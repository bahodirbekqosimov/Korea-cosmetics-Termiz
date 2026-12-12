"""Bot adminlari va mijozlarga e'lonlar."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models import BroadcastStatus

CAPTION_LIMIT = 1024  # Telegram: rasm izohi; oddiy xabar — 4096 belgi


class BotAdminIn(BaseModel):
    telegram_id: int = Field(gt=0, description="Bot /id buyrug'i ko'rsatadigan raqam")
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class BotAdminOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    telegram_id: int
    name: str
    created_at: datetime


class BroadcastIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4096)]
    image_id: int | None = None

    @model_validator(mode="after")
    def _caption(self) -> "BroadcastIn":
        if self.image_id is not None and len(self.text) > CAPTION_LIMIT:
            raise ValueError(f"Rasmli e'lon matni {CAPTION_LIMIT} belgidan oshmasin")
        return self


class BroadcastOut(BaseModel):
    id: int
    text: str | None
    image: str | None
    from_bot: bool
    status: BroadcastStatus
    total: int
    sent: int
    failed: int
    created_at: datetime
    finished_at: datetime | None
