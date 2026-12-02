import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.clients.odoo import OdooAuthError, OdooClient, OdooUnavailable
from app.config import Settings
from app.db import normalize_url
from app.main import create_app
from app.utils import client_ip
from tests.conftest import PASSWORD, make_user
from tests.fakes import FakeHavells, FakeOdoo

PROD = dict(_env_file=None, app_env="production", serverless=True, jwt_secret="x" * 40, odoo_api_key="k",
            database_url="postgresql://u:p@ep-x-pooler.ap-south-1.aws.neon.tech/db?sslmode=require&channel_binding=require",
            odoo_url="https://odoo-api.example.com", tunnel_secret="s" * 40,
            cron_secret="c" * 24)


def test_neon_url_is_made_asyncpg_friendly():
    u = normalize_url("postgresql://u:p@host/db?sslmode=require&channel_binding=require")
    assert u == "postgresql+asyncpg://u:p@host/db?ssl=require"
    assert normalize_url("postgres://u:p@host/db") == "postgresql+asyncpg://u:p@host/db"
    assert normalize_url("sqlite+aiosqlite:///x.db") == "sqlite+aiosqlite:///x.db"


def test_production_on_vercel_refuses_unsafe_config():
    Settings(**PROD)
    for override, text in [
        ({"database_url": "sqlite+aiosqlite:///./a.db"}, "PostgreSQL"),
        ({"odoo_url": "http://x.example.com"}, "https"),
        ({"tunnel_secret": "short"}, "TUNNEL_SECRET"),
        ({"cron_secret": "short"}, "CRON_SECRET"),
    ]:
        with pytest.raises(ValueError, match=text):
            Settings(**{**PROD, **override})


@pytest.fixture
def sv(tmp_path):
    s = Settings(_env_file=None, app_env="test", serverless=True, database_url=f"sqlite+aiosqlite:///{tmp_path / 's.db'}",
                 jwt_secret="x" * 40, odoo_api_key="k", login_max_failures=3, cron_secret="c" * 24)
    make_user(s, "staffer")
    app = create_app(s)
    with TestClient(app) as c:
        assert c.get("/healthz").status_code == 200  # first request builds the per-loop state
        c.app_ = app
        yield c


def test_throttle_survives_new_instances(sv):
    """Each failed attempt lands on a 'fresh instance' (state rebuilt); the DB still remembers them."""
    for _ in range(3):
        sv.app_.state.loop = None
        assert sv.post("/auth/login", json={"username": "staffer", "password": "nope-nope-nope"}).status_code == 401
    sv.app_.state.loop = None
    r = sv.post("/auth/login", json={"username": "staffer", "password": PASSWORD})
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_cron_cleanup_needs_secret(sv):
    assert sv.get("/internal/cleanup").status_code == 404
    assert sv.get("/internal/cleanup", headers={"Authorization": "Bearer wrong"}).status_code == 404
    r = sv.get("/internal/cleanup", headers={"Authorization": "Bearer " + "c" * 24})
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_client_ip_ignores_forgeable_cloudflare_header_on_vercel(sv):
    def req(h):
        return Request({"type": "http", "headers": [(k.encode(), v.encode()) for k, v in h.items()], "client": ("9.9.9.9", 1)})
    s = Settings(_env_file=None, app_env="test", serverless=True, jwt_secret="x" * 40, odoo_api_key="k")
    assert client_ip(req({"cf-connecting-ip": "6.6.6.6", "x-forwarded-for": "1.2.3.4"}), s) == "1.2.3.4"


def _odoo(handler):
    return OdooClient("https://odoo-api.example.com", "db", "KEY", transport=httpx.MockTransport(handler),
                      extra_headers={"X-Tunnel-Secret": "sec"})


def test_odoo_sends_tunnel_secret_header():
    seen = {}

    def h(req):
        seen.update(req.headers)
        return httpx.Response(200, json=[])

    asyncio.run(_odoo(h).call("res.partner", "search_read"))
    assert seen["x-tunnel-secret"] == "sec" and seen["authorization"] == "bearer KEY"


def test_tunnel_down_and_access_denied_are_told_apart():
    with pytest.raises(OdooUnavailable):
        asyncio.run(_odoo(lambda r: httpx.Response(530, text="error 1033")).call("a", "b", _retries=1))
    with pytest.raises(OdooAuthError, match="gate"):
        asyncio.run(_odoo(lambda r: httpx.Response(403, text="Forbidden", headers={"content-type": "text/plain"})).call("a", "b"))
    with pytest.raises(OdooAuthError, match="gate"):
        asyncio.run(_odoo(lambda r: httpx.Response(302, headers={"location": "https://x.cloudflareaccess.com/"})).call("a", "b"))
    with pytest.raises(OdooAuthError, match="API key"):  # Odoo's own JSON 403 is a different problem
        asyncio.run(_odoo(lambda r: httpx.Response(403, json={"message": "no"})).call("a", "b"))
