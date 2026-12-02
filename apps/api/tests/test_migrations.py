"""The Alembic migrations must produce exactly the schema the models describe, on fresh and legacy databases."""
import asyncio

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from app.db import Base, Database
from app.migrate import upgrade


def _diff(sync_url: str):
    from app import models  # noqa: F401

    eng = create_engine(sync_url)
    with eng.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    eng.dispose()
    return diff


def test_upgrade_matches_models_on_a_fresh_database(tmp_path):
    path = tmp_path / "fresh.db"
    upgrade(f"sqlite+aiosqlite:///{path}")
    assert _diff(f"sqlite:///{path}") == []
    tables = set(inspect(create_engine(f"sqlite:///{path}")).get_table_names())
    assert {"users", "refresh_tokens", "idempotency_keys", "login_failures", "audit_log", "alembic_version"} <= tables


def test_upgrade_adopts_a_database_created_by_create_all(tmp_path):
    path = tmp_path / "legacy.db"

    async def legacy():
        db = Database(f"sqlite+aiosqlite:///{path}")
        await db.create_all()
        await db.dispose()

    asyncio.run(legacy())
    upgrade(f"sqlite+aiosqlite:///{path}")  # must not fail with "table already exists"
    upgrade(f"sqlite+aiosqlite:///{path}")  # and is repeatable
    assert _diff(f"sqlite:///{path}") == []
