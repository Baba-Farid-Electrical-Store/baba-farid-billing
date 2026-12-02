# Security

## What is protected, and how
| Layer | Blocks | Where |
|---|---|---|
| App login: Argon2 hashes, 15-min access JWT, rotating 30-day refresh tokens (stored as SHA-256), reuse detection | Anyone without an account; stolen/replayed refresh tokens | `security.py`, `routers/auth.py` |
| DB-backed failed-login throttle (per IP+username and per IP, default 5 / 15 min) | Password guessing, across all serverless instances | `throttle.py` |
| Uniform login failure + dummy hash verification | Username enumeration by message or timing | `routers/auth.py` |
| Roles: `owner` / `staff`; only owners manage users and delete drafts; owners can't lock themselves out | Privilege misuse | `deps.py`, `routers/users.py` |
| Caddy gate on the shop PC: `X-Tunnel-Secret` + path allow-list (`/json/2/*`, `/my/invoices/*`) | Public Odoo login, `/web`, database manager, scanners | `deploy/caddy/Caddyfile` |
| Dedicated low-privilege Odoo API user | A leaked key can't do admin things | Odoo setup |
| No inbound port on the router (Tailscale makes outbound connections) | Port scans / direct attacks on the PC | Tailscale Funnel |
| Production refuses to start with weak secrets, SQLite on Vercel, or a non-HTTPS Odoo URL | Misconfiguration | `config.py` |
| Security headers, `Cache-Control: no-store`, HSTS in production, request body cap, optional `TrustedHost` and CORS allow-list | Common web issues | `main.py` |
| Idempotency keys | Duplicate invoices from retries | `routers/invoices.py` |
| Audit log (logins and failures, refresh-token reuse, password and user changes, customer/product/invoice create, confirm and draft delete) | Lack of accountability | `audit.py` |
| API docs disabled in production by default | Easy reconnaissance | `config.py` |

## Trust boundaries
- **Phone / browser -> API:** untrusted. Everything is validated server-side.
- **API -> Odoo:** authenticated with the Odoo API key *and* the tunnel secret. The key never reaches clients.
- **API -> Havells / GST provider:** credentials live only in the API's environment.
- **Secrets** live only in Vercel environment variables (or the Docker host's `.env`) and the Caddyfile on the Odoo PC. Never in Git: `.gitignore` excludes `.env*`; only `.env.example` files are committed.

## Known limitations (read these)
- A flood of junk requests to the public tunnel address reaches the shop PC (Caddy answers 403). Acceptable for a shop; keep the tunnel secret long. A managed access layer (e.g. Cloudflare Access) would move that load off the PC.
- Access tokens are stateless JWTs, but the API re-reads the user on every request, so disabling an account takes effect on the very next call. Refresh tokens are revoked when a user is disabled or changes password.
- The web app keeps its session in `localStorage`, which any XSS could read. There is no user-generated HTML in the app and React escapes output, but treat any change that renders raw HTML as security-sensitive. The Android app uses the Keystore.
- `reset-password` via the CLI doesn't end existing sessions (the CLI says so); disable and re-enable the user, or use `PATCH /users/{id}` with a password, which does revoke sessions.
- Throttling is keyed on the client IP as seen by Vercel (`X-Forwarded-For`). On Docker behind your own proxy, set `TRUST_PROXY_HEADERS=true` only if the proxy overwrites that header.
- Vercel Hobby is for non-commercial use; a commercial shop needs a Pro plan.
- The API has not been penetration-tested. CodeQL runs on every PR and weekly; consider a review before storing more sensitive data.

## Secret handling
- Generate: `python scripts/gen_secrets.py`.
- Minimums enforced at startup in production: `JWT_SECRET` 32+, `TUNNEL_SECRET` 32+ (Vercel), `CRON_SECRET` 16+ (Vercel).
- Rotation steps: [operations.md](operations.md#rotating-secrets).
- Scanning: enable GitHub secret scanning + push protection ([github-setup.md](github-setup.md)); `gitleaks` is available through pre-commit.

## Reporting
See [SECURITY.md](../SECURITY.md).
