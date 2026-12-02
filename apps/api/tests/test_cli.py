"""Admin CLI: init-db (Alembic), create-user, reset-password, list-users."""
import asyncio

import pytest
from sqlalchemy import select

from app import cli
from app.config import get_settings
from app.db import Database
from app.models import User
from app.security import verify_password


@pytest.fixture
def cli_env(tmp_path, monkeypatch):
    url = f"sqlite+aiosqlite:///{tmp_path / 'cli.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    yield url
    get_settings.cache_clear()


def run_cli(monkeypatch, *argv):
    monkeypatch.setattr("sys.argv", ["app.cli", *argv])
    cli.main()


def fetch_users(url):
    async def go():
        db = Database(url)
        async with db.sessionmaker() as s:
            rows = (await s.execute(select(User))).scalars().all()
        await db.dispose()
        return rows

    return asyncio.run(go())


def test_init_create_list_and_reset(cli_env, monkeypatch, capsys):
    run_cli(monkeypatch, "init-db")
    run_cli(monkeypatch, "init-db")  # safe to repeat
    pw = iter(["first-password-1", "first-password-1", "second-password-2", "second-password-2"])
    monkeypatch.setattr("getpass.getpass", lambda _="": next(pw))

    run_cli(monkeypatch, "create-user", "Owner1", "--role", "owner")
    users = fetch_users(cli_env)
    assert [(u.username, u.role) for u in users] == [("owner1", "owner")]
    assert verify_password(users[0].password_hash, "first-password-1")

    run_cli(monkeypatch, "list-users")
    assert "owner1" in capsys.readouterr().out

    run_cli(monkeypatch, "reset-password", "owner1")
    assert verify_password(fetch_users(cli_env)[0].password_hash, "second-password-2")


def test_duplicate_and_missing_user_and_bad_password(cli_env, monkeypatch):
    run_cli(monkeypatch, "init-db")
    monkeypatch.setattr("getpass.getpass", lambda _="": "long-enough-pass")
    run_cli(monkeypatch, "create-user", "dup")
    with pytest.raises(SystemExit, match="already exists"):
        run_cli(monkeypatch, "create-user", "dup")
    with pytest.raises(SystemExit, match="No such user"):
        run_cli(monkeypatch, "reset-password", "ghost")

    answers = iter(["short", "short"])
    monkeypatch.setattr("getpass.getpass", lambda _="": next(answers))
    with pytest.raises(SystemExit, match="at least 10"):
        run_cli(monkeypatch, "create-user", "tiny")

    answers = iter(["long-enough-pass", "different-pass-1"])
    with pytest.raises(SystemExit, match="do not match"):
        run_cli(monkeypatch, "create-user", "mismatch")
