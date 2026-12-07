"""Compile daily Stage 1 Grok X-scouting reports into:
1) 08:15 3-Minute Morning Decision Brief (--mode morning)
2) Strict <= 15-Line Evening Closeout Summary (--mode evening)

Usage:
    python3 -m core.brief_aggregator --mode morning --dir examples/sample-day --config config.example.json
    python3 -m core.brief_aggregator --mode evening --dir examples/sample-day --config config.example.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence
from urllib.parse import urlparse

from core.guardrails import (
    CampaignHealthDecision,
    EvalHealthSummary,
    GateMode,
    ScheduleMode,
    can_graduate_scheduled_job,
    check_immutable_verifier_integrity,
    compute_eval_health,
    evaluate_campaign_health,
)

_CANONICAL_HEADER_ORDER: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("status", re.compile(r"^\s*(?:Status|状态)\s*[:：]\s*(.+?)\s*$", re.I)),
    ("timestamp", re.compile(r"^\s*(?:Timestamp|交差时间)\s*[:：]\s*(.+?)\s*$", re.I)),
    ("findings", re.compile(r"^\s*(?:Findings|有什么)\s*[:：]\s*(.+?)\s*$", re.I)),
    ("impact", re.compile(r"^\s*(?:Impact|对我们有什么帮助)\s*[:：]\s*(.+?)\s*$", re.I)),
    ("deep_read", re.compile(r"^\s*(?:Deep-Read|建议细看原文)\s*[:：]\s*(.+?)\s*$", re.I)),
)
_URL_RE = re.compile(r"https?://(?:\[[0-9a-fA-F:]+\]|[^\s<>\"']+)(?:[^\s<>\"']*)")
_ANY_STATUS_LINE_RE = re.compile(r"^\s*(?:Status|状态)\s*[:：]", re.I)
_DATE_IN_TS_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_DEMO_HOST_SUFFIXES = (
    ".example",
    ".example.com",
    ".example.org",
    ".example.net",
    ".test",
    ".invalid",
    ".localhost",
)
_DEMO_EXACT_HOSTS = frozenset(
    {"example.com", "example.org", "example.net", "example", "test", "invalid", "localhost", "127.0.0.1", "::1"}
)
_DEFAULT_PROTECTED_PATHS = ("core/guardrails.py", "tests/", "REVIEW.md")


def _one_line(text: object) -> str:
    """Collapse any embedded newlines/tabs so rendered single-line entries stay strictly single-line."""
    return " ".join(str(text or "").split())


def _parse_strict_bool(val: object) -> bool:
    """Accept ONLY genuine JSON boolean True; never coerce strings like 'false' to True."""
    return val is True


def _clean_extracted_url(raw: str) -> str:
    url = raw.rstrip(".,;:")
    while url.endswith(")") and url.count(")") > url.count("("):
        url = url[:-1]
    while url.endswith("]") and url.count("]") > url.count("["):
        url = url[:-1]
    return url


def _is_demo_url(url: str) -> bool:
    try:
        host = (urlparse(url).hostname or "").rstrip(".").lower()
    except ValueError:
        return True
    if not host:
        return True
    if host in _DEMO_EXACT_HOSTS:
        return True
    return any(host.endswith(suf) for suf in _DEMO_HOST_SUFFIXES)


def _fmt_money(amount: float, currency: str) -> str:
    ccy = _one_line(currency or "USD").upper()
    return f"${amount:.2f}" if ccy == "USD" else f"{ccy} {amount:.2f}"


@dataclass
class PipelineSignal:
    filename: str
    status: str
    timestamp: str
    findings: str
    impact: str
    deep_read: str
    real_links: list[str] = field(default_factory=list)
    demo_links: list[str] = field(default_factory=list)
    contract_warnings: list[str] = field(default_factory=list)
    is_no_signal: bool = False
    is_quarantined: bool = False

    @property
    def all_links(self) -> list[str]:
        return self.real_links + self.demo_links


@dataclass(frozen=True)
class PendingL2Item:
    severity: int  # 0=critical, 1=high, 2=normal
    category: str
    title: str
    detail: str


def parse_pipeline_report(
    path: Path,
    *,
    run_date: dt.date | None = None,
    max_age_days: int = 3,
) -> PipelineSignal:
    """Parse and strictly validate the top 5-line header contract in canonical order."""
    text = path.read_text(encoding="utf-8")
    all_lines = text.splitlines()
    top_five = all_lines[:5]

    extracted = {key: "" for key, _ in _CANONICAL_HEADER_ORDER}
    warnings: list[str] = []

    if len(top_five) < 5:
        warnings.append(f"Header contract violation: expected 5 top header lines, found {len(top_five)}.")

    for idx, (key, pat) in enumerate(_CANONICAL_HEADER_ORDER):
        line = top_five[idx] if idx < len(top_five) else ""
        m = pat.match(line)
        if m:
            extracted[key] = _one_line(m.group(1))
        else:
            warnings.append(f"Line {idx + 1} must be canonical '{key}' header.")

    # Reject duplicate or contradictory Status headers (including empty 'Status:') anywhere in the document
    extra_status_lines = [
        i + 1 for i, ln in enumerate(all_lines[1:], start=1) if _ANY_STATUS_LINE_RE.match(ln)
    ]
    if extra_status_lines:
        warnings.append(f"Duplicate/contradictory Status header found on line(s): {extra_status_lines}.")

    raw_status = extracted["status"].upper()
    is_no_signal = raw_status == "NO_SIGNAL"
    is_done = raw_status == "DONE"
    if raw_status and not (is_done or is_no_signal):
        warnings.append(f"Invalid Status '{extracted['status']}' (expected exact DONE or NO_SIGNAL).")

    # Date freshness check (strictly reject future dates rep_date > run_date)
    ts_match = _DATE_IN_TS_RE.search(extracted["timestamp"])
    if not ts_match:
        warnings.append("Missing ISO date (YYYY-MM-DD) in Timestamp header.")
    elif run_date is not None:
        try:
            rep_date = dt.date.fromisoformat(ts_match.group(1))
            age = (run_date - rep_date).days
            if age > max_age_days:
                warnings.append(
                    f"Stale report dated {rep_date.isoformat()} ({age}d older than run date {run_date.isoformat()})."
                )
            elif age < 0:
                warnings.append(
                    f"Future-dated report {rep_date.isoformat()} ahead of run date {run_date.isoformat()}."
                )
        except ValueError:
            warnings.append(f"Unparseable Timestamp date '{ts_match.group(1)}'.")

    raw_links = sorted({_clean_extracted_url(u) for u in _URL_RE.findall(text) if _clean_extracted_url(u)})
    real_links = [u for u in raw_links if not _is_demo_url(u)]
    demo_links = [u for u in raw_links if _is_demo_url(u)]

    if is_done and not raw_links:
        warnings.append("Status is DONE but zero http(s) source links were found.")

    is_quarantined = bool(warnings) or not (is_done or is_no_signal)

    return PipelineSignal(
        filename=path.name,
        status=extracted["status"] or "UNKNOWN",
        timestamp=extracted["timestamp"] or "n/a",
        findings=extracted["findings"] or "(missing findings)",
        impact=extracted["impact"] or "(missing impact)",
        deep_read=extracted["deep_read"] or "No",
        real_links=real_links,
        demo_links=demo_links,
        contract_warnings=warnings,
        is_no_signal=is_no_signal and not is_quarantined,
        is_quarantined=is_quarantined,
    )


def build_pending_l2_queue(
    campaign_decisions: Sequence[CampaignHealthDecision],
    *,
    scheduled_jobs: Sequence[dict] = (),
    quarantined_signals: Sequence[PipelineSignal] = (),
    orphan_store_campaigns: Sequence[CampaignHealthDecision] = (),
    extra_proposals: Sequence[dict] = (),
) -> list[PendingL2Item]:
    """Assemble a single unified, severity-sorted L2 approval queue across ads, jobs, feeds, and proposals."""
    items: list[PendingL2Item] = []

    sev_map = {
        "STOP_LOSS_TRIPPED": 0,
        "EXPIRED_NEEDS_REVIEW": 1,
        "MISSING_METRICS": 1,
        "RENEWAL_ALERT": 2,
    }
    for dec in campaign_decisions:
        if dec.requires_human_approval:
            items.append(
                PendingL2Item(
                    severity=sev_map.get(dec.status, 2),
                    category=dec.status,
                    title=_one_line(dec.name),
                    detail=_one_line(dec.recommended_action),
                )
            )

    for orphan in orphan_store_campaigns:
        items.append(
            PendingL2Item(
                severity=1,
                category="ORPHAN_STORE",
                title=_one_line(orphan.name),
                detail=f"Campaign storeId '{_one_line(orphan.store_id) or 'missing'}' is not registered in storeModePlugins.",
            )
        )

    for job in scheduled_jobs:
        jid = _one_line(job.get("jobId", "unknown-job"))
        raw_mode = str(job.get("mode", "DRAFT")).strip().upper()
        mode = ScheduleMode.AUTO if raw_mode == "AUTO" else ScheduleMode.DRAFT
        completed = int(job.get("burnInCompletedRuns", 0))
        required = int(job.get("requiredBurnInRuns", 3))
        approved = _parse_strict_bool(job.get("humanApproved"))
        ok, msg = can_graduate_scheduled_job(
            current_mode=mode,
            burn_in_completed_runs=completed,
            required_burn_in_runs=required,
            human_approved=approved,
        )
        if not ok:
            is_violation = msg.startswith("POLICY VIOLATION")
            if is_violation or completed >= required:
                items.append(
                    PendingL2Item(
                        severity=0 if is_violation else 2,
                        category="JOB_POLICY_VIOLATION" if is_violation else "JOB_GRADUATION",
                        title=jid,
                        detail=_one_line(msg),
                    )
                )

    for sig in quarantined_signals:
        items.append(
            PendingL2Item(
                severity=1,
                category="QUARANTINED_FEED",
                title=_one_line(sig.filename),
                detail=_one_line("; ".join(sig.contract_warnings) or "Contract validation failed."),
            )
        )

    for prop in extra_proposals:
        items.append(
            PendingL2Item(
                severity=2,
                category=_one_line(prop.get("category", "L2_PROPOSAL")).upper(),
                title=_one_line(prop.get("title", "Unnamed Proposal")),
                detail=_one_line(prop.get("action", "Review and approve/reject.")),
            )
        )

    items.sort(key=lambda x: (x.severity, x.category, x.title))
    return items


def _is_live_budget_campaign(dec: CampaignHealthDecision) -> bool:
    return (
        dec.state == "ENABLED"
        and dec.status not in ("EXPIRED_NEEDS_REVIEW", "INACTIVE", "MISSING_METRICS")
        and (dec.days_left is None or dec.days_left >= 0)
        and dec.daily_budget_usd is not None
    )


def render_morning_brief(
    signals: Sequence[PipelineSignal],
    campaign_decisions: Sequence[CampaignHealthDecision],
    eval_health: EvalHealthSummary,
    l2_queue: Sequence[PendingL2Item],
    *,
    project_name: str,
    run_date: dt.date,
    stores: Sequence[dict],
    draft_jobs: Sequence[str] = (),
    timezone: str = "UTC",
    data_cutoff: str = "n/a",
) -> str:
    """Render the 08:15 3-Minute Morning Decision Brief with full store/currency/timezone traceability."""
    active = [s for s in signals if not s.is_no_signal and not s.is_quarantined]
    folded = [s for s in signals if s.is_no_signal]
    quarantined = [s for s in signals if s.is_quarantined]
    rate_str = f"{eval_health.rollback_rate:.1%}" if eval_health.rollback_rate is not None else "n/a"

    lines = [
        f"# 08:15 3-Minute Morning Decision Brief | {run_date.isoformat()}",
        "",
        f"> **System**: {_one_line(project_name)} ({len(stores)} store plugins · TZ `{_one_line(timezone)}` · Cutoff `{_one_line(data_cutoff)}`) "
        f"| **Active Signals**: {len(active)}/{len(signals)} | **Folded `NO_SIGNAL`**: {len(folded)} "
        f"| **Quarantined**: {len(quarantined)} | **Verified Shipped**: {eval_health.verified_shipped} "
        f"| **Rollback Rate**: {rate_str} ({eval_health.health_status})",
        "",
        "## 1. Per-Store Reconciliation & Ad Guardrails (Live Active Cap vs. Actual Spend)",
        "",
    ]

    store_ccy_map: dict[str, str] = {}
    if stores:
        lines.extend(
            [
                "| Store Plugin | Mode | Currency / TZ | Cutoff | Store Orders | Ad-Attr Orders | Active Cap | Actual Spend |",
                "|---|---|---|---|---:|---:|---:|---:|",
            ]
        )
        for st in stores:
            sid = _one_line(st.get("id", "unknown"))
            mode = _one_line(st.get("mode", "n/a"))
            ccy = _one_line(st.get("currency", "USD")).upper()
            st_tz = _one_line(st.get("timezone", timezone))
            st_cutoff = _one_line(st.get("dataCutoff") or data_cutoff or "n/a")
            store_ccy_map[sid] = ccy
            store_orders = st.get("storeOrders")
            store_orders_txt = str(int(store_orders)) if isinstance(store_orders, int) and not isinstance(store_orders, bool) else "n/a"

            st_camps = [c for c in campaign_decisions if c.store_id == sid]
            live_camps = [c for c in st_camps if _is_live_budget_campaign(c)]
            cap_sum = sum(c.daily_budget_usd or 0.0 for c in live_camps)

            has_missing_cost = any(c.actual_cost_usd is None for c in st_camps)
            known_spend = sum(c.actual_cost_usd or 0.0 for c in st_camps)
            if has_missing_cost:
                spend_cell = f"MISSING (partial {_fmt_money(known_spend, ccy)})" if known_spend > 0 else "MISSING"
            else:
                spend_cell = _fmt_money(known_spend, ccy)

            has_missing_orders = any(c.attributed_orders is None for c in st_camps)
            known_attr_orders = sum(c.attributed_orders or 0 for c in st_camps)
            attr_orders_cell = f"MISSING ({known_attr_orders}+)" if has_missing_orders else str(known_attr_orders)

            lines.append(
                f"| `{sid}` | `{mode}` | {ccy} · `{st_tz}` | `{st_cutoff}` | {store_orders_txt} | {attr_orders_cell} "
                f"| {_fmt_money(cap_sum, ccy)} | {spend_cell} |"
            )
        lines.append("")
    else:
        lines.append("- **Warning**: Zero store plugins configured in `storeModePlugins`.")
        lines.append("")

    if not campaign_decisions:
        lines.append("- No campaigns configured.")
    else:
        lines.extend(
            [
                "| Campaign | Store | Status | Live Active Cap | Actual Spend | Days Left | Action | Gate |",
                "|---|---|---|---|---:|---:|---|---|",
            ]
        )
        for dec in campaign_decisions:
            ccy = store_ccy_map.get(dec.store_id, "USD")
            dleft = str(dec.days_left) if dec.days_left is not None else "n/a"
            if _is_live_budget_campaign(dec) and dec.daily_budget_usd is not None:
                cap_txt = _fmt_money(dec.daily_budget_usd, ccy)
            elif dec.status == "MISSING_METRICS":
                cap_txt = "MISSING"
            else:
                cap_txt = f"{_fmt_money(0.0, ccy)} (inactive/expired)"
            spend_txt = _fmt_money(dec.actual_cost_usd, ccy) if dec.actual_cost_usd is not None else "MISSING"
            gate = "L2 Required" if dec.requires_human_approval else "L0 OK"
            lines.append(
                f"| `{_one_line(dec.name)}` | `{_one_line(dec.store_id) or 'unassigned'}` | **{dec.status}** "
                f"| {cap_txt} | {spend_txt} | {dleft} | {_one_line(dec.recommended_action)} | {gate} |"
            )

    lines.extend(["", "## 2. Stage 1 Product Selection Signals", ""])
    if not active:
        lines.append("- No validated active signals passed contract checks today.")
        lines.append("")
    for sig in active:
        badge = "Deep-Read Recommended" if sig.deep_read.lower().startswith(("yes", "是")) else "Summary Only"
        if sig.real_links:
            link_badge = f"{len(sig.real_links)} external source link(s)"
        else:
            link_badge = f"{len(sig.demo_links)} demo link(s) only — not live-verified"
        lines.append(f"### `{sig.filename}` — {badge} ({link_badge})")
        lines.append(f"- **Timestamp**: `{sig.timestamp}`")
        lines.append(f"- **Findings**: {sig.findings}")
        lines.append(f"- **Actionable Impact**: {sig.impact}")
        lines.append(f"- **Sources**: {', '.join(sig.all_links)}")
        lines.append("")

    if folded:
        folded_names = ", ".join(f"`{s.filename}`" for s in folded)
        lines.append(f"> **Folded `NO_SIGNAL` feeds (zero noise)**: {folded_names}")
        lines.append("")

    if quarantined:
        lines.append("### Quarantined / Invalid Feeds (Excluded From Active Signals)")
        for sig in quarantined:
            lines.append(f"- `{sig.filename}` (`{sig.status}`): {'; '.join(sig.contract_warnings)}")
        lines.append("")

    if draft_jobs:
        lines.append(f"> **Scheduled Jobs Still in `DRAFT` Burn-In**: {', '.join(f'`{j}`' for j in draft_jobs)}")
        lines.append("")

    lines.extend(["## 3. 08:15 Unified Human L2 Approval Checkboxes (Nightly Proposals Only)", ""])
    if l2_queue:
        for item in l2_queue:
            lines.append(f"- [ ] **[{item.category}] {item.title}**: {item.detail}")
    else:
        lines.append("- [ ] No urgent L2 approvals today.")
    return "\n".join(lines) + "\n"


def render_evening_closeout(
    signals: Sequence[PipelineSignal],
    campaign_decisions: Sequence[CampaignHealthDecision],
    eval_health: EvalHealthSummary,
    l2_queue: Sequence[PendingL2Item],
    *,
    run_date: dt.date,
    store_count: int,
    max_lines: int = 15,
) -> str:
    """Render a strictly physical <= 15-line Evening Closeout Summary (hard-clamped <= 15)."""
    effective_max = min(max(1, max_lines), 15)
    active_count = sum(1 for s in signals if not s.is_no_signal and not s.is_quarantined)
    folded_count = sum(1 for s in signals if s.is_no_signal)
    quarantined_count = sum(1 for s in signals if s.is_quarantined)

    has_missing_cost = any(d.actual_cost_usd is None for d in campaign_decisions)
    total_actual_spend = sum(d.actual_cost_usd or 0.0 for d in campaign_decisions)
    active_daily_cap = sum(d.daily_budget_usd or 0.0 for d in campaign_decisions if _is_live_budget_campaign(d))
    spend_summary = (
        f"MISSING (partial ${total_actual_spend:.2f})"
        if has_missing_cost and total_actual_spend > 0
        else ("MISSING" if has_missing_cost else f"**${total_actual_spend:.2f}**")
    )
    rate_str = f"{eval_health.rollback_rate:.1%}" if eval_health.rollback_rate is not None else "n/a"

    header = [
        _one_line(f"# Evening Closeout | {run_date.isoformat()} (<={effective_max} lines)"),
        _one_line(
            f"- **Stores**: {store_count} mode plugins | **Verified Shipped**: {eval_health.verified_shipped} "
            f"(excluded {eval_health.unverified_drafts_excluded} unverified drafts)"
        ),
        _one_line(
            f"- **Eval Health**: Rollback rate {rate_str} ({eval_health.rollbacks} rollbacks) "
            f"| Observe blocks: {eval_health.observe_would_block} (FP: {eval_health.observe_false_positives}) -> **{eval_health.health_status}**"
        ),
        _one_line(
            f"- **Stage 1 Selection Radar**: {active_count} active | {folded_count} folded `NO_SIGNAL` | {quarantined_count} quarantined"
        ),
        _one_line(
            f"- **Ads**: Actual spend {spend_summary} (live active cap ${active_daily_cap:.2f}; budget != spend)"
        ),
        _one_line(
            "- **3-Gate Discipline**: Gate 1 Self-Smoke != Gate 2 Orchestrator 3-Round != Gate 3 Cross-Vendor 17:30 Audit"
        ),
    ]
    footer = _one_line("- **Nightly Mode**: Proposals only overnight; all L2 items queued for tomorrow 08:15 checkboxes.")

    slots_for_items = max(0, effective_max - len(header) - 1)
    body_items: list[str] = []
    if len(l2_queue) <= slots_for_items:
        shown = l2_queue
        overflow = 0
    else:
        shown = l2_queue[: max(0, slots_for_items - 1)]
        overflow = len(l2_queue) - len(shown)

    for item in shown:
        body_items.append(_one_line(f"- **L2 [{item.category}]** `{item.title}`: {item.detail}"))
    if overflow > 0 and slots_for_items > 0:
        body_items.append(_one_line(f"- **L2 Overflow**: +{overflow} more pending L2 item(s) queued in 08:15 Morning Brief."))

    final_lines = (header + body_items + [footer])[:effective_max]
    return "\n".join(final_lines) + "\n"


def _check_out_not_protected(out_path: Path, config_path: Path, configured_protected: Sequence[str]) -> tuple[bool, str]:
    """Ensure --out cannot overwrite protected paths (case-insensitive + samefile check across both roots)."""
    resolved_out = out_path.resolve()
    merged_protected = list(dict.fromkeys([*_DEFAULT_PROTECTED_PATHS, *configured_protected]))
    roots = {config_path.resolve().parent, Path(__file__).resolve().parent.parent}
    for root in roots:
        try:
            rel_out = str(resolved_out.relative_to(root))
        except ValueError:
            rel_out = ""
        if rel_out:
            allowed, violations = check_immutable_verifier_integrity(
                [rel_out], merged_protected, gate_mode=GateMode.ENFORCE, case_insensitive=True
            )
            if not allowed:
                return (False, f"ERROR: Refusing to overwrite protected path '{rel_out}': {violations[0]}")
        for prot in merged_protected:
            prot_target = (root / prot.rstrip("/")).resolve()
            try:
                if resolved_out.exists() and prot_target.exists() and os.path.samefile(resolved_out, prot_target):
                    return (False, f"ERROR: Refusing to overwrite protected file '{prot}' (samefile match).")
                if prot_target.is_dir():
                    if any(parent.exists() and os.path.samefile(parent, prot_target) for parent in resolved_out.parents):
                        return (False, f"ERROR: Refusing to write inside protected directory '{prot}'.")
                    if resolved_out.exists():
                        for child in prot_target.rglob("*"):
                            if child.is_file() and os.path.samefile(resolved_out, child):
                                return (
                                    False,
                                    f"ERROR: Refusing to overwrite protected file inside '{prot}' (samefile match).",
                                )
            except OSError:
                continue
    return (True, "")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Aggregate daily Stage 1 Grok reports into Morning Brief or <=15-line Evening Closeout."
    )
    parser.add_argument("--mode", choices=["morning", "evening"], default="morning")
    parser.add_argument("--dir", required=True, help="Directory containing daily Grok *.md reports.")
    parser.add_argument("--config", required=True, help="Path to multi-shop JSON config.")
    parser.add_argument("--date", default=None, help="Override run date (YYYY-MM-DD).")
    parser.add_argument("--out", default=None, help="Optional output Markdown file path.")
    args = parser.parse_args(argv)

    report_dir = Path(args.dir)
    if not report_dir.is_dir():
        print(f"ERROR: Report directory not found: {report_dir}", file=sys.stderr)
        return 2

    config_path = Path(args.config)
    if not config_path.is_file():
        print(f"ERROR: Config file not found: {config_path}", file=sys.stderr)
        return 2

    md_files = sorted(p for p in report_dir.glob("*.md") if p.is_file())
    if not md_files:
        print(f"ERROR: No *.md pipeline reports found in {report_dir}", file=sys.stderr)
        return 2

    config = json.loads(config_path.read_text(encoding="utf-8"))
    run_date = dt.date.fromisoformat(args.date) if args.date else dt.date.today()
    gr = config.get("guardrails", {})

    if args.out:
        ok_out, err_out = _check_out_not_protected(
            Path(args.out), config_path, gr.get("protectedVerifierPaths", [])
        )
        if not ok_out:
            print(err_out, file=sys.stderr)
            return 2

    max_age_days = int(gr.get("maxReportAgeDays", 3))
    signals = [parse_pipeline_report(p, run_date=run_date, max_age_days=max_age_days) for p in md_files]
    quarantined = [s for s in signals if s.is_quarantined]

    stores = config.get("storeModePlugins", [])
    store_ccy_lookup = {
        str(s.get("id", "")).strip(): str(s.get("currency", "USD")).strip().upper()
        for s in stores
        if str(s.get("id", "")).strip()
    }
    decisions = [
        evaluate_campaign_health(
            camp,
            today=run_date,
            stop_loss_max_cost_usd=float(gr.get("stopLossMaxCostUsd", 30.0)),
            stop_loss_max_clicks_no_orders=int(gr.get("stopLossMaxClicksNoOrders", 40)),
            renewal_alert_days_before_end=int(gr.get("renewalAlertDaysBeforeEnd", 1)),
            renewal_extend_days=int(gr.get("renewalExtendDays", 4)),
            currency=store_ccy_lookup.get(str(camp.get("storeId", "")).strip(), "USD"),
        )
        for camp in config.get("sampleCampaigns", [])
    ]

    registered_store_ids = set(store_ccy_lookup)
    orphan_campaigns = [d for d in decisions if not d.store_id or d.store_id not in registered_store_ids]

    ev = config.get("evalMetrics", {})
    eval_health = compute_eval_health(
        verified_shipped=int(ev.get("verifiedShipped", 0)),
        unverified_drafts=int(ev.get("unverifiedDrafts", 0)),
        rollbacks=int(ev.get("rollbacks", 0)),
        observe_would_block=int(ev.get("observeWouldBlock", 0)),
        observe_false_positives=int(ev.get("observeFalsePositives", 0)),
    )

    scheduled_jobs = config.get("scheduler", {}).get("scheduledJobs", [])
    draft_jobs = [
        str(j.get("jobId", ""))
        for j in scheduled_jobs
        if str(j.get("mode", "")).strip().upper() == "DRAFT"
    ]
    extra_proposals = config.get("pendingL2Proposals", [])

    l2_queue = build_pending_l2_queue(
        decisions,
        scheduled_jobs=scheduled_jobs,
        quarantined_signals=quarantined,
        orphan_store_campaigns=orphan_campaigns,
        extra_proposals=extra_proposals,
    )

    if args.mode == "evening":
        output = render_evening_closeout(
            signals,
            decisions,
            eval_health,
            l2_queue,
            run_date=run_date,
            store_count=len(stores),
        )
    else:
        output = render_morning_brief(
            signals,
            decisions,
            eval_health,
            l2_queue,
            project_name=str(config.get("projectName", "Multi-Agent to Multi-Shop")),
            run_date=run_date,
            stores=stores,
            draft_jobs=draft_jobs,
            timezone=str(config.get("timezone", "UTC")),
            data_cutoff=str(config.get("dataCutoff") or "n/a"),
        )

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
