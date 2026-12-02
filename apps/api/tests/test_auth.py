from tests.conftest import PASSWORD, login


def test_login_and_me(client):
    tokens = login(client)
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert r.status_code == 200 and r.json()["username"] == "staffer"


def test_requires_token(client):
    r = client.get("/customers?q=te")
    assert r.status_code == 401 and r.json()["error"]["code"] == "not_authenticated"
    r = client.get("/customers?q=te", headers={"Authorization": "Bearer garbage"})
    assert r.json()["error"]["code"] == "invalid_token"


def test_wrong_password_then_throttle(client):
    for _ in range(3):
        r = client.post("/auth/login", json={"username": "staffer", "password": "nope-nope-nope"})
        assert r.status_code == 401
    r = client.post("/auth/login", json={"username": "staffer", "password": PASSWORD})
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_unknown_user_same_error(client):
    r = client.post("/auth/login", json={"username": "ghost", "password": "whatever-123"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_credentials"


def test_refresh_rotation_and_reuse_detection(client):
    t1 = login(client)
    r = client.post("/auth/refresh", json={"refresh_token": t1["refresh_token"]})
    assert r.status_code == 200
    t2 = r.json()
    assert t2["refresh_token"] != t1["refresh_token"]
    # replaying the old token kills the whole session family
    r = client.post("/auth/refresh", json={"refresh_token": t1["refresh_token"]})
    assert r.status_code == 401 and r.json()["error"]["code"] == "refresh_token_reused"
    r = client.post("/auth/refresh", json={"refresh_token": t2["refresh_token"]})
    assert r.status_code == 401


def test_logout_revokes_refresh(client):
    t = login(client)
    assert client.post("/auth/logout", json={"refresh_token": t["refresh_token"]}).status_code == 204
    assert client.post("/auth/refresh", json={"refresh_token": t["refresh_token"]}).status_code == 401


def test_change_password(client, staff):
    r = client.post("/auth/change-password", headers=staff,
                    json={"old_password": "bad-bad-bad-bad", "new_password": "a-new-strong-pass"})
    assert r.status_code == 400
    r = client.post("/auth/change-password", headers=staff,
                    json={"old_password": PASSWORD, "new_password": "a-new-strong-pass"})
    assert r.status_code == 200
    assert client.post("/auth/login", json={"username": "staffer", "password": PASSWORD}).status_code == 401
    assert client.post("/auth/login", json={"username": "staffer", "password": "a-new-strong-pass"}).status_code == 200


def test_user_management_owner_only(client, staff, owner):
    body = {"username": "Ramesh", "password": "long-enough-pass", "role": "staff"}
    assert client.post("/users", json=body, headers=staff).status_code == 403
    r = client.post("/users", json=body, headers=owner)
    assert r.status_code == 201 and r.json()["username"] == "ramesh"
    assert client.post("/users", json=body, headers=owner).status_code == 409
    uid = r.json()["id"]
    assert client.patch(f"/users/{uid}", json={"is_active": False}, headers=owner).status_code == 200
    assert client.post("/auth/login", json={"username": "ramesh", "password": "long-enough-pass"}).status_code == 401
    me = client.get("/auth/me", headers=owner).json()["id"]
    assert client.patch(f"/users/{me}", json={"is_active": False}, headers=owner).status_code == 400


def test_health_endpoints(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    r = client.get("/readyz")
    assert r.status_code == 200 and r.json()["checks"]["odoo"] == "ok"
