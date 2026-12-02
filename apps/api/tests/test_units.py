"""Pure-logic unit tests: GSTIN, GST provider client, price conversion, caches, throttle, HSN, security helpers."""
import asyncio
import time

import httpx
import jwt
import pytest

from app.clients.cache import TTLCache
from app.config import Settings
from app.db import normalize_url
from app.gst import GstClient, GstError, gstin_checksum_ok, normalize_gstin, parse_taxpayer, state_from_gstin
from app.hsn import common_hsn
from app.security import create_access_token, decode_access_token, hash_password, hash_token, new_refresh_token, verify_password
from app.utils import from_odoo_price, gst_from_havells, to_odoo_price


def run(coro):
    return asyncio.run(coro)


def settings(**kw):
    return Settings(_env_file=None, app_env="test", jwt_secret="x" * 40, **kw)


def make_gstin(body14: str) -> str:
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    total = 0
    for i, ch in enumerate(body14):
        v = alphabet.index(ch) * (1 if i % 2 == 0 else 2)
        total += v // 36 + v % 36
    return body14 + alphabet[(36 - total % 36) % 36]


VALID = make_gstin("03ABCDE1234F1Z")


# ---------------------------------------------------------------- GSTIN
def test_gstin_valid_and_state():
    assert normalize_gstin(f" {VALID.lower()[:5]} {VALID[5:]} ") == VALID
    assert gstin_checksum_ok(VALID)
    assert state_from_gstin(VALID) == ("Punjab", "PB")


@pytest.mark.parametrize("bad,msg", [
    ("123", "15 characters"),
    ("99ABCDE1234F1Z5", "state code"),
    (VALID[:14] + ("A" if VALID[14] != "A" else "B"), "check digit"),
])
def test_gstin_rejected(bad, msg):
    with pytest.raises(ValueError, match=msg):
        normalize_gstin(bad)


# ---------------------------------------------------------------- GST provider
TAXPAYER = {"taxpayerInfo": {"lgnm": " BABA  FARID ", "tradeNam": "Baba Farid Store", "sts": "Active",
                             "pradr": {"addr": {"bno": "12", "st": "Main Bazaar", "loc": "Ferozepur", "pncd": "152002"}}}}


def test_parse_taxpayer_shapes():
    p = parse_taxpayer(TAXPAYER)
    assert p["legal_name"] == "BABA FARID" and p["street"] == "12, Main Bazaar, Ferozepur" and p["zip"] == "152002"
    flat = parse_taxpayer({"data": {"legalName": "A", "pradr": {"adr": "Some address"}}})
    assert flat["street"] == "Some address" and flat["zip"] is None
    assert parse_taxpayer({"taxpayerInfo": {}}) is None and parse_taxpayer([]) is None and parse_taxpayer({"data": 5}) is None
    assert parse_taxpayer({"lgnm": "A", "pradr": {"addr": {"pncd": "12"}}})["zip"] is None


def gst_client(handler, **kw):
    return GstClient("https://gst.test/{gstin}?k={key}", "KEY", transport=httpx.MockTransport(handler), **kw)


def test_gst_lookup_success_and_cache():
    calls = []

    def handler(req):
        calls.append(str(req.url))
        return httpx.Response(200, json=TAXPAYER)

    c = gst_client(handler)
    assert run(c.lookup(VALID))["trade_name"] == "Baba Farid Store"
    run(c.lookup(VALID))
    assert calls == [f"https://gst.test/{VALID}?k=KEY"]  # second call from cache


def test_gst_key_in_header_and_unconfigured():
    seen = {}

    def handler(req):
        seen.update(req.headers)
        return httpx.Response(200, json=TAXPAYER)

    run(GstClient("https://gst.test/{gstin}", "KEY", "X-Key", transport=httpx.MockTransport(handler)).lookup(VALID))
    assert seen["x-key"] == "KEY"
    with pytest.raises(GstError, match="not_configured"):
        run(GstClient("", "").lookup(VALID))


def test_gst_not_found_is_cached_as_none():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(404, json={"error": "nope"})

    c = gst_client(handler)
    assert run(c.lookup(VALID)) is None and run(c.lookup(VALID)) is None and len(calls) == 1


@pytest.mark.parametrize("resp,msg", [
    (httpx.Response(401, json={}), "rejected"),
    (httpx.Response(429, json={}), "rate limit"),
    (httpx.Response(200, text="<html>"), "unreadable"),
    (httpx.Response(503, json={}), "down"),
])
def test_gst_provider_failures(resp, msg):
    with pytest.raises(GstError, match=msg):
        run(gst_client(lambda r: resp).lookup(VALID))


def test_gst_unreachable():
    def boom(req):
        raise httpx.ConnectError("x")

    with pytest.raises(GstError, match="unreachable"):
        run(gst_client(boom).lookup(VALID))


# ---------------------------------------------------------------- prices
def test_price_conversion_round_trip():
    s = settings()
    assert to_odoo_price(118.0, 18.0, s) == 100.0
    assert from_odoo_price(100.0, 18.0, s) == 118.0
    assert to_odoo_price(118.0, None, s) == 118.0 and to_odoo_price(118.0, 0, s) == 118.0
    assert from_odoo_price(None, 18.0, s) is None
    inclusive = settings(odoo_prices_tax_included=True)
    assert to_odoo_price(118.0, 18.0, inclusive) == 118.0 and from_odoo_price(118.0, 18.0, inclusive) == 118.0


def test_gst_hint_from_havells_snaps_to_allowed_slab():
    rates = {0.0, 5.0, 18.0, 40.0}
    assert gst_from_havells({"total_price": 30283.75, "tax": 5451.08}, rates) == 18.0
    assert gst_from_havells({"total_price": 100, "tax": 13}, rates) is None  # 13% is not a slab
    assert gst_from_havells({"total_price": 0, "tax": 5}, rates) is None
    assert gst_from_havells(None, rates) is None


# ---------------------------------------------------------------- misc helpers
def test_ttl_cache_expiry_and_eviction():
    c = TTLCache(ttl=0.01, maxsize=2)
    c.set("a", 1)
    assert c.get("a") == 1
    time.sleep(0.02)
    assert c.get("a") is None
    c2 = TTLCache(ttl=60, maxsize=2)
    for k in "abc":
        c2.set(k, k)
    assert c2.get("a") is None and c2.get("c") == "c"
    c2.clear()
    assert c2.get("c") is None


def test_common_hsn():
    assert common_hsn("8536")[0]["code"] == "8536"
    assert any(h["code"] == "8414" for h in common_hsn("fan"))
    assert common_hsn("zzzz") == []


def test_normalize_db_url():
    assert normalize_url("postgresql://u:p@h-pooler/db?sslmode=require&channel_binding=require") == \
        "postgresql+asyncpg://u:p@h-pooler/db?ssl=require"
    assert normalize_url("postgres://u@h/db") == "postgresql+asyncpg://u@h/db"
    assert normalize_url("sqlite+aiosqlite:///x.db") == "sqlite+aiosqlite:///x.db"


def test_password_and_tokens():
    h = hash_password("a-long-password")
    assert verify_password(h, "a-long-password") and not verify_password(h, "other") and not verify_password("junk", "x")
    assert len(hash_token(new_refresh_token())) == 64
    tok = create_access_token("s" * 40, 5, "owner", 5)
    assert decode_access_token("s" * 40, tok)["sub"] == "5"
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token("t" * 40, tok)
    refresh_like = jwt.encode({"sub": "1", "exp": time.time() + 60, "typ": "refresh"}, "s" * 40, algorithm="HS256")
    with pytest.raises(jwt.InvalidTokenError, match="wrong token type"):
        decode_access_token("s" * 40, refresh_like)


# ---------------------------------------------------------------- settings
def test_production_requires_strong_secrets():
    with pytest.raises(ValueError) as e:
        Settings(_env_file=None, app_env="production", serverless=True, jwt_secret="short", database_url="sqlite+aiosqlite:///x",
                 odoo_url="http://x")
    msg = str(e.value)
    for needle in ("JWT_SECRET", "ODOO_API_KEY", "PostgreSQL", "https://", "TUNNEL_SECRET", "CRON_SECRET"):
        assert needle in msg


def test_production_ok_and_helpers():
    s = Settings(_env_file=None, app_env="production", serverless=True, jwt_secret="j" * 40, odoo_api_key="k",
                 database_url="postgresql://u:p@h-pooler/db", odoo_url="https://odoo.example.ts.net",
                 tunnel_secret="t" * 40, cron_secret="c" * 20, cors_origins="https://a.example, https://b.example",
                 allowed_hosts="api.example", allowed_gst_rates="0, 5,18")
    assert s.is_production and not s.docs_enabled and s.trust_proxy_headers
    assert s.cors_list == ["https://a.example", "https://b.example"] and s.host_list == ["api.example"]
    assert s.gst_rates == {0.0, 5.0, 18.0}


def test_dev_gets_ephemeral_jwt_secret():
    s = Settings(_env_file=None, app_env="development", serverless=False)
    assert len(s.jwt_secret.get_secret_value()) >= 32 and s.docs_enabled
