# Contributing

Pull requests are welcome as long as they keep this repo clean, simple, and free of real store data.

## Ground Rules
1. **No real business data**: Do not commit real domains, SKUs, pricing, customer info, ad account IDs, or API keys. Stick to `.example` domains and synthetic test data.
2. **Keep the scheduler single-owner**: One local scheduler owns all cron jobs. Utilities like Huginn, OpenRefine, Listmonk, and Node-RED stay optional connector or notification plugins.
3. **Do not weaken guardrails to make a PR green**: Feature PRs should not edit `core/guardrails.py`, `tests/`, or `REVIEW.md` to pass checks. Guardrail changes belong in their own PR with negative-case tests.
4. **Zero third-party dependencies in `core/`**: Keep everything runnable on plain Python 3.10+.

## Run Checks Locally Before Opening a PR
```bash
python3 -m py_compile core/__init__.py core/guardrails.py core/brief_aggregator.py tests/test_pipeline.py
python3 -m unittest discover -s tests -v
python3 -m core.brief_aggregator --mode morning --dir examples/sample-day --config config.example.json --date 2026-12-07
python3 -m core.brief_aggregator --mode evening --dir examples/sample-day --config config.example.json --date 2026-12-07
```
