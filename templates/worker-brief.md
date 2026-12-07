# Worker Brief Template (Boundary-Locked)

> Every delegated job across Stages 2–3 (Store/Launch/Ads Track or Ad Creative & Landing-Page Track) MUST lock write scope, protected verifier paths, and the 3 non-interchangeable review gates.

## 1. Assignment & Scope Lock
- **Task ID**: `<YYYY-MM-DD-TXX>`
- **Commerce Stage**: `Stage 1 (Selection) | Stage 2 (Store Launch) | Stage 3a (Ads & Traffic) | Stage 3b (Ad Creative & Paid Landing Page) | Stage 4 (Review & Audit)`
- **Execution Track**: `Store & Ops Track (Codex) | Ad Creative & Landing-Page Track`
- **Target Store Mode Plugin**: `<shop-a | shop-b | shop-c | shop-n | local-core>`
- **Approval Tier**: `L0_AUTO | L1_PROPOSE | L2_HUMAN_REQUIRED` (L2 approval timestamp: `<YYYY-MM-DD HH:MM>`)
- **Divide-by-30 Check**:
  - Real constraints (start today in parallel): `<...>`
  - Inherited constraints (dropped): `<...>`
  - Verification gap to close: `<...>`

## 2. Allowed Write Scope vs. `DO NOT TOUCH`
- **Allowed files / APIs**: `<exact file paths or API endpoints>`
- **Protected `DO NOT TOUCH` paths (immutable verifier & baselines)**:
  - `core/guardrails.py`, `tests/`, `REVIEW.md`
  - `<unrelated store plugins, live budgets, prices, protected scripts>`
- **Pre-write backup path**: `<timestamped backup directory>`

## 3. Hard Stop & 3 Non-Interchangeable Verification Gates
1. **Fail-3-Rounds Rule**: If any automated check still fails after 3 fix rounds, STOP and escalate to human with raw logs/screenshots.
2. **Gate 1 · Execution Self-Smoke (Codex 3-Pass)** *(author self-smoke only — NOT sign-off)*:
   - Pass 1 (Business & scope rules): `<...>`
   - Pass 2 (Real buyer entry / E2E / creative playback check): `<...>`
   - Pass 3 (Independent SHA-256 / JSON readback + test cart cleanup): `<...>`
3. **Gate 2 · Orchestrator Acceptance (Antigravity 3-Round)** *(cannot replace Gate 1 or Gate 3)*:
   - Round 1 (Redlines, backup & diff scope): `PASS | REVISE`
   - Round 2 (Verify exact file paths, readback hashes & dual-viewport screenshots): `PASS | REVISE`
   - Round 3 (Re-verify fixes & sign off): `PASS | REVISE`
4. **Gate 3 · Cross-Vendor Final Audit (Claude Opus 17:30 Daily)** *(clean context, different vendor)*:
   - Verdict: `PASS | REVISE | PENDING_INFO` (evening closeout capped at `<= 15` lines)
