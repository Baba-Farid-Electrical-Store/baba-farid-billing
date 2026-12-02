# Contributing

Thanks for helping. This is a small shop-billing codebase, so the process is deliberately light.

## Setup
```bash
make setup           # API venv + web + mobile dependencies
make dev-api         # terminal 1: API on :8000 (SQLite, docs at /docs)
make dev-web         # terminal 2: web app on :5173
```
Full details, including Windows PowerShell commands and how to work without a live Odoo: [docs/local-development.md](docs/local-development.md).

## Before you open a pull request
```bash
make check
```
This runs exactly what CI runs: Ruff, pytest with the 90% coverage gate, ESLint, TypeScript, Vitest, the web build and the OpenAPI snapshot check.

- Changed an endpoint or schema? Run `make openapi` and commit `docs/openapi.json`.
- Changed a database model? Add an Alembic migration (`cd apps/api && alembic revision --autogenerate -m "what changed"`), review it, and keep it safe to run on a database that already has data. `tests/test_migrations.py` fails if models and migrations disagree.
- Added behaviour? Add a test. Fixed a bug? Add the test that would have caught it.
- User-visible change? Add a line under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md).

## Conventions
- **Money is GST-inclusive at the API boundary.** The API converts to and from Odoo's before-tax price. Read [ADR 0003](docs/adr/0003-gst-inclusive-prices.md) before touching price code.
- **Errors** are always `{"error": {"code", "message"}}`. Add a stable `code`; the apps match on it.
- **Never log or return secrets**, tokens, passwords or full customer details. Use the audit log for who-did-what.
- **Reads may be retried, writes must not.** `OdooClient.call(..., _retries=n)` is for reads only.
- Commit messages: short imperative summary (`Add GSTIN check digit validation`). Conventional-commit prefixes are welcome but not required.

## Pull requests
Keep them focused. CI must be green. One approval from a code owner is required on `main` (see [docs/github-setup.md](docs/github-setup.md)).

## Reporting security issues
Do not open a public issue. See [SECURITY.md](SECURITY.md).
