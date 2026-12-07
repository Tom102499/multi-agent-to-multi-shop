---
name: product-selection-radar
description: Stage 1 (Product Selection & Demand Validation) skill for cross-border e-commerce. Runs daily trend, buyer pain-point, competitor gap, and platform policy scouting via Grok X pipelines and optional read-only feed plugins, enforcing verified links, automatic NO_SIGNAL folding, demand-first validation, and a hard ban on doxxing or personal-privacy lookup tools.
---

# Stage 1 · Product Selection & Demand Validation (`product-selection-radar`)

> **Commerce Workflow Stage**: **Stage 1 · Product Selection & Demand Validation** (validate real buyer demand before building inventory; no R&D, no blind stock build).  
> **Control-Plane Role**: Read-only scouting bot plugins (Grok X pipelines + optional social/review plugins) feeding the Orchestrator (`Antigravity`). Never edits live stores or spends budget.

## 1. Daily Multi-Source Selection Radar (Before `08:00`)
Run four product-agnostic Grok pipelines in [`grok-pipelines/`](../../grok-pipelines/) plus optional read-only review/trend feeds:
1. `01-buyer-pain-points.md` — real buyer complaints, negative-review gaps, and "where can I buy?" threads
2. `02-category-demand-radar.md` — breakout demand, backorder bottlenecks, and buyer comparison friction
3. `03-github-skill-scout.md` — reusable open-source commerce/creative tools with security screening
4. `04-marketplace-policy-watch.md` — confirmed marketplace, ad-account, or compliance policy updates

Optional ingestion/cleaning plugins (**Huginn**, **OpenRefine**, **Node-RED**) may attach strictly as read-only connectors — **never** as a second parallel scheduler.

## 2. Strict 5-Line Output Contract
Every daily feed MUST begin with these five headers so [`core/brief_aggregator.py`](../../core/brief_aggregator.py) parses it deterministically into the `08:15` Morning Decision Brief:

```markdown
Status: DONE | NO_SIGNAL
Timestamp: YYYY-MM-DD HH:MM UTC
Findings: <= 250 chars concrete demand / pain-point / policy summary
Impact: concrete Stage 2 (Launch) or Stage 3 (Ads/Creative) action
Deep-Read: Yes (<reason>) | No
```

## 3. Demand-First Validation & Anti-Hallucination Rules
1. **Verifiable links only**: Every `DONE` signal requires at least one real `http(s)` source URL and UTC date (`YYYY-MM-DD`). Separate verbatim buyer quotes from inference.
2. **Zero noise (`NO_SIGNAL`)**: If no signal clears the evidence threshold, output `Status: NO_SIGNAL` and stop — the aggregator folds it automatically.
3. **Demand before scale**: Validate real buyer demand with lightweight tests before committing large inventory bets.
4. **Hard-banned privacy tools**: NEVER install, reference, or invoke doxxing, leaked-PII lookup, or unauthorized surveillance tools (explicitly banned: **leak-check / 厘查**, **OSIRIS**, and any personal ID/phone/email/social lookup service). Enforced in `core/guardrails.py::check_tool_install_policy`.
5. **Nightly proposals only**: Overnight runs output read-only briefs and proposals; all L2 go/no-go calls queue cleanly for the `08:15` Morning Brief checkboxes.
