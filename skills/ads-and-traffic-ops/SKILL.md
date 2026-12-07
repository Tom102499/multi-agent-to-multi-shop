---
name: ads-and-traffic-ops
description: Stage 3a (Traffic, Paid Ads & Conversion Ops) skill for cross-border e-commerce. Enforces strict budget vs. actual spend reporting, live-ad protection, T-1 renewal alerts, hard stop-loss gates, organic community trust-first traffic with 48h reviews, and paid-traffic conversion optimization.
---

# Stage 3a · Traffic, Paid Ads & Conversion Ops (`ads-and-traffic-ops`)

> **Stage**: **Stage 3 · Traffic, Paid Ads & Creative** — paired with [`creative-production`](../creative-production/SKILL.md) for short-form ad videos and paid-traffic landing pages.  
> **Control-Plane Role**: Store & Ops Execution Track (`Codex`) + Orchestrator (`Antigravity`) with strict L2 budget gates.

## 1. Paid Advertising Hard Guardrails (`core/guardrails.py`)
1. **Budget ≠ Actual Spend**: Always report authorized daily/cycle budget cap separately from verified actual spend, attributed orders, clicks, and account timezone.
2. **Never Pause Live Ads Unprompted**: Pausing, enabling, raising daily budgets, or spending new budget are all **L2 human-required** (`spend_new_ad_budget`, `pause_live_campaign`).
3. **T-1 Renewal Alert & Order-of-Operations**:
   - Trigger `RENEWAL_ALERT` when a healthy live campaign has `<= 1` day before `endDate` (`evaluate_campaign_health`).
   - When renewing portfolio-capped campaigns (authorized extension), update and read back the **Portfolio endDate & budget cap BEFORE** updating the Campaign `endDate`.
4. **Hard Stop-Loss Gate**: Trip `STOP_LOSS_TRIPPED` when actual spend `>= $30` (or clicks `>= 40`) with `0` attributed orders — surface immediately in the `08:15` Morning Brief checkboxes for L2 decision.
5. **Channel Preconditions**: Launch marketplace search ads only on live in-stock listings; launch off-platform paid social/search ads only after the target D2C landing page passes Stage 2 QA and live checkout verification.

## 2. Paid Landing-Page & Message-Match Conversion Ops
- Pair every paid short-form video campaign (from [`creative-production`](../creative-production/SKILL.md)) with a dedicated or message-matched **paid-traffic landing page**:
  - Above-the-fold headline, visual proof, offer, and primary CTA must match the exact pain point and hook from the winning ad creative.
  - Track click-to-LP load speed, add-to-cart rate, checkout initiation, and attributed orders cleanly without double-counting ad-attributed orders against total store orders.

## 3. Organic Community Traffic (Trust-First 4-Step Loop)
1. **Mine Real Pain Points**: Pull real user complaints and top questions from Stage 1 (`product-selection-radar`).
2. **Draft Authentic Value-First Shares**: Acknowledge limitations honestly, speak in native community tone, avoid promotional buzzwords, and stage drafts for human editing and posting.
3. **Verify Community Rules First**: Check subreddit/forum self-promotion rules, link bans, and participation ratios (e.g., 9:1 helpful participation vs. product mentions); never use sockpuppets or vote manipulation.
4. **48-Hour Post-Mortem**: Log engagement, click-throughs, add-to-carts, orders, and which pain-point angles convert best — feed winners directly into Stage 3b (`creative-production`) for paid short-form video hooks.

## 4. Scheduled Ad Monitoring & Optional Plugins
- New recurring ad-audit or traffic-reporting jobs MUST run in `DRAFT` burn-in mode before graduating to `AUTO` (`can_graduate_scheduled_job`).
- Optional notification tools (`Listmonk`, `Node-RED`) handle alerts or email delivery as plugins while one local scheduler owns all schedules.
