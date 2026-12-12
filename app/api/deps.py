"""Umumiy bog'liqliklar: baza sessiyasi, joriy mijoz va xodim."""

from typing import Annotated, Any

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.errors import AppError, forbidden, invalid_token, user_blocked
from app.core.security import decode_token
from app.models import Role, Staff, User

DbSession = Annotated[AsyncSession, Depends(get_db)]
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _claims(credentials: HTTPAuthorizationCredentials | None, kind: str) -> dict[str, Any]:
    if credentials is None:
        raise AppError(401, "not_authenticated", "Avtorizatsiya talab qilinadi")
    claims = decode_token(credentials.credentials)
    if claims["typ"] != kind:
        raise forbidden("Bu token bilan ruxsat yo'q")
    return claims


async def current_user(credentials: Credentials, db: DbSession) -> User:
    user = await db.get(User, int(_claims(credentials, "user")["sub"]))
    if user is None:
        raise invalid_token()
    if user.is_blocked:
        raise user_blocked()
    return user


async def current_staff(credentials: Credentials, db: DbSession) -> Staff:
    claims = _claims(credentials, "staff")
    staff = await db.get(Staff, int(claims["sub"]))
    if staff is None or not staff.is_active or staff.token_version != claims.get("ver"):
        raise invalid_token()
    return staff


async def require_admin(staff: Annotated[Staff, Depends(current_staff)]) -> Staff:
    if staff.role != Role.admin:
        raise forbidden("Faqat admin uchun")
    return staff


CurrentUser = Annotated[User, Depends(current_user)]
CurrentStaff = Annotated[Staff, Depends(current_staff)]
AdminStaff = Annotated[Staff, Depends(require_admin)]


async def optional_user(credentials: Credentials, db: DbSession) -> User | None:
    """Katalog uchun: token bo'lmasa `None`; token bor-u yaroqsiz bo'lsa — 401."""
    return None if credentials is None else await current_user(credentials, db)


async def require_registered(user: CurrentUser) -> User:
    if not user.is_registered:
        raise AppError(
            403, "registration_required", "Avval ro'yxatdan o'ting: ikkinchi raqam va lokatsiya"
        )
    return user


OptionalUser = Annotated[User | None, Depends(optional_user)]
RegisteredUser = Annotated[User, Depends(require_registered)]
