import asyncio

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Database
from app.main import create_app
from app.models import User
from app.security import hash_password
from app.gst import GstClient
from tests.fakes import FakeHavells, FakeOdoo

PASSWORD = "correct-horse-battery"


def make_user(settings, username, role="staff", password=PASSWORD):
    async def go():
        db = Database(settings.database_url)
        await db.create_all()
        async with db.sessionmaker() as s:
            s.add(User(username=username, role=role, password_hash=hash_password(password)))
            await s.commit()
        await db.dispose()

    asyncio.run(go())


@pytest.fixture
def settings(tmp_path):
    return Settings(
        _env_file=None, app_env="test", database_url=f"sqlite+aiosqlite:///{tmp_path / 't.db'}",
        jwt_secret="x" * 40, odoo_api_key="k", havells_user="u", havells_pass="p",
        login_max_failures=3)


@pytest.fixture
def client(settings):
    make_user(settings, "boss", "owner")
    make_user(settings, "staffer", "staff")
    app = create_app(settings)
    with TestClient(app) as c:
        c.odoo = app.state.odoo = FakeOdoo()
        c.havells = app.state.havells = FakeHavells()
        c.gst = app.state.gst = GstClient("", "")
        yield c


def login(client, username="staffer", password=PASSWORD):
    r = client.post("/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def staff(client):
    return {"Authorization": f"Bearer {login(client)['access_token']}"}


@pytest.fixture
def owner(client):
    return {"Authorization": f"Bearer {login(client, 'boss')['access_token']}"}
