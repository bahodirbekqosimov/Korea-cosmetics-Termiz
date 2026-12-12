"""Mijoz hisobi: Telegram orqali kirish, profil va telefon raqamlari."""

from typing import Any, Protocol

from sqlalchemy import func, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, user_blocked
from app.core.redis import rate_limit
from app.core.security import create_token, parse_init_data
from app.core.timeutil import now
from app.models import Language, User
from app.services.phones import normalize_phone

__all__ = ["normalize_phone"]  # bot shu yerdan import qiladi


class TelegramProfile(Protocol):
    """aiogram `User` va Mini App `WebAppUser` — ikkalasida ham shu maydonlar bor."""

    id: int
    first_name: str
    last_name: str | None
    username: str | None
    language_code: str | None


def language_from_code(code: str | None) -> Language:
    return Language.ru if code and code.lower().startswith("ru") else Language.uz


async def upsert_user(db: AsyncSession, tg: TelegramProfile) -> User:
    """Mijozni yaratadi yoki topadi. Ism va til faqat birinchi marta Telegram'dan olinadi
    (keyin mijoz profilda o'zgartiradi); `username` va rasm har safar yangilanadi.
    Commit qilmaydi."""
    full_name = " ".join(filter(None, [tg.first_name, tg.last_name]))[:128]
    stmt = insert(User).values(
        telegram_id=tg.id,
        full_name=full_name,
        username=tg.username,
        photo_url=getattr(tg, "photo_url", None),  # faqat Mini App beradi
        language=language_from_code(tg.language_code),
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[User.telegram_id],
        set_={
            "username": stmt.excluded.username,
            "photo_url": func.coalesce(stmt.excluded.photo_url, User.photo_url),
            "last_seen_at": func.now(),
        },
    ).returning(User)
    result = await db.execute(stmt, execution_options={"populate_existing": True})
    return result.scalar_one()


async def touch_user(db: AsyncSession, tg: TelegramProfile) -> User:
    """Bot uchun: mijozni yaratadi yoki yangilaydi va saqlaydi."""
    user = await upsert_user(db, tg)
    await db.commit()
    return user


async def telegram_login(db: AsyncSession, init_data: str, ip: str) -> tuple[str, User]:
    await rate_limit(f"tg-auth:{ip}", limit=30, window=60)
    user = await upsert_user(db, parse_init_data(init_data))
    if user.is_blocked:
        raise user_blocked()
    await db.commit()
    return create_token(user.id, "user", get_settings().user_token_ttl), user


async def update_profile(db: AsyncSession, user: User, changes: dict[str, Any]) -> User:
    if "phone2" in changes and changes["phone2"] == user.phone:
        raise AppError(422, "same_phone", "Ikkinchi raqam asosiy raqamdan farq qilishi kerak")
    if location := changes.pop("location", None):
        user.latitude, user.longitude = location["latitude"], location["longitude"]
    for field, value in changes.items():
        setattr(user, field, value)
    await db.commit()
    return user


async def save_phone(db: AsyncSession, tg: TelegramProfile, phone: str) -> User:
    """Botga kelgan (Telegram tasdiqlagan) raqamni saqlaydi. Raqam boshqa hisobda bo'lsa,
    o'sha hisobdan olinadi — raqamning hozirgi egasi shu mijoz."""
    user = await upsert_user(db, tg)
    await db.execute(update(User).where(User.phone == phone, User.id != user.id).values(phone=None))
    user.phone = phone
    if user.phone2 == phone:
        user.phone2 = None
    await db.commit()
    return user


async def save_delivery_location(
    db: AsyncSession, tg: TelegramProfile, latitude: float, longitude: float
) -> User:
    """Botga yuborilgan joylashuv — keyingi buyurtmaning yangi manzili (ro'yxatdagi o'zgarmaydi)."""
    user = await upsert_user(db, tg)
    user.delivery_latitude, user.delivery_longitude = latitude, longitude
    user.delivery_location_at = now()
    await db.commit()
    return user
