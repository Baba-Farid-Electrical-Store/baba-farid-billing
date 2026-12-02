# Operations runbook

## Health at a glance
`GET https://<api>/readyz`
```json
{"status": "ok", "checks": {"database": "ok", "odoo": "ok", "havells": {"configured": true, "logged_in": true, "login_paused_seconds": 0}}}
```
`503 degraded` means the database or Odoo check failed (the failing check says `error: <ExceptionName>`). Havells is informational only: the app still works without it (staff type price/HSN/GST by hand). `/healthz` is a cheap liveness probe that touches nothing. Point an uptime monitor (UptimeRobot, Better Stack, etc.) at `/readyz`.

## Daily use
Switch on the shop PC. Odoo and the tunnel start by themselves. If the PC is off the apps show "Odoo is not reachable"; nothing is lost.

## Troubleshooting
| Symptom | Likely cause | Fix |
|---|---|---|
| App: "Odoo is not reachable" (`503 odoo_unavailable`) | PC off, Odoo service stopped, Tailscale or Caddy stopped | Start the PC; check `tailscale funnel status`, the `OdooGate` scheduled task, and the Odoo service |
| `502 odoo_auth`: "tunnel gate rejected the API's secret" | `TUNNEL_SECRET` differs between Vercel and the Caddyfile | Make them identical (restart Caddy after editing; redeploy Vercel after changing env) |
| `502 odoo_auth`: "rejected the API key" | API key revoked/expired or the API user lost access | Create a new key for the `api-billing` user; update `ODOO_API_KEY`; redeploy |
| `502 odoo_error` with Odoo's message | Odoo rejected the data (e.g. missing tax, unknown field) | Read the message; e.g. "No sale tax with total GST 28%": create that tax in Odoo or fix `ALLOWED_GST_RATES` |
| Login says "Too many failed attempts" (`429`) | Lockout (5 failures / 15 min) | Wait for `Retry-After`, or delete rows from `login_failures` for that key |
| All requests `401 token_expired` right after deploy | `JWT_SECRET` changed | Expected: everyone signs in again |
| `/readyz` database `error` | Wrong `DATABASE_URL`, Neon project suspended/over quota | Check Neon console; use the **pooled** (`-pooler`) string |
| Havells lookups fail, `login_paused_seconds` > 0 | Wrong Havells credentials; client backs off to avoid lockout | Fix `HAVELLS_USER/PASS`, redeploy |
| `409 request_in_progress` on a bill | A previous attempt died mid-request | Check recent invoices in Odoo before retrying; the key expires after 15 min |
| PDF download fails | Portal-link PDF not available for that invoice | Print from Odoo; report the HTTP status shown |
| Startup error "JWT_SECRET must be at least 32 characters" etc. | Weak/missing production secret | Fix the variable named in the message |

Logs: Vercel -> Project -> Logs (structured JSON, one line per request with `X-Request-ID`; search by that ID). Docker: `docker compose logs -f api`.

## Users
```bash
# From a machine that can reach the database (DATABASE_URL set):
cd apps/api
python -m app.cli list-users
python -m app.cli create-user ramesh --role staff
python -m app.cli reset-password ramesh
```
Owners can also manage users from the API (`/users`). Disable a user (`PATCH /users/{id}` `{"is_active": false}`) when someone leaves: it revokes their sessions.

## Database
- **Migrations:** `cd apps/api && alembic upgrade head` (or `python -m app.cli init-db`). Run it **before** deploying code that needs the new schema; migrations must stay backward-compatible for one release so the old code keeps working during the switch.
- **Existing database created by an older version?** Just run `alembic upgrade head`; the baseline migration adopts it.
- **Backups:** the API database holds only users, sessions and the audit log, so losing it is an inconvenience (recreate users), not a data loss. Neon keeps point-in-time history (window depends on plan). **The data that matters is in Odoo**: see below.
- **Cleanup:** automatic (Vercel Cron `/internal/cleanup` daily at 21:30 UTC = 03:00 IST; in Docker a 6-hour background task). It removes old refresh tokens, idempotency rows and login failures. Audit log rows are kept.

## Odoo backups (do this)
Odoo's PostgreSQL database holds every invoice. Schedule a nightly backup on the shop PC (Odoo database manager export, or `pg_dump`), copy it off the PC (cloud drive / external disk), and **test a restore** at least once. This repo cannot do it for you.

## Rotating secrets
| Secret | Where to change | Effect |
|---|---|---|
| `JWT_SECRET` | Vercel env -> redeploy | Everyone signs in again |
| `TUNNEL_SECRET` | **Both** `C:\caddy\Caddyfile` (then `caddy reload` or restart the task) **and** Vercel env -> redeploy | Brief Odoo outage if the two are out of step; do them back-to-back |
| `ODOO_API_KEY` | Odoo (new key for `api-billing`, then delete the old) -> Vercel env -> redeploy | None if done in this order |
| `CRON_SECRET` | Vercel env -> redeploy | None |
| `HAVELLS_PASS`, `GST_API_KEY` | Vercel env -> redeploy | None |
| A user's password | `python -m app.cli reset-password NAME` | Disable/re-enable the user to force sign-out |

Rotate everything relevant if a phone/laptop is lost or a secret appeared anywhere public.

## Routine checklist
- Weekly: glance at `/readyz`; Dependabot PRs reviewed and merged.
- Monthly: restore-test an Odoo backup; review `audit_log` for odd `login_failed` bursts and `refresh_token_reuse` events (`SELECT * FROM audit_log WHERE action IN ('login_failed','refresh_token_reuse') ORDER BY id DESC LIMIT 50;`).
- After the first confirmed invoice on a new deployment: check the bill number continues from the last Odoo number.
