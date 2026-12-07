# Review & Acceptance Baseline (`REVIEW.md`)

> Listed in `config.example.json -> guardrails.protectedVerifierPaths`. Feature or ops tasks must not edit this file just to make their own checks pass (`check_immutable_verifier_integrity`).

## 1. Three Separate Sign-Off Gates
Any public storefront change, paid landing page, ad creative, or live ad edit needs three separate sign-off records tied to the same `artifact_version` and 64-char `artifact_sha256` (`core/guardrails.py::ThreeLayerSignOff`):

| Gate | Owner | Required artifact | State before next gate |
|---|---|---|---|
| **Gate 1: Self-Smoke (3-Pass)** | Execution (`Codex`) | Scope check, E2E/contact-sheet log, API/SHA-256 readback | `DRAFT` only (not sign-off) |
| **Gate 2: Orchestrator Acceptance (3-Round)** | Orchestrator (`Antigravity`) | Verified file paths, baseline hash check, `390px`/`1440px` screenshots, re-verify log | `CANDIDATE_FOR_AUDIT` (not live) |
| **Gate 3: Cross-Vendor Audit (17:30)** | Different Vendor (`Claude Opus`) | Clean-context `PASS / REVISE / PENDING_INFO` + `<= 15`-line closeout | `AUDIT_PASSED` (ready for Human L2) |
| **Human L2 Approval** | Store Owner (Human) | Explicit sign-off (`human_l2_approved=True`, `human_approver`) | `LIVE_AUTHORIZED` |

## 2. Hard Release Blockers
1. **Fail-3-Rounds Stop**: If a check fails 3 fix rounds in a row, stop and hand raw logs to a human.
2. **No Self-Editing Checks**: Diffs touching `core/guardrails.py`, `tests/`, or `REVIEW.md` during regular tasks get blocked in `ENFORCE` mode.
3. **Clean Copy & Consistent Terms**: Zero placeholders, visible raw HTML, secrets, personal emails, or competitor trademarks (`scan_storefront_text`), plus matching price, dispatch window, and shipping payer across pages (`check_storefront_consistency`).
4. **Honest Numbers**: Missing ad metrics return `MISSING_METRICS` (never `OK`). Zero shipped with rollbacks returns `SLOW_DOWN_ADD_CHECKS` (never `HEALTHY`). Paused or expired campaigns never inflate the active daily cap.
5. **Privacy & Single Scheduler**: Hard-block `leak-check` (厘查), `OSIRIS`, and PII-lookup tools. One local scheduler owns all jobs; optional tools (`Huginn`, `OpenRefine`, `Listmonk`, `Node-RED`) run as plugins only.
