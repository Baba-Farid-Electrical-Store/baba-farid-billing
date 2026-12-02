# Baba Farid Billing

[![CI](https://github.com/baba-farid-electrical-store/baba-farid-billing/actions/workflows/ci.yml/badge.svg)](https://github.com/baba-farid-electrical-store/baba-farid-billing/actions/workflows/ci.yml)
[![CodeQL](https://github.com/baba-farid-electrical-store/baba-farid-billing/actions/workflows/codeql.yml/badge.svg)](https://github.com/baba-farid-electrical-store/baba-farid-billing/actions/workflows/codeql.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

GST billing for **Odoo 19 Community**, built for Baba Farid Electrical Store: scan or type an item code, price it, pick a customer (GSTIN auto-fill), and create the invoice in Odoo from a phone.

| App | Path | Stack |
|---|---|---|
| API | [`apps/api`](apps/api) | FastAPI, SQLAlchemy, Alembic; serverless on Vercel + Neon PostgreSQL |
| Web | [`apps/web`](apps/web) | React 18, Vite, TypeScript (mobile-first PWA) |
| Android | [`apps/mobile`](apps/mobile) | Expo / React Native, TypeScript |
| Gate config | [`deploy/caddy`](deploy/caddy) | Caddy allow-list in front of Odoo on the shop PC |

```
Phone / web --HTTPS--> Vercel (API) --HTTPS + secret--> Tailscale Funnel --> Caddy gate --> Odoo (shop PC)
                          \--> Neon PostgreSQL (users, sessions, audit)
```
Details: [docs/architecture.md](docs/architecture.md).

## Quick start (development)
```bash
git clone https://github.com/Baba-Farid-Electrical-Store/baba-farid-billing.git && cd baba-farid-billing
make setup                                 # API venv + web + mobile dependencies
cp apps/api/.env.example apps/api/.env     # set ODOO_URL, ODOO_API_KEY, HAVELLS_*; APP_ENV=development

make dev-api                               # terminal 1: applies migrations, serves http://localhost:8000/docs
cd apps/api && .venv/bin/python -m app.cli create-user owner --role owner   # terminal 2: first user
make dev-web                               # terminal 2 or 3: http://localhost:5173
```
Windows PowerShell commands, Docker, and the Android app: [docs/local-development.md](docs/local-development.md).

## Checks
```bash
make check     # Ruff, pytest (123 tests, 90% coverage gate), ESLint, tsc, Vitest, web build, OpenAPI snapshot
```
CI runs the same on every pull request, plus a Docker image build and CodeQL.

## Documentation
| | |
|---|---|
| [Architecture](docs/architecture.md) | components, request flow, invoice creation, data model |
| [Deployment](docs/deployment.md) | Vercel + Neon + Tailscale + Caddy step by step, first-deployment checklist, Docker alternative |
| [Operations](docs/operations.md) | health checks, troubleshooting table, users, backups, rotating secrets |
| [Security](docs/security.md) | layers, trust boundaries, known limitations |
| [API reference](docs/api-reference.md) | conventions, endpoints, error codes ([OpenAPI](docs/openapi.json)) |
| [Testing](docs/testing.md) · [Releasing](docs/releasing.md) · [GitHub setup](docs/github-setup.md) · [ADRs](docs/adr/README.md) | |

## Status and honest caveats
The automated tests use fakes and mocked HTTP; they do **not** exercise a live Odoo, Vercel, Neon, Tailscale, Caddy, the Havells portal, or the mobile app on a device. Follow the [first-deployment checklist](docs/deployment.md#first-deployment-checklist) before going live. Vercel Hobby is non-commercial; a shop needs the Pro plan.

## Contributing, security, license
[CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) · [CHANGELOG.md](CHANGELOG.md) · [MIT License](LICENSE)
