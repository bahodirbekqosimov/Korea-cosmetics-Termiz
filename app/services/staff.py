"""Xodimlar: kirish, parolni almashtirish va boshqaruv."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, not_found
from app.core.redis import rate_limit
from app.core.security import create_token, hash_password, verify_password
from app.models import Role, Staff
from app.schemas.staff import StaffCreateIn
from app.services.audit import audit


def issue_token(staff: Staff) -> str:
    return create_token(staff.id, "staff", get_settings().staff_token_ttl, staff.token_version)


async def login(db: AsyncSession, username: str, password: str, ip: str) -> tuple[str, Staff]:
    await rate_limit(f"staff-login:{username}:{ip}", limit=5, window=15 * 60)
    staff = await db.scalar(select(Staff).where(Staff.username == username))
    password_ok = verify_password(password, staff.password_hash if staff else None)
    if staff is None or not password_ok or not staff.is_active:
        raise AppError(401, "invalid_credentials", "Login yoki parol noto'g'ri")
    return issue_token(staff), staff


async def change_password(db: AsyncSession, staff: Staff, old: str, new: str) -> str:
    """Yangi parol o'rnatiladi, eski tokenlar bekor bo'ladi, yangi token qaytadi."""
    if not verify_password(old, staff.password_hash):
        raise AppError(400, "wrong_password", "Joriy parol noto'g'ri")
    staff.password_hash = hash_password(new)
    staff.token_version += 1
    audit(db, staff.id, "staff.password", "staff", staff.id)
    await db.commit()
    return issue_token(staff)


async def list_staff(db: AsyncSession) -> list[Staff]:
    return list(await db.scalars(select(Staff).order_by(Staff.id)))


async def create_staff(db: AsyncSession, data: StaffCreateIn, actor_id: int | None) -> Staff:
    staff = Staff(
        username=data.username,
        full_name=data.full_name,
        role=data.role,
        password_hash=hash_password(data.password),
    )
    db.add(staff)
    try:
        await db.flush()
    except IntegrityError:
        raise AppError(409, "conflict", "Bu login band") from None
    audit(db, actor_id, "staff.create", "staff", staff.id, {"role": data.role})
    await db.commit()
    return staff


async def update_staff(
    db: AsyncSession, actor: Staff, staff_id: int, changes: dict[str, Any]
) -> Staff:
    staff = await db.get(Staff, staff_id)
    if staff is None:
        raise not_found("Xodim topilmadi")
    demoting = changes.get("role", Role.admin) != Role.admin
    if staff.id == actor.id and (changes.get("is_active") is False or demoting):
        raise AppError(409, "self_action", "O'zingizni o'chira yoki rolingizni pasaytira olmaysiz")
    password = changes.pop("password", None)
    if password:
        staff.password_hash = hash_password(password)
    for field, value in changes.items():
        setattr(staff, field, value)
    if password or changes.get("is_active") is False:
        staff.token_version += 1  # eski tokenlar bekor bo'ladi
    fields = sorted([*changes, *(["password"] if password else [])])
    audit(db, actor.id, "staff.update", "staff", staff.id, {"fields": fields})
    await db.commit()
    return staff
