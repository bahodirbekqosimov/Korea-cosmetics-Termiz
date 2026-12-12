"""Admin: bot adminlari (Telegram ID) va mijozlarga e'lonlar (faqat admin)."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import AdminStaff, DbSession
from app.schemas.bot import BotAdminIn, BotAdminOut, BroadcastIn, BroadcastOut
from app.schemas.common import Page, Pagination
from app.services import bot_admins, broadcasts

router = APIRouter(tags=["Admin: bot va e'lonlar"])


@router.get("/bot-admins", response_model=list[BotAdminOut])
async def list_bot_admins(_: AdminStaff, db: DbSession) -> list[BotAdminOut]:
    return [BotAdminOut.model_validate(a) for a in await bot_admins.list_admins(db)]


@router.post("/bot-admins", response_model=BotAdminOut, status_code=201)
async def add_bot_admin(body: BotAdminIn, admin: AdminStaff, db: DbSession) -> BotAdminOut:
    """Botdagi admin menyusiga (hisobot, Excel, e'lon) ruxsat. ID ni bot /id buyrug'i beradi."""
    return BotAdminOut.model_validate(await bot_admins.add_admin(db, body, admin.id))


@router.delete("/bot-admins/{admin_id}", status_code=204)
async def delete_bot_admin(admin_id: int, admin: AdminStaff, db: DbSession) -> None:
    await bot_admins.delete_admin(db, admin_id, admin.id)


@router.get("/broadcasts", response_model=Page[BroadcastOut])
async def list_broadcasts(
    page: Annotated[Pagination, Query()], _: AdminStaff, db: DbSession
) -> Page[BroadcastOut]:
    items, total = await broadcasts.list_broadcasts(db, page.limit, page.offset)
    return Page(items=items, total=total)


@router.post("/broadcasts", response_model=BroadcastOut, status_code=201)
async def create_broadcast(body: BroadcastIn, admin: AdminStaff, db: DbSession) -> BroadcastOut:
    """Barcha mijozlarga (bloklanganlardan tashqari); worker yuboradi, holati — ro'yxatda."""
    broadcast = await broadcasts.create_broadcast(
        db, text=body.text, image_id=body.image_id, staff_id=admin.id
    )
    return broadcasts.broadcast_out(broadcast)


@router.post("/broadcasts/{broadcast_id}/cancel", response_model=BroadcastOut)
async def cancel_broadcast(broadcast_id: int, admin: AdminStaff, db: DbSession) -> BroadcastOut:
    return broadcasts.broadcast_out(await broadcasts.cancel_broadcast(db, broadcast_id, admin.id))
