"""Async client for the Odoo 19 JSON-2 API (https://www.odoo.com/documentation/19.0/developer/reference/external_api.html)."""
import asyncio
import html
import logging
import re
from urllib.parse import quote

import httpx

from .cache import TTLCache

log = logging.getLogger("odoo")

PRODUCT_FIELDS = ["name", "default_code", "list_price", "l10n_in_hsn_code", "taxes_id"]
INVOICE_FIELDS = [
    "ref", "narration",
    "name", "state", "partner_id", "invoice_date", "amount_untaxed",
    "amount_tax", "amount_total", "payment_state", "move_type",
]
_BRACKET = re.compile(r"\[([^\]]+)\]")


class OdooError(Exception):
    pass


class OdooUnavailable(OdooError):
    pass


class OdooAuthError(OdooError):
    pass


def _m2o(v):
    if isinstance(v, (list, tuple)) and v:
        return v[0], (v[1] if len(v) > 1 else None)
    if isinstance(v, int) and not isinstance(v, bool):
        return v, None
    return None, None


def _plain(v) -> str | None:
    """Odoo stores notes as HTML; the app only needs the text."""
    if not v:
        return None
    t = re.sub(r"<br\s*/?>|</p>", "\n", str(v))
    return html.unescape(re.sub(r"<[^>]+>", "", t)).strip() or None


def _str(v):
    return v if isinstance(v, str) and v else None


TUNNEL_DOWN = (502, 503, 504, 530)


def _gate_blocked(r: httpx.Response) -> bool:
    """The Caddy gate in front of Odoo answers 403 text/plain (or 404 for a path it doesn't expose); Odoo itself answers JSON."""
    if r.status_code in (301, 302, 303, 307, 308):
        return True
    return r.status_code == 403 and "json" not in r.headers.get("content-type", "")


class OdooClient:
    def __init__(self, url: str, db: str, api_key: str, timeout: float = 20.0, transport=None,
                 extra_headers: dict[str, str] | None = None):
        self._db = db
        self._base = url.rstrip("/")
        self._http = httpx.AsyncClient(
            base_url=self._base,
            headers={"Authorization": f"bearer {api_key}", "X-Odoo-Database": db, **(extra_headers or {})},
            timeout=timeout,
            transport=transport,
        )
        # Separate client without the API key, for Odoo's public portal PDF link.
        self._public = httpx.AsyncClient(
            base_url=self._base, timeout=timeout, transport=transport, follow_redirects=True,
            headers=extra_headers or {}
        )
        self._tax_rates = TTLCache(ttl=3600)
        self._sale_tax_ids = TTLCache(ttl=3600)
        self._geo = TTLCache(ttl=86400)

    async def aclose(self) -> None:
        await self._http.aclose()
        await self._public.aclose()

    # ------------------------------------------------------------------ transport
    async def call(self, model: str, method: str, *, _retries: int = 0, **payload):
        """POST /json/2/<model>/<method>. Only reads are retried (pass _retries)."""
        for attempt in range(_retries + 1):
            try:
                r = await self._http.post(f"/json/2/{model}/{method}", json=payload)
            except (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError) as e:
                if attempt < _retries:
                    await asyncio.sleep(0.3 * (attempt + 1))
                    continue
                raise OdooUnavailable(f"Cannot reach Odoo ({type(e).__name__})") from e
            # 502/503/504 (and 530 on Cloudflare) mean the tunnel is down: PC off, Tailscale or Caddy stopped
            if r.status_code in TUNNEL_DOWN:
                if attempt < _retries:
                    await asyncio.sleep(0.3 * (attempt + 1))
                    continue
                raise OdooUnavailable(f"Odoo tunnel is down (HTTP {r.status_code})")
            break
        if _gate_blocked(r):
            log.error("the gate in front of Odoo rejected the request: check TUNNEL_SECRET matches the Caddyfile")
            raise OdooAuthError("The tunnel gate rejected the API's secret (TUNNEL_SECRET mismatch)")
        if r.status_code in (401, 403):
            raise OdooAuthError("Odoo rejected the API key or the user lacks access")
        if r.status_code != 200:
            raise OdooError(self._error_message(model, method, r))
        return r.json()

    @staticmethod
    def _error_message(model, method, r) -> str:
        msg = ""
        try:
            data = r.json()
            if isinstance(data, dict):
                msg = str(data.get("message") or data.get("name") or "")
        except ValueError:
            pass
        log.warning("odoo call failed", extra={"fields": {
            "model": model, "method": method, "status": r.status_code, "body": r.text[:500]}})
        return f"Odoo {model}.{method} failed ({r.status_code}): {msg[:300] or 'no details'}"

    async def ping(self) -> None:
        await self.call("res.company", "search_read", domain=[], fields=["name"], limit=1)

    # ------------------------------------------------------------------ taxes
    async def _rates(self, tax_ids: list[int]) -> dict[int, float]:
        """Total % for each tax id; group taxes (CGST+SGST) are summed from their children."""
        need = [t for t in tax_ids if self._tax_rates.get(t) is None]
        if need:
            rows = await self.call(
                "account.tax", "read", ids=need,
                fields=["amount", "amount_type", "children_tax_ids"], _retries=2)
            groups: dict[int, list[int]] = {}
            for t in rows:
                if t["amount_type"] == "percent":
                    self._tax_rates.set(t["id"], float(t["amount"]))
                elif t["amount_type"] == "group":
                    groups[t["id"]] = t["children_tax_ids"]
                else:
                    self._tax_rates.set(t["id"], 0.0)
            if groups:
                kid_ids = sorted({k for ks in groups.values() for k in ks})
                kids = {}
                if kid_ids:
                    kids = {k["id"]: k for k in await self.call(
                        "account.tax", "read", ids=kid_ids, fields=["amount", "amount_type"], _retries=2)}
                for gid, ks in groups.items():
                    total = sum(float(kids[k]["amount"]) for k in ks
                                if k in kids and kids[k]["amount_type"] == "percent")
                    self._tax_rates.set(gid, total)
        return {t: self._tax_rates.get(t) or 0.0 for t in tax_ids}

    async def _gst_percent(self, tax_ids) -> float | None:
        if not tax_ids:
            return None
        return sum((await self._rates(list(tax_ids))).values())

    async def find_sale_tax(self, gst: float) -> int:
        cached = self._sale_tax_ids.get(gst)
        if cached:
            return cached
        rows = await self.call(
            "account.tax", "search_read",
            domain=[["type_tax_use", "=", "sale"], ["name", "ilike", "GST"]],
            fields=["name"], limit=200, _retries=2)
        rates = await self._rates([r["id"] for r in rows])
        matches = [r for r in rows if abs(rates[r["id"]] - gst) < 1e-6]
        if not matches:
            raise OdooError(f"No sale tax with total GST {gst:g}% exists in Odoo")
        # Prefer the plain combined tax (e.g. "GST 18%") over IGST / single-component taxes.
        matches.sort(key=lambda t: ("IGST" in t["name"], "CGST" in t["name"], "SGST" in t["name"], t["id"]))
        self._sale_tax_ids.set(gst, matches[0]["id"])
        return matches[0]["id"]

    # ------------------------------------------------------------------ products
    async def _normalize_product(self, p: dict) -> dict:
        code = _str(p.get("default_code"))
        if not code:
            m = _BRACKET.search(p.get("name") or "")  # migrated products keep the item code in [brackets]
            code = m.group(1).strip() if m else None
        return {
            "id": p["id"],
            "code": code,
            "name": p["name"],
            "price": p["list_price"],
            "hsn": _str(p.get("l10n_in_hsn_code")),
            "gst": await self._gst_percent(p.get("taxes_id")),
        }

    async def find_product(self, code: str) -> dict | None:
        rows = await self.call(
            "product.product", "search_read",
            domain=["|", ["default_code", "=", code], ["name", "ilike", f"[{code}]"]],
            fields=PRODUCT_FIELDS, limit=10, _retries=2)
        if not rows:
            return None
        # If duplicates exist, prefer the complete record (HSN + tax), then an exact code match.
        rows.sort(key=lambda p: (
            0 if (p.get("l10n_in_hsn_code") and p.get("taxes_id")) else 1,
            0 if p.get("default_code") == code else 1,
            p["id"]))
        return await self._normalize_product(rows[0])

    async def suggest_hsn(self, q: str, limit: int = 8) -> list[dict]:
        """HSN codes already used on Odoo products: by code prefix when q is digits, else by product-name match."""
        domain = ([["l10n_in_hsn_code", "=like", f"{q}%"]] if q.isdigit()
                  else [["l10n_in_hsn_code", "!=", False], ["name", "ilike", q]])
        rows = await self.call("product.product", "search_read", domain=domain,
                               fields=["name", "l10n_in_hsn_code"], limit=300, _retries=2)
        found: dict[str, dict] = {}
        for r in rows:
            code = _str(r.get("l10n_in_hsn_code"))
            if not code:
                continue
            d = found.setdefault(code, {"code": code, "label": re.sub(r"^\[[^\]]*\]\s*", "", r["name"])[:80],
                                        "source": "odoo", "uses": 0})
            d["uses"] += 1
        return sorted(found.values(), key=lambda d: (-d["uses"], d["code"]))[:limit]

    async def get_product(self, product_id: int) -> dict | None:
        rows = await self.call("product.product", "read", ids=[product_id], fields=PRODUCT_FIELDS, _retries=2)
        return await self._normalize_product(rows[0]) if rows else None

    async def create_product(self, code: str, name: str, price: float, hsn: str, gst: float) -> dict:
        tax_id = await self.find_sale_tax(gst)
        await self.call("product.template", "create", vals_list=[{
            "name": name,
            "default_code": code,
            "list_price": price,
            "l10n_in_hsn_code": hsn,
            "taxes_id": [[6, 0, [tax_id]]],
            "sale_ok": True,
        }])
        created = await self.find_product(code)
        if not created:
            raise OdooError("Product was created but could not be read back")
        return created

    async def update_product(self, product_id: int, *, hsn=None, gst=None, price=None) -> dict | None:
        vals: dict = {}
        if hsn is not None:
            vals["l10n_in_hsn_code"] = hsn
        if price is not None:
            vals["list_price"] = price
        if gst is not None:
            vals["taxes_id"] = [[6, 0, [await self.find_sale_tax(gst)]]]
        if vals:
            await self.call("product.product", "write", ids=[product_id], vals=vals)
        return await self.get_product(product_id)

    # ------------------------------------------------------------------ customers
    async def search_customers(self, q: str, limit: int = 10, exact: bool = False) -> list[dict]:
        name_op = "=ilike" if exact else "ilike"
        domain = [["name", name_op, q]] if exact else ["|", ["name", "ilike", q], ["phone", "ilike", q]]
        rows = await self.call(
            "res.partner", "search_read", domain=domain,
            fields=["name", "phone", "vat", "street", "city", "zip", "state_id", "country_id"],
            limit=limit, order="name", _retries=2)
        return [self._customer(r) for r in rows]

    @staticmethod
    def _customer(r: dict) -> dict:
        return {"id": r["id"], "name": r["name"], "phone": _str(r.get("phone")), "vat": _str(r.get("vat")),
                "street": _str(r.get("street")), "city": _str(r.get("city")), "zip": _str(r.get("zip")),
                "state": _m2o(r.get("state_id"))[1], "country": _m2o(r.get("country_id"))[1]}

    async def list_countries(self) -> list[dict]:
        hit = self._geo.get("countries")
        if hit is None:
            rows = await self.call("res.country", "search_read", domain=[], fields=["name", "code"],
                                   order="name", _retries=2)
            hit = [{"code": r["code"], "name": r["name"]} for r in rows if r.get("code")]
            self._geo.set("countries", hit)
        return hit

    async def _country(self, code: str) -> tuple[int, str] | None:
        rows = await self.call("res.country", "search_read", domain=[["code", "=", code.upper()]],
                               fields=["name"], limit=1, _retries=2)
        return (rows[0]["id"], rows[0]["name"]) if rows else None

    async def list_states(self, country_code: str) -> list[dict]:
        key = "states:" + country_code.upper()
        hit = self._geo.get(key)
        if hit is None:
            c = await self._country(country_code)
            if c is None:
                return []
            rows = await self.call("res.country.state", "search_read", domain=[["country_id", "=", c[0]]],
                                   fields=["name", "code"], order="name", _retries=2)
            hit = [{"code": _str(r.get("code")), "name": r["name"]} for r in rows]
            self._geo.set(key, hit)
        return hit

    async def _resolve_geo(self, country_code: str, state: str | None) -> tuple[dict, str | None, str | None]:
        """Odoo vals for country/state. Raises OdooError for an unknown state so nothing is saved half-right."""
        c = await self._country(country_code)
        if c is None:
            raise OdooError(f"Unknown country code '{country_code}'")
        vals: dict = {"country_id": c[0]}
        state_name = None
        if state:
            wanted = state.strip().lower().replace("&", "and")
            match = next((s for s in await self.list_states(country_code)
                          if s["name"].lower().replace("&", "and") == wanted or (s["code"] or "").lower() == wanted), None)
            if match is None:
                raise OdooError(f"State '{state}' not found in Odoo for {c[1]}")
            rows = await self.call("res.country.state", "search_read",
                                   domain=[["country_id", "=", c[0]], ["name", "=", match["name"]]],
                                   fields=["name"], limit=1, _retries=2)
            vals["state_id"] = rows[0]["id"]
            state_name = rows[0]["name"]
        return vals, state_name, c[1]

    async def create_customer(self, name: str, phone: str | None = None, gstin: str | None = None,
                              street: str | None = None, city: str | None = None, zip: str | None = None,
                              state: str | None = None, country: str = "IN") -> dict:
        geo, state_name, country_name = await self._resolve_geo(country, state)
        vals: dict = {"name": name, **geo}
        for k, v in (("street", street), ("city", city), ("zip", zip)):
            if v:
                vals[k] = v
        if phone:
            vals["phone"] = phone
        if gstin:
            vals["vat"] = gstin
        ids = await self.call("res.partner", "create", vals_list=[vals])
        pid = ids[0] if isinstance(ids, list) else ids
        return {"id": pid, "name": name, "phone": phone, "vat": gstin, "street": street, "city": city, "zip": zip,
                "state": state_name, "country": country_name}

    # ------------------------------------------------------------------ invoices
    async def create_draft_invoice(self, partner_id: int, lines: list[dict], invoice_date=None,
                                   ref: str | None = None, note: str | None = None) -> int:
        """lines: [{product_id, quantity, price_unit?, serial_numbers?, description?}]"""
        names: dict[int, str] = {}
        need = sorted({ln["product_id"] for ln in lines if ln.get("serial_numbers") or ln.get("description")})
        if need:
            for p in await self.call("product.product", "read", ids=need, fields=["display_name"], _retries=2):
                names[p["id"]] = p["display_name"]
        invoice_lines = []
        for ln in lines:
            vals = {"product_id": ln["product_id"], "quantity": ln["quantity"]}
            if ln.get("price_unit") is not None:
                vals["price_unit"] = ln["price_unit"]
            serials = ln.get("serial_numbers") or []
            text = ln.get("description") or names.get(ln["product_id"])
            if serials:
                sn = f"S/N: {', '.join(serials)}"
                text = f"{text}\n{sn}" if text else sn
            if text and (serials or ln.get("description")):
                vals["name"] = text
            invoice_lines.append([0, 0, vals])
        move: dict = {"move_type": "out_invoice", "partner_id": partner_id, "invoice_line_ids": invoice_lines}
        if invoice_date:
            move["invoice_date"] = invoice_date.isoformat()
        if ref:
            move["ref"] = ref
        if note:
            move["narration"] = "<p>" + html.escape(note).replace("\n", "<br/>") + "</p>"
        ids = await self.call("account.move", "create", vals_list=[move])
        return ids[0] if isinstance(ids, list) else ids

    async def post_invoice(self, invoice_id: int) -> None:
        await self.call("account.move", "action_post", ids=[invoice_id])

    @staticmethod
    def _summary(row: dict) -> dict:
        pid, pname = _m2o(row.get("partner_id"))
        name = row.get("name")
        return {
            "id": row["id"],
            "name": None if name in (None, False, "", "/") else name,
            "state": row.get("state"),
            "partner": {"id": pid, "name": pname},
            "invoice_date": _str(row.get("invoice_date")),
            "amount_total": row.get("amount_total") or 0.0,
            "payment_state": _str(row.get("payment_state")),
        }

    async def get_invoice(self, invoice_id: int) -> dict | None:
        rows = await self.call("account.move", "read", ids=[invoice_id], fields=INVOICE_FIELDS, _retries=2)
        if not rows or rows[0].get("move_type") != "out_invoice":
            return None
        inv = self._summary(rows[0])
        inv["amount_untaxed"] = rows[0].get("amount_untaxed") or 0.0
        inv["amount_tax"] = rows[0].get("amount_tax") or 0.0
        inv["ref"] = _str(rows[0].get("ref"))
        inv["note"] = _plain(rows[0].get("narration"))
        inv["customer_gstin"], inv["customer_address"] = None, None
        if inv["partner"]["id"]:
            ps = await self.call("res.partner", "read", ids=[inv["partner"]["id"]],
                                 fields=["vat", "street", "city", "zip", "state_id"], _retries=2)
            if ps:
                inv["customer_gstin"] = _str(ps[0].get("vat"))
                inv["customer_address"] = ", ".join(x for x in (_str(ps[0].get("street")), _str(ps[0].get("city")), _m2o(ps[0].get("state_id"))[1], _str(ps[0].get("zip"))) if x) or None
        lines = await self.call(
            "account.move.line", "search_read",
            domain=[["move_id", "=", invoice_id], ["display_type", "=", "product"]],
            fields=["name", "product_id", "quantity", "price_unit", "price_total"], order="sequence, id", _retries=2)
        inv["lines"] = [{
            "name": ln["name"] or "",
            "product_id": _m2o(ln.get("product_id"))[0],
            "quantity": ln["quantity"],
            "price_unit": ln["price_unit"],
            "price_total": ln["price_total"],
        } for ln in lines]
        return inv

    async def list_invoices(self, q: str | None, limit: int, offset: int) -> list[dict]:
        domain: list = [["move_type", "=", "out_invoice"]]
        if q:
            domain += ["|", ["name", "ilike", q], ["partner_id", "ilike", q]]
        rows = await self.call(
            "account.move", "search_read", domain=domain,
            fields=INVOICE_FIELDS, limit=limit, offset=offset, order="id desc", _retries=2)
        return [self._summary(r) for r in rows]

    async def delete_invoice(self, invoice_id: int) -> None:
        await self.call("account.move", "unlink", ids=[invoice_id])

    async def invoice_pdf(self, invoice_id: int) -> bytes:
        """Fetch Odoo's own invoice PDF through its tokenised portal link (API keys can't call /report/pdf)."""
        url = await self.call("account.move", "get_portal_url", ids=[invoice_id], report_type="pdf", download=True)
        if not isinstance(url, str) or not url:
            raise OdooError("Odoo did not return a portal URL for this invoice")
        url += ("&" if "?" in url else "?") + f"db={quote(self._db)}"
        try:
            r = await self._public.get(url)
        except httpx.HTTPError as e:
            raise OdooUnavailable(f"Cannot reach Odoo ({type(e).__name__})") from e
        if r.status_code in TUNNEL_DOWN:
            raise OdooUnavailable(f"Odoo tunnel is down (HTTP {r.status_code})")
        if r.status_code != 200 or not r.content.startswith(b"%PDF"):
            raise OdooError(f"Odoo did not return a PDF (HTTP {r.status_code})")
        return r.content
