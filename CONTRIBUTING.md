# Contributing

Useful contributions:

- New kit signatures, each with a public write-up that published the indicators, and only those indicators.
- Corrections to the routing series table or the directory layout, with a link to the ABA or Federal Reserve text.
- Registry loaders for other public lists (for example NCUA data), reading files the user downloads.

Code changes:

- `ruff check .`, `ruff format --check .`, `python scripts/check.py`, `mypy` and `pytest -q` must pass.
- No network calls outside `fetch-fdic` and `--rdap`, and never to a suspect site.
- Never commit Federal Reserve directory data; its terms forbid redistribution.
- Synthetic data only in tests and examples. Never commit a real customer, account or case.
