"""GSTIN helpers: checksum, state from the first two digits, and an optional taxpayer-details lookup.

The GST portal itself needs a captcha, so details come from a third-party GST search API that you
subscribe to (GST_API_URL / GST_API_KEY). Without one, the app still validates the GSTIN and
derives the state offline; only name/address auto-fill needs the provider.
"""
import logging
import re

import httpx

from .clients.cache import TTLCache

log = logging.getLogger("gst")

GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

# GST state code -> (state name as Odoo's India localisation spells it, ISO 3166-2:IN suffix)
STATES: dict[str, tuple[str, str]] = {
    "01": ("Jammu and Kashmir", "JK"), "02": ("Himachal Pradesh", "HP"), "03": ("Punjab", "PB"),
    "04": ("Chandigarh", "CH"), "05": ("Uttarakhand", "UK"), "06": ("Haryana", "HR"), "07": ("Delhi", "DL"),
    "08": ("Rajasthan", "RJ"), "09": ("Uttar Pradesh", "UP"), "10": ("Bihar", "BR"), "11": ("Sikkim", "SK"),
    "12": ("Arunachal Pradesh", "AR"), "13": ("Nagaland", "NL"), "14": ("Manipur", "MN"), "15": ("Mizoram", "MZ"),
    "16": ("Tripura", "TR"), "17": ("Meghalaya", "ML"), "18": ("Assam", "AS"), "19": ("West Bengal", "WB"),
    "20": ("Jharkhand", "JH"), "21": ("Odisha", "OR"), "22": ("Chhattisgarh", "CG"), "23": ("Madhya Pradesh", "MP"),
    "24": ("Gujarat", "GJ"), "26": ("Dadra and Nagar Haveli and Daman and Diu", "DN"), "27": ("Maharashtra", "MH"),
    "29": ("Karnataka", "KA"), "30": ("Goa", "GA"), "31": ("Lakshadweep", "LD"), "32": ("Kerala", "KL"),
    "33": ("Tamil Nadu", "TN"), "34": ("Puducherry", "PY"), "35": ("Andaman and Nicobar", "AN"),
    "36": ("Telangana", "TS"), "37": ("Andhra Pradesh", "AP"), "38": ("Ladakh", "LA"),
}


def gstin_checksum_ok(gstin: str) -> bool:
    total = 0
    for i, ch in enumerate(gstin[:14]):
        v = _ALPHABET.index(ch) * (1 if i % 2 == 0 else 2)
        total += v // 36 + v % 36
    return _ALPHABET[(36 - total % 36) % 36] == gstin[14]


def normalize_gstin(v: str) -> str:
    v = re.sub(r"\s+", "", v).upper()
    if len(v) != 15 or not GSTIN_RE.match(v):
        raise ValueError("GSTIN must be 15 characters, e.g. 03ABCDE1234F1Z5")
    if v[:2] not in STATES:
        raise ValueError("GSTIN starts with an unknown state code")
    if not gstin_checksum_ok(v):
        raise ValueError("GSTIN check digit is wrong. Re-check for a typo")
    return v


def state_from_gstin(gstin: str) -> tuple[str, str] | None:
    return STATES.get(gstin[:2])


def _s(v) -> str:
    return " ".join(str(v).split()) if v not in (None, "") else ""


def parse_taxpayer(data: dict) -> dict | None:
    """Tolerant parser for the common GST-search response shape (taxpayerInfo / data wrappers)."""
    if not isinstance(data, dict):
        return None
    info = data.get("taxpayerInfo") or data.get("data") or data.get("result") or data
    if not isinstance(info, dict):
        return None
    legal = _s(info.get("lgnm") or info.get("legal_name") or info.get("legalName"))
    trade = _s(info.get("tradeNam") or info.get("trade_name") or info.get("tradeName"))
    if not (legal or trade):
        return None
    pr = info.get("pradr") or info.get("principal_address") or {}
    addr = pr.get("addr") if isinstance(pr, dict) and isinstance(pr.get("addr"), dict) else (pr if isinstance(pr, dict) else {})
    street = ", ".join(p for p in (_s(addr.get(k)) for k in ("bno", "flno", "bnm", "st", "locality", "loc")) if p)
    city = _s(addr.get("city") or addr.get("dst") or addr.get("loc"))
    if not street and isinstance(pr, dict) and pr.get("adr"):
        street = _s(pr["adr"])
    zip_ = _s(addr.get("pncd") or addr.get("pincode"))
    return {
        "legal_name": legal or None, "trade_name": trade or None,
        "street": street or None, "city": city or None,
        "zip": zip_ if re.fullmatch(r"\d{6}", zip_) else None,
        "status": _s(info.get("sts") or info.get("status")) or None,
    }


class GstError(Exception):
    pass


class GstClient:
    def __init__(self, url_template: str, api_key: str, key_header: str = "", *, transport=None, ttl: float = 86400):
        self._url = url_template
        self._key = api_key
        self._header = key_header.strip()
        self._http = httpx.AsyncClient(timeout=15, transport=transport, headers={"User-Agent": "BabaFaridBilling/1"})
        self._cache = TTLCache(ttl=ttl, maxsize=500)

    @property
    def configured(self) -> bool:
        return bool(self._url and self._key)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def lookup(self, gstin: str) -> dict | None:
        """Returns parsed details, None if the GSTIN is not found. Raises GstError if the provider fails."""
        if not self.configured:
            raise GstError("not_configured")
        hit = self._cache.get(gstin)
        if hit is not None:
            return hit or None
        url = self._url.replace("{gstin}", gstin).replace("{key}", self._key)
        headers = {self._header: self._key} if self._header else None
        try:
            r = await self._http.get(url, headers=headers)
        except httpx.HTTPError as e:
            raise GstError(f"GST service unreachable ({type(e).__name__})") from e
        if r.status_code in (401, 403):
            log.error("gst provider rejected the API key")
            raise GstError("GST service rejected the API key")
        if r.status_code == 429:
            raise GstError("GST service rate limit reached")
        try:
            body = r.json()
        except ValueError:
            raise GstError("GST service returned an unreadable response")
        parsed = parse_taxpayer(body) if r.status_code == 200 else None
        if parsed is None and r.status_code >= 500:
            raise GstError("GST service is down")
        self._cache.set(gstin, parsed or {})  # cache "not found" too, so typos don't burn quota
        return parsed
