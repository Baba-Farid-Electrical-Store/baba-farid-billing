from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from ..audit import audit
from ..deps import OwnerUser, SessionDep
from ..errors import AppError
from ..models import User
from ..schemas import UserCreate, UserOut, UserUpdate
from ..security import hash_password
from .auth import revoke_all

router = APIRouter(prefix="/users", tags=["users (owner only)"])


@router.get("", response_model=list[UserOut])
async def list_users(_: OwnerUser, session: SessionDep):
    return (await session.execute(select(User).order_by(User.username))).scalars().all()


@router.post("", response_model=UserOut, status_code=201)
async def create_user(body: UserCreate, request: Request, owner: OwnerUser, session: SessionDep):
    user = User(username=body.username, role=body.role,
                password_hash=await run_in_threadpool(hash_password, body.password))
    session.add(user)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise AppError(409, "username_taken", "That username already exists")
    await audit(session, request, owner, "user_created", new_user=user.username, role=user.role)
    return user


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(user_id: int, body: UserUpdate, request: Request, owner: OwnerUser, session: SessionDep):
    user = await session.get(User, user_id)
    if user is None:
        raise AppError(404, "user_not_found", "User not found")
    if user.id == owner.id and (body.is_active is False or body.role == "staff"):
        raise AppError(400, "cannot_lock_self_out", "You can't deactivate or demote yourself")
    if body.role is not None:
        user.role = body.role
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.password is not None:
        user.password_hash = await run_in_threadpool(hash_password, body.password)
    await session.commit()
    if body.password is not None or body.is_active is False:
        await revoke_all(session, user.id)
    await audit(session, request, owner, "user_updated", target=user.username,
                changed=[k for k, v in body.model_dump().items() if v is not None and k != "password"]
                + (["password"] if body.password else []))
    return user
