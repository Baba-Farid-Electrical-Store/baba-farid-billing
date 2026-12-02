# Baba Farid Invoicing API

FastAPI backend between the billing app, Odoo 19 (JSON-2 API) and the Havells dealer portal.

**Stack:** Python 3.12+, FastAPI, async httpx, SQLAlchemy 2 (async) on SQLite (PostgreSQL-ready), argon2 password hashing, JWT access tokens with rotating refresh tokens, structured JSON logs, Docker.

## What it does
- **Per-user login** (owner / staff) replaces the shared `X-App-Token`. Access token 15 min, refresh token 30 days, rotated on use; a replayed refresh token ends all of that user's sessions. Failed-login throttling.
- **Product lookup**: Havells name + image (cached, auto re-login, backs off after a rejected login so the portal account isn't locked) merged with HSN / GST / price from Odoo. Duplicate Odoo records are resolved to the complete one. Works if Havells is down.
- **Customers, products, invoices**: search/create customers, create/patch products, draft or confirmed invoices, serial numbers on invoice lines, confirm (Odoo assigns the bill number), PDF, list, owner-only draft delete.
- **Idempotency-Key** on `POST /invoices` so a retry after a dropped connection never creates a duplicate bill.
- Audit log table, request IDs, `/healthz`, `/readyz`, uniform `{"error": {"code", "message"}}` errors, security headers, body size limit.

## Run (Windows PowerShell)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env        # then edit it (set APP_ENV=development for local testing)
python -m app.cli create-user owner --role owner
python -m app.cli create-user counter --role staff
uvicorn app.main:app_factory --factory --host 0.0.0.0 --port 8000
```
Interactive docs at `/docs` (disabled when `APP_ENV=production`).

## API
| Method | Path | Who |
|---|---|---|
| POST | `/auth/login`, `/auth/refresh`, `/auth/logout` | public |
| GET | `/auth/me` · POST `/auth/change-password` | user |
| GET/POST/PATCH | `/users` | owner |
| GET | `/products/suggest?q=` (Havells item-code autocomplete) | user |
| GET | `/products/{item_code}` -> `status: ready` or `needs_input` + `needs_input: [price,hsn,gst]` | user |
| POST | `/products` · PATCH `/products/{odoo_id}` | user |
| GET | `/customers?q=` | user |
| POST | `/customers` (name, phone, gstin, street, city, zip, **state**, **country**) | user |
| GET | `/customers/gst/{gstin}`: validates GSTIN, returns state, and name/address if a GST API is configured | user |
| GET | `/customers/countries`, `/customers/states?country=IN` (from Odoo) | user |
| POST | `/invoices` (header `Idempotency-Key`, body `confirm: true` to post immediately) | user |
| GET | `/invoices`, `/invoices/{id}`, `/invoices/{id}/pdf` | user |
| POST | `/invoices/{id}/confirm` | user |
| DELETE | `/invoices/{id}` (drafts only) | owner |
| GET | `/healthz`, `/readyz` | public |

**Prices are GST-inclusive everywhere in the API** (product `price`, new/patched products, invoice line `price_unit`). The API converts to Odoo's before-tax price using the product's GST rate. If your Odoo sale taxes are set to "Included in price", set `ODOO_PRICES_TAX_INCLUDED=true` and no conversion is done. Odoo keeps 2 decimals, so a converted price can differ from the typed one by a paisa.

Invoice line example: `{"product_id": 1, "quantity": 2, "price_unit": 120, "serial_numbers": ["S1","S2"]}`. Serials are written under the product name on the invoice line.

## Customer details and GSTIN
GSTINs are checked for format and check digit. The state comes from the first two digits, so it is filled even with no provider. Name, trade name, address and PIN auto-fill need a third-party GST-search API (the GST portal itself requires a captcha): set `GST_API_URL` / `GST_API_KEY` in `.env`. The default URL matches Appyflow; the parser accepts the usual `taxpayerInfo` shape. If the provider is off or down, the endpoint still returns the state and the user types the rest. Country defaults to India. State is matched to Odoo's states by name or code; an unknown state is rejected with `unknown_state`.

## Production checklist
1. `.env`: `APP_ENV=production`, a 48-char `JWT_SECRET`, `ODOO_API_KEY`, Havells credentials. The app refuses to start in production with a weak secret.
2. **HTTPS is required** (phone cameras and tokens need it). Easiest options: Tailscale (private, no public exposure) or a Cloudflare Tunnel to port 8000; then set `TRUST_PROXY_HEADERS=true` and `ALLOWED_HOSTS=your.hostname`.
3. Keep one worker (the Havells session, caches and throttle are per process).
4. Run as a service: `docker compose up -d --build` (uses `host.docker.internal` to reach Odoo on the same PC), or a Windows service via NSSM.
5. Back up `data/app.db` (users, audit log) and, more importantly, the Odoo database, daily.
6. Schema changes later: tables are created automatically; adopt Alembic before changing existing columns.

## Things to check against your real Odoo (not verifiable without it)
- Create one customer with a GSTIN: the state should appear on the Odoo contact (state names are matched against `res.country.state`).
- Test `GET /customers/gst/<a real GSTIN>` once with your GST API key; if fields come back empty, send me one sample response and I'll adjust the parser.
- `GET /invoices/{id}/pdf` uses Odoo's tokenised portal link, since API keys can't call `/report/pdf`. Test it on one posted invoice; if it fails, print from Odoo.
- After the first confirmed invoice, check the bill number continues from 547.
- Tests mock Odoo and Havells (`pytest`); the first run against the real systems is yours.
- GST slabs default to 0/5/18/40. Edit `ALLOWED_GST_RATES` if you need others.
- If a phone dies mid-request, an Idempotency-Key row can stay "pending" for up to 15 minutes; check recent invoices before retrying.
