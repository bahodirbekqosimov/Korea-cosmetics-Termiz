"""Bot xabarlari (API'dan commit'dan keyin BackgroundTasks bilan): mijozga — buyurtma holati,
admin guruhiga — yangi buyurtma. Xato logga yoziladi (matnsiz), qayta urinilmaydi."""

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from sqlalchemy import func, select

from app.bot.texts import ADMIN_CUSTOMER_CANCELLED, ADMIN_NEW_ORDER, money, t
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import Order, OrderItem, OrderStatus, User

logger = logging.getLogger(__name__)


async def send(chat_id: int, text: str) -> None:
    token = get_settings().bot_token
    if not token:
        return
    bot = Bot(token)
    try:
        await bot.send_message(chat_id, text)
    except TelegramAPIError as error:
        logger.warning("Telegram xabari yuborilmadi (chat %s): %s", chat_id, type(error).__name__)
    finally:
        await bot.session.close()


async def _load(order_id: int) -> tuple[Order, User, int] | None:
    async with SessionLocal() as db:
        count = select(func.count(OrderItem.id)).where(OrderItem.order_id == Order.id)
        stmt = (
            select(Order, User, count.scalar_subquery())
            .join(User, User.id == Order.user_id)
            .where(Order.id == order_id)
        )
        row = (await db.execute(stmt)).first()
    return tuple(row) if row else None


def _reason(text: str | None, lang: str) -> str:
    return t("reason", lang, text=text) if text else ""


async def order_status_changed(order_id: int) -> None:
    """Mijozga: tasdiqlandi, yo'lda, yetkazildi yoki bekor qilindi."""
    loaded = await _load(order_id)
    if loaded is None or loaded[0].status == OrderStatus.new:
        return
    order, user, _ = loaded
    params = {"id": str(order.id), "reason": _reason(order.cancel_reason, user.language)}
    await send(user.telegram_id, t(f"order_{order.status}", user.language, **params))


async def new_order(order_id: int) -> None:
    chat_id = get_settings().admin_chat_id
    loaded = await _load(order_id)
    if chat_id is None or loaded is None:
        return
    order, _, count = loaded
    panel = get_settings().admin_panel_url
    text = ADMIN_NEW_ORDER.format(
        id=order.id,
        name=order.full_name,
        phone=order.phone,
        phone2=f", {order.phone2}" if order.phone2 else "",
        total=money(order.total),
        count=count,
        location=f"\n📍 {order.map_url}" if order.map_url else "",
        comment=f"\n💬 {order.comment}" if order.comment else "",
        link=f"{panel.rstrip('/')}/orders/{order.id}" if panel else "",
    )
    await send(chat_id, text.strip())


async def cancelled_by_customer(order_id: int) -> None:
    chat_id = get_settings().admin_chat_id
    loaded = await _load(order_id)
    if chat_id is None or loaded is None:
        return
    order = loaded[0]
    reason = f"\nSabab: {order.cancel_reason}" if order.cancel_reason else ""
    await send(chat_id, ADMIN_CUSTOMER_CANCELLED.format(id=order.id, reason=reason))
