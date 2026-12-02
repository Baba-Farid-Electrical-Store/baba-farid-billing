# Testing

| Suite | Command | What it covers |
|---|---|---|
| API | `cd apps/api && pytest --cov=app` | 123 tests, ~95% line+branch coverage, **fails under 90%** |
| Web | `cd apps/web && npm test` | API layer: auth storage, token refresh single-flight, error mapping |
| Types/lint | `ruff check .` · `npm run lint` · `npm run typecheck` · `npx tsc --noEmit` (mobile) | static checks |
| Contract | part of the API suite | `docs/openapi.json` matches the code; migrations match the models |

## API test layout (`apps/api/tests`)
| File | Focus |
|---|---|
| `test_auth.py` | login, lockout, refresh rotation + reuse detection, logout, password change |
| `test_api_extras.py` | users admin, disabled accounts, `/readyz` degraded, body limit, headers, error shape |
| `test_products.py`, `test_invoices.py` | lookup states, GST hints, price conversion, idempotency, confirm/delete rules |
| `test_clients.py` | Havells client (on-demand login, cache, re-login on expiry, back-off on bad credentials) and Odoo error mapping / tunnel-secret header |
| `test_odoo_client.py` | Odoo JSON-2 client against an in-memory fake server: taxes, products, geography, invoices, error mapping, read-only retries |
| `test_units.py` | GSTIN checksum, GST provider parsing, price maths, caches, security helpers, settings validation |
| `test_cli.py` | `init-db`, `create-user`, `reset-password`, `list-users` |
| `test_migrations.py` | fresh upgrade == models; legacy `create_all` database is adopted |
| `test_serverless.py` | Vercel mode: Neon URL normalisation, unsafe production config refused, throttle shared across instances, cron cleanup auth, forged proxy headers ignored |
| `test_scripts_and_contract.py` | OpenAPI snapshot, secret generator vs. production validation, Caddyfile allow-list |

Fixtures (`conftest.py`): `client` (TestClient on a temp SQLite DB with `FakeOdoo`/`FakeHavells`), `staff`, `owner` (auth headers).

## What is **not** tested automatically
Be explicit about the gaps; cover them with the manual checks in [deployment.md](deployment.md#first-deployment-checklist):
- a real Odoo 19 (field names such as `l10n_in_hsn_code`, tax setup, the portal PDF link, bill numbering);
- Vercel, Neon, Tailscale Funnel and Caddy behaviour;
- the Havells portal and the GST provider's live responses;
- the mobile app on a device (camera scanner, share sheet) and the web UI components (only the API layer has unit tests).

## Conventions
- New endpoint or rule -> a test through the `client` fixture, asserting the **error `code`**, not just the status.
- Anything that talks to Odoo/Havells/GST over HTTP -> `httpx.MockTransport`, never the network.
- Bug fix -> first write the failing test.
- Don't lower `fail_under` to make CI pass; add tests or justify the exclusion in `pyproject.toml`.
