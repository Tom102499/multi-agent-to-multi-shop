# IMPOSSIBLE.md (Hard-Wall Log)

Log tasks where agents hit a real platform, permission, or model wall so nobody burns tokens retrying dead ends. Re-test only when the trigger column changes.

| Date | Task | Context | Wall / Failing Check | Workaround | Re-Test Trigger |
|---|---|---|---|---|---|
| 2026-12-07 | Unattended login behind anti-bot / CAPTCHA | Headless browser hitting a protected login page | Bot check blocks automated login | Stop and let a human sign in manually (never bypass CAPTCHA) | Official OAuth API or CLI auth ships |
| 2026-12-07 | API overwrite of platform-locked policy | Storefront admin toggle locks policy text against API writes | API rejects mutation while toggle is on | Tell human the exact toggle to flip; retry write + SHA-256 readback | Platform exposes toggle in Admin API |
| 2026-12-07 | Live payment checkout completion | Storefront checkout smoke test | Requires real payment authorization | Verify through pre-payment summary, clear cart to 0, hand live checkout to human | Approved sandbox mirror becomes available |
