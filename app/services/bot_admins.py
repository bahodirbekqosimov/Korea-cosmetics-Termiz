"""Bot adminlari: dashboard'da qo'shiladi va o'chiriladi; botdagi admin menyusi shularga ochiq."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import not_found
from app.models import BotAdmin
from app.schemas.bot import BotAdminIn
from app.services.audit import audit


async def is_admin(db: AsyncSession, telegram_id: int) -> bool:
    stmt = select(BotAdmin.id).where(BotAdmin.telegram_id == telegram_id)
    return await db.scalar(stmt) is not None


async def list_admins(db: AsyncSession) -> list[BotAdmin]:
    return list(await db.scalars(select(BotAdmin).order_by(BotAdmin.id)))


async def add_admin(db: AsyncSession, data: BotAdminIn, staff_id: int) -> BotAdmin:
    """Telegram ID takrorlansa — 409 `conflict` (umumiy IntegrityError ishlovchisi)."""
    admin = BotAdmin(**data.model_dump())
    db.add(admin)
    await db.flush()
    audit(db, staff_id, "bot_admin.create", "bot_admin", admin.id)
    await db.commit()
    return admin


async def delete_admin(db: AsyncSession, admin_id: int, staff_id: int) -> None:
    admin = await db.get(BotAdmin, admin_id)
    if admin is None:
        raise not_found("Bot admini topilmadi")
    await db.delete(admin)
    audit(db, staff_id, "bot_admin.delete", "bot_admin", admin_id)
    await db.commit()
