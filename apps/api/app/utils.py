from fastapi import Request

from .config import Settings


def client_ip(request: Request, settings: Settings) -> str:
    if settings.trust_proxy_headers:
        fwd = request.headers.get("x-forwarded-for", "") if settings.serverless else (
            request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for", ""))
        if fwd:
            return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def gst_from_havells(h: dict | None, rates: set[float]) -> float | None:
    """TAX / TotalPrice is the GST rate (TotalPrice is the taxable amount). Snap to an allowed slab, else no hint."""
    total, tax = (h or {}).get("total_price"), (h or {}).get("tax")
    if not total or not tax or total <= 0 or tax <= 0:
        return None
    pct = tax / total * 100
    best = min(rates, key=lambda r: abs(r - pct), default=None)
    return best if best is not None and abs(best - pct) <= 0.5 else None


def to_odoo_price(incl: float, gst: float | None, settings: Settings) -> float:
    """GST-inclusive price from the app -> the price Odoo stores/charges before tax."""
    if settings.odoo_prices_tax_included or not gst:
        return incl
    return round(incl / (1 + gst / 100), 4)


def from_odoo_price(price: float | None, gst: float | None, settings: Settings) -> float | None:
    """Odoo price -> GST-inclusive price shown in the app."""
    if price is None or settings.odoo_prices_tax_included or not gst:
        return price
    return round(price * (1 + gst / 100), 2)
