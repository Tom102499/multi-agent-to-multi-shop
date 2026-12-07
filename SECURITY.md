# Security & Privacy

## Hard Rules
- **No secrets or real PII**: Never commit API tokens, refresh tokens, personal emails, real store domains, or customer records.
- **No privacy/doxxing tools**: Tools or prompts for PII lookup, doxxing, or leaked-data searches (including `leak-check` / 厘查 and `OSIRIS`) are hard-blocked in `core/guardrails.py::check_tool_install_policy`.
- **Human L2 for external tools**: Any third-party skill, MCP server, or plugin needs a quick source review and explicit L2 approval before installing or running.

## Reporting a Bug or Leak
If you spot a guardrail bypass or accidental sensitive data in this repo:
1. Do not post exploits or credentials in a public issue.
2. Use GitHub's Private Security Advisory tab on this repo (or contact the maintainer privately) with the file, line number, and a minimal synthetic repro.
3. Confirmed bypasses or repeat leaks (`>= 2` real tasks) get turned into permanent tests in `tests/test_pipeline.py`.
