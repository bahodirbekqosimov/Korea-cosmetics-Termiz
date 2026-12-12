"""Baza ulanishi, sessiya va modellar uchun umumiy asos."""

from collections.abc import AsyncIterator
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, ClassVar

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Identity, MetaData, func
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, mapped_column
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

_settings = get_settings()
# Testlarda har test o'z event loop'ida ishlashi mumkin — ulanishlar havzasi kerak emas
_engine_options: dict[str, Any] = (
    {"poolclass": NullPool} if _settings.environment == "test" else {"pool_pre_ping": True}
)
engine = create_async_engine(_settings.database_url, **_engine_options)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map: ClassVar[dict[Any, Any]] = {datetime: DateTime(timezone=True)}


IntPK = Annotated[int, mapped_column(BigInteger, Identity(), primary_key=True)]
CreatedAt = Annotated[datetime, mapped_column(server_default=func.now())]


def enum_check(column: str, enum: type[StrEnum]) -> CheckConstraint:
    """Ustun faqat `enum` qiymatlarini qabul qilsin (TEXT + CHECK)."""
    values = ", ".join(f"'{item.value}'" for item in enum)
    return CheckConstraint(f"{column} IN ({values})", name=column)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
