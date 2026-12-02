# Changelog

All notable changes are listed here. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.0] - 2026-12-02

First production-ready release of the monorepo.

### Added
- **API** (`apps/api`): FastAPI service for GST billing on Odoo 19 Community. JWT login with rotating refresh tokens, database-backed login throttling, idempotent invoice creation, Havells item lookup, GSTIN validation with optional provider auto-fill, audit log, Vercel Cron cleanup.
- **Web** (`apps/web`): React + Vite mobile-first PWA.
- **Mobile** (`apps/mobile`): Expo / React Native Android app.
- Alembic migrations (`apps/api/migrations`); the baseline is idempotent so databases created by earlier versions are adopted without changes.
- Dockerfile and `docker-compose.yml` for running the API on a PC or VPS with PostgreSQL.
- Test suites: API (123 tests, 90% coverage gate), web API layer (Vitest), OpenAPI contract check.
- CI (lint, type-check, tests, build, Docker build), CodeQL, Dependabot, release workflow.
- Documentation in `docs/`: architecture, local development, deployment, operations runbook, security, testing, releasing, ADRs.
- `scripts/gen_secrets.py`, `scripts/export_openapi.py`, `Makefile`.

### Changed
- `python -m app.cli init-db` now applies Alembic migrations instead of calling `create_all`.
- Caddy gate config moved to `deploy/caddy/Caddyfile`.

[Unreleased]: https://github.com/baba-farid-electrical-store/baba-farid-billing/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/baba-farid-electrical-store/baba-farid-billing/releases/tag/v1.0.0
