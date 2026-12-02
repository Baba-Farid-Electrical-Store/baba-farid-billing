# Architecture decision records

Short notes on why things are the way they are. Add a new numbered file when you make a decision that would surprise a future maintainer; don't edit old ones, supersede them.

| # | Decision |
|---|---|
| [0001](0001-serverless-api-on-vercel-and-neon.md) | Run the API serverless on Vercel with Neon PostgreSQL |
| [0002](0002-odoo-behind-tailscale-funnel-and-caddy-gate.md) | Reach Odoo on the shop PC through Tailscale Funnel and a Caddy gate |
| [0003](0003-gst-inclusive-prices.md) | Prices are GST-inclusive at the API boundary |
| [0004](0004-state-in-the-database.md) | Throttling, sessions and idempotency live in the database, not memory |
| [0005](0005-alembic-idempotent-baseline.md) | Alembic migrations with an idempotent baseline |
