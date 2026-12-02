from datetime import timedelta

from sqlalchemy import delete, func, select

from .errors import AppError
from .models import LoginFailure, utcnow


class FailureThrottle:
    """Sliding-window limiter for failed logins, stored in the database so every serverless instance sees the same counts."""

    def __init__(self, max_failures: int, window_seconds: int, prefix: str = ""):
        self.max = max_failures
        self.window = window_seconds
        self.prefix = prefix

    def _k(self, key: str) -> str:
        return (self.prefix + key)[:160]

    async def check(self, session, key: str) -> None:
        since = utcnow() - timedelta(seconds=self.window)
        n, first = (await session.execute(
            select(func.count(), func.min(LoginFailure.created_at)).where(
                LoginFailure.key == self._k(key), LoginFailure.created_at >= since))).one()
        if n >= self.max:
            retry = max(1, int(self.window - (utcnow() - first).total_seconds()))
            raise AppError(429, "too_many_attempts", "Too many failed attempts. Try again later.",
                           headers={"Retry-After": str(retry)})

    async def fail(self, session, key: str) -> None:
        session.add(LoginFailure(key=self._k(key)))
        await session.flush()

    async def reset(self, session, key: str) -> None:
        await session.execute(delete(LoginFailure).where(LoginFailure.key == self._k(key)))
