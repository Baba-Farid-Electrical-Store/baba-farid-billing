# Local development

## Prerequisites
Python 3.12, Node 22, Git. Optional: Docker, GNU Make (on Windows use WSL/Git Bash, or run the commands below directly).

## 1. API
```bash
cd apps/api
python -m venv .venv
source .venv/bin/activate            # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cp .env.example .env                 # Windows: copy .env.example .env
```
Edit `.env` for development:
```ini
APP_ENV=development
DATABASE_URL=sqlite+aiosqlite:///./data/app.db     # default if unset
ODOO_URL=http://localhost:8069                      # your Odoo, or the tunnel address
ODOO_API_KEY=...
HAVELLS_USER=...
HAVELLS_PASS=...
```
Leave `TUNNEL_SECRET`, `CRON_SECRET` empty locally. In development `JWT_SECRET` is generated per run (tokens die on restart); set it if that bothers you.

```bash
python -m app.cli init-db                           # applies migrations
python -m app.cli create-user owner --role owner    # prompts for a password (min 10 chars)
uvicorn app.main:app_factory --factory --reload --port 8000
```
Open http://localhost:8000/docs (disabled when `APP_ENV=production` unless `DOCS_IN_PRODUCTION=true`).

### With Docker instead
```bash
cp apps/api/.env.example apps/api/.env      # fill ODOO_* and HAVELLS_*
docker compose up --build                   # PostgreSQL + API on :8000
docker compose exec api python -m app.cli create-user owner --role owner
```
The compose file overrides `DATABASE_URL` and `APP_ENV`, so the rest of `.env` is used as-is.

## 2. Web app
```bash
cd apps/web
npm ci
npm run dev        # http://localhost:5173 ; /api is proxied to http://localhost:8000
```
For the phone camera and "Add to Home Screen", the page needs **HTTPS**; use a tunnel (Tailscale or Cloudflare) in front of the dev server.

## 3. Android app
```bash
cd apps/mobile
npm ci
npx expo start     # scan the QR code with Expo Go
```
Enter the API address on the sign-in screen (must be HTTPS; release builds block cleartext). Expo upgrades are SDK-wide: use `npx expo install --fix` instead of bumping packages by hand.

## Working without a live Odoo
The API needs an Odoo to talk to for products, customers and invoices. There is no bundled mock server. For UI-only work, point `ODOO_URL` at a throw-away Odoo 19 Community instance. Automated tests never need Odoo: they use fakes (`apps/api/tests/fakes.py`) and `httpx.MockTransport`.

## Everyday commands
```bash
make check        # everything CI runs
make test         # API (coverage gate) + web tests
make openapi      # regenerate docs/openapi.json after API changes
make secrets      # print fresh JWT_SECRET / TUNNEL_SECRET / CRON_SECRET values
```

## Adding a database migration
```bash
cd apps/api
alembic revision --autogenerate -m "add invoice_note table"
```
Review the generated file (autogenerate misses some changes), keep it safe on a database with data, then `pytest tests/test_migrations.py`.
