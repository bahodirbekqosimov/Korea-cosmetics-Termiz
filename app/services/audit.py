"""Xodim amallari jurnali. Commit qilmaydi — chaqiruvchi servis qiladi."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog


def audit(
    db: AsyncSession,
    staff_id: int | None,
    action: str,
    entity: str,
    entity_id: int | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """`details` ga shaxsiy ma'lumot (telefon, ism, parol) yozilmaydi."""
    db.add(
        AuditLog(
            staff_id=staff_id,
            action=action,
            entity=entity,
            entity_id=entity_id,
            details=details or {},
        )
    )
