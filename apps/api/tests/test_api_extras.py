"""Edge cases around users, health, request limits, headers and error shape."""
from tests.conftest import PASSWORD, login


def test_users_list_patch_role_password_and_404(client, owner, staff):
    users = client.get("/users", headers=owner).json()
    assert [u["username"] for u in users] == ["boss", "staffer"]
    assert client.get("/users", headers=staff).status_code == 403

    sid = next(u["id"] for u in users if u["username"] == "staffer")
    r = client.patch(f"/users/{sid}", json={"role": "owner", "password": "brand-new-password"}, headers=owner)
    assert r.status_code == 200 and r.json()["role"] == "owner"
    assert client.post("/auth/login", json={"username": "staffer", "password": PASSWORD}).status_code == 401
    assert client.post("/auth/login", json={"username": "staffer", "password": "brand-new-password"}).status_code == 200

    assert client.patch("/users/9999", json={"is_active": False}, headers=owner).status_code == 404
    me = client.get("/auth/me", headers=owner).json()["id"]
    assert client.patch(f"/users/{me}", json={"role": "staff"}, headers=owner).status_code == 400


def test_disabled_user_loses_access_immediately(client, owner):
    tokens = login(client)
    sid = client.get("/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}).json()["id"]
    client.patch(f"/users/{sid}", json={"is_active": False}, headers=owner)
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert r.status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401


def test_readyz_reports_degraded_when_odoo_is_down(client):
    async def down():
        raise RuntimeError("tunnel down")

    client.odoo.ping = down
    r = client.get("/readyz")
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "degraded" and body["checks"]["odoo"].startswith("error") and body["checks"]["database"] == "ok"


def test_body_size_limit(client):
    r = client.post("/auth/login", content=b"x" * 1_100_000, headers={"content-type": "application/json"})
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"


def test_security_headers_and_request_id(client):
    r = client.get("/healthz", headers={"X-Request-ID": "abc123"})
    assert r.headers["x-request-id"] == "abc123"
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "no-store"
    assert r.headers["referrer-policy"] == "no-referrer"


def test_errors_share_one_shape(client):
    assert set(client.get("/nope").json()["error"]) == {"code", "message"}
    r = client.post("/auth/login", json={"username": "a"})
    body = r.json()["error"]
    assert r.status_code == 422 and body["code"] == "validation_error" and body["details"][0]["field"]


def test_docs_are_available_outside_production(client):
    assert client.get("/docs").status_code == 200 and client.get("/openapi.json").status_code == 200
