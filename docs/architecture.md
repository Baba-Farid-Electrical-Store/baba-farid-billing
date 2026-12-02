# Architecture

## Overview
Baba Farid Billing creates GST invoices in **Odoo 19 Community** from a phone. Odoo stays the system of record for products, customers and invoices; this repo adds a thin API and two clients so counter staff don't have to use Odoo's interface.

```mermaid
flowchart LR
    subgraph Clients
      M[Android app<br/>Expo / React Native]
      W[Web app<br/>React + Vite PWA]
    end
    subgraph Vercel
      A[FastAPI API<br/>apps/api]
    end
    N[(Neon PostgreSQL<br/>users, sessions,<br/>audit, idempotency)]
    H[Havells dealer portal]
    G[GST lookup provider<br/>optional]
    subgraph Shop PC
      T[Tailscale Funnel] --> C[Caddy gate :8080] --> O[Odoo 19 :8069]
    end
    M -->|HTTPS + JWT| A
    W -->|HTTPS + JWT| A
    A --> N
    A -->|HTTPS + X-Tunnel-Secret| T
    A --> H
    A --> G
```

| Component | Path | Responsibility |
|---|---|---|
| API | `apps/api` | Auth, validation, GST/price rules, orchestration of Odoo / Havells / GST calls, audit log |
| Web app | `apps/web` | Mobile-first PWA: sign in, new bill, bills list/detail |
| Android app | `apps/mobile` | Same flows, native camera scanner, Keystore token storage, PDF share sheet |
| Gate | `deploy/caddy/Caddyfile` | Only lets requests with the shared secret reach two Odoo paths |
| Database | Neon (or any PostgreSQL) | Users, refresh tokens, login failures, idempotency keys, audit log. **Not** business data |

Business data (products, customers, invoices) lives only in Odoo. If the shop PC is off, sign-in still works but every Odoo-backed action returns `503 odoo_unavailable`.

## Request lifecycle
1. Middleware assigns/propagates `X-Request-ID`, enforces the body-size cap, adds security headers, logs one structured line.
2. `current_user` verifies the HS256 access token (15 min) and loads the user; disabled users are rejected on the next request.
3. The router validates input with Pydantic (`schemas.py`), calls the clients, and returns JSON. Every error is `{"error": {"code", "message"}}` (see [api-reference.md](api-reference.md)).

## Creating an invoice (the critical path)
1. The app generates a unique `Idempotency-Key` per bill and `POST /invoices`.
2. The API inserts `(user_id, key, request_hash)` as `pending`. A unique constraint makes a concurrent duplicate fail fast.
   - same key, same body, `done` -> the stored response is replayed (`200`, `Idempotent-Replay: true`);
   - same key, different body -> `422 idempotency_key_reused`;
   - same key, still `pending` -> `409 request_in_progress`.
3. For each priced line the API loads the Odoo product, requires a GST rate, and converts the GST-inclusive price to Odoo's before-tax price ([ADR 0003](adr/0003-gst-inclusive-prices.md)).
4. A **draft** `account.move` is created. With `confirm: true` it is then posted; if posting fails the draft is kept and a warning is returned, so a sale is never lost.
5. The key is marked `done` with the response. If anything fails before the draft exists, the key row is removed so the client can retry.

Posted invoices cannot be deleted through the API (their numbers are legal records); drafts can, by an owner.

## Product lookup
`GET /products/{item_code}`: Odoo is asked first (prefers a record that has both HSN and tax when duplicates exist). Havells supplies name and image only (its price is ignored on purpose). `status: ready` means HSN and GST are known; `needs_input` lists what the user must supply (`price`, `hsn`, `gst`). A GST rate hint is derived from Havells' tax/total and snapped to an allowed slab.

## Authentication and sessions
Argon2 password hashes; 15-minute access JWTs; 30-day **rotating** refresh tokens stored only as SHA-256 hashes. Re-using a rotated refresh token revokes every session of that user. Failed logins are counted in the database (per IP+username and per IP) so lockout works across serverless instances. Details: [security.md](security.md).

## Runtime modes
| | Serverless (Vercel) | Long-running (Docker / PC) |
|---|---|---|
| Detected by | `VERCEL` env var | otherwise |
| DB pool | `NullPool` (Neon's `-pooler` host pools) | SQLAlchemy pool |
| HTTP clients | rebuilt when the event loop changes | built once at startup |
| Cleanup | Vercel Cron -> `/internal/cleanup` (daily) | background task every 6 h |
| Schema | `alembic upgrade head` run by an operator | `alembic upgrade head` in the container start command |

## Data model (API database)
`users`, `refresh_tokens`, `idempotency_keys`, `login_failures`, `audit_log`. Migrations live in `apps/api/migrations`; the baseline is idempotent so databases created by an older `create_all` are adopted without changes ([ADR 0005](adr/0005-alembic-idempotent-baseline.md)).

## Why these choices
See [docs/adr](adr/README.md).
