# Baba Farid Invoicing API: Vercel edition

Same FastAPI backend, hosted on **Vercel**, with logins stored in **Neon Postgres** and your **Odoo on your own PC reached through Tailscale Funnel** (free `*.ts.net` address, **no domain needed**). Your PC only has to be on for Odoo-backed actions (products, customers, bills). Sign-in works even when it is off.

```
Phone / web-app --HTTPS--> Vercel (this API) --HTTPS + secret header--> Tailscale Funnel --> your PC: Caddy gate :8080 --> Odoo :8069
                                  |
                                  +--> Neon Postgres (users, sessions, audit log)
```

## Security layers
| Layer | What it blocks |
|---|---|
| App login (argon2, 15-min tokens, rotating refresh tokens, DB-backed lockout) | Anyone without a user account |
| Caddy gate on your PC: needs the `X-Tunnel-Secret` header (40+ random characters) | Anyone who finds the public address but doesn't hold the secret. They get a bare 403 |
| Gate path allow-list (`/json/2/`, `/my/invoices/`) | Odoo's login page, `/web`, the database manager. Not reachable from the internet even with the secret |
| Dedicated low-privilege Odoo API user + key | A leaked key can't do admin things |
| No inbound port on your router | Tailscale makes only outbound connections |
| Secrets only in Vercel env vars; production refuses to start with weak or missing ones | Secrets in code, weak JWT or tunnel secret, SQLite/HTTP by mistake |

Compared with a Cloudflare Access setup, the gate is your own Caddy rather than Cloudflare's network, so a flood of junk requests reaches your PC (it only answers 403). Fine for a shop; keep the secret long.

## Setup (about 45 minutes, once)

### 1. Odoo API user
Odoo -> Settings -> Users -> new user `api-billing` (not Administrator; give only Invoicing/Billing and Contacts rights). Log in as it -> Preferences -> Account Security -> **New API Key**. Keep the key.

### 2. Tailscale Funnel (Windows PowerShell)
1. Create a free account at tailscale.com and install Tailscale on the PC. Rename the PC to something neutral (admin console -> Machines), e.g. `shop-pc`: its name becomes part of the public address.
2. Admin console -> DNS: turn on **MagicDNS** and **HTTPS Certificates**.
3. Start the funnel (it asks you to enable Funnel for the PC the first time; accept):
```powershell
tailscale funnel --bg 8080
tailscale funnel status        # shows your address: https://shop-pc.<tailnet>.ts.net
```
It keeps running across reboots. Port 8080 is the Caddy gate from the next step.

### 3. Caddy gate
```powershell
winget install CaddyServer.Caddy
mkdir C:\caddy
python -c "import secrets;print(secrets.token_urlsafe(40))"     # this is your TUNNEL_SECRET
```
Copy `deploy/caddy/Caddyfile` (repo root) to `C:\caddy\Caddyfile` and replace `PASTE-TUNNEL-SECRET` with that value. Start it at boot (run PowerShell as Administrator):
```powershell
schtasks /create /tn "OdooGate" /tr "caddy run --config C:\caddy\Caddyfile" /sc onstart /ru SYSTEM
schtasks /run /tn "OdooGate"
```
Make sure Odoo itself also starts at boot (Odoo Windows service).

Check from any PC (use your real address and secret):
```powershell
curl.exe -i https://shop-pc.TAILNET.ts.net/json/2/res.company/search_read                                  # no secret: must be 403
curl.exe -i -H "X-Tunnel-Secret: SECRET" https://shop-pc.TAILNET.ts.net/web/login                          # must be 403
curl.exe -i -X POST -H "X-Tunnel-Secret: SECRET" https://shop-pc.TAILNET.ts.net/json/2/res.company/search_read   # reaches Odoo (a JSON error about the API key is fine)
```

### 4. Neon database
neon.tech -> new project, region **AWS Asia Pacific (Mumbai)**. Copy the **pooled** connection string (host has `-pooler`).

### 5. Create tables and users (from your PC, once)
```powershell
cd apps/api
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
$env:DATABASE_URL = "<Neon connection string>"
python -m app.cli init-db          # applies the Alembic migrations (safe to repeat; also adopts a database created by an older version)
python -m app.cli create-user owner --role owner
python -m app.cli create-user counter --role staff
```

### 6. Deploy to Vercel
Push this folder to your GitHub repo -> vercel.com -> Add New Project -> import it (framework: Other). Keep `.env` out of Git and add every variable from `.env.example` under Settings -> Environment Variables (Production), then Deploy. Or with the CLI: `npm i -g vercel`, `vercel`, `vercel --prod`.

Check `https://YOUR-PROJECT.vercel.app/readyz`: `database` and `odoo` should both say `ok`.

### 7. Point the apps at it
Android app: Sign in screen -> Server address = your Vercel URL. Web-app: set its API URL to the same.

## Daily use
Switch on the PC. Odoo and the tunnel start by themselves. If the PC is off, the app says "Odoo is not reachable".

## Limits to know
- **Vercel Hobby is for non-commercial use.** A shop's billing app technically needs the Pro plan.
- First request after idle takes 1 to 2 seconds (cold start). Havells is logged into again on each cold start.
- Login lockout, sessions and idempotency live in Neon, so they work across serverless instances. Caches are per instance.
- A daily Vercel Cron (`/internal/cleanup`, 03:00 IST) clears old tokens and login failures.
- Rotate the Odoo API key, `TUNNEL_SECRET` (change it in both the Caddyfile and Vercel) and `JWT_SECRET` if a laptop or phone is lost.
- The automated tests (123, ~95% coverage) use fakes and mock HTTP transports. They do not cover real Vercel, Neon, Tailscale, Caddy or a live Odoo, so follow the checks in steps 3 and 6 on first deploy and see `docs/deployment.md` and `docs/operations.md`.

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

## Things to check against your real Odoo (not verifiable without it)
- Create one customer with a GSTIN: the state should appear on the Odoo contact (state names are matched against `res.country.state`).
- Test `GET /customers/gst/<a real GSTIN>` once with your GST API key; if fields come back empty, send me one sample response and I'll adjust the parser.
- `GET /invoices/{id}/pdf` uses Odoo's tokenised portal link, since API keys can't call `/report/pdf`. Test it on one posted invoice; if it fails, print from Odoo.
- After the first confirmed invoice, check that the bill number continues from the current Odoo sequence.
- GST slabs default to 0/5/18/40. Edit `ALLOWED_GST_RATES` if you need others.
- If a phone dies mid-request, an Idempotency-Key row can stay "pending" for up to 15 minutes; check recent invoices before retrying.
