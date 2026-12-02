# Deployment

Target setup (what the repo is built for):

```
Phone / web app --HTTPS--> Vercel (apps/api) --HTTPS + secret header--> Tailscale Funnel --> Caddy gate :8080 --> Odoo :8069 (shop PC)
                                |
                                +--> Neon PostgreSQL (users, sessions, audit)
```
Two alternatives are covered at the end: Docker on a PC/VPS, and hosting the web app.

> The automated tests use fakes. **Nothing here has been exercised against real Vercel, Neon, Tailscale or Caddy from this repo's CI.** Work through the [first-deployment checklist](#first-deployment-checklist) and fix anything it finds before relying on it.

## 1. Odoo API user
Odoo -> Settings -> Users -> new user `api-billing` (not Administrator; only Invoicing/Billing and Contacts access). Log in as it -> Preferences -> Account Security -> **New API Key**. Keep the key (it becomes `ODOO_API_KEY`). Odoo 19 Community must be installed with the India localisation (GST taxes, HSN field `l10n_in_hsn_code`).

## 2. Generate secrets
```bash
python scripts/gen_secrets.py        # JWT_SECRET, TUNNEL_SECRET, CRON_SECRET
```

## 3. Tailscale Funnel (shop PC, Windows PowerShell)
1. Create a free Tailscale account and install Tailscale on the PC. Rename the machine to something neutral (`shop-pc`): the name is part of the public address.
2. Admin console -> DNS: enable **MagicDNS** and **HTTPS Certificates**.
3. ```powershell
   tailscale funnel --bg 8080
   tailscale funnel status          # https://shop-pc.<tailnet>.ts.net
   ```

## 4. Caddy gate (shop PC)
```powershell
winget install CaddyServer.Caddy
mkdir C:\caddy
```
Copy `deploy/caddy/Caddyfile` to `C:\caddy\Caddyfile`, replace `PASTE-TUNNEL-SECRET` with your `TUNNEL_SECRET`, then start it at boot (Administrator PowerShell):
```powershell
schtasks /create /tn "OdooGate" /tr "caddy run --config C:\caddy\Caddyfile" /sc onstart /ru SYSTEM
schtasks /run /tn "OdooGate"
```
Ensure Odoo itself starts at boot (Odoo Windows service).

Verify (use your address and secret):
```powershell
curl.exe -i https://shop-pc.TAILNET.ts.net/json/2/res.company/search_read                                  # no secret: must be 403
curl.exe -i -H "X-Tunnel-Secret: SECRET" https://shop-pc.TAILNET.ts.net/web/login                          # must be 403
curl.exe -i -X POST -H "X-Tunnel-Secret: SECRET" https://shop-pc.TAILNET.ts.net/json/2/res.company/search_read   # reaches Odoo (a JSON error about the key is fine)
```

## 5. Neon database
neon.tech -> new project in **AWS Asia Pacific (Mumbai)** (`ap-south-1`). Copy the **pooled** connection string (host contains `-pooler`). Paste it as-is into `DATABASE_URL`; the app rewrites it for asyncpg.

Create the schema and first users from your own machine, once:
```powershell
cd apps\api
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
$env:DATABASE_URL = "<Neon connection string>"
python -m app.cli init-db                           # = alembic upgrade head
python -m app.cli create-user owner --role owner
python -m app.cli create-user counter --role staff
```

## 6. Vercel (API)
Vercel -> Add New Project -> import this repo -> **Root Directory: `apps/api`**, framework **Other**. Add every variable from `apps/api/.env.example` under Settings -> Environment Variables (Production):

| Variable | Notes |
|---|---|
| `APP_ENV` | `production` |
| `JWT_SECRET`, `TUNNEL_SECRET`, `CRON_SECRET` | from `gen_secrets.py`; startup refuses short values |
| `DATABASE_URL` | Neon pooled string |
| `ODOO_URL` | `https://shop-pc.<tailnet>.ts.net` (must be https) |
| `ODOO_DB`, `ODOO_API_KEY` | `baba-farid-electrical-store`, key from step 1 |
| `HAVELLS_USER`, `HAVELLS_PASS` | dealer portal login |
| `GST_API_URL`, `GST_API_KEY` | optional GSTIN auto-fill |
| `CORS_ORIGINS` | only if a browser app on another domain calls the API |
| `ALLOWED_HOSTS` | optional hardening: your API hostname |

Deploy. Vercel Cron (`vercel.json`) calls `/internal/cleanup` daily with `CRON_SECRET`. CLI alternative: `npm i -g vercel && vercel && vercel --prod` from `apps/api`.

Note: the Vercel Hobby plan is for non-commercial use; a shop needs Pro.

## 7. Web app (optional second Vercel project)
New project from the same repo, **Root Directory `apps/web`** (a `vercel.json` is included). Set `VITE_API_URL` to the API's `https://` origin, then add the web app's origin to the API's `CORS_ORIGINS` and redeploy the API. The web app uses hash routing, so no rewrite rules are needed.

## 8. Android app
Set the server address on the sign-in screen (or bake it in with `EXPO_PUBLIC_API_URL`). Builds: [releasing.md](releasing.md#android-app).

## First-deployment checklist
Run these once on real infrastructure and fix what fails:
- [ ] `GET https://<api>/readyz` -> `database: ok`, `odoo: ok`.
- [ ] Sign in as owner and as staff; staff cannot open `/users`.
- [ ] Look up a product you know exists in Odoo (`GET /products/<item code>`): `status: ready` with correct HSN and GST.
- [ ] Look up a Havells code that is not in Odoo: name/image appear, `needs_input` lists price/HSN/GST.
- [ ] Create a customer with a GSTIN: the state shows on the Odoo contact. Test `GET /customers/gst/<real GSTIN>` once with your GST key; if fields come back empty, the provider's response shape differs (parser is in `app/gst.py`).
- [ ] Create a **draft** invoice with one line: compare the Odoo total to the app (prices are GST-inclusive in the API).
- [ ] Confirm it and download the PDF (`/invoices/{id}/pdf` uses Odoo's tokenised portal link).
- [ ] Check the first confirmed bill number continues from your last Odoo number.
- [ ] Wrong `X-Tunnel-Secret` is refused; the Odoo login page is not reachable through the tunnel.
- [ ] Vercel Cron shows a successful `/internal/cleanup` run the next day.

## Alternative: Docker on a PC or VPS
```bash
cp apps/api/.env.example apps/api/.env      # fill values; APP_ENV=production needs a 32+ char JWT_SECRET
docker compose up -d --build                # PostgreSQL + API on :8000
docker compose exec api python -m app.cli create-user owner --role owner
```
The image runs as a non-root user, applies migrations on start (`alembic upgrade head`) and has a health check. Put HTTPS in front (Caddy, nginx, Cloudflare Tunnel); set `ALLOWED_HOSTS` to your hostname. The compose file sets `APP_ENV=development` so it works over plain HTTP locally; change it for a real server. The Docker image is built in CI and checked to answer `/healthz`; it has not been tried against your Odoo.

## Rollback
Vercel: Deployments -> promote the previous deployment. Database migrations are forward-only by convention (keep them backward-compatible for one release); if a migration must be undone, `alembic downgrade -1` on a **copy** first.
