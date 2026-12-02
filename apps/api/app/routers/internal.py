import hmac

from fastapi import APIRouter, Request

from ..errors import AppError

router = APIRouter(prefix="/internal", tags=["internal"], include_in_schema=False)


@router.get("/cleanup")
async def cleanup(request: Request):
    """Called daily by Vercel Cron, which sends `Authorization: Bearer $CRON_SECRET`."""
    secret = request.app.state.settings.cron_secret.get_secret_value()
    given = request.headers.get("authorization", "")
    if not secret or not hmac.compare_digest(given.encode(), f"Bearer {secret}".encode()):
        raise AppError(404, "not_found", "Not found")  # don't reveal the route exists
    from ..main import run_cleanup

    await run_cleanup(request.app)
    return {"status": "ok"}
