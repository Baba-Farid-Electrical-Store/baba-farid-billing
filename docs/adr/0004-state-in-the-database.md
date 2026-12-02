# 0004: Throttling, sessions and idempotency live in the database

**Status:** accepted

## Context
Serverless instances share no memory and come and go. In-memory login counters, session lists or "seen keys" would reset constantly and could be bypassed by hitting different instances.

## Decision
Store failed logins (`login_failures`), refresh tokens (hashed, rotating, with reuse detection), idempotency keys (unique on `(user_id, key)`) and the audit log in PostgreSQL. A daily job prunes expired rows.

## Consequences
- Lockout, session revocation and duplicate-bill protection hold across instances and restarts.
- Every login and invoice creation costs a few small queries; fine at shop scale.
- Idempotency rows can get stuck `pending` if a phone dies mid-request; they expire after 15 minutes and the API tells the user to check recent invoices first (`409 request_in_progress`).
- Caches that are purely performance (tax rates, product lookups, geography) stay in memory, per instance.
