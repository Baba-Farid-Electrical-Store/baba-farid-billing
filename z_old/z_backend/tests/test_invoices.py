LINE = {"product_id": 1, "quantity": 2, "price_unit": 120}


def body(**kw):
    return {"partner_id": 10, "lines": [LINE], **kw}


def test_create_draft_then_confirm_then_pdf(client, staff):
    r = client.post("/invoices", json=body(), headers=staff)
    assert r.status_code == 201 and r.json()["state"] == "draft" and r.json()["name"] is None
    iid = r.json()["id"]
    assert client.get(f"/invoices/{iid}/pdf", headers=staff).status_code == 409  # not posted yet
    r = client.post(f"/invoices/{iid}/confirm", headers=staff)
    assert r.status_code == 200 and r.json()["state"] == "posted" and r.json()["name"]
    assert client.post(f"/invoices/{iid}/confirm", headers=staff).status_code == 409
    r = client.get(f"/invoices/{iid}/pdf", headers=staff)
    assert r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    assert "INV-2026" in r.headers["content-disposition"]
    assert [i["id"] for i in client.get("/invoices", headers=staff).json()] == [iid]


def test_create_and_confirm_in_one_call(client, staff):
    r = client.post("/invoices", json=body(confirm=True), headers=staff)
    assert r.json()["state"] == "posted"


def test_confirm_failure_keeps_draft(client, staff):
    client.odoo.fail_post = True
    r = client.post("/invoices", json=body(confirm=True), headers=staff)
    assert r.status_code == 201 and r.json()["state"] == "draft" and "not confirmed" in r.json()["warnings"][0]


def test_idempotency_replay(client, staff):
    h = {**staff, "Idempotency-Key": "bill-001"}
    a = client.post("/invoices", json=body(), headers=h)
    b = client.post("/invoices", json=body(), headers=h)
    assert a.status_code == 201 and b.status_code == 200
    assert a.json()["id"] == b.json()["id"] and b.headers["Idempotent-Replay"] == "true"
    assert client.odoo.create_calls == 1


def test_idempotency_key_with_different_body(client, staff):
    h = {**staff, "Idempotency-Key": "bill-002"}
    client.post("/invoices", json=body(), headers=h)
    other = {"partner_id": 10, "lines": [{**LINE, "quantity": 5}]}
    r = client.post("/invoices", json=other, headers=h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "idempotency_key_reused"


def test_failed_create_releases_key(client, staff, monkeypatch):
    from app.clients.odoo import OdooUnavailable

    async def boom(*a, **k):
        raise OdooUnavailable("down")

    h = {**staff, "Idempotency-Key": "bill-003"}
    good = client.odoo.create_draft_invoice
    client.odoo.create_draft_invoice = boom
    assert client.post("/invoices", json=body(), headers=h).status_code == 503
    client.odoo.create_draft_invoice = good
    assert client.post("/invoices", json=body(), headers=h).status_code == 201  # retry works


def test_validation(client, staff):
    assert client.post("/invoices", json={"partner_id": 10, "lines": []}, headers=staff).status_code == 422
    bad = {"partner_id": 10, "lines": [{**LINE, "quantity": 1, "serial_numbers": ["A1B", "C2D"]}]}
    assert client.post("/invoices", json=bad, headers=staff).status_code == 422
    assert client.post("/invoices", json={"partner_id": 10, "lines": [{**LINE, "quantity": 0}]},
                       headers=staff).status_code == 422


def test_delete_draft_owner_only(client, staff, owner):
    iid = client.post("/invoices", json=body(), headers=staff).json()["id"]
    assert client.delete(f"/invoices/{iid}", headers=staff).status_code == 403
    assert client.delete(f"/invoices/{iid}", headers=owner).status_code == 204
    iid = client.post("/invoices", json=body(confirm=True), headers=staff).json()["id"]
    assert client.delete(f"/invoices/{iid}", headers=owner).status_code == 409
    assert client.get("/invoices/99999", headers=staff).status_code == 404
