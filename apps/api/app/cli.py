"""Admin commands:  python -m app.cli init-db | create-user NAME --role owner|staff | reset-password NAME | list-users"""
import argparse
import asyncio
import getpass
import sys

from sqlalchemy import select

from .config import get_settings
from .db import Database
from .models import User
from .schemas import UserCreate
from .security import hash_password


def _ask_password() -> str:
    pw = getpass.getpass("Password (min 10 characters): ")
    if pw != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match")
    if len(pw) < 10:
        sys.exit("Password must be at least 10 characters")
    return pw


async def _run(args) -> None:
    db = Database(get_settings().database_url)  # run from your PC: DATABASE_URL points at Neon
    async with db.sessionmaker() as s:
        if args.cmd == "list-users":
            for u in (await s.execute(select(User).order_by(User.id))).scalars():
                print(f"{u.id:>3}  {u.username:<20} {u.role:<6} {'active' if u.is_active else 'DISABLED'}")
        elif args.cmd == "create-user":
            data = UserCreate(username=args.username, password=_ask_password(), role=args.role)
            if (await s.execute(select(User).where(User.username == data.username))).scalar_one_or_none():
                sys.exit("That username already exists")
            s.add(User(username=data.username, role=data.role, password_hash=hash_password(data.password)))
            await s.commit()
            print(f"Created {data.role} '{data.username}'")
        elif args.cmd == "reset-password":
            user = (await s.execute(select(User).where(User.username == args.username.lower()))).scalar_one_or_none()
            if not user:
                sys.exit("No such user")
            user.password_hash = hash_password(_ask_password())
            await s.commit()
            print("Password updated (existing sessions stay valid until they expire; disable and re-enable the user to force logout)")
    await db.dispose()


def main() -> None:
    p = argparse.ArgumentParser(prog="app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-user")
    c.add_argument("username")
    c.add_argument("--role", choices=["owner", "staff"], default="staff")
    r = sub.add_parser("reset-password")
    r.add_argument("username")
    sub.add_parser("list-users")
    sub.add_parser("init-db")
    args = p.parse_args()
    if args.cmd == "init-db":
        from .migrate import upgrade

        upgrade()  # same as `alembic upgrade head`; safe to repeat
        print("Database schema is up to date")
        return
    asyncio.run(_run(args))


if __name__ == "__main__":
    main()
