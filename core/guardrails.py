"""Hard engineering guardrails for Multi-Agent -> Multi-Shop operations.

Deterministic, testable v0.1 controls (Python 3.10+ standard library only):
1. L0 / L1 / L2 human-in-the-loop approval classification (including paid-ad creative & landing pages).
2. Tri-state tool policy (`DENY` / `L2_APPROVAL_REQUIRED` / `ALLOW_BUILTIN`) checking name & purpose,
   hard-blocking privacy/doxxing/PII-lookup tools (leak-check, OSIRIS) and duplicate schedulers.
3. Three non-interchangeable review gates bound to identical artifact version, 64-hex SHA-256,
   3 distinct reviewers & evidence references, distinct Gate 3 vendor, and mandatory Human L2 sign-off.
4. Fail-3-rounds escalation, directory-aware immutable verifier isolation + non-empty SHA-256 baseline check,
   OBSERVE -> ENFORCE gate promotion, leak-to-rule promotion (>= 2 distinct real tasks),
   and DRAFT burn-in enforcement (rejecting premature AUTO declarations).
5. Ad campaign stop-loss, missing/negative-budget detection, expired-campaign review (renewal_extend_days >= 1),
   and T-1 renewal gates.
6. Storefront compliance & multi-page consistency scanner (redacted reports including placeholders,
   personal-email detection, >= 2 pages required, null-safe field checks) and zero-denominator-safe Eval health.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path, PurePosixPath
from typing import Iterable, Sequence

_SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class ApprovalTier(str, Enum):
    L0_AUTO = "L0_AUTO"
    L1_PROPOSE = "L1_PROPOSE"
    L2_HUMAN_REQUIRED = "L2_HUMAN_REQUIRED"


class GateMode(str, Enum):
    OFF = "OFF"
    OBSERVE = "OBSERVE"
    ENFORCE = "ENFORCE"


class ScheduleMode(str, Enum):
    DRAFT = "DRAFT"
    AUTO = "AUTO"


class ToolPolicyDecision(str, Enum):
    DENY = "DENY"
    L2_APPROVAL_REQUIRED = "L2_APPROVAL_REQUIRED"
    ALLOW_BUILTIN = "ALLOW_BUILTIN"


L0_ACTIONS = frozenset(
    {
        "read_metrics",
        "sync_inventory",
        "backup_theme",
        "run_e2e_audit",
        "compile_brief",
        "lint_code",
        "generate_creative_storyboard_draft",
    }
)

L1_ACTIONS = frozenset(
    {
        "draft_product_copy",
        "draft_ad_plan",
        "propose_keyword_pack",
        "audit_github_skill",
        "prepare_policy_html",
        "prepare_creative_preview",
        "draft_paid_landing_page",
    }
)

L2_ACTIONS = frozenset(
    {
        "spend_new_ad_budget",
        "pause_live_campaign",
        "update_product_price",
        "publish_live_theme",
        "publish_live_policy",
        "publish_paid_landing_page",
        "publish_creative_asset",
        "install_third_party_skill",
        "delete_data",
    }
)

# Explicitly banned privacy/doxxing/surveillance tools & purpose patterns
BANNED_TOOL_KEYWORDS = frozenset(
    {
        "leak-check",
        "leakcheck",
        "garinasset",
        "厘查",
        "osiris",
        "osirisai",
        "doxx",
        "人肉",
        "sgk",
        "社工库",
        "pii lookup",
        "pii-lookup",
        "lookup pii",
        "lookup personal",
        "phone lookup",
        "email lookup",
        "id lookup",
        "identity lookup",
        "person search",
        "scrape pii",
        "查隐私",
        "查手机号",
        "查身份证",
    }
)

OPTIONAL_NON_SCHEDULER_PLUGINS = frozenset({"huginn", "openrefine", "listmonk", "node-red"})


def classify_action(action_name: str) -> ApprovalTier:
    """Classify an action into L0 (auto), L1 (propose), or L2 (human gate)."""
    normalized = action_name.strip().lower()
    if normalized in L0_ACTIONS:
        return ApprovalTier.L0_AUTO
    if normalized in L1_ACTIONS:
        return ApprovalTier.L1_PROPOSE
    return ApprovalTier.L2_HUMAN_REQUIRED


def check_tool_install_policy(
    tool_name_or_url: str,
    *,
    as_second_scheduler: bool = False,
    purpose: str = "",
    is_builtin: bool = False,
) -> tuple[ToolPolicyDecision, str]:
    """Enforce tri-state tool policy for both installation and runtime invocation."""
    combined = " ".join(f"{tool_name_or_url} {purpose}".lower().split())
    for banned in BANNED_TOOL_KEYWORDS:
        if banned in combined:
            return (
                ToolPolicyDecision.DENY,
                f"HARD BLOCKED: matches banned privacy/doxxing/surveillance rule ('{banned}').",
            )
    if as_second_scheduler:
        for opt in OPTIONAL_NON_SCHEDULER_PLUGINS:
            if opt in combined:
                return (
                    ToolPolicyDecision.DENY,
                    f"BLOCKED: '{opt}' is allowed ONLY as an optional data/connector plugin, never as a second scheduler.",
                )
        return (
            ToolPolicyDecision.DENY,
            "BLOCKED: Single-scheduler rule forbids running a second parallel scheduler.",
        )
    if is_builtin:
        return (ToolPolicyDecision.ALLOW_BUILTIN, "Allowed: vetted built-in module.")
    return (
        ToolPolicyDecision.L2_APPROVAL_REQUIRED,
        "L2 human approval + source-code inspection required before installing or invoking external tools.",
    )


def check_fix_round_escalation(failed_rounds: int, *, max_rounds: int = 3) -> tuple[bool, str]:
    """Return (must_escalate_to_human, reason). Hard floor: max_rounds >= 1."""
    if failed_rounds < 0:
        raise ValueError("failed_rounds must be >= 0")
    effective_max = max(1, max_rounds)
    if failed_rounds >= effective_max:
        return (
            True,
            f"STOP & ESCALATE: Check failed {failed_rounds}/{effective_max} rounds. Hand raw logs/evidence to human.",
        )
    return (False, f"Continue local fix attempt ({failed_rounds}/{effective_max} failed rounds).")


def _normalize_rel_posix(raw_path: str) -> str:
    """Normalize a relative path to clean POSIX form and reject traversal."""
    cleaned = raw_path.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    cleaned = cleaned.rstrip("/")
    parts = PurePosixPath(cleaned).parts
    if any(p == ".." for p in parts):
        raise ValueError(f"Path traversal not allowed in protected check: {raw_path!r}")
    return "/".join(parts)


def check_immutable_verifier_integrity(
    changed_paths: Sequence[str],
    protected_verifier_paths: Sequence[str],
    *,
    gate_mode: GateMode = GateMode.ENFORCE,
    case_insensitive: bool = True,
) -> tuple[bool, list[str]]:
    """Reject changes that modify protected verifier files or any file under a protected directory.

    Uses case-insensitive matching by default to prevent macOS/Windows case-alias bypasses (`review.md` vs `REVIEW.md`).
    """
    if gate_mode == GateMode.OFF:
        return (True, [])

    protected_norms: list[tuple[str, str]] = []
    for raw in protected_verifier_paths:
        norm = _normalize_rel_posix(raw)
        if norm:
            protected_norms.append((norm, norm.casefold() if case_insensitive else norm))

    violations: list[str] = []
    for raw_changed in changed_paths:
        try:
            changed_norm = _normalize_rel_posix(raw_changed)
        except ValueError as exc:
            violations.append(f"Immutable verifier violation: {exc}")
            continue
        changed_cmp = changed_norm.casefold() if case_insensitive else changed_norm
        for prot_orig, prot_cmp in protected_norms:
            if changed_cmp == prot_cmp or changed_cmp.startswith(prot_cmp + "/"):
                violations.append(
                    f"Immutable verifier violation: diff modified protected path '{changed_norm}' (rule '{prot_orig}')."
                )
                break

    if not violations:
        return (True, [])
    if gate_mode == GateMode.OBSERVE:
        return (True, [f"[OBSERVE would-block] {v}" for v in violations])
    return (False, violations)


def compute_file_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest of a file on disk."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_protected_file_hashes(
    repo_root: Path,
    baseline_sha256: dict[str, str],
) -> tuple[bool, list[str]]:
    """Verify non-empty trusted SHA-256 baselines exist on disk and match exact 64-hex digests."""
    if not baseline_sha256:
        return (False, ["Empty protected baseline hash map is not allowed."])
    violations: list[str] = []
    for rel_path, expected_hash in baseline_sha256.items():
        try:
            norm = _normalize_rel_posix(rel_path)
        except ValueError as exc:
            violations.append(f"Invalid protected baseline path: {exc}")
            continue
        if not norm:
            violations.append("Empty path key in protected baseline hash map.")
            continue
        exp = str(expected_hash or "").strip().lower()
        if not _SHA256_HEX_RE.match(exp):
            violations.append(f"Invalid SHA-256 digest format for '{norm}' (expected 64 hex chars).")
            continue
        target = repo_root / norm
        if not target.is_file():
            violations.append(f"Protected baseline file missing: '{norm}'.")
            continue
        actual = compute_file_sha256(target)
        if actual.lower() != exp:
            violations.append(
                f"Protected baseline hash mismatch on '{norm}': expected {exp[:12]}..., got {actual[:12]}...."
            )
    return (len(violations) == 0, violations)


def can_promote_gate_mode(
    *,
    current_mode: GateMode,
    target_mode: GateMode,
    observe_runs: int,
    observe_false_positives: int,
    min_observe_runs: int = 3,
    human_approved: bool = False,
) -> tuple[bool, str]:
    """Enforce OBSERVE -> ENFORCE rollout discipline before hard-blocking."""
    if target_mode != GateMode.ENFORCE:
        return (True, f"Transition to {target_mode.value} allowed.")
    if current_mode == GateMode.OFF:
        return (False, "Cannot jump directly from OFF to ENFORCE; run OBSERVE first.")
    if observe_runs < max(1, min_observe_runs):
        return (
            False,
            f"Keep in OBSERVE: only {observe_runs}/{max(1, min_observe_runs)} observation runs completed.",
        )
    if observe_false_positives > 0:
        return (
            False,
            f"Keep in OBSERVE: {observe_false_positives} false positives must be resolved before ENFORCE.",
        )
    if not human_approved:
        return (False, "Observation clean; awaiting L2 human approval to switch OBSERVE -> ENFORCE.")
    return (True, "Eligible to promote gate from OBSERVE to ENFORCE.")


def should_promote_leak_to_rule(
    incident_task_ids: Sequence[str],
    *,
    detectable_from_diff: bool,
    min_incidents: int = 2,
) -> bool:
    """Promote a leak into a permanent automated rule ONLY if confirmed across >= 2 distinct real tasks."""
    effective_min = max(2, min_incidents)
    distinct_tasks = {tid.strip() for tid in incident_task_ids if isinstance(tid, str) and tid.strip()}
    return detectable_from_diff and len(distinct_tasks) >= effective_min


def can_graduate_scheduled_job(
    *,
    current_mode: ScheduleMode,
    burn_in_completed_runs: int,
    required_burn_in_runs: int = 3,
    human_approved: bool = False,
) -> tuple[bool, str]:
    """Enforce DRAFT burn-in even if a config attempts to declare AUTO prematurely."""
    required = max(1, required_burn_in_runs)
    if burn_in_completed_runs < required:
        if current_mode == ScheduleMode.AUTO:
            return (
                False,
                f"POLICY VIOLATION: Job declared AUTO with only {burn_in_completed_runs}/{required} burn-in runs; downgrade to DRAFT.",
            )
        return (
            False,
            f"Keep in DRAFT mode: completed {burn_in_completed_runs}/{required} burn-in runs.",
        )
    if not human_approved:
        if current_mode == ScheduleMode.AUTO:
            return (
                False,
                "POLICY VIOLATION: Job declared AUTO without recorded L2 human approval; downgrade to DRAFT.",
            )
        return (False, "Burn-in complete; awaiting L2 human approval to switch DRAFT -> AUTO.")
    return (True, "Verified AUTO eligibility (burn-in complete + L2 human approved).")


@dataclass(frozen=True)
class GateEvidence:
    passed: bool
    reviewer: str
    vendor: str
    artifact_version: str
    artifact_sha256: str
    evidence_ref: str


@dataclass
class ThreeLayerSignOff:
    """Bind all 3 non-interchangeable review gates to exact version, 64-hex SHA-256, distinct evidence & mandatory Human L2."""

    execution_self_smoke: GateEvidence
    orchestrator_3round: GateEvidence
    cross_vendor_audit: GateEvidence
    human_l2_approved: bool = False
    human_approver: str = ""

    def ready_for_final_release(self) -> tuple[bool, list[str]]:
        """Verify all 3 gates + mandatory Human L2 approval on identical version & 64-hex SHA-256."""
        missing: list[str] = []
        gates = [
            ("Gate 1 (Execution 3-pass self-smoke)", self.execution_self_smoke),
            ("Gate 2 (Orchestrator 3-round acceptance)", self.orchestrator_3round),
            ("Gate 3 (Cross-vendor 17:30 final audit)", self.cross_vendor_audit),
        ]
        for label, g in gates:
            if g.passed is not True:
                missing.append(f"{label} did not pass (requires strict boolean True).")
            if not (
                isinstance(g.reviewer, str) and g.reviewer.strip()
                and isinstance(g.vendor, str) and g.vendor.strip()
                and isinstance(g.artifact_version, str) and g.artifact_version.strip()
                and isinstance(g.artifact_sha256, str) and g.artifact_sha256.strip()
                and isinstance(g.evidence_ref, str) and g.evidence_ref.strip()
            ):
                missing.append(f"{label} missing reviewer, vendor, version, SHA-256, or evidence_ref.")
            elif not _SHA256_HEX_RE.match(g.artifact_sha256.strip()):
                missing.append(f"{label} artifact_sha256 is not a valid 64-char hex SHA-256 digest.")

        versions = {g.artifact_version.strip() for _, g in gates if isinstance(g.artifact_version, str) and g.artifact_version.strip()}
        hashes = {g.artifact_sha256.strip().lower() for _, g in gates if isinstance(g.artifact_sha256, str) and g.artifact_sha256.strip()}
        if len(versions) > 1 or len(hashes) > 1:
            missing.append("Artifact mismatch: all 3 gates must sign the exact same version and SHA-256.")

        norm_refs: list[str] = []
        for _, g in gates:
            if isinstance(g.evidence_ref, str) and g.evidence_ref.strip():
                try:
                    norm_refs.append(_normalize_rel_posix(g.evidence_ref).casefold())
                except ValueError:
                    norm_refs.append(g.evidence_ref.strip().casefold())
        if len(norm_refs) == 3 and len(set(norm_refs)) < 3:
            missing.append("Evidence reuse rejected: all 3 gates must provide distinct evidence_ref records.")

        reviewers = [g.reviewer.strip().lower() for _, g in gates if g.reviewer.strip()]
        if len(reviewers) == 3 and len(set(reviewers)) < 3:
            missing.append("Reviewer reuse rejected: all 3 gates must be signed by distinct reviewers.")

        v1 = self.execution_self_smoke.vendor.strip().lower()
        v2 = self.orchestrator_3round.vendor.strip().lower()
        v3 = self.cross_vendor_audit.vendor.strip().lower()
        if v3 and v3 in {v1, v2}:
            missing.append(
                f"Cross-vendor violation: Gate 3 vendor '{self.cross_vendor_audit.vendor}' must differ from Gate 1/Gate 2."
            )

        if not (self.human_l2_approved is True and self.human_approver.strip()):
            missing.append("Mandatory Human L2 approval missing for final release.")

        return (len(missing) == 0, missing)


@dataclass
class EvalHealthSummary:
    verified_shipped: int
    unverified_drafts_excluded: int
    rollbacks: int
    rollback_rate: float | None
    observe_would_block: int
    observe_false_positives: int
    health_status: str  # HEALTHY | SLOW_DOWN_ADD_CHECKS | NO_VERIFIED_DATA


def compute_eval_health(
    *,
    verified_shipped: int,
    unverified_drafts: int,
    rollbacks: int,
    observe_would_block: int = 0,
    observe_false_positives: int = 0,
    max_acceptable_rollback_rate: float = 0.10,
) -> EvalHealthSummary:
    """Report ONLY verified throughput and track rollback rate safely (zero-denominator returns None, never 0% or 100%)."""
    for label, val in (
        ("verified_shipped", verified_shipped),
        ("unverified_drafts", unverified_drafts),
        ("rollbacks", rollbacks),
        ("observe_would_block", observe_would_block),
        ("observe_false_positives", observe_false_positives),
    ):
        if val < 0:
            raise ValueError(f"{label} must be >= 0 (got {val})")

    if verified_shipped == 0:
        return EvalHealthSummary(
            verified_shipped=0,
            unverified_drafts_excluded=unverified_drafts,
            rollbacks=rollbacks,
            rollback_rate=None,
            observe_would_block=observe_would_block,
            observe_false_positives=observe_false_positives,
            health_status="SLOW_DOWN_ADD_CHECKS" if rollbacks > 0 else "NO_VERIFIED_DATA",
        )

    rate = rollbacks / verified_shipped
    status = "HEALTHY" if rate <= max_acceptable_rollback_rate else "SLOW_DOWN_ADD_CHECKS"
    return EvalHealthSummary(
        verified_shipped=verified_shipped,
        unverified_drafts_excluded=unverified_drafts,
        rollbacks=rollbacks,
        rollback_rate=round(rate, 4),
        observe_would_block=observe_would_block,
        observe_false_positives=observe_false_positives,
        health_status=status,
    )


@dataclass
class CampaignHealthDecision:
    campaign_id: str
    name: str
    store_id: str
    state: str
    status: str  # OK | RENEWAL_ALERT | EXPIRED_NEEDS_REVIEW | STOP_LOSS_TRIPPED | MISSING_METRICS | INACTIVE
    days_left: int | None
    daily_budget_usd: float | None
    actual_cost_usd: float | None
    attributed_orders: int | None
    recommended_action: str
    requires_human_approval: bool


def _parse_non_negative_float(val: object) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return num if num >= 0.0 else None


def _parse_non_negative_int(val: object) -> int | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, float) and not val.is_integer():
        return None
    try:
        num = int(val)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return num if num >= 0 else None


def _fmt_curr(amount: float, currency: str) -> str:
    ccy = (currency or "USD").strip().upper()
    return f"${amount:.2f}" if ccy == "USD" else f"{ccy} {amount:.2f}"


def evaluate_campaign_health(
    campaign: dict,
    *,
    today: dt.date,
    stop_loss_max_cost_usd: float = 30.0,
    stop_loss_max_clicks_no_orders: int = 40,
    renewal_alert_days_before_end: int = 1,
    renewal_extend_days: int = 4,
    currency: str = "USD",
) -> CampaignHealthDecision:
    """Evaluate a live ad campaign with strict handling of missing/negative budgets, expiry, and stop-loss."""
    if renewal_extend_days < 1:
        raise ValueError(f"renewal_extend_days must be >= 1 (got {renewal_extend_days})")
    if stop_loss_max_cost_usd <= 0 or stop_loss_max_clicks_no_orders < 1:
        raise ValueError("Stop-loss thresholds must be positive.")

    cid = " ".join(str(campaign.get("campaignId", "unknown")).splitlines()).strip() or "unknown"
    name = " ".join(str(campaign.get("name", cid)).splitlines()).strip() or cid
    store_id = " ".join(str(campaign.get("storeId", "")).splitlines()).strip()
    state = str(campaign.get("state", "UNKNOWN")).strip().upper()
    daily_budget = _parse_non_negative_float(campaign.get("dailyBudgetUsd"))
    cost = _parse_non_negative_float(campaign.get("costUsd"))
    clicks = _parse_non_negative_int(campaign.get("clicks"))
    orders = _parse_non_negative_int(campaign.get("orders"))
    end_raw = str(campaign.get("endDate", "")).strip()

    days_left: int | None = None
    end_date_obj: dt.date | None = None
    if end_raw:
        try:
            end_date_obj = dt.date.fromisoformat(end_raw)
            days_left = (end_date_obj - today).days
        except ValueError:
            return CampaignHealthDecision(
                campaign_id=cid,
                name=name,
                store_id=store_id,
                state=state,
                status="MISSING_METRICS",
                days_left=None,
                daily_budget_usd=daily_budget,
                actual_cost_usd=cost,
                attributed_orders=orders,
                recommended_action=f"Invalid endDate '{end_raw}'; verify campaign schedule before acting.",
                requires_human_approval=True,
            )

    if state != "ENABLED":
        return CampaignHealthDecision(
            campaign_id=cid,
            name=name,
            store_id=store_id,
            state=state,
            status="INACTIVE",
            days_left=days_left,
            daily_budget_usd=daily_budget,
            actual_cost_usd=cost,
            attributed_orders=orders,
            recommended_action="Not ENABLED; excluded from active daily budget cap.",
            requires_human_approval=False,
        )

    missing_fields = [
        lbl
        for lbl, v in (
            ("dailyBudgetUsd", daily_budget),
            ("costUsd", cost),
            ("clicks", clicks),
            ("orders", orders),
        )
        if v is None
    ]
    if missing_fields:
        return CampaignHealthDecision(
            campaign_id=cid,
            name=name,
            store_id=store_id,
            state=state,
            status="MISSING_METRICS",
            days_left=days_left,
            daily_budget_usd=daily_budget,
            actual_cost_usd=cost,
            attributed_orders=orders,
            recommended_action=(
                f"Incomplete/invalid metrics ({', '.join(missing_fields)}); "
                "re-pull same-window report before any stop-loss or renewal call."
            ),
            requires_human_approval=True,
        )

    assert daily_budget is not None and cost is not None and clicks is not None and orders is not None

    if orders == 0 and (cost >= stop_loss_max_cost_usd or clicks >= stop_loss_max_clicks_no_orders):
        return CampaignHealthDecision(
            campaign_id=cid,
            name=name,
            store_id=store_id,
            state=state,
            status="STOP_LOSS_TRIPPED",
            days_left=days_left,
            daily_budget_usd=daily_budget,
            actual_cost_usd=cost,
            attributed_orders=orders,
            recommended_action=(
                f"HALT renewal & request L2 review: actual spend {_fmt_curr(cost, currency)} / {clicks} clicks "
                "with 0 orders breached stop-loss."
            ),
            requires_human_approval=True,
        )

    if days_left is not None and days_left < 0 and end_date_obj is not None:
        fresh_end = today + dt.timedelta(days=renewal_extend_days)
        return CampaignHealthDecision(
            campaign_id=cid,
            name=name,
            store_id=store_id,
            state=state,
            status="EXPIRED_NEEDS_REVIEW",
            days_left=days_left,
            daily_budget_usd=daily_budget,
            actual_cost_usd=cost,
            attributed_orders=orders,
            recommended_action=(
                f"Already expired {abs(days_left)}d ago ({end_raw}); excluded from active cap. Verify live status and if relaunching, "
                f"set future endDate {fresh_end.isoformat()} at {_fmt_curr(daily_budget, currency)}/day (L2 required)."
            ),
            requires_human_approval=True,
        )

    if days_left is not None and days_left <= renewal_alert_days_before_end and end_date_obj is not None:
        new_end = end_date_obj + dt.timedelta(days=renewal_extend_days)
        return CampaignHealthDecision(
            campaign_id=cid,
            name=name,
            store_id=store_id,
            state=state,
            status="RENEWAL_ALERT",
            days_left=days_left,
            daily_budget_usd=daily_budget,
            actual_cost_usd=cost,
            attributed_orders=orders,
            recommended_action=(
                f"T-{days_left} alert: expires {end_raw}. Extend +{renewal_extend_days}d "
                f"to {new_end.isoformat()} at {_fmt_curr(daily_budget, currency)}/day cap unless stopped."
            ),
            requires_human_approval=True,
        )

    return CampaignHealthDecision(
        campaign_id=cid,
        name=name,
        store_id=store_id,
        state=state,
        status="OK",
        days_left=days_left,
        daily_budget_usd=daily_budget,
        actual_cost_usd=cost,
        attributed_orders=orders,
        recommended_action="Keep running; never pause healthy active ads unprompted.",
        requires_human_approval=False,
    )


_PLACEHOLDER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("BRACKET_PLACEHOLDER", re.compile(r"\[(?:INSERT|STORE|YOUR|TODO|TBD)[^\]\n]{0,80}\]", re.I)),
    ("MY_STORE", re.compile(r"\bMy Store\b")),
    ("LOREM_IPSUM", re.compile(r"\bLorem ipsum\b", re.I)),
    ("TEMPLATE_VAR", re.compile(r"\{\{[^{}\n]+\}\}")),
)
_RAW_HTML_TAG_CAPTURE = re.compile(
    r"<(/?)(h[1-6]|p|div|span|ul|ol|li|a|strong|em|br|table|tr|td)\b([^>]*)>", re.I
)
_SECRET_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bshpat_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
]
_EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def _redact_email(addr: str) -> str:
    local, _, domain = addr.partition("@")
    prefix = local[:1] if local else "*"
    return f"{prefix}***@{domain}"


_ANY_HTML_TAG_CAPTURE = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9:-]*)\b([^>]*)>")


def _redact_report_fragment(text: str) -> str:
    """Redact emails, secrets, and ANY HTML tag attributes inside returned report snippets."""
    out = _ANY_HTML_TAG_CAPTURE.sub(
        lambda m: f"<{m.group(1)}{m.group(2).lower()} [attrs redacted]>" if m.group(3).strip() else f"<{m.group(1)}{m.group(2).lower()}>",
        text,
    )
    out = _EMAIL_PATTERN.sub(lambda m: _redact_email(m.group(0)), out)
    for pat in _SECRET_PATTERNS:
        out = pat.sub(lambda m: m.group(0)[:6] + "...[REDACTED]", out)
    return out


@dataclass
class ComplianceReport:
    passed: bool
    placeholders: list[str] = field(default_factory=list)
    raw_html_tags: list[str] = field(default_factory=list)
    leaked_secrets: list[str] = field(default_factory=list)
    leaked_personal_emails: list[str] = field(default_factory=list)
    competitor_terms: list[str] = field(default_factory=list)


def scan_storefront_text(
    visible_text: str,
    *,
    forbidden_competitor_terms: Iterable[str] = (),
    allowed_support_emails: Iterable[str] = (),
) -> ComplianceReport:
    """Scan rendered visible storefront/policy text for ship-blocking defects with full report redaction."""
    placeholders: list[str] = []
    for label, pat in _PLACEHOLDER_PATTERNS:
        for _hit in pat.findall(visible_text):
            placeholders.append(f"[PLACEHOLDER:{label}]")

    raw_html: list[str] = []
    for slash, tag, attrs in _RAW_HTML_TAG_CAPTURE.findall(visible_text):
        has_attrs = bool(attrs.strip())
        raw_html.append(f"<{slash}{tag.lower()} [attrs redacted]>" if has_attrs else f"<{slash}{tag.lower()}>")

    secrets: list[str] = []
    for pat in _SECRET_PATTERNS:
        for match in pat.findall(visible_text):
            secrets.append(match[:6] + "...[REDACTED]")

    allowed_lower = {e.strip().lower() for e in allowed_support_emails if e.strip()}
    personal_emails: list[str] = []
    for email in _EMAIL_PATTERN.findall(visible_text):
        if email.lower() not in allowed_lower:
            personal_emails.append(_redact_email(email))

    competitors: list[str] = []
    for term in forbidden_competitor_terms:
        if term and re.search(rf"\b{re.escape(term)}\b", visible_text, re.I):
            competitors.append(term)

    passed = not (placeholders or raw_html or secrets or personal_emails or competitors)
    return ComplianceReport(
        passed=passed,
        placeholders=placeholders,
        raw_html_tags=raw_html,
        leaked_secrets=secrets,
        leaked_personal_emails=personal_emails,
        competitor_terms=competitors,
    )


def check_storefront_consistency(
    pages: dict[str, dict[str, object]],
    *,
    required_consistent_keys: Sequence[str] = ("dispatch_window", "unit_price_usd", "shipping_payer"),
) -> tuple[bool, list[str]]:
    """Verify commercial promises match across >= 2 distinct pages; reject null/empty/single-page inputs."""
    if len(pages) < 2:
        return (False, ["Need at least 2 distinct storefront pages for cross-page consistency check."])
    mismatches: list[str] = []
    for key in required_consistent_keys:
        observed: dict[str, list[str]] = {}
        missing_pages: list[str] = []
        for page_name, fields in pages.items():
            raw_val = fields.get(key) if isinstance(fields, dict) else None
            if not isinstance(raw_val, (str, int, float)) or isinstance(raw_val, bool) or not str(raw_val).strip():
                missing_pages.append(page_name)
            else:
                val = str(raw_val).strip()
                observed.setdefault(val, []).append(page_name)
        if missing_pages:
            mismatches.append(f"Missing/null '{key}' on page(s): {', '.join(sorted(missing_pages))}.")
        if len(observed) > 1:
            detail = "; ".join(f"'{v}' ({', '.join(ps)})" for v, ps in observed.items())
            mismatches.append(f"Conflicting '{key}' across pages: {detail}.")
    return (len(mismatches) == 0, mismatches)
