"""Unit and negative-case tests for Multi-Agent -> Multi-Shop guardrails and brief aggregator."""

from __future__ import annotations

import datetime as dt
import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from core.brief_aggregator import (
    PendingL2Item,
    build_pending_l2_queue,
    main,
    parse_pipeline_report,
    render_evening_closeout,
    render_morning_brief,
)
from core.guardrails import (
    ApprovalTier,
    GateEvidence,
    GateMode,
    ScheduleMode,
    ThreeLayerSignOff,
    ToolPolicyDecision,
    can_graduate_scheduled_job,
    can_promote_gate_mode,
    check_fix_round_escalation,
    check_immutable_verifier_integrity,
    check_storefront_consistency,
    check_tool_install_policy,
    classify_action,
    compute_eval_health,
    evaluate_campaign_health,
    scan_storefront_text,
    should_promote_leak_to_rule,
    verify_protected_file_hashes,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
# Known literal SHA-256 of b"baseline-v1\n" (independently computed, not self-referential)
_KNOWN_BASELINE_BYTES = b"baseline-v1\n"
_KNOWN_BASELINE_SHA256 = "cfe421a6cd123c0781eea7fb04b0f78e3e44e1ae9d56638e75333b60ddae954a"


class TestGuardrails(unittest.TestCase):
    def test_approval_tiers_including_creative_and_landing_page(self) -> None:
        self.assertEqual(classify_action("sync_inventory"), ApprovalTier.L0_AUTO)
        self.assertEqual(classify_action("generate_creative_storyboard_draft"), ApprovalTier.L0_AUTO)
        self.assertEqual(classify_action("draft_paid_landing_page"), ApprovalTier.L1_PROPOSE)
        self.assertEqual(classify_action("prepare_creative_preview"), ApprovalTier.L1_PROPOSE)
        self.assertEqual(classify_action("publish_creative_asset"), ApprovalTier.L2_HUMAN_REQUIRED)
        self.assertEqual(classify_action("publish_paid_landing_page"), ApprovalTier.L2_HUMAN_REQUIRED)
        self.assertEqual(classify_action("spend_new_ad_budget"), ApprovalTier.L2_HUMAN_REQUIRED)
        self.assertEqual(classify_action("unknown_risky_op"), ApprovalTier.L2_HUMAN_REQUIRED)

    def test_fail_3_rounds_escalation(self) -> None:
        esc2, _ = check_fix_round_escalation(2, max_rounds=3)
        self.assertFalse(esc2)
        esc3, msg3 = check_fix_round_escalation(3, max_rounds=3)
        self.assertTrue(esc3)
        self.assertIn("ESCALATE", msg3)
        with self.assertRaises(ValueError):
            check_fix_round_escalation(-1)

    def test_immutable_verifier_directory_prefix_and_independent_sha256(self) -> None:
        protected = ["core/guardrails.py", "tests/", "REVIEW.md"]
        ok_clean, v_clean = check_immutable_verifier_integrity(
            ["templates/worker-brief.md"], protected, gate_mode=GateMode.ENFORCE
        )
        self.assertTrue(ok_clean)
        self.assertEqual(v_clean, [])

        ok_nested, v_nested = check_immutable_verifier_integrity(
            ["tests/test_pipeline.py", "./tests/sub/helper.py"], protected, gate_mode=GateMode.ENFORCE
        )
        self.assertFalse(ok_nested)
        self.assertEqual(len(v_nested), 2)

        ok_trav, v_trav = check_immutable_verifier_integrity(
            ["../outside.py"], protected, gate_mode=GateMode.ENFORCE
        )
        self.assertFalse(ok_trav)
        self.assertTrue(v_trav)

        ok_obs, v_obs = check_immutable_verifier_integrity(
            ["core/guardrails.py"], protected, gate_mode=GateMode.OBSERVE
        )
        self.assertTrue(ok_obs)
        self.assertTrue(v_obs and "OBSERVE" in v_obs[0])

        # Empty baseline and invalid non-hex digest MUST be rejected
        ok_empty, _ = verify_protected_file_hashes(REPO_ROOT, {})
        self.assertFalse(ok_empty)
        ok_nonhex, _ = verify_protected_file_hashes(REPO_ROOT, {"REVIEW.md": "not-a-sha256"})
        self.assertFalse(ok_nonhex)

        # Independent fixture file verified against hardcoded literal SHA-256
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            (td_path / "REVIEW.md").write_bytes(_KNOWN_BASELINE_BYTES)
            ok_lit, errs_lit = verify_protected_file_hashes(td_path, {"REVIEW.md": _KNOWN_BASELINE_SHA256})
            self.assertTrue(ok_lit, errs_lit)
            (td_path / "REVIEW.md").write_bytes(b"tampered\n")
            ok_tamper, errs_tamper = verify_protected_file_hashes(td_path, {"REVIEW.md": _KNOWN_BASELINE_SHA256})
            self.assertFalse(ok_tamper)
            self.assertTrue(errs_tamper)

    def test_observe_to_enforce_leak_to_rule_and_draft_burn_in(self) -> None:
        ok_jump, _ = can_promote_gate_mode(
            current_mode=GateMode.OFF, target_mode=GateMode.ENFORCE, observe_runs=5, observe_false_positives=0, human_approved=True
        )
        self.assertFalse(ok_jump)
        ok_fp, _ = can_promote_gate_mode(
            current_mode=GateMode.OBSERVE, target_mode=GateMode.ENFORCE, observe_runs=5, observe_false_positives=1, human_approved=True
        )
        self.assertFalse(ok_fp)
        ok_prom, _ = can_promote_gate_mode(
            current_mode=GateMode.OBSERVE, target_mode=GateMode.ENFORCE, observe_runs=3, observe_false_positives=0, human_approved=True
        )
        self.assertTrue(ok_prom)

        self.assertFalse(should_promote_leak_to_rule(["T01"], detectable_from_diff=True, min_incidents=1))
        self.assertFalse(should_promote_leak_to_rule(["T01", "T01"], detectable_from_diff=True))
        self.assertFalse(should_promote_leak_to_rule(["T01", "T02"], detectable_from_diff=False))
        self.assertTrue(should_promote_leak_to_rule(["T01", "T02"], detectable_from_diff=True))

        ok_auto_skip, msg_skip = can_graduate_scheduled_job(
            current_mode=ScheduleMode.AUTO, burn_in_completed_runs=1, required_burn_in_runs=3, human_approved=True
        )
        self.assertFalse(ok_auto_skip)
        self.assertIn("POLICY VIOLATION", msg_skip)

        ok_auto_unapproved, _ = can_graduate_scheduled_job(
            current_mode=ScheduleMode.AUTO, burn_in_completed_runs=3, required_burn_in_runs=3, human_approved=False
        )
        self.assertFalse(ok_auto_unapproved)

        ok_grad, _ = can_graduate_scheduled_job(
            current_mode=ScheduleMode.DRAFT, burn_in_completed_runs=3, required_burn_in_runs=3, human_approved=True
        )
        self.assertTrue(ok_grad)

    def test_three_non_interchangeable_gates_strict_sha_evidence_and_l2(self) -> None:
        h_v1 = "a" * 64
        g1 = GateEvidence(True, "Codex", "openai", "v1.0", h_v1, "logs/g1.json")
        g2 = GateEvidence(True, "Antigravity", "google", "v1.0", h_v1, "logs/g2.md")
        g3_ok = GateEvidence(True, "Claude Opus", "anthropic", "v1.0", h_v1, "logs/g3.md")

        ok, missing = ThreeLayerSignOff(g1, g2, g3_ok, human_l2_approved=True, human_approver="owner").ready_for_final_release()
        self.assertTrue(ok, missing)

        # Reject non-SHA256 string even if identical across all 3 gates
        bad_g1 = GateEvidence(True, "Codex", "openai", "v1.0", "fake-hash", "logs/g1.json")
        bad_g2 = GateEvidence(True, "Antigravity", "google", "v1.0", "fake-hash", "logs/g2.md")
        bad_g3 = GateEvidence(True, "Claude Opus", "anthropic", "v1.0", "fake-hash", "logs/g3.md")
        ok_badhash, err_bh = ThreeLayerSignOff(bad_g1, bad_g2, bad_g3, human_l2_approved=True, human_approver="owner").ready_for_final_release()
        self.assertFalse(ok_badhash)
        self.assertTrue(any("64-char hex" in e for e in err_bh))

        # Reject reused evidence_ref across gates
        dup_g3 = GateEvidence(True, "Claude Opus", "anthropic", "v1.0", h_v1, "logs/g1.json")
        ok_dup, err_dup = ThreeLayerSignOff(g1, g2, dup_g3, human_l2_approved=True, human_approver="owner").ready_for_final_release()
        self.assertFalse(ok_dup)
        self.assertTrue(any("Evidence reuse" in e for e in err_dup))

        # Reject same vendor on Gate 3
        sv_g3 = GateEvidence(True, "OtherOpenAI", "openai", "v1.0", h_v1, "logs/g3.md")
        ok_sv, err_sv = ThreeLayerSignOff(g1, g2, sv_g3, human_l2_approved=True, human_approver="owner").ready_for_final_release()
        self.assertFalse(ok_sv)
        self.assertTrue(any("Cross-vendor" in e for e in err_sv))

        # Reject missing mandatory Human L2 sign-off
        ok_l2, err_l2 = ThreeLayerSignOff(g1, g2, g3_ok, human_l2_approved=False).ready_for_final_release()
        self.assertFalse(ok_l2)
        self.assertTrue(any("Mandatory Human L2" in e for e in err_l2))

    def test_tri_state_tool_policy_and_single_scheduler(self) -> None:
        for bad in ("garinasset/leak-check", "厘查", "https://osiris.example", "OSIRIS"):
            dec, msg = check_tool_install_policy(bad)
            self.assertEqual(dec, ToolPolicyDecision.DENY)
            self.assertIn("HARD BLOCKED", msg)

        for bad_purpose in ("PII lookup", "lookup personal phone", "scrape pii"):
            dec_p, _ = check_tool_install_policy("generic-cli", purpose=bad_purpose)
            self.assertEqual(dec_p, ToolPolicyDecision.DENY)

        dec_plugin, _ = check_tool_install_policy("Node-RED", as_second_scheduler=False)
        self.assertEqual(dec_plugin, ToolPolicyDecision.L2_APPROVAL_REQUIRED)

        dec_builtin, _ = check_tool_install_policy("core.brief_aggregator", is_builtin=True)
        self.assertEqual(dec_builtin, ToolPolicyDecision.ALLOW_BUILTIN)

        for opt in ("Huginn", "OpenRefine", "Listmonk", "Node-RED"):
            dec_dup, msg_dup = check_tool_install_policy(opt, as_second_scheduler=True)
            self.assertEqual(dec_dup, ToolPolicyDecision.DENY)
            self.assertIn("optional data/connector plugin", msg_dup)

    def test_eval_health_zero_denominator_and_negative_rejection(self) -> None:
        healthy = compute_eval_health(verified_shipped=10, unverified_drafts=5, rollbacks=1)
        self.assertEqual(healthy.rollback_rate, 0.1)
        self.assertEqual(healthy.health_status, "HEALTHY")

        # 0 shipped with 1 rollback -> rollback_rate is None (not 0% or 100%) AND SLOW_DOWN_ADD_CHECKS
        zero_bad = compute_eval_health(verified_shipped=0, unverified_drafts=3, rollbacks=1)
        self.assertIsNone(zero_bad.rollback_rate)
        self.assertEqual(zero_bad.health_status, "SLOW_DOWN_ADD_CHECKS")

        zero_empty = compute_eval_health(verified_shipped=0, unverified_drafts=2, rollbacks=0)
        self.assertIsNone(zero_empty.rollback_rate)
        self.assertEqual(zero_empty.health_status, "NO_VERIFIED_DATA")

        with self.assertRaises(ValueError):
            compute_eval_health(verified_shipped=-1, unverified_drafts=0, rollbacks=0)

    def test_campaign_missing_negative_budget_expired_and_renewal(self) -> None:
        today = dt.date(2026, 12, 7)

        # Negative dailyBudgetUsd -> MISSING_METRICS (never OK / $0.00)
        d_neg = evaluate_campaign_health(
            {"campaignId": "c_neg", "name": "NegBudget", "storeId": "shop-a", "state": "ENABLED", "dailyBudgetUsd": -5.0, "endDate": "2026-12-20", "costUsd": 1.0, "clicks": 1, "orders": 1},
            today=today,
        )
        self.assertEqual(d_neg.status, "MISSING_METRICS")
        self.assertTrue(d_neg.requires_human_approval)

        # Missing orders on ENABLED -> MISSING_METRICS (never false stop-loss)
        d_miss = evaluate_campaign_health(
            {"campaignId": "c0", "name": "MissingOrders", "storeId": "shop-a", "state": "ENABLED", "dailyBudgetUsd": 10.0, "costUsd": 45.0, "clicks": 50},
            today=today,
        )
        self.assertEqual(d_miss.status, "MISSING_METRICS")

        # renewal_extend_days <= 0 raises ValueError
        with self.assertRaises(ValueError):
            evaluate_campaign_health(
                {"campaignId": "c_bad", "name": "BadExt", "storeId": "shop-a", "state": "ENABLED", "dailyBudgetUsd": 5.0, "endDate": "2026-12-01", "costUsd": 4.0, "clicks": 2, "orders": 1},
                today=today,
                renewal_extend_days=0,
            )

        # Expired 6 days ago -> EXPIRED_NEEDS_REVIEW with future date
        d_exp = evaluate_campaign_health(
            {"campaignId": "c_exp", "name": "OldCamp", "storeId": "shop-a", "state": "ENABLED", "dailyBudgetUsd": 5.0, "endDate": "2026-12-01", "costUsd": 4.0, "clicks": 2, "orders": 1},
            today=today,
        )
        self.assertEqual(d_exp.status, "EXPIRED_NEEDS_REVIEW")
        self.assertIn("2026-12-11", d_exp.recommended_action)

        # T-1 renewal & stop-loss
        d_t1 = evaluate_campaign_health(
            {"campaignId": "c1", "name": "ShopA_Phrase", "storeId": "shop-a", "state": "ENABLED", "dailyBudgetUsd": 4.5, "endDate": "2026-12-08", "costUsd": 2.4, "clicks": 2, "orders": 1},
            today=today,
        )
        self.assertEqual(d_t1.status, "RENEWAL_ALERT")

        d_sl = evaluate_campaign_health(
            {"campaignId": "c2", "name": "ShopA_Broad", "storeId": "shop-a", "state": "ENABLED", "dailyBudgetUsd": 10.0, "endDate": "2026-12-12", "costUsd": 31.0, "clicks": 25, "orders": 0},
            today=today,
        )
        self.assertEqual(d_sl.status, "STOP_LOSS_TRIPPED")

    def test_storefront_scanner_full_redaction_and_consistency(self) -> None:
        clean = "Orders ship in 3-5 business days. Contact support@shop-b.example for help."
        res_clean = scan_storefront_text(
            clean,
            forbidden_competitor_terms=["CompetitorX"],
            allowed_support_emails=["support@shop-b.example"],
        )
        self.assertTrue(res_clean.passed)

        # Synthetic RFC 2606 email + HTML attrs BOTH outside and inside placeholders (including '>' inside quoted attr) MUST NEVER leak
        dirty = (
            '<a href="https://secret.example/token=123">Refund</a> '
            '[INSERT <img alt="a>b" title="https://leak.example/x"> alice@personal.example] '
            "My Store CompetitorX shpat_1234567890abcdefghij"
        )
        res = scan_storefront_text(dirty, forbidden_competitor_terms=["CompetitorX"])
        self.assertFalse(res.passed)
        self.assertEqual(res.leaked_personal_emails, ["a***@personal.example"])
        self.assertIn("[PLACEHOLDER:BRACKET_PLACEHOLDER]", res.placeholders)
        combined_report = " ".join(res.placeholders + res.raw_html_tags + res.leaked_secrets)
        self.assertNotIn("secret.example", combined_report)
        self.assertNotIn("leak.example", combined_report)
        self.assertNotIn("alice@personal.example", combined_report)

        # Single page or all-null fields MUST fail cross-page consistency
        ok_single, _ = check_storefront_consistency(
            {"buy_box": {"dispatch_window": "3-5 business days", "unit_price_usd": "10.00", "shipping_payer": "customer"}}
        )
        self.assertFalse(ok_single)

        ok_nulls, _ = check_storefront_consistency(
            {
                "buy_box": {"dispatch_window": None, "unit_price_usd": None, "shipping_payer": None},
                "policy": {"dispatch_window": None, "unit_price_usd": None, "shipping_payer": None},
            }
        )
        self.assertFalse(ok_nulls)

        # Conflicting pages detected cleanly
        ok_conf, mismatches = check_storefront_consistency(
            {
                "buy_box": {"dispatch_window": "3-5 business days", "unit_price_usd": "10.00", "shipping_payer": "customer"},
                "shipping_policy": {"dispatch_window": "7-10 business days", "unit_price_usd": "10.00", "shipping_payer": "customer"},
                "faq": {"dispatch_window": "3-5 business days", "unit_price_usd": "20.00", "shipping_payer": "customer"},
            }
        )
        self.assertFalse(ok_conf)
        self.assertEqual(len(mismatches), 2)


class TestBriefAggregator(unittest.TestCase):
    def test_morning_evening_stdout_exact_line_count_and_active_cap(self) -> None:
        sample_dir = REPO_ROOT / "examples" / "sample-day"
        run_date = dt.date(2026, 12, 7)
        reports = [parse_pipeline_report(p, run_date=run_date) for p in sorted(sample_dir.glob("*.md"))]
        self.assertEqual(len(reports), 4)
        self.assertEqual(sum(1 for r in reports if r.is_no_signal), 1)
        self.assertEqual(sum(1 for r in reports if r.is_quarantined), 0)

        # Check stdout exact physical line count (no extra print() blank newline!)
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc_std = main(
                [
                    "--mode",
                    "evening",
                    "--dir",
                    str(sample_dir),
                    "--config",
                    str(REPO_ROOT / "config.example.json"),
                    "--date",
                    "2026-12-07",
                ]
            )
        self.assertEqual(rc_std, 0)
        stdout_text = buf.getvalue()
        self.assertEqual(stdout_text.count("\n"), 10)
        self.assertLessEqual(len(stdout_text.splitlines()), 15)
        self.assertIn("live active cap $14.50", stdout_text)

    def test_negative_cases_strict_headers_bool_parsing_currency_and_overflow_stdout(self) -> None:
        # Missing dir -> exit 2
        self.assertEqual(
            main(["--mode", "morning", "--dir", str(REPO_ROOT / "examples" / "nope"), "--config", str(REPO_ROOT / "config.example.json"), "--date", "2026-12-07"]),
            2,
        )

        # Protected --out rejected even if custom config omits protectedVerifierPaths
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            minimal_cfg = td_path / "min.json"
            minimal_cfg.write_text(json.dumps({"storeModePlugins": [], "sampleCampaigns": []}), encoding="utf-8")
            rc_prot = main(
                [
                    "--mode",
                    "evening",
                    "--dir",
                    str(REPO_ROOT / "examples" / "sample-day"),
                    "--config",
                    str(minimal_cfg),
                    "--date",
                    "2026-12-07",
                    "--out",
                    str(REPO_ROOT / "tests" / "test_pipeline.py"),
                ]
            )
            self.assertEqual(rc_prot, 2)

            # Out-of-order headers, duplicate Status, tomorrow date, .test TLD, and 4 URLs
            (td_path / "01-out-of-order.md").write_text(
                "Timestamp: 2026-12-07 07:00 UTC\nStatus: DONE\nFindings: x\nImpact: y\nDeep-Read: No\nhttps://example.org/1\n",
                encoding="utf-8",
            )
            (td_path / "02-dup-status.md").write_text(
                "Status: DONE\nTimestamp: 2026-12-07 07:00 UTC\nFindings: x\nImpact: y\nDeep-Read: No\nStatus: NO_SIGNAL\nhttps://example.org/1\n",
                encoding="utf-8",
            )
            (td_path / "03-tomorrow.md").write_text(
                "Status: DONE\nTimestamp: 2026-12-08 07:00 UTC\nFindings: x\nImpact: y\nDeep-Read: No\nhttps://example.org/1\n",
                encoding="utf-8",
            )
            (td_path / "04-four-links-test-tld.md").write_text(
                "Status: DONE\nTimestamp: 2026-12-07 07:00 UTC\nFindings: x\nImpact: y\nDeep-Read: No\n"
                "https://a.test/1 https://b.test/2 https://c.test/3 https://d.test/4\n",
                encoding="utf-8",
            )
            s1 = parse_pipeline_report(td_path / "01-out-of-order.md", run_date=dt.date(2026, 12, 7))
            s2 = parse_pipeline_report(td_path / "02-dup-status.md", run_date=dt.date(2026, 12, 7))
            s3 = parse_pipeline_report(td_path / "03-tomorrow.md", run_date=dt.date(2026, 12, 7))
            s4 = parse_pipeline_report(td_path / "04-four-links-test-tld.md", run_date=dt.date(2026, 12, 7))
            self.assertTrue(s1.is_quarantined and s2.is_quarantined and s3.is_quarantined)
            self.assertFalse(s4.is_quarantined)
            self.assertEqual(s4.real_links, [])
            self.assertEqual(len(s4.demo_links), 4)

            # String "false" for humanApproved MUST NOT bypass AUTO approval check
            q_jobs = build_pending_l2_queue(
                [],
                scheduled_jobs=[
                    {"jobId": "sneaky-job", "mode": "AUTO", "burnInCompletedRuns": 5, "requiredBurnInRuns": 3, "humanApproved": "false"}
                ],
            )
            self.assertTrue(any(it.category == "JOB_POLICY_VIOLATION" and it.title == "sneaky-job" for it in q_jobs))

            # Non-USD store, expired ENABLED excluded from active cap, missing spend shown as MISSING, all 4 URLs shown
            eur_stores = [{"id": "shop-eu", "mode": "brand-d2c", "currency": "EUR", "timezone": "Europe/Berlin", "dataCutoff": "2026-12-07 08:00 UTC", "storeOrders": 5}]
            c_ok = evaluate_campaign_health(
                {"campaignId": "e1", "name": "EU_Live", "storeId": "shop-eu", "state": "ENABLED", "dailyBudgetUsd": 5.0, "endDate": "2026-12-20", "costUsd": 3.0, "clicks": 2, "orders": 1},
                today=dt.date(2026, 12, 7),
            )
            c_exp = evaluate_campaign_health(
                {"campaignId": "e2", "name": "EU_Expired", "storeId": "shop-eu", "state": "ENABLED", "dailyBudgetUsd": 7.0, "endDate": "2026-12-01", "costUsd": 2.0, "clicks": 1, "orders": 1},
                today=dt.date(2026, 12, 7),
            )
            c_miss = evaluate_campaign_health(
                {"campaignId": "e3", "name": "EU_Missing", "storeId": "shop-eu", "state": "ENABLED", "dailyBudgetUsd": 4.0, "endDate": "2026-12-20"},
                today=dt.date(2026, 12, 7),
            )
            ev = compute_eval_health(verified_shipped=4, unverified_drafts=1, rollbacks=0)
            brief = render_morning_brief([s4], [c_ok, c_exp, c_miss], ev, [], project_name="Demo", run_date=dt.date(2026, 12, 7), stores=eur_stores)
            self.assertIn("EUR 5.00", brief)
            self.assertNotIn("EUR 12.00", brief)
            self.assertIn("MISSING (partial EUR 5.00)", brief)
            self.assertIn("https://d.test/4", brief)

            # 10 multi-line L2 items -> evening closeout strictly <= 15 even if caller passes max_lines=16
            many_items = [
                PendingL2Item(0, "STOP_LOSS_TRIPPED", f"Camp_{i}\nLine2", f"Detail\nLine2 ({i})")
                for i in range(10)
            ]
            closeout = render_evening_closeout([s4], [], ev, many_items, run_date=dt.date(2026, 12, 7), store_count=4, max_lines=16)
            self.assertEqual(closeout.count("\n"), 15)
            self.assertLessEqual(len(closeout.splitlines()), 15)
            self.assertIn("L2 Overflow", closeout)

            # Case-alias protection (review.md vs REVIEW.md), IPv6 URL safety, expired excluded, empty array consistency rejected
            ok_case, _ = check_immutable_verifier_integrity(["review.md"], ["REVIEW.md"], gate_mode=GateMode.ENFORCE)
            self.assertFalse(ok_case)
            (td_path / "05-ipv6.md").write_text(
                "Status: DONE\nTimestamp: 2026-12-07 07:00 UTC\nFindings: ipv6\nImpact: ok\nDeep-Read: No\nhttps://[2001:db8::1]/report\n",
                encoding="utf-8",
            )
            s_ipv6 = parse_pipeline_report(td_path / "05-ipv6.md", run_date=dt.date(2026, 12, 7))
            self.assertFalse(s_ipv6.is_quarantined)
            self.assertIn("https://[2001:db8::1]/report", s_ipv6.all_links)
            ok_arr, _ = check_storefront_consistency(
                {"p1": {"dispatch_window": [], "unit_price_usd": {}, "shipping_payer": "customer"},
                 "p2": {"dispatch_window": [], "unit_price_usd": {}, "shipping_payer": "customer"}}
            )
            self.assertFalse(ok_arr)


class TestWorkflowSkillsAndLinks(unittest.TestCase):
    def test_five_commerce_workflow_skills_review_md_and_relative_links(self) -> None:
        self.assertTrue((REPO_ROOT / "REVIEW.md").is_file())
        self.assertTrue((REPO_ROOT / "CONTRIBUTING.md").is_file())
        self.assertTrue((REPO_ROOT / "SECURITY.md").is_file())
        self.assertTrue((REPO_ROOT / ".github" / "workflows" / "ci.yml").is_file())

        expected = [
            "product-selection-radar",
            "store-launch-qa",
            "ads-and-traffic-ops",
            "creative-production",
            "verify-and-audit-gate",
        ]
        skills_root = REPO_ROOT / "skills"
        actual_dirs = sorted(p.name for p in skills_root.iterdir() if p.is_dir())
        self.assertEqual(actual_dirs, sorted(expected))

        for skill_name in expected:
            skill_file = skills_root / skill_name / "SKILL.md"
            self.assertTrue(skill_file.is_file(), f"Missing {skill_file}")
            text = skill_file.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\n"), f"{skill_file} missing YAML frontmatter")
            self.assertIn(f"name: {skill_name}\n", text)
            self.assertIn("description:", text)

        link_re = re.compile(r"\[[^\]]+\]\(([^)#\s]+)(?:#[^)]+)?\)")
        for md in sorted(REPO_ROOT.rglob("*.md")):
            if ".git" in md.parts:
                continue
            txt = md.read_text(encoding="utf-8")
            for target in link_re.findall(txt):
                if target.startswith(("http://", "https://", "mailto:")):
                    continue
                self.assertTrue((md.parent / target).resolve().exists(), f"Broken link '{target}' in {md}")


if __name__ == "__main__":
    unittest.main()
