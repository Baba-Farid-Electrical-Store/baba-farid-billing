# 0005: Alembic migrations with an idempotent baseline

**Status:** accepted

## Context
The first versions created tables with `Base.metadata.create_all`, which can't evolve a schema. A database created that way already exists on Neon.

## Decision
Use Alembic (async env, URL taken from `DATABASE_URL`). Migration `0001` creates each table **only if it is missing**, so `alembic upgrade head` works on both a fresh database and one created by `create_all`, and then records the version. `python -m app.cli init-db` runs the same upgrade. `tests/test_migrations.py` asserts that migrating a fresh database yields exactly the schema the models describe, and that a legacy database is adopted.

## Consequences
- Future schema changes are normal Alembic revisions (autogenerate, review, commit).
- Migrations are run by an operator before deploying code that needs them; the serverless runtime never alters the schema.
- `create_all` still runs at startup in long-lived mode for convenience; it is a no-op on a migrated database.
- Keep migrations backward-compatible for one release so a rollback of the code doesn't need a schema rollback.
