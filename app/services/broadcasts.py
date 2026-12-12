"""Mijozlarga e'lonlar: yaratish (dashboard yoki bot), ro'yxat, bekor qilish va worker navbati."""

from sqlalchemy import Select, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.core.storage import image_url
from app.core.timeutil import now
from app.models import Broadcast, BroadcastStatus, User
from app.schemas.bot import BroadcastOut
from app.services.audit import audit
from app.services.catalog import require_image

ACTIVE = (BroadcastStatus.pending, BroadcastStatus.sending)


def recipients(after_user_id: int = 0) -> Select:
    """Bloklanmagan mijozlar `id` tartibida (worker shu tartibda, to'xtagan joyidan davom etadi)."""
    stmt = select(User.id, User.telegram_id, User.language).where(~User.is_blocked)
    return stmt.where(User.id > after_user_id).order_by(User.id)


async def count_recipients(db: AsyncSession) -> int:
    return await db.scalar(select(func.count()).select_from(recipients().subquery())) or 0


def broadcast_out(broadcast: Broadcast) -> BroadcastOut:
    return BroadcastOut(
        id=broadcast.id,
        text=broadcast.text,
        image=image_url(broadcast.image_id),
        from_bot=broadcast.source_message_id is not None,
        status=broadcast.status,
        total=broadcast.total,
        sent=broadcast.sent,
        failed=broadcast.failed,
        created_at=broadcast.created_at,
        finished_at=broadcast.finished_at,
    )


async def create_broadcast(
    db: AsyncSession,
    *,
    text: str | None = None,
    image_id: int | None = None,
    source: tuple[int, int] | None = None,
    staff_id: int | None = None,
    telegram_id: int | None = None,
) -> Broadcast:
    """Dashboard'dan — matn va rasm; botdan — `source` (admin xabari: chat va xabar raqami)."""
    await require_image(db, image_id)
    chat_id, message_id = source or (None, None)
    broadcast = Broadcast(
        text=text,
        image_id=image_id,
        source_chat_id=chat_id,
        source_message_id=message_id,
        staff_id=staff_id,
        telegram_id=telegram_id,
        total=await count_recipients(db),
    )
    db.add(broadcast)
    await db.flush()
    details = {"total": broadcast.total, "telegram_id": telegram_id}
    audit(db, staff_id, "broadcast.create", "broadcast", broadcast.id, details)
    await db.commit()
    return broadcast


async def list_broadcasts(
    db: AsyncSession, limit: int, offset: int
) -> tuple[list[BroadcastOut], int]:
    total = await db.scalar(select(func.count(Broadcast.id)))
    rows = await db.scalars(
        select(Broadcast).order_by(Broadcast.id.desc()).limit(limit).offset(offset)
    )
    return [broadcast_out(b) for b in rows], total or 0


async def cancel_broadcast(db: AsyncSession, broadcast_id: int, staff_id: int) -> Broadcast:
    broadcast = await db.get(Broadcast, broadcast_id, with_for_update=True)
    if broadcast is None:
        raise not_found("E'lon topilmadi")
    if broadcast.status not in ACTIVE:
        raise AppError(409, "invalid_transition", "E'lon allaqachon tugagan")
    broadcast.status, broadcast.finished_at = BroadcastStatus.cancelled, now()
    audit(db, staff_id, "broadcast.cancel", "broadcast", broadcast_id)
    await db.commit()
    return broadcast


async def claim(db: AsyncSession) -> Broadcast | None:
    """Navbatdagi e'lon `sending` holatiga o'tadi (bir vaqtda bitta)."""
    stmt = (
        select(Broadcast)
        .where(Broadcast.status == BroadcastStatus.pending)
        .order_by(Broadcast.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    broadcast = await db.scalar(stmt)
    if broadcast is not None:
        broadcast.status = BroadcastStatus.sending
        await db.commit()
    return broadcast


async def requeue_stuck(db: AsyncSession) -> None:
    """Worker to'xtab qolgan bo'lsa, yuborilayotgan e'lon `last_user_id` dan davom etadi."""
    stmt = update(Broadcast).where(Broadcast.status == BroadcastStatus.sending)
    await db.execute(stmt.values(status=BroadcastStatus.pending))
    await db.commit()


async def save_progress(
    db: AsyncSession, broadcast_id: int, last_user_id: int, sent: int, failed: int
) -> None:
    values = {
        "last_user_id": last_user_id,
        "sent": Broadcast.sent + sent,
        "failed": Broadcast.failed + failed,
    }
    await db.execute(update(Broadcast).where(Broadcast.id == broadcast_id).values(**values))
    await db.commit()


async def finish(db: AsyncSession, broadcast_id: int) -> Broadcast:
    broadcast = await db.get(Broadcast, broadcast_id, populate_existing=True)
    if broadcast.status == BroadcastStatus.sending:
        broadcast.status, broadcast.finished_at = BroadcastStatus.done, now()
        await db.commit()
    return broadcast
