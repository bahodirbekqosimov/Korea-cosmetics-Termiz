"""Parol xeshi, JWT va Telegram `initData` tekshiruvi."""

import time
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from aiogram.utils.web_app import WebAppUser, safe_parse_webapp_init_data
from pwdlib import PasswordHash

from app.core.config import get_settings
from app.core.errors import AppError, invalid_token

_hasher = PasswordHash.recommended()
_DUMMY_HASH = _hasher.hash("hisob-topilmaganda-vaqtni-tenglash-uchun")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    """Hisob topilmasa ham xesh tekshiriladi — javob vaqti login borligini oshkor qilmaydi."""
    valid = _hasher.verify(password, hashed or _DUMMY_HASH)
    return valid and hashed is not None


def create_token(subject: int, kind: str, ttl: int, version: int | None = None) -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(subject),
        "typ": kind,
        "iat": now,
        "exp": now + timedelta(seconds=ttl),
    }
    if version is not None:
        payload["ver"] = version
    return jwt.encode(payload, get_settings().jwt_secret, algorithm="HS256")


def decode_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=["HS256"],
            options={"require": ["sub", "typ", "exp"]},
        )
    except jwt.PyJWTError:
        raise invalid_token() from None


def parse_init_data(init_data: str) -> WebAppUser:
    """Telegram imzosini va `auth_date` muddatini tekshirib, foydalanuvchini qaytaradi."""
    settings = get_settings()
    invalid = AppError(401, "invalid_init_data", "Telegram ma'lumotlari tasdiqlanmadi")
    if not settings.bot_token:  # bo'sh token bilan imzoni istalgan kishi yasay oladi
        raise invalid
    try:
        data = safe_parse_webapp_init_data(settings.bot_token, init_data)
    except ValueError:
        raise invalid from None
    if data.user is None or time.time() - data.auth_date.timestamp() > settings.init_data_max_age:
        raise invalid
    return data.user
