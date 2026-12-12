"""Bot: adminlar ro'yxati (Telegram ID) va mijozlarga e'lonlar navbati."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, ForeignKey, String, Text
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, CreatedAt, IntPK, enum_check


class BroadcastStatus(StrEnum):
    pending = "pending"
    sending = "sending"
    done = "done"
    cancelled = "cancelled"


class BotAdmin(Base):
    """Botda admin menyusidan foydalanadiganlar (hisobot, Excel, e'lon)."""

    __tablename__ = "bot_admins"

    id: Mapped[IntPK]
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[CreatedAt]


class Broadcast(Base):
    """E'lon: dashboard'dan (matn, rasm) yoki botdan (admin xabarining nusxasi).
    Worker mijozlarga `id` tartibida yuboradi; `last_user_id` — qayerga yetgani."""

    __tablename__ = "broadcasts"
    __table_args__ = (enum_check("status", BroadcastStatus),)

    id: Mapped[IntPK]
    text: Mapped[str | None] = mapped_column(Text)
    image_id: Mapped[int | None] = mapped_column(ForeignKey("media.id", ondelete="SET NULL"))
    source_chat_id: Mapped[int | None] = mapped_column(BigInteger)
    source_message_id: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(12), server_default=BroadcastStatus.pending.value)
    total: Mapped[int] = mapped_column(server_default=sql_text("0"))
    sent: Mapped[int] = mapped_column(server_default=sql_text("0"))
    failed: Mapped[int] = mapped_column(server_default=sql_text("0"))
    last_user_id: Mapped[int] = mapped_column(BigInteger, server_default=sql_text("0"))
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"))
    telegram_id: Mapped[int | None] = mapped_column(BigInteger)  # botdan yuborgan admin
    created_at: Mapped[CreatedAt]
    finished_at: Mapped[datetime | None]
