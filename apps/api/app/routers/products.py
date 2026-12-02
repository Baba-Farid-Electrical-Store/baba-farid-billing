import asyncio
import logging
from typing import Annotated

from fastapi import APIRouter, Query, Request

from ..audit import audit
from ..clients.havells import HavellsError
from ..deps import CurrentUser, HavellsDep, OdooDep, SessionDep, SettingsDep
from ..errors import AppError
from ..hsn import common_hsn
from ..utils import from_odoo_price, gst_from_havells, to_odoo_price
from ..schemas import CODE_RE, HsnSuggestion, NewProduct, OdooProduct, ProductLookup, ProductPatch, Suggestion, clean_code

router = APIRouter(prefix="/products", tags=["products"])
log = logging.getLogger("products")


def _check_gst(gst: float, settings) -> None:
    if gst not in settings.gst_rates:
        allowed = ", ".join(f"{r:g}" for r in sorted(settings.gst_rates))
        raise AppError(422, "invalid_gst", f"GST must be one of: {allowed}")


@router.get("/suggest", response_model=list[Suggestion])
async def suggest(_: CurrentUser, havells: HavellsDep, q: Annotated[str, Query(min_length=3, max_length=40)]):
    """Item-code autocomplete from Havells. The QR code only holds a serial number, so the code is typed."""
    try:
        return (await havells.suggest(q))[:20]
    except HavellsError as e:
        log.warning("havells suggest failed: %s", e)
        raise AppError(503, "havells_unavailable", "Havells lookup is unavailable. Type the full item code.")


@router.get("/hsn", response_model=list[HsnSuggestion])
async def hsn_suggest(_: CurrentUser, odoo: OdooDep, q: Annotated[str, Query(min_length=2, max_length=40)]):
    """HSN autocomplete: codes already used in your Odoo first, then common electrical codes."""
    q = q.strip()
    used = await odoo.suggest_hsn(q)
    seen = {u["code"] for u in used}
    return (used + [c for c in common_hsn(q) if c["code"] not in seen])[:10]


@router.get("/{code}", response_model=ProductLookup)
async def lookup(code: str, _: CurrentUser, odoo: OdooDep, havells: HavellsDep, settings: SettingsDep):
    """Havells name + image, merged with HSN / GST / price from Odoo when the product is saved."""
    try:
        code = clean_code(code)
    except ValueError as e:
        raise AppError(422, "invalid_code", str(e))

    h_res, o_res = await asyncio.gather(havells.product(code), odoo.find_product(code), return_exceptions=True)
    if isinstance(o_res, BaseException):
        raise o_res  # Odoo is required to invoice; the global handler maps it to 502/503
    warnings: list[str] = []
    h = None
    if isinstance(h_res, HavellsError):
        log.warning("havells product lookup failed: %s", h_res)
        warnings.append("Havells is unavailable, so the product image may be missing.")
    elif isinstance(h_res, BaseException):
        raise h_res
    else:
        h = h_res

    if not h and not o_res:
        raise AppError(404, "product_not_found", f"{code} was not found in Havells or Odoo")

    name = (h or {}).get("name") or (o_res or {}).get("name")
    base = {"code": code, "name": name, "gst_hint": gst_from_havells(h, settings.gst_rates), "image": (h or {}).get("image"),
            "sources": {"havells": bool(h), "odoo": bool(o_res)}, "warnings": warnings}

    if o_res is None:
        return ProductLookup(status="needs_input", odoo_id=None, price=None, hsn=None, gst=None,
                             needs_input=["price", "hsn", "gst"], **base)
    # A price saved in Odoo is before tax; without a GST rate it cannot be shown GST-inclusive, so ask again.
    has_price = (o_res["price"] or 0) > 0 and o_res["gst"] is not None
    missing = [k for k, ok in (("price", has_price),
                               ("hsn", bool(o_res["hsn"])),
                               ("gst", o_res["gst"] is not None)) if not ok]
    return ProductLookup(
        status="needs_input" if missing else "ready", odoo_id=o_res["id"],
        price=from_odoo_price(o_res["price"], o_res["gst"], settings) if has_price else None,
        hsn=o_res["hsn"], gst=o_res["gst"], needs_input=missing, **base)


@router.post("", response_model=OdooProduct, status_code=201)
async def create(body: NewProduct, request: Request, user: CurrentUser, odoo: OdooDep,
                 session: SessionDep, settings: SettingsDep):
    _check_gst(body.gst, settings)
    if await odoo.find_product(body.code):
        raise AppError(409, "product_exists", f"{body.code} already exists in Odoo")
    product = await odoo.create_product(body.code, body.name, to_odoo_price(body.price, body.gst, settings), body.hsn, body.gst)
    await audit(session, request, user, "product_created", code=body.code, odoo_id=product["id"])
    return {**product, "price": from_odoo_price(product["price"], product["gst"], settings)}


@router.patch("/{odoo_id}", response_model=OdooProduct)
async def patch(odoo_id: int, body: ProductPatch, request: Request, user: CurrentUser, odoo: OdooDep,
                session: SessionDep, settings: SettingsDep):
    """Fill in missing HSN / GST / price on a product that already exists in Odoo."""
    if body.gst is not None:
        _check_gst(body.gst, settings)
    price = None
    if body.price is not None:
        gst = body.gst
        if gst is None:
            current = await odoo.get_product(odoo_id)
            if current is None:
                raise AppError(404, "product_not_found", "Product not found in Odoo")
            gst = current["gst"]
        if gst is None and not settings.odoo_prices_tax_included:
            raise AppError(422, "gst_required", "Set the GST rate together with the price")
        price = to_odoo_price(body.price, gst, settings)
    product = await odoo.update_product(odoo_id, hsn=body.hsn, gst=body.gst, price=price)
    if product is None:
        raise AppError(404, "product_not_found", "Product not found in Odoo")
    await audit(session, request, user, "product_updated", odoo_id=odoo_id,
                changed=[k for k, v in body.model_dump().items() if v is not None])
    return {**product, "price": from_odoo_price(product["price"], product["gst"], settings)}
