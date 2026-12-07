---
name: verify-and-audit-gate
description: Stage 4 (Ops Review, Verification Gates & Cross-Vendor Final Audit) skill covering multi-shop KPI reconciliation, 3-gate sign-off bound to SHA-256 hashes, fail-3-rounds escalation, verifier isolation, observe-to-enforce rollout, leak-to-rule promotion, rollback-rate Eval health, IMPOSSIBLE.md tracking, and <=15-line evening closeouts.
---

# Stage 4 · Ops Review, Verification & Final Audit (`verify-and-audit-gate`)

> **Stage**: **Stage 4 · Ops Review & Daily Audit** (reconcile real orders, actual spend, and rollback rate, then lock repeat mistakes into code).  
> **Roles**: Orchestrator Acceptance (`Antigravity` 3-round) + Cross-Vendor Final Audit (`Claude Opus` · 17:30 daily).

## 1. Three-Gate Sign-Off Flow
Every live release records three separate checks bound to the same `artifact_version` and 64-char `artifact_sha256` (`core/guardrails.py::ThreeLayerSignOff`, [`REVIEW.md`](../../REVIEW.md)):

1. **Gate 1 · Execution Self-Smoke (`Codex` 3-Pass)**: Scope check, buyer-path/E2E smoke, and independent SHA-256/API readback. Produces `DRAFT` only.
2. **Gate 2 · Orchestrator Acceptance (`Antigravity` 3-Round)**:
   - Round 1: Check L0/L1/L2 approval, backup, and diff scope.
   - Round 2: Inspect actual file paths, SHA-256 hashes (`verify_protected_file_hashes`), raw exit codes, and `390px`/`1440px` screenshots.
   - Round 3: Re-verify fixes and sign `CANDIDATE_FOR_AUDIT`.
3. **Gate 3 · Cross-Vendor Final Audit (`Claude Opus` · 17:30 Daily)**: Separate model vendor in a clean context auditing false completions, KPI honesty, and next-day priorities (`PASS / REVISE / PENDING_INFO`), followed by mandatory Human L2 sign-off.

## 2. Verification & Eval Rules
- **Fail-3-Rounds Stop**: After 3 consecutive failed fix rounds, stop and hand raw logs/screenshots to a human (`check_fix_round_escalation`).
- **Protected Verifiers**: Tasks under review cannot modify `core/guardrails.py`, `tests/`, or `REVIEW.md` (`check_immutable_verifier_integrity`).
- **Observe -> Enforce**: Run new gates in `OBSERVE` mode first until false positives hit zero, then switch to `ENFORCE` (`can_promote_gate_mode`).
- **Leak-to-Rule**: Promote a defect to a permanent rule only after it hits **>= 2 distinct real tasks** and is detectable from diffs/outputs (`should_promote_leak_to_rule`).
- **Verified Throughput & Rollback Rate**: Count only verified shipped outputs and watch `rollback_rate = rollbacks / verified_shipped` (`compute_eval_health`). When rollbacks climb, slow down and add checks.
- **Divide-by-30 Planning**: Divide multi-week estimates by ~30 to separate real constraints (start in parallel now), inherited assumptions (drop), and verification gaps (add smoke tests).
- **Hard-Wall Log**: Record real platform, CAPTCHA, or permission walls in [`IMPOSSIBLE.md`](../../IMPOSSIBLE.md) with a concrete re-test trigger.

## 3. Daily KPI Reconciliation & <= 15-Line Closeout
- Reconcile daily orders, gross revenue, and actual ad spend per store plugin with explicit timezone, currency, and data cutoff; keep ad-attributed orders separate from total store orders.
- Generate the `<= 15`-line closeout (`python3 -m core.brief_aggregator --mode evening ...`).
- Keep noisy daily execution logs separate from durable long-term operational memory; only verified facts and approved rules enter durable memory.
