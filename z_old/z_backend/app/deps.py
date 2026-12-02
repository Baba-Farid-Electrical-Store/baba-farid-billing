from typing import Annotated

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from .clients.havells import HavellsClient
from .clients.odoo import OdooClient
from .config import Settings
from .errors import AppError
from .gst import GstClient
from .models import User
from .security import decode_access_token

_bearer = HTTPBearer(auto_error=False)


async def get_session(request: Request):
    async with request.app.state.db.sessionmaker() as session:
        yield session


def get_odoo(request: Request) -> OdooClient:
    return request.app.state.odoo


def get_havells(request: Request) -> HavellsClient:
    return request.app.state.havells


def get_gst(request: Request) -> GstClient:
    return request.app.state.gst


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


SessionDep = Annotated[AsyncSession, Depends(get_session)]
OdooDep = Annotated[OdooClient, Depends(get_odoo)]
HavellsDep = Annotated[HavellsClient, Depends(get_havells)]
GstDep = Annotated[GstClient, Depends(get_gst)]
SettingsDep = Annotated[Settings, Depends(get_settings_dep)]


async def current_user(
    request: Request,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: SessionDep,
    settings: SettingsDep,
) -> User:
    unauth = {"WWW-Authenticate": "Bearer"}
    if creds is None:
        raise AppError(401, "not_authenticated", "Missing bearer token", headers=unauth)
    try:
        payload = decode_access_token(settings.jwt_secret.get_secret_value(), creds.credentials)
    except jwt.ExpiredSignatureError:
        raise AppError(401, "token_expired", "Access token expired", headers=unauth)
    except jwt.PyJWTError:
        raise AppError(401, "invalid_token", "Invalid access token", headers=unauth)
    user = await session.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise AppError(401, "invalid_token", "Account disabled or removed", headers=unauth)
    request.state.username = user.username  # plain string: safe to read after the DB session closes
    return user


async def require_owner(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "owner":
        raise AppError(403, "forbidden", "Owner access required")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
OwnerUser = Annotated[User, Depends(require_owner)]
