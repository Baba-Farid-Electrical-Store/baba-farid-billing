# 0001: Serverless API on Vercel with Neon PostgreSQL

**Status:** accepted

## Context
A single-shop deployment with a handful of users and bursty traffic. The owner doesn't want to run or patch a server; the only machine on site is the PC that runs Odoo, and it is often off.

## Decision
Host the FastAPI app on Vercel (Python serverless function, region `bom1`) and keep API state (users, sessions, audit) in Neon PostgreSQL (Mumbai). Sign-in works even when the shop PC is off.

## Consequences
- No server to maintain, HTTPS and deploys are handled; cold starts add 1 to 2 s on the first request after idle.
- Each invocation may run on a new event loop, so HTTP clients are rebuilt when the loop changes and the DB uses `NullPool` with Neon's `-pooler` host.
- No background tasks: cleanup runs via Vercel Cron.
- Anything in memory (caches, Havells session) is per instance and disposable.
- Vercel Hobby is non-commercial only; budget for Pro.
- The same code runs as a long-lived process (Docker/PC) when `VERCEL` is not set.
