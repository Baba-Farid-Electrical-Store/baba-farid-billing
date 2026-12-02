import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz():
    return {"status": "ok"}


@router.get("/readyz")
async def readyz(request: Request):
    st = request.app.state
    checks: dict = {}
    ok = True
    for name, coro in (("database", st.db.ping()), ("odoo", st.odoo.ping())):
        try:
            await asyncio.wait_for(coro, timeout=8)
            checks[name] = "ok"
        except Exception as e:  # noqa: BLE001
            checks[name] = f"error: {type(e).__name__}"
            ok = False
    checks["havells"] = st.havells.status()  # informational only: the app still works without Havells
    return JSONResponse({"status": "ok" if ok else "degraded", "checks": checks}, status_code=200 if ok else 503)
