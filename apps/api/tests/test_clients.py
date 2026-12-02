import asyncio

import httpx
import pytest

from app.clients.havells import HavellsAuthError, HavellsClient, HavellsUnavailable
from app.clients.odoo import OdooAuthError, OdooClient, OdooError, OdooUnavailable


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------- Havells
def havells(handler, user="u", pw="p"):
    return HavellsClient("https://h.test", user, pw, transport=httpx.MockTransport(handler))


def test_havells_logs_in_on_demand_and_caches():
    calls = []

    def handler(req):
        calls.append(req.url.path)
        if req.url.path.endswith("AuthenticateUser"):
            return httpx.Response(200, json={"Result": "User is authentic", "DaysLeft": 90})
        return httpx.Response(200, json=[{"ProductId": "gls18c3ywchd", "SHORT_TEXT": "Glaze", "ProductImage": "i.png", "Price": 5, "TotalPrice": 30283.75, "TAX": "5,451.08"}])

    async def go():
        c = havells(handler)
        p = await c.product("GLS18C3YWCHD")
        assert p == {"code": "gls18c3ywchd", "name": "Glaze", "image": "i.png",
                     "total_price": 30283.75, "tax": 5451.08}  # Havells "Price" never leaks; tax figures only feed the GST hint
        await c.product("GLS18C3YWCHD")
        assert calls.count("/Order/GetProductDetails/") == 1  # second call served from cache
        assert calls.count("/UserAuthentication/AuthenticateUser") == 1

    run(go())


def test_havells_relogs_when_session_expires():
    state = {"logins": 0, "expired": True}

    def handler(req):
        if req.url.path.endswith("AuthenticateUser"):
            state["logins"] += 1
            state["expired"] = False
            return httpx.Response(200, json={"Result": "User is authentic"})
        if state["expired"]:
            return httpx.Response(200, text="<html>login</html>", headers={"content-type": "text/html"})
        return httpx.Response(200, json=[{"Value": "ABC123", "Label": "ABC123 thing"}])

    async def go():
        c = havells(handler)
        await c._ensure_login()
        state["expired"] = True  # server forgets the session
        assert (await c.suggest("abc"))[0]["code"] == "ABC123"
        assert state["logins"] == 2

    run(go())


def test_havells_bad_credentials_backs_off():
    logins = []

    def handler(req):
        logins.append(1)
        return httpx.Response(200, json={"Result": "Invalid password", "RAttempt": 2})

    async def go():
        c = havells(handler)
        with pytest.raises(HavellsAuthError):
            await c.product("X1Y2Z3")
        with pytest.raises(HavellsUnavailable):  # paused: does not hit the portal again
            await c.product("X1Y2Z3")
        assert len(logins) == 1 and c.status()["login_paused_seconds"] > 0

    run(go())


def test_havells_not_configured():
    async def go():
        with pytest.raises(HavellsUnavailable):
            await havells(lambda r: httpx.Response(500), user="", pw="").product("ABC")

    run(go())


# ---------------------------------------------------------------- Odoo
def odoo(handler):
    return OdooClient("http://odoo.test", "db1", "key", transport=httpx.MockTransport(handler))


def test_odoo_prefers_complete_duplicate_and_sums_group_tax():
    def handler(req):
        path = req.url.path
        assert req.headers["authorization"] == "bearer key" and req.headers["x-odoo-database"] == "db1"
        if path == "/json/2/product.product/search_read":
            return httpx.Response(200, json=[
                {"id": 1, "name": "[ABC123] Old", "default_code": False, "list_price": 10.0,
                 "l10n_in_hsn_code": False, "taxes_id": []},
                {"id": 2, "name": "[ABC123] Good", "default_code": "ABC123", "list_price": 99.0,
                 "l10n_in_hsn_code": "8536", "taxes_id": [7]}])
        if path == "/json/2/account.tax/read":
            ids = __import__("json").loads(req.content)["ids"]
            if ids == [7]:
                return httpx.Response(200, json=[{"id": 7, "amount": 0.0, "amount_type": "group", "children_tax_ids": [8, 9]}])
            return httpx.Response(200, json=[{"id": 8, "amount": 9.0, "amount_type": "percent"},
                                             {"id": 9, "amount": 9.0, "amount_type": "percent"}])
        raise AssertionError(path)

    p = run(odoo(handler).find_product("ABC123"))
    assert p["id"] == 2 and p["gst"] == 18.0 and p["hsn"] == "8536"


def test_odoo_code_from_bracket_when_default_code_empty():
    def handler(req):
        return httpx.Response(200, json=[{"id": 3, "name": "[ZZZ999] Thing [SN123]", "default_code": False,
                                          "list_price": 5.0, "l10n_in_hsn_code": False, "taxes_id": []}])

    assert run(odoo(handler).find_product("ZZZ999"))["code"] == "ZZZ999"


def test_odoo_error_mapping():
    def make(status, body=None):
        return odoo(lambda r: httpx.Response(status, json=body or {}))

    with pytest.raises(OdooAuthError):
        run(make(401).ping())
    with pytest.raises(OdooError) as e:
        run(make(422, {"message": "Invalid field"}).post_invoice(1))
    assert "Invalid field" in str(e.value)

    def refuse(req):
        raise httpx.ConnectError("refused")

    with pytest.raises(OdooUnavailable):
        run(odoo(refuse).ping())


def test_odoo_invoice_lines_carry_serial_numbers():
    sent = {}

    def handler(req):
        body = __import__("json").loads(req.content)
        if req.url.path.endswith("product.product/read"):
            return httpx.Response(200, json=[{"id": 1, "display_name": "[ABC123] Glaze"}])
        sent.update(body)
        return httpx.Response(200, json=[55])

    iid = run(odoo(handler).create_draft_invoice(10, [
        {"product_id": 1, "quantity": 2, "price_unit": None, "serial_numbers": ["S1", "S2"]}]))
    line = sent["vals_list"][0]["invoice_line_ids"][0][2]
    assert iid == 55 and line["name"] == "[ABC123] Glaze\nS/N: S1, S2" and "price_unit" not in line


def test_odoo_pdf_via_portal_link():
    def handler(req):
        if req.url.path.endswith("get_portal_url"):
            return httpx.Response(200, json="/my/invoices/5?access_token=abc&report_type=pdf&download=true")
        assert req.url.path == "/my/invoices/5" and req.url.params["db"] == "db1"
        assert "authorization" not in req.headers  # the API key must not go to the public route
        return httpx.Response(200, content=b"%PDF-1.7 data", headers={"content-type": "application/pdf"})

    assert run(odoo(handler).invoice_pdf(5)).startswith(b"%PDF")
