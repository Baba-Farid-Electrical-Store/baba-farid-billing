"""OdooClient against an in-memory fake of the JSON-2 API (httpx.MockTransport). No network."""
import asyncio
import datetime as dt

import httpx
import pytest

from app.clients.odoo import OdooAuthError, OdooClient, OdooError, OdooUnavailable, _plain


def run(coro):
    return asyncio.run(coro)


class FakeServer:
    """Routes POST /json/2/<model>/<method> to canned data and records every call."""

    def __init__(self):
        self.calls: list[tuple[str, str, dict]] = []
        self.created: list[tuple[str, dict]] = []
        self.taxes = [
            {"id": 1, "name": "GST 18%", "amount": 18.0, "amount_type": "percent", "children_tax_ids": []},
            {"id": 2, "name": "IGST 18%", "amount": 18.0, "amount_type": "percent", "children_tax_ids": []},
            {"id": 3, "name": "GST 5%", "amount": 0.0, "amount_type": "group", "children_tax_ids": [4, 5]},
            {"id": 4, "name": "CGST 2.5%", "amount": 2.5, "amount_type": "percent", "children_tax_ids": []},
            {"id": 5, "name": "SGST 2.5%", "amount": 2.5, "amount_type": "percent", "children_tax_ids": []},
            {"id": 6, "name": "Fixed", "amount": 10.0, "amount_type": "fixed", "children_tax_ids": []},
        ]
        self.products = [
            {"id": 7, "name": "[ABC1] Switch", "default_code": False, "list_price": 100.0,
             "l10n_in_hsn_code": False, "taxes_id": []},
            {"id": 8, "name": "[ABC1] Switch", "default_code": "ABC1", "list_price": 100.0,
             "l10n_in_hsn_code": "8536", "taxes_id": [1]},
        ]
        self.status = 200
        self.content_type = "application/json"

    def handler(self, request: httpx.Request) -> httpx.Response:
        if not request.url.path.startswith("/json/2/"):
            return httpx.Response(200, content=b"%PDF-1.4 fake", headers={"content-type": "application/pdf"})
        _, _, _, model, method = request.url.path.split("/")
        import json
        payload = json.loads(request.content or b"{}")
        self.calls.append((model, method, payload))
        if self.status != 200:
            return httpx.Response(self.status, text="x", headers={"content-type": self.content_type})
        return httpx.Response(200, json=self.dispatch(model, method, payload))

    def dispatch(self, model, method, p):
        key = f"{model}.{method}"
        if key == "account.tax.read":
            return [t for t in self.taxes if t["id"] in p["ids"]]
        if key == "account.tax.search_read":
            return [{"id": t["id"], "name": t["name"]} for t in self.taxes if "GST" in t["name"]]
        if key == "product.product.search_read":
            if "l10n_in_hsn_code" in p.get("fields", []) and "name" in p["fields"] and len(p["fields"]) == 2:
                return [{"name": "[X] Switch plate", "l10n_in_hsn_code": "8536"},
                        {"name": "Another plate", "l10n_in_hsn_code": "8536"},
                        {"name": "No hsn", "l10n_in_hsn_code": False}]
            return self.products
        if key == "product.product.read":
            if p["fields"] == ["display_name"]:
                return [{"id": i, "display_name": f"[C{i}] Item {i}"} for i in p["ids"]]
            return [x for x in self.products if x["id"] in p["ids"]]
        if key in ("product.template.create", "res.partner.create", "account.move.create"):
            self.created.append((key, p["vals_list"][0]))
            return [900]
        if key == "res.country.search_read":
            if p["domain"]:
                return [{"id": 104, "name": "India"}] if p["domain"][0][2] == "IN" else []
            return [{"id": 104, "name": "India", "code": "IN"}, {"id": 1, "name": "Nowhere", "code": False}]
        if key == "res.country.state.search_read":
            name = [d for d in p["domain"] if d[0] == "name"]
            if name:
                return [{"id": 555, "name": name[0][2]}]
            return [{"name": "Punjab", "code": "PB"}, {"name": "Jammu & Kashmir", "code": "JK"}]
        if key == "res.partner.search_read":
            return [{"id": 10, "name": "Ravi", "phone": "98", "vat": False, "street": "Main", "city": "Ferozepur",
                     "zip": "152002", "state_id": [555, "Punjab"], "country_id": [104, "India"]}]
        if key == "res.partner.read":
            return [{"vat": "03ABCDE1234F1Z5", "street": "Main", "city": "Ferozepur", "zip": "152002",
                     "state_id": [555, "Punjab"]}]
        if key == "account.move.read":
            return [{"id": 1, "name": "INV/2026/0001", "state": "posted", "partner_id": [10, "Ravi"],
                     "invoice_date": "2026-12-01", "amount_untaxed": 100.0, "amount_tax": 18.0, "amount_total": 118.0,
                     "payment_state": "not_paid", "move_type": "out_invoice", "ref": "R1",
                     "narration": "<p>Thanks &amp; bye<br/>Line2</p>"}]
        if key == "account.move.search_read":
            return [{"id": 2, "name": "/", "state": "draft", "partner_id": False, "invoice_date": False,
                     "amount_total": 0.0, "payment_state": False}]
        if key == "account.move.line.search_read":
            return [{"name": "Switch", "product_id": [8, "Switch"], "quantity": 2, "price_unit": 50.0, "price_total": 118.0}]
        if key == "account.move.get_portal_url":
            return "/my/invoices/1?access_token=abc&report_type=pdf&download=true"
        return True


@pytest.fixture
def server():
    return FakeServer()


@pytest.fixture
def odoo(server):
    return OdooClient("https://odoo.test", "db1", "key", transport=httpx.MockTransport(server.handler),
                      extra_headers={"X-Tunnel-Secret": "s"})


def test_find_product_prefers_complete_record(odoo):
    p = run(odoo.find_product("ABC1"))
    assert p["id"] == 8 and p["hsn"] == "8536" and p["gst"] == 18.0 and p["code"] == "ABC1"


def test_find_product_not_found(odoo, server):
    server.products = []
    assert run(odoo.find_product("NOPE")) is None


def test_code_is_read_from_brackets_when_default_code_missing(odoo, server):
    server.products = [server.products[0]]
    p = run(odoo.find_product("ABC1"))
    assert p["code"] == "ABC1" and p["gst"] is None and p["hsn"] is None


def test_group_tax_rates_are_summed(odoo, server):
    server.products = [{"id": 9, "name": "x", "default_code": "G", "list_price": 1, "l10n_in_hsn_code": "1", "taxes_id": [3, 6]}]
    assert run(odoo.find_product("G"))["gst"] == 5.0  # 2.5 + 2.5 from the group, the fixed tax counts as 0


def test_tax_rates_are_cached(odoo, server):
    run(odoo.find_product("ABC1"))
    run(odoo.find_product("ABC1"))
    assert sum(1 for m, me, _ in server.calls if (m, me) == ("account.tax", "read")) == 1


def test_find_sale_tax_prefers_plain_gst_over_igst(odoo):
    assert run(odoo.find_sale_tax(18.0)) == 1
    assert run(odoo.find_sale_tax(5.0)) == 3


def test_find_sale_tax_missing_rate(odoo):
    with pytest.raises(OdooError, match="No sale tax"):
        run(odoo.find_sale_tax(28.0))


def test_create_and_update_product(odoo, server):
    created = run(odoo.create_product("ABC1", "Switch", 100.0, "8536", 18.0))
    assert created["id"] == 8
    model, vals = server.created[0]
    assert model == "product.template.create" and vals["taxes_id"] == [[6, 0, [1]]] and vals["default_code"] == "ABC1"
    updated = run(odoo.update_product(8, hsn="8537", gst=18.0, price=120.0))
    write = [c for c in server.calls if c[:2] == ("product.product", "write")][0][2]
    assert write["vals"]["l10n_in_hsn_code"] == "8537" and write["vals"]["list_price"] == 120.0 and updated["id"] == 8


def test_update_product_without_changes_skips_write(odoo, server):
    run(odoo.update_product(8))
    assert not [c for c in server.calls if c[1] == "write"]


def test_get_product_missing(odoo, server):
    assert run(odoo.get_product(12345)) is None


def test_suggest_hsn_counts_uses(odoo):
    out = run(odoo.suggest_hsn("8536"))
    assert out == [{"code": "8536", "label": "Switch plate", "source": "odoo", "uses": 2}]
    assert run(odoo.suggest_hsn("plate"))[0]["code"] == "8536"


def test_customers_and_geography(odoo):
    c = run(odoo.search_customers("rav"))[0]
    assert c["state"] == "Punjab" and c["country"] == "India" and c["vat"] is None
    run(odoo.search_customers("Ravi", exact=True))
    assert run(odoo.list_countries()) == [{"code": "IN", "name": "India"}]  # entries without a code are dropped
    assert {s["code"] for s in run(odoo.list_states("IN"))} == {"PB", "JK"}
    assert run(odoo.list_states("ZZ")) == []


def test_create_customer_resolves_state_by_name_code_and_ampersand(odoo, server):
    out = run(odoo.create_customer("Ravi", phone="98", gstin="03ABCDE1234F1Z5", street="S", city="C", zip="152002",
                                   state="pb", country="IN"))
    vals = server.created[-1][1]
    assert vals["state_id"] == 555 and vals["country_id"] == 104 and vals["vat"] == "03ABCDE1234F1Z5"
    assert out["id"] == 900 and out["state"] == "Punjab"
    run(odoo.create_customer("K", state="Jammu and Kashmir"))  # "&" and "and" are treated alike


def test_create_customer_rejects_unknown_state_and_country(odoo):
    with pytest.raises(OdooError, match="State 'Atlantis'"):
        run(odoo.create_customer("X", state="Atlantis"))
    with pytest.raises(OdooError, match="Unknown country"):
        run(odoo.create_customer("X", country="ZZ"))


def test_create_draft_invoice_writes_serials_description_and_note(odoo, server):
    iid = run(odoo.create_draft_invoice(
        10, [{"product_id": 8, "quantity": 2, "price_unit": 50.0, "serial_numbers": ["S1", "S2"]},
             {"product_id": 7, "quantity": 1, "description": "Custom text"},
             {"product_id": 7, "quantity": 1}],
        invoice_date=dt.date(2026, 12, 1), ref="R1", note="a & b\nc"))
    assert iid == 900
    move = server.created[-1][1]
    l1, l2, l3 = (ln[2] for ln in move["invoice_line_ids"])
    assert l1["name"] == "[C8] Item 8\nS/N: S1, S2" and l1["price_unit"] == 50.0
    assert l2["name"] == "Custom text" and "name" not in l3 and "price_unit" not in l3
    assert move["invoice_date"] == "2026-12-01" and move["ref"] == "R1"
    assert move["narration"] == "<p>a &amp; b<br/>c</p>"


def test_get_invoice_full(odoo):
    inv = run(odoo.get_invoice(1))
    assert inv["name"] == "INV/2026/0001" and inv["note"] == "Thanks & bye\nLine2"
    assert inv["customer_gstin"] == "03ABCDE1234F1Z5" and inv["customer_address"] == "Main, Ferozepur, Punjab, 152002"
    assert inv["lines"][0]["quantity"] == 2 and inv["amount_tax"] == 18.0


def test_get_invoice_ignores_other_move_types(odoo, server):
    orig = server.dispatch

    def other(model, method, p):
        rows = orig(model, method, p)
        if (model, method) == ("account.move", "read"):
            rows[0]["move_type"] = "in_invoice"
        return rows

    server.dispatch = other
    assert run(odoo.get_invoice(1)) is None


def test_list_invoices_normalises_slash_name_to_none(odoo, server):
    out = run(odoo.list_invoices("rav", 10, 0))
    assert out[0]["name"] is None and out[0]["partner"] == {"id": None, "name": None}
    assert ["partner_id", "ilike", "rav"] in server.calls[-1][2]["domain"]


def test_post_and_delete_invoice(odoo, server):
    run(odoo.post_invoice(1))
    run(odoo.delete_invoice(1))
    methods = [c[1] for c in server.calls]
    assert "action_post" in methods and "unlink" in methods


def test_invoice_pdf(odoo):
    assert run(odoo.invoice_pdf(1)).startswith(b"%PDF")


def test_invoice_pdf_not_a_pdf(server):
    def handler(req):
        if req.url.path.startswith("/json/2/"):
            return httpx.Response(200, json="/my/invoices/1?access_token=abc")
        return httpx.Response(200, text="<html>login</html>")

    c = OdooClient("https://odoo.test", "db1", "key", transport=httpx.MockTransport(handler))
    with pytest.raises(OdooError, match="did not return a PDF"):
        run(c.invoice_pdf(1))


def test_invoice_pdf_without_portal_url(server):
    c = OdooClient("https://odoo.test", "db1", "key", transport=httpx.MockTransport(lambda r: httpx.Response(200, json=False)))
    with pytest.raises(OdooError, match="portal URL"):
        run(c.invoice_pdf(1))


@pytest.mark.parametrize("status,ctype,exc", [
    (502, "text/plain", OdooUnavailable),
    (503, "text/plain", OdooUnavailable),
    (403, "text/plain", OdooAuthError),      # the Caddy gate: plain-text 403 means TUNNEL_SECRET mismatch
    (403, "application/json", OdooAuthError),  # Odoo itself: the API key lacks access
    (401, "application/json", OdooAuthError),
    (302, "text/html", OdooAuthError),
    (500, "application/json", OdooError),
])
def test_error_mapping(odoo, server, status, ctype, exc):
    server.status, server.content_type = status, ctype
    with pytest.raises(exc):
        run(odoo.call("res.company", "search_read", domain=[]))


def test_reads_are_retried_but_writes_are_not(server):
    attempts = {"n": 0}

    def flaky(req):
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise httpx.ConnectError("boom")
        return httpx.Response(200, json=[])

    c = OdooClient("https://odoo.test", "db1", "key", transport=httpx.MockTransport(flaky))
    assert run(c.call("res.partner", "search_read", _retries=2)) == []
    attempts["n"] = 0
    with pytest.raises(OdooUnavailable):
        run(c.call("account.move", "create"))  # no _retries: a create must never be repeated
    assert attempts["n"] == 1


def test_ping_and_close(odoo):
    run(odoo.ping())
    run(odoo.aclose())


def test_plain_text_helper():
    assert _plain(None) is None and _plain("<p></p>") is None
    assert _plain("<p>A&nbsp;&amp;<br>B</p>") == "A\xa0&\nB"
