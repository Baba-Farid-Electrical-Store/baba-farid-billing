"""Havells dealer-portal client: password login, cookie session reuse, cached lookups."""
import asyncio
import logging
import time

import httpx

from .cache import TTLCache

log = logging.getLogger("havells")


def _num(v) -> float | None:
    try:
        return float(str(v).replace(",", "")) if v not in (None, "") else None
    except ValueError:
        return None


class HavellsError(Exception):
    pass


class HavellsUnavailable(HavellsError):
    pass


class HavellsAuthError(HavellsError):
    pass


class HavellsClient:
    def __init__(self, base_url: str, user: str, password: str, *, transport=None,
                 product_ttl: float = 86400, suggest_ttl: float = 3600):
        self._user = user
        self._password = password
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest",
                     "User-Agent": "Mozilla/5.0"},
            timeout=20,
            transport=transport,
        )
        self._lock = asyncio.Lock()
        self._gen = 0  # bumped on every successful login; avoids duplicate re-logins under concurrency
        self._logged_in = False
        self._blocked_until = 0.0
        self._failures = 0
        self._products = TTLCache(ttl=product_ttl)
        self._suggestions = TTLCache(ttl=suggest_ttl)

    @property
    def configured(self) -> bool:
        return bool(self._user and self._password)

    def status(self) -> dict:
        return {
            "configured": self.configured,
            "logged_in": self._logged_in,
            "login_paused_seconds": max(0, int(self._blocked_until - time.monotonic())),
        }

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _ensure_login(self) -> None:
        if not self.configured:
            raise HavellsUnavailable("Havells credentials are not configured")
        async with self._lock:
            if self._logged_in:
                return
            now = time.monotonic()
            if now < self._blocked_until:
                raise HavellsUnavailable(f"Havells login paused for {int(self._blocked_until - now)}s")
            try:
                r = await self._http.post(
                    "/UserAuthentication/AuthenticateUser",
                    json={"UserId": self._user, "Password": self._password, "RememberMe": True},
                )
                data = r.json()
            except (httpx.HTTPError, ValueError) as e:
                self._blocked_until = time.monotonic() + 30
                raise HavellsUnavailable("Havells login request failed") from e
            if not isinstance(data, dict) or data.get("Result") != "User is authentic":
                # The portal counts failed attempts, so back off hard (5 min, 10 min, 20 min ... max 6 h).
                self._failures += 1
                self._blocked_until = time.monotonic() + min(300 * 2 ** (self._failures - 1), 6 * 3600)
                log.error("havells login rejected; check HAVELLS_USER / HAVELLS_PASS")
                raise HavellsAuthError("Havells rejected the login")
            self._failures = 0
            self._blocked_until = 0.0
            self._logged_in = True
            self._gen += 1
            days = data.get("DaysLeft")
            if isinstance(days, int) and days < 7:
                log.warning("havells password expires soon", extra={"fields": {"days_left": days}})

    async def _post(self, path: str, payload: dict):
        for _ in range(2):
            await self._ensure_login()
            gen = self._gen
            try:
                r = await self._http.post(path, json=payload)
            except httpx.HTTPError as e:
                raise HavellsUnavailable(f"Havells unreachable ({type(e).__name__})") from e
            rejected = (r.status_code in (301, 302, 303, 307, 308, 401, 403)
                        or "text/html" in r.headers.get("content-type", ""))
            if rejected:  # session missing or expired
                if self._gen == gen:
                    self._logged_in = False
                continue
            if r.status_code >= 500:
                raise HavellsUnavailable(f"Havells HTTP {r.status_code}")
            if r.status_code >= 400:
                raise HavellsError(f"Havells HTTP {r.status_code}")
            try:
                return r.json()
            except ValueError as e:
                raise HavellsError("Havells returned invalid JSON") from e
        raise HavellsError("Havells session rejected after login")

    async def suggest(self, prefix: str) -> list[dict]:
        key = prefix.strip().lower()
        cached = self._suggestions.get(key)
        if cached is not None:
            return cached
        data = await self._post("/BookAnOrder/GetProductSuggestionWithSKU/", {"prefix": key})
        items = [{"code": d["Value"], "label": d.get("Label") or d["Value"]}
                 for d in (data or []) if isinstance(d, dict) and d.get("Value")]
        self._suggestions.set(key, items)
        return items

    async def product(self, code: str) -> dict | None:
        """Name, image and the tax figures. The Havells price is ignored on purpose (Odoo is the source of truth);
        TotalPrice/TAX are only used to suggest the GST slab."""
        key = code.strip().lower()
        cached = self._products.get(key)
        if cached is not None:
            return cached
        data = await self._post(
            "/Order/GetProductDetails/", {"ProductId": key, "Qty": "", "IsRecommendation": "X"})
        if not data or not isinstance(data, list):
            return None
        p = data[0]
        result = {"code": p.get("ProductId") or code, "name": p.get("SHORT_TEXT"), "image": p.get("ProductImage"),
                  "total_price": _num(p.get("TotalPrice")), "tax": _num(p.get("TAX"))}
        self._products.set(key, result)
        return result
