# API reference

The complete, machine-readable contract is [openapi.json](openapi.json) (kept in sync by a test). When running locally, interactive docs are at `/docs`. This page explains the conventions.

## Conventions
- **Base URL:** your Vercel domain (production) or `http://localhost:8000`.
- **Auth:** `Authorization: Bearer <access_token>` on everything except `/auth/login`, `/auth/refresh`, `/auth/logout`, `/healthz`, `/readyz`.
- **Money:** every price in requests and responses is **GST-inclusive**, in rupees ([ADR 0003](adr/0003-gst-inclusive-prices.md)).
- **Errors:** always `{"error": {"code": "<stable_code>", "message": "<human text>"}}`. Validation failures add `details: [{field, message}]`. Match on `code`, never on `message`.
- **Tracing:** send `X-Request-ID` (or let the server make one); it is echoed on every response and appears in logs.
- **Limits:** request bodies over 1 MB are rejected (`413`). Responses are `Cache-Control: no-store`.

## Endpoints
| Method | Path | Who | Purpose |
|---|---|---|---|
| POST | `/auth/login` | public | `{username, password}` -> `{access_token, refresh_token, expires_in, user}` |
| POST | `/auth/refresh` | public | Exchange a refresh token for a new pair (the old one is invalidated) |
| POST | `/auth/logout` | public | Revoke a refresh token (`204`) |
| GET | `/auth/me` | user | Current user |
| POST | `/auth/change-password` | user | Returns new tokens; other devices are signed out |
| GET / POST / PATCH | `/users`, `/users/{id}` | owner | List, create, update role / active flag / password |
| GET | `/products/suggest?q=` | user | Havells item-code autocomplete |
| GET | `/products/hsn?q=` | user | HSN suggestions: codes used in Odoo first, then common electrical-store codes |
| GET | `/products/{item_code}` | user | `status: ready` or `needs_input` (+ `needs_input: [price, hsn, gst]`), `gst_hint`, image |
| POST | `/products` | user | Save a new product to Odoo (`code, name, price, hsn, gst`) |
| PATCH | `/products/{odoo_id}` | user | Fill in missing `price`, `hsn`, `gst` |
| GET | `/customers?q=` | user | Search by name or phone |
| POST | `/customers` | user | Create (`name`, `phone`, `gstin`, address, `state`, `country`, default `IN`) |
| GET | `/customers/gst/{gstin}` | user | Validate GSTIN, derive state; fills name/address if a GST provider is configured |
| GET | `/customers/countries`, `/customers/states?country=IN` | user | Lists from Odoo |
| POST | `/invoices` | user | Create a draft (or confirmed with `confirm: true`). Send `Idempotency-Key` |
| GET | `/invoices?q=&limit=&offset=` | user | Newest first |
| GET | `/invoices/{id}` | user | Detail with lines |
| POST | `/invoices/{id}/confirm` | user | Post a draft; Odoo assigns the bill number |
| GET | `/invoices/{id}/pdf` | user | PDF of a posted invoice |
| DELETE | `/invoices/{id}` | owner | Delete a **draft** (`204`); posted bills can't be deleted |
| GET | `/healthz` | public | Liveness |
| GET | `/readyz` | public | Database + Odoo check (`200` or `503`) |

### Creating an invoice
```http
POST /invoices
Authorization: Bearer ...
Idempotency-Key: 7b1f0c2e-...   # new unique value per bill; reuse it only to retry the SAME bill

{"partner_id": 10, "confirm": false,
 "lines": [{"product_id": 1, "quantity": 2, "price_unit": 120, "serial_numbers": ["S1", "S2"]}],
 "invoice_date": "2026-12-02", "ref": "optional", "note": "optional"}
```
`201` with the invoice, or `200` + `Idempotent-Replay: true` when the key was already used with the same body. If `confirm: true` and posting fails, the draft is kept and `warnings` explains.

## Error codes
| Status | Code | Meaning |
|---|---|---|
| 400 | `wrong_password` | Current password incorrect |
| 400 | `cannot_lock_self_out` | An owner tried to deactivate/demote themselves |
| 401 | `not_authenticated`, `invalid_token`, `token_expired` | Missing / bad / expired access token (refresh, then retry) |
| 401 | `invalid_credentials` | Wrong username or password |
| 401 | `invalid_refresh_token`, `refresh_token_expired` | Sign in again |
| 401 | `refresh_token_reused` | A rotated token was replayed; **all sessions were ended** |
| 403 | `forbidden` | Owner access required |
| 404 | `invoice_not_found`, `user_not_found`, `product_not_found`, `not_found` | Missing resource |
| 409 | `username_taken`, `customer_exists`, `product_exists` | Duplicate |
| 409 | `not_draft`, `not_posted` | Wrong invoice state for the action |
| 409 | `request_in_progress` | Same `Idempotency-Key` still running/interrupted: check recent invoices |
| 422 | `validation_error` | Body/query invalid (see `details`) |
| 422 | `invalid_code`, `invalid_gst`, `invalid_gstin`, `gst_required`, `gst_missing`, `unknown_state`, `product_not_found` | Business-rule rejection (message explains) |
| 422 | `idempotency_key_reused` | Key used earlier for a different invoice |
| 413 | `payload_too_large` | Body over 1 MB |
| 429 | `too_many_attempts` | Login lockout; honour `Retry-After` |
| 502 | `odoo_auth` | The API's key or tunnel secret was rejected: administrator action needed |
| 502 | `odoo_error` | Odoo refused the operation (message from Odoo) |
| 503 | `odoo_unavailable` | Odoo / tunnel unreachable |
| 503 | `havells_unavailable` | Havells lookup down: type the full item code |
| 500 | `internal_error` | Unexpected; quote the `X-Request-ID` |
