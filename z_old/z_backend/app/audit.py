import json

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from .models import AuditLog, User
from .utils import client_ip


async def audit(session: AsyncSession, request: Request, user: User | None, action: str, **detail) -> None:
    session.add(AuditLog(
        user_id=user.id if user else None,
        username=user.username if user else detail.pop("username", None),
        action=action,
        detail=json.dumps(detail, default=str),
        ip=client_ip(request, request.app.state.settings),
    ))
    await session.commit()
