# Multi-Agent -> Multi-Shop

Running multiple cross-border stores solo with AI agents sounds easy until agents start making up product trends, reporting your daily ad cap as actual spend, or editing their own test files so checks pass.

This repo is the stripped-down workflow, skill set, and zero-dependency Python guardrail code I use to keep agents on a tight leash across N stores. There are no real store domains, products, SKUs, prices, credentials, or sales ledgers here. Just the reusable setup.

---

## 1. Scaling to N Stores with Mode Plugins

Instead of hardcoding store logic into the core loop, each storefront plugs into [`config.example.json`](config.example.json) as a store mode entry. The example config shows three common modes using placeholder `.example` domains:

- **Marketplace (`shop-a.example`)**: Marketplace listings, catalog sync, and search ads.
- **Brand D2C (`shop-b.example`)**: Owned storefront for product launches, paid-traffic landing pages, and off-platform ads.
- **Niche / Multi-Variant Store (`shop-c.example`)**: Catalogs with multiple options or variants where buyers need clear side-by-side comparisons.

Every campaign in the config has to point to a registered `storeId`. Unassigned campaigns get flagged straight into the `08:15` approval queue instead of slipping through.

---

## 2. Four Commerce Stages, Four Agent Roles

Everything follows the actual cross-border store loop. If a task does not help get orders or validate real buyer demand, it waits.

| Stage | What happens here | Guardrails | Skill |
|---|---|---|---|
| **1. Product Selection & Demand Validation** | Pull daily X pain points, review gaps, competitor shifts, and policy changes before putting money into stock. | Empty feeds emit `NO_SIGNAL` so they stay quiet. No blind R&D or inventory bets. Privacy/doxxing tools are hard-blocked. | [`skills/product-selection-radar/SKILL.md`](skills/product-selection-radar/SKILL.md) |
| **2. Storefront Setup, Compliance & Launch** | Build compliant storefront pages and marketplace listings, with human-owned sourcing and fulfillment. | Enforce each channel's fulfillment rules, keep pricing and shipping promises consistent across pages, scan for placeholders/leaks, and pass QA **before** turning on paid traffic. | [`skills/store-launch-qa/SKILL.md`](skills/store-launch-qa/SKILL.md) |
| **3. Traffic, Paid Ads & Creative** | **3a. Ads & Organic Traffic**: Marketplace/D2C ads, trust-first community posts (48h review), and conversion fixes.<br>**3b. Ad Videos & Paid Landing Pages**: Keyframe-first short videos, 3D/product shots, audio/scoring, and landing pages matched to the video hook. | Only unlocks after Stage 2 QA passes. Never confuse daily cap with actual spend. Never pause live ads without asking. Stop-loss and T-1 renewal checks run daily. Any spend, ad creative, or live landing page needs L2 sign-off. | [`skills/ads-and-traffic-ops/SKILL.md`](skills/ads-and-traffic-ops/SKILL.md)<br>[`skills/creative-production/SKILL.md`](skills/creative-production/SKILL.md) |
| **4. Ops Review & Daily Audit** | Reconcile orders, actual spend, and rollback rate across stores. Run three separate review gates and turn repeat mistakes into code. | Self-smoke, orchestrator review, and cross-vendor 17:30 audit are never interchangeable. Evening closeout stays at 15 lines max. | [`skills/verify-and-audit-gate/SKILL.md`](skills/verify-and-audit-gate/SKILL.md) |

### Agent Roles

Scouting feeds, store scripts, and ad-creative pipelines map onto four roles:

1. **Scouting Bots** (Grok X pipelines + optional read-only feeds): Feed Stage 1 under a strict 5-line top header. Quiet days collapse into `NO_SIGNAL`.
2. **Orchestrator (`Antigravity`)**: Runs across Stages 1 to 4. Compiles the `08:15` morning brief, locks worker file scopes, routes `L0/L1/L2` approvals, and runs 3-round acceptance checks.
3. **Execution (`Codex` for Store/Ads + Creative Track for Video/Landing Pages)**: Handles Stage 2 launches, Stage 3 ads, short-form videos, paid landing pages, and Stage 4 data pulls. Public releases and spend still wait on L2 approval.
4. **Cross-Vendor Final Audit (`Claude Opus`, 17:30 daily)**: Different model vendor, clean context. Catches fake completions, tunnel vision, and bad numbers before the day closes.

```mermaid
flowchart LR
    S1["Stage 1: Product Selection & Demand Validation<br/>Grok X & Review Bots<br/>(DONE / NO_SIGNAL)"] --> O["Orchestrator (Antigravity)<br/>08:15 Brief · Worker Briefs · L0/L1/L2<br/>3-Round Acceptance"]
    O --> S2["Stage 2: Storefront Setup & Launch<br/>(Codex · Compliance / Policies / QA)<br/>Must PASS Before Paid Traffic"]
    S2 -->|Launch QA PASS| S3["Stage 3: Traffic, Paid Ads & Creative<br/>(3a Paid Ads & Organic Traffic +<br/>3b Short-Form Video & Paid Landing Pages)<br/>L2 Spend & Release Sign-Off"]
    S3 --> O
    O --> S4["Stage 4: Ops Review & Cross-Vendor Audit<br/>(Claude Opus · 17:30 Daily)<br/>PASS / REVISE + <=15-Line Closeout"]
```

### Three Separate Review Gates

See [`REVIEW.md`](REVIEW.md) for the full baseline. All three gates have to sign the exact same `artifact_version` and 64-char `artifact_sha256`, and Gate 3 must come from a different model vendor (`core/guardrails.py::ThreeLayerSignOff`):

| Gate | Who runs it | What they leave behind | Status before next gate |
|---|---|---|---|
| **Gate 1: Self-Smoke (3-Pass)** | Execution (`Codex`) | Scope check, E2E/contact-sheet log, independent SHA-256/API readback | `DRAFT` only (never counts as sign-off) |
| **Gate 2: Orchestrator Acceptance (3-Round)** | Orchestrator (`Antigravity`) | Verified file paths, baseline hash check, `390px`/`1440px` screenshots, re-verify log | `CANDIDATE_FOR_AUDIT` (not live) |
| **Gate 3: Cross-Vendor Audit (17:30)** | Different Vendor (`Claude Opus`) | Clean-context `PASS` / `REVISE` / `PENDING_INFO` + `<= 15`-line closeout | `AUDIT_PASSED` (ready for Human L2) |
| **Human L2 Sign-Off** | Store Owner (Human) | Explicit approval (`human_l2_approved=True`, `human_approver`) | `LIVE_AUTHORIZED` |

---

## 3. What Is Actually Enforced in Code (`v0.1`)

What runs in Python/CLI today vs. what lives in templates and checklists:

| Rule | Status in `v0.1` | Where it lives |
|---|---|---|
| **L0 / L1 / L2 Approval Tiers** | **Library Helper (Tested)** | `core/guardrails.py::classify_action` |
| **Tool Policy (`DENY` / `L2` / `BUILTIN`) & Banned Privacy Tools (`leak-check`/厘查/`OSIRIS`)** | **Library Helper (Tested)** | `core/guardrails.py::check_tool_install_policy` |
| **Single-Scheduler Check (`Huginn`/`OpenRefine`/`Listmonk`/`Node-RED` plugin-only)** | **Library Helper (Tested)** | `core/guardrails.py::check_tool_install_policy` |
| **Fail-3-Rounds Human Escalation** | **Library Helper (Tested)** *(caller stops when `must_escalate=True`)* | `core/guardrails.py::check_fix_round_escalation` |
| **Immutable Verifier Path Protection + SHA-256 Baseline Check** | **CLI (`--out` Guard) + CI PR Check (`OBSERVE`) + Library Helper** | `core/guardrails.py`, `core/brief_aggregator.py`, `.github/workflows/ci.yml`, `REVIEW.md` |
| **Observe -> Enforce Gate Rollout** | **Library Helper (Tested)** | `core/guardrails.py::can_promote_gate_mode` |
| **Leak-to-Rule Promotion (`>= 2` distinct tasks)** | **Library Helper (Tested)** | `core/guardrails.py::should_promote_leak_to_rule` |
| **Scheduled Job `DRAFT` Burn-In (blocks premature `AUTO`)** | **CLI (`08:15` Queue) + Library Helper** | `core/guardrails.py::can_graduate_scheduled_job`, `core/brief_aggregator.py` |
| **Three-Gate Version/SHA-256/Vendor + Mandatory Human L2** | **Library Helper (Tested)** | `core/guardrails.py::ThreeLayerSignOff` |
| **Ad Stop-Loss, Missing/Negative Budget, Expired Check & T-1 Renewal** | **CLI + Library Enforced** *(live active cap only; per-store currency/TZ/cutoff in Morning Brief; Evening aggregate assumes USD)* | `core/guardrails.py::evaluate_campaign_health`, `core/brief_aggregator.py` |
| **Storefront Text Scan & Multi-Page Consistency (Redacted)** | **Library Helper (Tested)** *(visual screenshots and checkout need a browser/human)* | `core/guardrails.py::scan_storefront_text`, `check_storefront_consistency` |
| **Eval Health (Verified Shipped Only & Zero-Denominator-Safe Rollback Rate)** | **CLI + Library Enforced** | `core/guardrails.py::compute_eval_health`, `core/brief_aggregator.py` |
| **Top-5-Line Feed Contract, Unified `08:15` L2 Queue & `<= 15`-Line Evening Cap** | **CLI + CI Enforced** *(newline cleanup + overflow counter)* | `core/brief_aggregator.py`, `.github/workflows/ci.yml` |
| **Divide-by-30 Planning & `DO NOT TOUCH` Worker Briefs** | **Template / Orchestrator Convention** | [`templates/worker-brief.md`](templates/worker-brief.md) |
| **Hard-Wall Log & Layered Memory Split** | **Doc / Human Convention** | [`IMPOSSIBLE.md`](IMPOSSIBLE.md), [`skills/verify-and-audit-gate/SKILL.md`](skills/verify-and-audit-gate/SKILL.md) |
| **Mobile (`390px`) / Desktop (`1440px`) Visual QA & Checkout Smoke** | **Skill / Browser Runner Convention** | [`skills/store-launch-qa/SKILL.md`](skills/store-launch-qa/SKILL.md), [`skills/creative-production/SKILL.md`](skills/creative-production/SKILL.md) |

---

## 4. Quick Start (Python 3.10+, No External Packages)

```bash
# 1. Run unit and negative-case tests
python3 -m unittest discover -s tests -v

# 2. Build the 08:15 Morning Decision Brief
python3 -m core.brief_aggregator \
  --mode morning \
  --dir examples/sample-day \
  --config config.example.json \
  --date 2026-12-07

# 3. Build the <= 15-line Evening Closeout
python3 -m core.brief_aggregator \
  --mode evening \
  --dir examples/sample-day \
  --config config.example.json \
  --date 2026-12-07
```

### Sample Passing Output (`--mode evening`, 10 physical lines)
```text
# Evening Closeout | 2026-12-07 (<=15 lines)
- **Stores**: 3 mode plugins | **Verified Shipped**: 8 (excluded 3 unverified drafts)
- **Eval Health**: Rollback rate 0.0% (0 rollbacks) | Observe blocks: 1 (FP: 0) -> **HEALTHY**
- **Stage 1 Selection Radar**: 3 active | 1 folded `NO_SIGNAL` | 0 quarantined
- **Ads**: Actual spend **$34.90** (live active cap $14.50; budget != spend)
- **3-Gate Discipline**: Gate 1 Self-Smoke != Gate 2 Orchestrator 3-Round != Gate 3 Cross-Vendor 17:30 Audit
- **L2 [STOP_LOSS_TRIPPED]** `ShopA_Broad_Test`: HALT renewal & request L2 review: actual spend $32.50 / 44 clicks with 0 orders breached stop-loss.
- **L2 [CREATIVE_RELEASE]** `ShopB_ShortVideo_HookA_v1_review`: Review 6-frame contact sheet & matched paid landing page before live launch.
- **L2 [RENEWAL_ALERT]** `ShopA_Core_LongTail_Phrase`: T-1 alert: expires 2026-12-08. Extend +4d to 2026-12-12 at $4.50/day cap unless stopped.
- **Nightly Mode**: Proposals only overnight; all L2 items queued for tomorrow 08:15 checkboxes.
```

### Sample Blocked Outputs
```text
# Missing report folder -> exit code 2:
ERROR: Report directory not found: examples/does-not-exist

# Trying to overwrite a protected test file with --out -> exit code 2:
ERROR: Refusing to overwrite protected path 'tests/test_pipeline.py': Immutable verifier violation: diff modified protected path 'tests/test_pipeline.py' (rule 'tests').

# Trying to install a banned privacy/doxxing tool -> ToolPolicyDecision.DENY:
HARD BLOCKED: matches banned privacy/doxxing/surveillance rule ('leak-check').
```

---

## Layout

```text
multi-agent-to-multi-shop/
├── README.md
├── REVIEW.md                        # Protected 3-gate acceptance baseline
├── IMPOSSIBLE.md                    # Hard-wall log so agents stop retrying dead ends
├── CONTRIBUTING.md                  # PR rules & local check commands
├── SECURITY.md                      # Privacy redlines & vulnerability reporting
├── LICENSE                          # MIT
├── .gitignore
├── .github/workflows/ci.yml         # Python 3.10/3.11/3.13 tests, CLI overflow & leak/link checks
├── config.example.json              # N-shop plugins, 4-stage config, guardrails & eval inputs
├── templates/
│   └── worker-brief.md              # Boundary-locked brief + 3 review gates
├── skills/
│   ├── product-selection-radar/     # Stage 1: Trend/pain-point/policy scouting + NO_SIGNAL
│   │   └── SKILL.md
│   ├── store-launch-qa/             # Stage 2: Store setup, compliance scan & dual-viewport QA
│   │   └── SKILL.md
│   ├── ads-and-traffic-ops/         # Stage 3a: Paid ads guardrails, community traffic & CRO
│   │   └── SKILL.md
│   ├── creative-production/         # Stage 3b: Short-form ad videos & paid-traffic landing pages
│   │   └── SKILL.md
│   └── verify-and-audit-gate/       # Stage 4: KPI review, 3-gate sign-off, Eval & <=15-line closeout
│       └── SKILL.md
├── core/
│   ├── __init__.py
│   ├── guardrails.py                # L0-L2, 3-gate hash binding, verifier isolation, ads/eval/compliance checks
│   └── brief_aggregator.py          # 08:15 Morning Brief + <=15-line Evening Closeout CLI
├── grok-pipelines/                  # 4 product-free Grok X prompt templates (Stage 1)
├── examples/sample-day/             # Placeholder sample day outputs
└── tests/test_pipeline.py           # Unit & negative-case test suite
```

## License

MIT — see [`LICENSE`](LICENSE).
