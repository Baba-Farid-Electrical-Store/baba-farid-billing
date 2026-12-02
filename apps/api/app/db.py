from pathlib import Path

from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool


class Base(DeclarativeBase):
    pass


def normalize_url(url: str) -> str:
    """Accept the URL exactly as Neon/Supabase/Vercel print it and make it work with asyncpg."""
    for old in ("postgresql://", "postgres://"):
        if url.startswith(old):
            url = "postgresql+asyncpg://" + url[len(old):]
    if url.startswith("postgresql+asyncpg://") and "?" in url:
        base, query = url.split("?", 1)
        keep = []
        for part in query.split("&"):
            k, _, v = part.partition("=")
            if k == "sslmode":
                keep.append("ssl=" + v)  # asyncpg spells it ssl=
            elif k not in ("channel_binding", "options"):
                keep.append(part)
        url = base + ("?" + "&".join(keep) if keep else "")
    return url


class Database:
    def __init__(self, url: str, *, serverless: bool = False):
        url = normalize_url(url)
        is_sqlite = url.startswith("sqlite")
        if is_sqlite and ":memory:" not in url:
            Path(url.split("///", 1)[1]).parent.mkdir(parents=True, exist_ok=True)
        # Serverless: a pool would outlive its event loop between invocations, so open a fresh connection per
        # request and let Neon's pooler (the "-pooler" host) do the pooling.
        extra = {"poolclass": NullPool} if serverless and not is_sqlite else {"pool_pre_ping": True}
        self.engine = create_async_engine(url, **extra)
        if is_sqlite:

            @event.listens_for(self.engine.sync_engine, "connect")
            def _pragmas(dbapi_conn, _record):
                cur = dbapi_conn.cursor()
                cur.execute("PRAGMA journal_mode=WAL")
                cur.execute("PRAGMA foreign_keys=ON")
                cur.execute("PRAGMA busy_timeout=5000")
                cur.close()

        self.sessionmaker = async_sessionmaker(self.engine, expire_on_commit=False)

    async def create_all(self) -> None:
        from . import models  # noqa: F401  (register tables)

        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async def ping(self) -> None:
        from sqlalchemy import text

        async with self.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    async def dispose(self) -> None:
        await self.engine.dispose()
