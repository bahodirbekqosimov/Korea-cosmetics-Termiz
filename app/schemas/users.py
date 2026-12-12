"""Mijoz: Telegram orqali kirish, profil va ro'yxatdan o'tish."""

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.models import Language
from app.services.phones import normalize_phone

Phone = Annotated[str, AfterValidator(normalize_phone)]


class Location(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class SentLocation(Location):
    """Bot orqali yuborilgan yangi yetkazish manzili."""

    sent_at: datetime


class TelegramAuthIn(BaseModel):
    init_data: str = Field(min_length=1, max_length=4096)


class MeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    username: str | None
    phone: str | None
    phone2: str | None
    location: Location | None
    delivery_location: SentLocation | None
    photo_url: str | None
    language: Language
    is_registered: bool


class MePatch(BaseModel):
    """Faqat yuborilgan maydonlar o'zgaradi; null qiymat qabul qilinmaydi."""

    full_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=128)
    ] = Field(default=None)
    phone2: Phone = Field(default=None)
    location: Location = Field(default=None)
    language: Language = Field(default=None)


class UserTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: MeOut
