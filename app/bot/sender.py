"""Bot xabarlari (API'dan commit'dan keyin BackgroundTasks bilan, bot va worker'dan ham):
mijozga — buyurtma holati, admin guruhiga — yangi buyurtma (tugmalar bilan) va uning holati.
Xato logga yoziladi (matnsiz), qayta urinilmaydi."""

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import InlineKeyboardMarkup
from sqlalchemy import func, select, update

from app.bot.texts import ADMIN_CUSTOMER_CANCELLED, t
from app.bot.views import order_keyboard, order_text
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import Order, OrderItem, OrderStatus, User

logger = logging.getLogger(__name__)


def _warn(action: str, chat_id: int, error: TelegramAPIError) -> None:
    logger.warning("Telegram xabari %s (chat %s): %s", action, chat_id, type(error).__name__)


async def send(chat_id: int, text: str, markup: InlineKeyboardMarkup | None = None) -> int | None:
    """Xabar yuboradi va uning `message_id` sini qaytaradi (yuborilmasa `None`)."""
    token = get_settings().bot_token
    if not token:
        return None
    bot = Bot(token)
    try:
        return (await bot.send_message(chat_id, text, reply_markup=markup)).message_id
    except TelegramAPIError as error:
        _warn("yuborilmadi", chat_id, error)
        return None
    finally:
        await bot.session.close()


async def edit(
    chat_id: int, message_id: int, text: str, markup: InlineKeyboardMarkup | None = None
) -> None:
    """Xabar matni va tugmalarini almashtiradi; `markup=None` — tugmalar olib tashlanadi."""
    token = get_settings().bot_token
    if not token:
        return
    bot = Bot(token)
    try:
        await bot.edit_message_text(
            text=text, chat_id=chat_id, message_id=message_id, reply_markup=markup
        )
    except TelegramAPIError as error:
        if "not modified" not in str(error):
            _warn("tahrirlanmadi", chat_id, error)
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
    """Admin guruhiga "Qabul qilish / Bekor qilish" tugmalari bilan; xabar raqami saqlanadi."""
    chat_id = get_settings().admin_chat_id
    loaded = await _load(order_id)
    if chat_id is None or loaded is None:
        return
    order, _, count = loaded
    message_id = await send(chat_id, order_text(order, count), order_keyboard(order))
    if message_id is not None:
        async with SessionLocal() as db:
            stmt = update(Order).where(Order.id == order_id).values(admin_message_id=message_id)
            await db.execute(stmt)
            await db.commit()


async def refresh_order_message(order_id: int, actor: str | None = None) -> None:
    """Guruhdagi xabarda holat qatori va tugmalar joriy holatga moslanadi."""
    chat_id = get_settings().admin_chat_id
    loaded = await _load(order_id)
    if chat_id is None or loaded is None or loaded[0].admin_message_id is None:
        return
    order, _, count = loaded
    text, keyboard = order_text(order, count, actor), order_keyboard(order)
    await edit(chat_id, order.admin_message_id, text, keyboard)


async def cancelled_by_customer(order_id: int) -> None:
    chat_id = get_settings().admin_chat_id
    loaded = await _load(order_id)
    if chat_id is None or loaded is None:
        return
    order = loaded[0]
    reason = f"\nSabab: {order.cancel_reason}" if order.cancel_reason else ""
    await send(chat_id, ADMIN_CUSTOMER_CANCELLED.format(id=order.id, reason=reason))
