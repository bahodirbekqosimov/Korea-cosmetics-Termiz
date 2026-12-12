"""Mijozlar — Telegram foydalanuvchilari."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, Double, String, false, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, CreatedAt, IntPK, enum_check


class Language(StrEnum):
    uz = "uz"
    ru = "ru"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (enum_check("language", Language),)

    id: Mapped[IntPK]
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    full_name: Mapped[str] = mapped_column(String(128))
    username: Mapped[str | None] = mapped_column(String(32))
    phone: Mapped[str | None] = mapped_column(String(16), unique=True)
    phone2: Mapped[str | None] = mapped_column(String(16))
    latitude: Mapped[float | None] = mapped_column(Double)
    longitude: Mapped[float | None] = mapped_column(Double)
    photo_url: Mapped[str | None] = mapped_column(String(512))
    language: Mapped[str] = mapped_column(String(2), server_default=Language.uz.value)
    is_blocked: Mapped[bool] = mapped_column(server_default=false())
    created_at: Mapped[CreatedAt]
    last_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())

    @property
    def location(self) -> dict[str, float] | None:
        if self.latitude is None or self.longitude is None:
            return None
        return {"latitude": self.latitude, "longitude": self.longitude}

    @property
    def is_registered(self) -> bool:
        """Sevimlilar, savat, buyurtma va sharh uchun: ikkala raqam va lokatsiya bor."""
        return bool(self.phone and self.phone2 and self.location)
