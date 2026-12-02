# 0002: Odoo behind Tailscale Funnel and a Caddy gate

**Status:** accepted

## Context
Odoo runs on a PC in the shop with no public IP and no inbound ports. Vercel must call its JSON-2 API and fetch invoice PDFs, but Odoo's login page, `/web` and database manager must never be exposed to the internet.

## Decision
Publish port 8080 of the PC with Tailscale Funnel (free `*.ts.net` HTTPS address, outbound-only connection). Caddy listens on `127.0.0.1:8080` and forwards to Odoo only when the request carries the shared `X-Tunnel-Secret` header **and** targets `/json/2/*` or `/my/invoices/*`; everything else gets a bare `403`.

## Alternatives considered
- Cloudflare Tunnel + Access: stronger edge filtering but needs a domain.
- Port forwarding / public IP: exposes the router; rejected.
- Moving Odoo to a cloud VM: cost and migration effort; possible later without API changes (only `ODOO_URL` changes).

## Consequences
- Junk traffic to the public address still reaches the PC (it only answers 403). Keep `TUNNEL_SECRET` long.
- The client treats a plain-text `403`/redirect as "gate rejected the secret" and 502/503/504/530 as "tunnel down", so operators get distinct errors (`odoo_auth` vs `odoo_unavailable`).
- `TUNNEL_SECRET` must match in the Caddyfile and Vercel; rotation is a two-place change ([operations.md](../operations.md#rotating-secrets)).
