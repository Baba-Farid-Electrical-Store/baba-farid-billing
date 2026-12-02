def test_ready_product(client, staff):
    r = client.get("/products/gls18c3ywchd", headers=staff)
    assert r.status_code == 200
    d = r.json()
    assert d["status"] == "ready" and d["hsn"] == "8536" and d["gst"] == 18.0
    assert d["name"].startswith("Havells") and d["image"]


def test_partially_saved_product_needs_input(client, staff):
    d = client.get("/products/NEWCODE1", headers=staff).json()
    assert d["status"] == "needs_input" and set(d["needs_input"]) == {"price", "hsn", "gst"}
    assert d["odoo_id"] == 2


def test_havells_only_product(client, staff):
    d = client.get("/products/HAVELLSONLY", headers=staff).json()
    assert d["status"] == "needs_input" and d["odoo_id"] is None and d["sources"] == {"havells": True, "odoo": False}


def test_not_found_and_invalid_code(client, staff):
    assert client.get("/products/UNKNOWN99", headers=staff).status_code == 404
    r = client.get("/products/a%20b", headers=staff)
    assert r.status_code == 422


def test_havells_down_falls_back_to_odoo(client, staff):
    client.havells.down = True
    d = client.get("/products/GLS18C3YWCHD", headers=staff).json()
    assert d["status"] == "ready" and d["image"] is None and d["warnings"]
    r = client.get("/products/suggest?q=gls", headers=staff)
    assert r.status_code == 503 and r.json()["error"]["code"] == "havells_unavailable"


def test_suggest(client, staff):
    r = client.get("/products/suggest?q=gls18c3yw", headers=staff)
    assert r.json()[0]["code"] == "GLS18C3YWCHD"
    assert client.get("/products/suggest?q=gl", headers=staff).status_code == 422


def test_create_and_duplicate(client, staff):
    body = {"code": "xyz123", "name": "Test product", "price": 99.5, "hsn": "8536", "gst": 18}
    r = client.post("/products", json=body, headers=staff)
    assert r.status_code == 201 and r.json()["code"] == "XYZ123"
    assert client.post("/products", json=body, headers=staff).status_code == 409


def test_create_validation(client, staff):
    base = {"code": "xyz123", "name": "Test", "price": 10, "hsn": "8536", "gst": 18}
    assert client.post("/products", json={**base, "gst": 7}, headers=staff).json()["error"]["code"] == "invalid_gst"
    assert client.post("/products", json={**base, "hsn": "85"}, headers=staff).status_code == 422
    assert client.post("/products", json={**base, "price": 0}, headers=staff).status_code == 422


def test_patch_fills_missing_fields(client, staff):
    r = client.patch("/products/2", json={"hsn": "8536", "gst": 18, "price": 250}, headers=staff)
    assert r.status_code == 200 and r.json()["hsn"] == "8536"
    assert client.get("/products/NEWCODE1", headers=staff).json()["status"] == "ready"
    assert client.patch("/products/2", json={}, headers=staff).status_code == 422


def test_customers(client, staff):
    assert client.get("/customers?q=test", headers=staff).json()[0]["id"] == 10
    r = client.post("/customers", json={"name": "New  Buyer", "phone": "98765 43211",
                                        "gstin": "03aabcu9603r1zx"}, headers=staff)
    assert r.status_code == 201 and r.json()["name"] == "New Buyer" and r.json()["vat"] == "03AABCU9603R1ZX"
    assert client.post("/customers", json={"name": "Test Customer"}, headers=staff).status_code == 409
    assert client.post("/customers", json={"name": "Bad", "gstin": "123"}, headers=staff).status_code == 422


def test_customer_address_and_invoice_details(client, staff):
    r = client.post("/customers", json={"name": "Addr Buyer", "street": " 12  Model Town ", "city": "Ludhiana", "zip": "141002"}, headers=staff)
    assert r.status_code == 201 and r.json()["street"] == "12 Model Town" and r.json()["zip"] == "141002"
    assert client.post("/customers", json={"name": "Bad Pin", "zip": "12"}, headers=staff).status_code == 422
    body = {"partner_id": 10, "lines": [{"product_id": 1, "quantity": 1}], "invoice_date": "2026-11-01", "ref": " PO-7 ", "note": "Deliver Monday"}
    inv = client.post("/invoices", json=body, headers=staff).json()
    assert inv["invoice_date"] == "2026-11-01" and inv["ref"] == "PO-7" and inv["note"] == "Deliver Monday"
    body["invoice_date"] = "2999-01-01"
    assert client.post("/invoices", json=body, headers=staff).status_code == 422


def test_gst_hint_from_havells_tax(client, staff):
    d = client.get("/products/NEWCODE1", headers=staff).json()
    assert d["gst_hint"] == 18.0 and "gst" in d["needs_input"]  # 5451.08 / 30283.75 = 18%


def test_gst_hint_rejects_odd_ratio():
    from app.utils import gst_from_havells
    assert gst_from_havells({"total_price": 100, "tax": 12.3}, {0, 5, 18, 40}) is None
    assert gst_from_havells({"total_price": 100, "tax": 0}, {0, 5, 18, 40}) is None
    assert gst_from_havells({"total_price": 1000, "tax": 50.2}, {0, 5, 18, 40}) == 5.0


def test_hsn_suggestions(client, staff):
    r = client.get("/products/hsn?q=85", headers=staff).json()
    assert r[0] == {"code": "8536", "label": "Glaze", "source": "odoo", "uses": 3}
    assert {"8537", "8544", "8539"} <= {x["code"] for x in r}  # common codes follow, no duplicate 8536
    assert [x["code"] for x in r].count("8536") == 1
    assert any(x["code"] == "8414" for x in client.get("/products/hsn?q=fan", headers=staff).json())


def test_prices_are_gst_inclusive(client, staff):
    # Odoo stores 120 before tax at 18% GST -> the app sees 141.60
    assert client.get("/products/gls18c3ywchd", headers=staff).json()["price"] == 141.6
    # typing 118 (GST included) stores 100 in Odoo and echoes 118 back
    r = client.post("/products", json={"code": "inc118", "name": "Incl test", "price": 118, "hsn": "8536", "gst": 18}, headers=staff)
    assert r.status_code == 201 and r.json()["price"] == 118.0
    assert client.odoo.products["INC118"]["price"] == 100.0
    # invoice line price_unit is GST-inclusive too: 141.6 incl -> 120 before tax in Odoo
    inv = client.post("/invoices", json={"partner_id": 10, "lines": [{"product_id": 1, "quantity": 1, "price_unit": 141.6}]}, headers=staff).json()
    assert inv["lines"][0]["price_unit"] == 120.0


def test_price_needs_gst_to_be_inclusive(client, staff):
    # product 2 has no GST saved: a price alone cannot be converted
    assert client.patch("/products/2", json={"price": 100}, headers=staff).json()["error"]["code"] == "gst_required"
    d = client.get("/products/NEWCODE1", headers=staff).json()
    assert "price" in d["needs_input"] and d["price"] is None


# ---------------------------------------------------------------- GSTIN / state / country
import httpx as _httpx  # noqa: E402

from app.gst import GstClient, normalize_gstin, parse_taxpayer  # noqa: E402

GOOD = "27AAPFU0939F1ZV"


def _pb_gstin():
    from app.gst import _ALPHABET
    body = "03AAPFU0939F1Z"
    total = 0
    for i, ch in enumerate(body):
        v = _ALPHABET.index(ch) * (1 if i % 2 == 0 else 2)
        total += v // 36 + v % 36
    return body + _ALPHABET[(36 - total % 36) % 36]


def test_gstin_validation():
    assert normalize_gstin(" 27aapfu0939f1zv ") == GOOD
    for bad in ("27AAPFU0939F1ZX", "99AAPFU0939F1Z1", "123", "27AAPFU0939F1Y5"):
        try:
            normalize_gstin(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_gst_endpoint_without_provider_derives_state(client, staff):
    r = client.get(f"/customers/gst/{_pb_gstin()}", headers=staff)
    assert r.status_code == 200
    j = r.json()
    assert (j["state"], j["state_code"], j["source"]) == ("Punjab", "03", "gstin") and j["warnings"]
    assert client.get("/customers/gst/BADGSTIN", headers=staff).status_code == 422


def test_gst_endpoint_with_provider(client, staff):
    body = {"error": False, "taxpayerInfo": {"lgnm": "BABA TRADERS", "tradeNam": "Baba Electricals", "sts": "Active",
            "pradr": {"addr": {"bno": "12", "st": "Main Bazar", "loc": "Bajakhana", "dst": "Faridkot", "pncd": "151205"}}}}
    calls = []

    def handler(req):
        calls.append(str(req.url))
        return _httpx.Response(200, json=body)

    client.app.state.gst = GstClient("https://x.test/v?g={gstin}&k={key}", "KEY", transport=_httpx.MockTransport(handler))
    g = _pb_gstin()
    j = client.get(f"/customers/gst/{g}", headers=staff).json()
    assert j["source"] == "provider" and j["trade_name"] == "Baba Electricals" and j["zip"] == "151205"
    assert j["street"] == "12, Main Bazar, Bajakhana" and j["city"] == "Faridkot" and j["state"] == "Punjab"
    client.get(f"/customers/gst/{g}", headers=staff)
    assert len(calls) == 1  # second answer comes from cache


def test_gst_provider_down_still_returns_state(client, staff):
    client.app.state.gst = GstClient("https://x.test/{gstin}/{key}", "KEY",
                                     transport=_httpx.MockTransport(lambda r: _httpx.Response(503, text="x")))
    j = client.get(f"/customers/gst/{_pb_gstin()}", headers=staff).json()
    assert j["source"] == "gstin" and j["state"] == "Punjab" and j["warnings"]


def test_parse_taxpayer_rejects_empty():
    assert parse_taxpayer({"error": True, "message": "not found"}) is None


def test_geo_lists_and_customer_state(client, staff):
    assert {"code": "IN", "name": "India"} in client.get("/customers/countries", headers=staff).json()
    assert client.get("/customers/states?country=IN", headers=staff).json()[0]["name"] == "Punjab"
    r = client.post("/customers", json={"name": "Geo Buyer", "state": "Haryana"}, headers=staff)
    assert r.status_code == 201 and r.json()["state"] == "Haryana"
    r = client.post("/customers", json={"name": "Gst Buyer", "gstin": _pb_gstin()}, headers=staff)
    assert r.status_code == 201 and r.json()["state"] == "Punjab"  # derived from GSTIN
    assert client.post("/customers", json={"name": "Nowhere", "state": "Atlantis"}, headers=staff).status_code == 422
