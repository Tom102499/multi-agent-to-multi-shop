---
name: creative-production
description: Stage 3b skill under Traffic & Paid Ads for producing short-form ad videos, keyframe-first product visuals, 3D shots, audio/scoring, and matched paid-traffic landing pages. All public releases require L2 human sign-off.
---

# Stage 3b · Ad Creative, Short-Form Video & Paid Landing Pages (`creative-production`)

> **Stage**: **Stage 3 · Traffic, Paid Ads & Creative** — paired with [`ads-and-traffic-ops`](../ads-and-traffic-ops/SKILL.md).  
> **Release Gate**: Public ad creatives and paid landing pages require **L2 human sign-off** (`publish_creative_asset` / `publish_paid_landing_page`).

## 1. Keyframe-First Short-Form Ad Video Workflow
Skip blind one-shot text-to-video prompts. Work in five steps:

1. **Lock Hook & Specs (`L0/L1`)**: Pull real buyer complaints from Stage 1 (`product-selection-radar`) and winning angles from Stage 3a (`ads-and-traffic-ops`). Set the target store plugin, aspect ratio (`9:16` vertical, `1:1` feed, `16:9` horizontal), compliance limits, and verified product facts.
2. **Build the First Frame (`L0`)**: Generate or render a clean keyframe image (2D visual or 3D scene) with accurate packaging, lighting, and framing before animating.
3. **Write a Controlled Motion Prompt (`L0`)**: Use `[Camera Move] + [Subject & Concrete Action] + [Ambient Micro-Motion] + [Pacing & Lighting]`.
   - Stick to **1 primary camera move per 5-second shot** (don't stack push + orbit + zoom-out in one clip).
   - Strip original audio before passing reference clips into video-edit APIs; keep reference segments within model duration limits (e.g., `<= 10s`).
4. **Preview Cheap Before HD (`L1` Cost Check)**:
   - Render a low-res preview (`360p`) first and log estimated cost **before** exporting HD.
   - Pull a **6-frame side-by-side contact sheet** comparing the reference frame to the generated clip so label distortions or motion glitches get caught early.
5. **Audio, Scoring & Technical Check (`L0` -> `L2`)**:
   - Run audio/scoring or FFmpeg post-processing to align cuts, duck background music under voiceover, and check loudness (LUFS), resolution, and mobile safe zones.
   - Check four things: clear voice/hook, synced cuts, clean ending CTA, balanced audio levels.

## 2. Paid-Traffic Landing Page Pair
When building a **landing page for paid traffic** alongside the ad video:
1. **Match the Ad Hook**: The hero headline, opening visual, and offer must match the first 3 seconds of the ad video.
2. **Mobile First (`390px`)**: Build and check mobile layout first (above-the-fold CTA, concrete proof/specs, explicit shipping/dispatch terms, clear pricing), then verify `1440px` desktop.
3. **Run Stage 2 Checks**: Pass `scan_storefront_text(...)`, `check_storefront_consistency(...)`, and incognito checkout smoke tests (clearing the test cart back to `0`) before sending paid clicks.

## 3. Versioning & Release Sign-Off
- Keep versions separate by channel (`MARKETPLACE`, `D2C`, `PAID_SOCIAL`) and stage (`v1_draft` -> `v1_review` -> `v1_approved`) without overwriting reviewed builds.
- Follow the release chain in [`REVIEW.md`](../../REVIEW.md) tied to the same `artifact_version` and `artifact_sha256` (`ThreeLayerSignOff`):
  1. **Gate 1 (Self-Smoke)**: Contact sheet, FFmpeg probe, dual-viewport QA (`DRAFT`)
  2. **Gate 2 (Orchestrator 3-Round)**: Visual & message-match review (`CANDIDATE_FOR_AUDIT`)
  3. **Gate 3 (Cross-Vendor 17:30 Audit)**: Independent compliance & ROI review (`AUDIT_PASSED`)
  4. **Human L2 Sign-Off**: Explicit approval (`publish_creative_asset` / `publish_paid_landing_page`) before publishing or spending budget (`LIVE_AUTHORIZED`).
- Never install external video/3D/audio tools without source review and L2 approval (`check_tool_install_policy`).
