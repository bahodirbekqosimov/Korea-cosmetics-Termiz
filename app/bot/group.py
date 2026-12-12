"""Admin guruhi: buyurtma xabaridagi tugmalar — qabul qilish, yetkazildi, bekor qilish (sabab
bilan). Faqat `ADMIN_CHAT_ID` guruhidan bosilgani qabul qilinadi; kim bosgani auditga yoziladi."""

from aiogram import Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import sender
from app.bot.views import OrderCb, order_keyboard, reasons_keyboard
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.errors import AppError
from app.models import Order, OrderStatus
from app.models.orders import CANCEL_REASONS
from app.schemas.orders import StatusIn
from app.services import orders

router = Router()


async def _apply(db: AsyncSession, data: OrderCb, by: dict) -> None:
    if data.action == "acc":
        await orders.accept(db, data.order_id, by)
    elif data.action == "dlv":
        body = StatusIn(status=OrderStatus.delivered, payment_method=data.arg)
        await orders.change_status(db, data.order_id, body, by=by)
    elif data.action == "rsn":
        body = StatusIn(status=OrderStatus.cancelled, reason=CANCEL_REASONS[int(data.arg)])
        await orders.change_status(db, data.order_id, body, by=by)
    else:
        raise ValueError(data.action)


@router.callback_query(OrderCb.filter())
async def order_action(callback: CallbackQuery, callback_data: OrderCb) -> None:
    message, order_id = callback.message, callback_data.order_id
    if message is None or message.chat.id != get_settings().admin_chat_id:
        await callback.answer()
        return
    if callback_data.action in ("can", "back"):  # faqat tugmalar almashadi
        if callback_data.action == "can":
            keyboard = reasons_keyboard(order_id)
        else:
            async with SessionLocal() as db:
                order = await db.get(Order, order_id)
            keyboard = order_keyboard(order) if order else None
        await message.edit_reply_markup(reply_markup=keyboard)
        await callback.answer()
        return
    user = callback.from_user
    try:
        async with SessionLocal() as db:
            await _apply(db, callback_data, {"telegram_id": user.id, "name": user.full_name})
    except (AppError, ValueError, IndexError):
        await callback.answer("Bu buyurtmaning holati allaqachon o'zgargan", show_alert=True)
        await sender.refresh_order_message(order_id)
        return
    await callback.answer("Saqlandi ✅")
    await sender.refresh_order_message(order_id, user.full_name)
    await sender.order_status_changed(order_id)
