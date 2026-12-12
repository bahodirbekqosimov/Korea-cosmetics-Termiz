"""Xodimlar (admin, operator) va ularning amallari jurnali."""

from enum import StrEnum
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, String, text, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, CreatedAt, IntPK, enum_check


class Role(StrEnum):
    admin = "admin"
    operator = "operator"


class Staff(Base):
    __tablename__ = "staff"
    __table_args__ = (enum_check("role", Role),)

    id: Mapped[IntPK]
    username: Mapped[str] = mapped_column(String(32), unique=True)
    full_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16))
    is_active: Mapped[bool] = mapped_column(server_default=true())
    token_version: Mapped[int] = mapped_column(server_default=text("0"))
    created_at: Mapped[CreatedAt]


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[IntPK]
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"))
    action: Mapped[str] = mapped_column(String(64))
    entity: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[int | None] = mapped_column(BigInteger)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[CreatedAt]
