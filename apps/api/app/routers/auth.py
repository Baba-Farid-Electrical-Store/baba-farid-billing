from datetime import timedelta

from fastapi import APIRouter, Request, Response
from sqlalchemy import select, update
from starlette.concurrency import run_in_threadpool

from ..audit import audit
from ..config import Settings
from ..deps import CurrentUser, SessionDep, SettingsDep
from ..errors import AppError
from ..models import RefreshToken, User, utcnow
from ..schemas import LoginIn, PasswordChange, RefreshIn, TokenOut, UserOut
from ..security import (DUMMY_HASH, create_access_token, hash_password, hash_token,
                        new_refresh_token, verify_password)
from ..utils import client_ip

router = APIRouter(prefix="/auth", tags=["auth"])


async def revoke_all(session, user_id: int) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow()))
    await session.commit()


async def issue_tokens(session, settings: Settings, user: User) -> TokenOut:
    raw = new_refresh_token()
    session.add(RefreshToken(
        user_id=user.id, token_hash=hash_token(raw),
        expires_at=utcnow() + timedelta(days=settings.refresh_token_days)))
    await session.commit()
    return TokenOut(
        access_token=create_access_token(
            settings.jwt_secret.get_secret_value(), user.id, user.role, settings.access_token_minutes),
        refresh_token=raw,
        expires_in=settings.access_token_minutes * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/login", response_model=TokenOut)
async def login(body: LoginIn, request: Request, session: SessionDep, settings: SettingsDep):
    st = request.app.state
    ip = client_ip(request, settings)
    username = body.username.strip().lower()
    ukey = f"{ip}|{username}"
    await st.throttle_user.check(session, ukey)
    await st.throttle_ip.check(session, ip)

    user = (await session.execute(select(User).where(User.username == username))).scalar_one_or_none()
    ok = await run_in_threadpool(verify_password, user.password_hash if user else DUMMY_HASH, body.password)
    if not (user and ok and user.is_active):
        await st.throttle_user.fail(session, ukey)
        await st.throttle_ip.fail(session, ip)
        await audit(session, request, None, "login_failed", username=username)
        await session.commit()  # the failure must be saved even though we raise
        raise AppError(401, "invalid_credentials", "Wrong username or password")

    await st.throttle_user.reset(session, ukey)
    user.last_login_at = utcnow()
    tokens = await issue_tokens(session, settings, user)
    await audit(session, request, user, "login")
    return tokens


@router.post("/refresh", response_model=TokenOut)
async def refresh(body: RefreshIn, request: Request, session: SessionDep, settings: SettingsDep):
    row = (await session.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(body.refresh_token))
    )).scalar_one_or_none()
    if row is None:
        raise AppError(401, "invalid_refresh_token", "Invalid refresh token")
    if row.revoked_at is not None:
        # A rotated token came back: assume it leaked and end every session of this user.
        await revoke_all(session, row.user_id)
        await audit(session, request, None, "refresh_token_reuse", user_id=row.user_id)
        raise AppError(401, "refresh_token_reused", "Session ended for safety. Please log in again.")
    if row.expires_at < utcnow():
        raise AppError(401, "refresh_token_expired", "Session expired. Please log in again.")
    user = await session.get(User, row.user_id)
    if user is None or not user.is_active:
        raise AppError(401, "invalid_refresh_token", "Account disabled or removed")
    row.revoked_at = utcnow()
    return await issue_tokens(session, settings, user)


@router.post("/logout", status_code=204)
async def logout(body: RefreshIn, session: SessionDep):
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(body.refresh_token), RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow()))
    await session.commit()
    return Response(status_code=204)


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser):
    return user


@router.post("/change-password", response_model=TokenOut)
async def change_password(body: PasswordChange, request: Request, user: CurrentUser,
                          session: SessionDep, settings: SettingsDep):
    if not await run_in_threadpool(verify_password, user.password_hash, body.old_password):
        raise AppError(400, "wrong_password", "Current password is incorrect")
    user.password_hash = await run_in_threadpool(hash_password, body.new_password)
    await session.commit()
    await revoke_all(session, user.id)  # signs out every other device
    await audit(session, request, user, "password_changed")
    return await issue_tokens(session, settings, user)
