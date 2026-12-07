---
name: store-launch-qa
description: Stage 2 (Storefront Setup, Compliance & Launch) skill for N-shop cross-border e-commerce. Enforces per-channel fulfillment rules, pre-write backups, boundary-locked worker briefs, storefront compliance scanning, dual-viewport incognito QA, and L2 human sign-off before going live.
---

# Stage 2 · Storefront Setup, Compliance & Launch (`store-launch-qa`)

> **Stage**: **Stage 2 · Storefront Setup, Compliance & Launch** (set up compliant listings and storefronts per channel while physical sourcing and fulfillment stay human-owned).  
> **Control-Plane Role**: Store & Ops Execution Track (`Codex`) under Orchestrator (`Antigravity`) boundary-locked briefs.

## 1. Pre-Flight & Channel Isolation
1. **Boundary-Locked Brief**: Lock exact target Store Mode Plugin (`shop-a`, `shop-b`, `shop-c`, `shop-n`), allowed files/APIs, protected `DO NOT TOUCH` paths, and L0/L1/L2 tier using [`templates/worker-brief.md`](../../templates/worker-brief.md).
2. **Channel Fulfillment Rules**:
   - **Marketplace Mode**: Follow each marketplace's stock, lead-time, and compliance requirements strictly.
   - **Direct Storefront Mode**: Keep shipping, dispatch, return, and refund terms identical across the buy box, cart, FAQ, and legal policies; if fulfillment details are not finalized yet, keep the listing in `DRAFT`.
   - **Human Boundary**: Physical procurement, inventory stocking, and order fulfillment remain human-owned (agents propose direction only, never issue binding POs).
3. **Mandatory Pre-Write Backup**: Snapshot every target theme template, policy page, or catalog record before any write.

## 2. Automated Compliance & Cross-Page Consistency Gate
1. Run `scan_storefront_text(...)` (`core/guardrails.py`) on every modified storefront page and legal policy to confirm:
   - `0` unresolved placeholders (`[INSERT ...]`, `My Store`, `{{...}}`)
   - `0` visible raw HTML tags leaked into policy/page body text (attributes redacted in compliance reports)
   - `0` leaked credentials, API tokens, or unapproved personal emails
   - `0` competitor brand names inside your own copy
2. Run `check_storefront_consistency(...)` (`core/guardrails.py`) across extracted buy-box, cart, FAQ, shipping policy, and terms-of-service fields to confirm `100%` agreement on `dispatch_window`, `unit_price_usd`, and `shipping_payer`. *(Note: Automated text/field checks complement — and do not replace — real browser screenshot and live checkout verification below.)*

## 3. Dual-Viewport E2E Smoke & L2 Release Gate (Browser / Human Verification)
1. Test every modified route in an incognito browser at **390px mobile** and **1440px desktop** (capture real screenshots):
   - `0px` horizontal overflow, `HTTP 200` on every CTA and navigation link
   - Verify price, variant selection, and checkout summary, then **clear any test cart items back to `0`**
2. Perform independent API / SHA-256 readback confirming written bytes match submitted artifacts and protected verifier files remain untouched (`verify_protected_file_hashes`).
3. Stage 2 QA MUST pass before unlocking Stage 3 paid traffic; all live storefront, theme, price, or policy releases require **Gate 1 + Gate 2 + Gate 3 + Human L2 sign-off** (`ThreeLayerSignOff`).
