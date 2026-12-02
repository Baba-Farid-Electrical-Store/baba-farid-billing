import asyncio
import logging
import time
import uuid
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import delete
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .clients.havells import HavellsClient
from .clients.odoo import OdooAuthError, OdooClient, OdooError, OdooUnavailable
from .config import Settings, get_settings
from .db import Database
from .gst import GstClient
from .errors import AppError
from .logging_conf import request_id_var, setup_logging
from .models import IdempotencyKey, LoginFailure, RefreshToken, utcnow
from .routers import auth, customers, health, internal, invoices, products, users
from .throttle import FailureThrottle

log = logging.getLogger("app")


def _err(status: int, code: str, message: str, headers: dict | None = None, **extra) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message, **extra}}, status_code=status, headers=headers)


async def run_cleanup(app: FastAPI) -> None:
    """Drop expired sessions, stale idempotency rows and old login failures."""
    async with app.state.db.sessionmaker() as s:
        now = utcnow()
        await s.execute(delete(RefreshToken).where(RefreshToken.expires_at < now - timedelta(days=7)))
        await s.execute(delete(IdempotencyKey).where(IdempotencyKey.created_at < now - timedelta(days=2)))
        await s.execute(delete(IdempotencyKey).where(
            IdempotencyKey.status == "pending", IdempotencyKey.created_at < now - timedelta(minutes=15)))
        await s.execute(delete(LoginFailure).where(LoginFailure.created_at < now - timedelta(days=1)))
        await s.commit()


async def _maintenance(app: FastAPI) -> None:
    """Long-running deployments only (Docker/PC): cleanup every 6 hours. On Vercel a cron calls /internal/cleanup."""
    while True:
        try:
            await run_cleanup(app)
        except Exception:  # noqa: BLE001
            log.exception("maintenance failed")
        await asyncio.sleep(6 * 3600)


def _build_state(app: FastAPI, settings: Settings) -> None:
    app.state.settings = settings
    app.state.db = Database(settings.database_url, serverless=settings.serverless)
    app.state.odoo = OdooClient(settings.odoo_url, settings.odoo_db, settings.odoo_api_key.get_secret_value(),
                                settings.odoo_timeout, extra_headers=_gate_headers(settings))
    app.state.havells = HavellsClient(settings.havells_base_url, settings.havells_user,
                                      settings.havells_pass.get_secret_value())
    app.state.gst = GstClient(settings.gst_api_url, settings.gst_api_key.get_secret_value(),
                              settings.gst_api_key_header)
    app.state.throttle_user = FailureThrottle(settings.login_max_failures, settings.login_window_seconds, "u:")
    app.state.throttle_ip = FailureThrottle(settings.login_max_failures * 4, settings.login_window_seconds, "i:")


def _gate_headers(settings: Settings) -> dict[str, str]:
    s = settings.tunnel_secret.get_secret_value()
    return {"X-Tunnel-Secret": s} if s else {}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    setup_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.serverless:
            # Vercel: state is built per event loop on the first request (see request_context); nothing runs in the background.
            app.state.settings = settings
            app.state.loop = None
            yield
            return
        _build_state(app, settings)
        await app.state.db.create_all()
        task = asyncio.create_task(_maintenance(app))
        log.info("started", extra={"fields": {"version": __version__, "env": settings.app_env}})
        try:
            yield
        finally:
            task.cancel()
            await app.state.odoo.aclose()
            await app.state.havells.aclose()
            await app.state.gst.aclose()
            await app.state.db.dispose()

    docs = settings.docs_enabled
    app = FastAPI(
        title="Baba Farid Invoicing API", version=__version__, lifespan=lifespan,
        docs_url="/docs" if docs else None, redoc_url=None, openapi_url="/openapi.json" if docs else None,
    )

    if settings.cors_list:
        app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_methods=["*"],
                           allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
                           expose_headers=["Idempotent-Replay"])
    if settings.host_list != ["*"]:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.host_list)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        if settings.serverless:
            # HTTP clients and DB connections are tied to the event loop that made them. A serverless host may
            # run each invocation on a new loop, so rebuild them whenever the loop changes (cheap, no network).
            loop = asyncio.get_running_loop()
            if getattr(app.state, "loop", None) is not loop:
                _build_state(app, settings)
                app.state.loop = loop
        rid = (request.headers.get("x-request-id") or uuid.uuid4().hex)[:64]
        token = request_id_var.set(rid)
        start = time.perf_counter()
        try:
            cl = request.headers.get("content-length")
            if cl and cl.isdigit() and int(cl) > settings.max_body_bytes:
                response = _err(413, "payload_too_large", "Request body too large")
            else:
                response = await call_next(request)
            response.headers["X-Request-ID"] = rid
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers.setdefault("Cache-Control", "no-store")
            if settings.is_production:
                response.headers["Strict-Transport-Security"] = "max-age=31536000"
            if request.url.path not in ("/healthz", "/readyz"):
                log.info("request", extra={"fields": {
                    "method": request.method, "path": request.url.path, "status": response.status_code,
                    "ms": round((time.perf_counter() - start) * 1000, 1), "user": getattr(request.state, "username", None)}})
            return response
        finally:
            request_id_var.reset(token)

    # ---- error handling: every error is {"error": {"code", "message"}}
    @app.exception_handler(AppError)
    async def _app_error(_, e: AppError):
        return _err(e.status, e.code, e.message, e.headers)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_, e: StarletteHTTPException):
        return _err(e.status_code, "http_error", str(e.detail), getattr(e, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def _validation(_, e: RequestValidationError):
        details = [{"field": ".".join(str(p) for p in err["loc"] if p != "body"), "message": err["msg"]}
                   for err in e.errors()]
        return _err(422, "validation_error", "Invalid request", details=details)

    @app.exception_handler(OdooUnavailable)
    async def _odoo_down(_, e):
        return _err(503, "odoo_unavailable", "Odoo is not reachable. Is the Odoo server running?")

    @app.exception_handler(OdooAuthError)
    async def _odoo_auth(_, e):
        log.error("odoo auth error: %s", e)
        return _err(502, "odoo_auth", "The backend's Odoo API key was rejected. Contact the administrator.")

    @app.exception_handler(OdooError)
    async def _odoo_error(_, e):
        return _err(502, "odoo_error", str(e))

    @app.exception_handler(Exception)
    async def _unhandled(_, e: Exception):
        log.exception("unhandled error")
        return _err(500, "internal_error", "Something went wrong on the server")

    for r in (health.router, internal.router, auth.router, users.router, products.router, customers.router, invoices.router):
        app.include_router(r)
    return app


def app_factory() -> FastAPI:  # uvicorn app.main:app_factory --factory
    return create_app()
