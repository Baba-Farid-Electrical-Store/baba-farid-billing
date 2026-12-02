from app.clients.havells import HavellsUnavailable


class FakeHavells:
    def __init__(self):
        self.down = False

    def status(self):
        return {"configured": True, "logged_in": True, "login_paused_seconds": 0}

    async def suggest(self, prefix):
        if self.down:
            raise HavellsUnavailable("down")
        return [{"code": "GLS18C3YWCHD", "label": "GLS18C3YWCHD - Glaze switch"}]

    async def product(self, code):
        if self.down:
            raise HavellsUnavailable("down")
        if code in ("GLS18C3YWCHD", "NEWCODE1", "HAVELLSONLY"):
            return {"code": code, "name": f"Havells {code}", "image": f"https://img/{code}.png",
                    "total_price": 30283.75, "tax": 5451.08}
        return None

    async def aclose(self):
        pass


class FakeOdoo:
    def __init__(self):
        self.products = {
            "GLS18C3YWCHD": {"id": 1, "code": "GLS18C3YWCHD", "name": "[GLS18C3YWCHD] Glaze",
                             "price": 120.0, "hsn": "8536", "gst": 18.0},
            "NEWCODE1": {"id": 2, "code": "NEWCODE1", "name": "[NEWCODE1] Half saved",
                         "price": 0.0, "hsn": None, "gst": None},
        }
        self.customers = [{"id": 10, "name": "Test Customer", "phone": "9876543210", "vat": None}]
        self.invoices = {}
        self.next_id = 100
        self.create_calls = 0
        self.fail_post = False

    async def ping(self):
        return None

    async def find_product(self, code):
        return self.products.get(code)

    async def suggest_hsn(self, q, limit=8):
        return [{"code": "8536", "label": "Glaze", "source": "odoo", "uses": 3}] if "8536".startswith(q) or q == "glaze" else []

    async def get_product(self, pid):
        return next((p for p in self.products.values() if p["id"] == pid), None)

    async def create_product(self, code, name, price, hsn, gst):
        p = {"id": 50 + len(self.products), "code": code, "name": name, "price": price, "hsn": hsn, "gst": gst}
        self.products[code] = p
        return p

    async def update_product(self, pid, *, hsn=None, gst=None, price=None):
        p = await self.get_product(pid)
        if p is None:
            return None
        for k, v in (("hsn", hsn), ("gst", gst), ("price", price)):
            if v is not None:
                p[k] = v
        return p

    async def search_customers(self, q, limit=10, exact=False):
        return [c for c in self.customers if (c["name"].lower() == q.lower() if exact else q.lower() in c["name"].lower())]

    async def list_countries(self):
        return [{"code": "IN", "name": "India"}, {"code": "NP", "name": "Nepal"}]

    async def list_states(self, country):
        return [{"code": "PB", "name": "Punjab"}, {"code": "HR", "name": "Haryana"}] if country == "IN" else []

    async def create_customer(self, name, phone=None, gstin=None, street=None, city=None, zip=None, state=None, country="IN"):
        c = {"id": 11 + len(self.customers), "name": name, "phone": phone, "vat": gstin,
             "street": street, "city": city, "zip": zip, "state": state, "country": country}
        self.customers.append(c)
        return c

    async def create_draft_invoice(self, partner_id, lines, invoice_date=None, ref=None, note=None):
        self.create_calls += 1
        self.next_id += 1
        total = sum(l["quantity"] * (l["price_unit"] or 100.0) for l in lines)
        self.invoices[self.next_id] = {
            "id": self.next_id, "name": None, "state": "draft",
            "partner": {"id": partner_id, "name": "Test Customer"}, "invoice_date": invoice_date.isoformat() if invoice_date else None,
            "ref": ref, "note": note, "customer_gstin": None, "customer_address": None,
            "amount_total": total * 1.18, "payment_state": "not_paid", "amount_untaxed": total,
            "amount_tax": total * 0.18,
            "lines": [{"name": "x", "product_id": l["product_id"], "quantity": l["quantity"],
                       "price_unit": l["price_unit"] or 100.0, "price_total": 118.0} for l in lines]}
        return self.next_id

    async def post_invoice(self, iid):
        from app.clients.odoo import OdooError
        if self.fail_post:
            raise OdooError("tax missing")
        self.invoices[iid]["state"] = "posted"
        self.invoices[iid]["name"] = f"INV/2026/{iid}"

    async def get_invoice(self, iid):
        inv = self.invoices.get(iid)
        return dict(inv) if inv else None

    async def list_invoices(self, q, limit, offset):
        rows = [{k: v for k, v in i.items() if k in ("id", "name", "state", "partner", "invoice_date",
                                                      "amount_total", "payment_state")}
                for i in self.invoices.values()]
        return rows[offset:offset + limit]

    async def delete_invoice(self, iid):
        del self.invoices[iid]

    async def invoice_pdf(self, iid):
        return b"%PDF-1.4 fake"

    async def aclose(self):
        pass
