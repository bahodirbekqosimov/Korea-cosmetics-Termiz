"""Bot xabarlari ko'rinishi: do'kon tugmasi va guruhdagi buyurtma xabari (matn, holat, tugmalar).
API (BackgroundTasks), bot va worker uchun umumiy."""

import re

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from app.bot.texts import ADMIN_NEW_ORDER, money, t
from app.core.config import get_settings
from app.core.timeutil import TASHKENT
from app.models import Order, OrderStatus
from app.models.orders import CANCEL_REASONS
from app.services.excel import PAYMENT_NAMES

_START_PAYLOAD = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def shop_keyboard(
    payload: str | None = None, text: str = "open_shop"
) -> InlineKeyboardMarkup | None:
    """Mini App'ni ochadigan tugma. `/start p_12` bo'lsa, ilovaga `?start=p_12` uzatiladi."""
    url = get_settings().webapp_url
    if not url:
        return None
    if payload and _START_PAYLOAD.fullmatch(payload):
        url = f"{url}{'&' if '?' in url else '?'}start={payload}"
    button = InlineKeyboardButton(text=t(text), web_app=WebAppInfo(url=url))
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


class OrderCb(CallbackData, prefix="ord"):
    """acc — qabul qilish, dlv — yetkazildi (`arg`: cash/card), can — sabablar ro'yxati,
    rsn — shu sabab bilan bekor qilish (`arg`: raqami), back — asosiy tugmalarga qaytish."""

    action: str
    order_id: int
    arg: str = ""


def _button(text: str, action: str, order_id: int, arg: str = "") -> InlineKeyboardButton:
    data = OrderCb(action=action, order_id=order_id, arg=arg).pack()
    return InlineKeyboardButton(text=text, callback_data=data)


def order_keyboard(order: Order) -> InlineKeyboardMarkup | None:
    cancel = _button("❌ Bekor qilish", "can", order.id)
    if order.status in (OrderStatus.new, OrderStatus.confirmed):
        rows = [[_button("✅ Qabul qilish", "acc", order.id), cancel]]
    elif order.status == OrderStatus.delivering:
        cash = _button("💵 Yetkazildi — naqd", "dlv", order.id, "cash")
        card = _button("💳 Yetkazildi — karta", "dlv", order.id, "card")
        rows = [[cash, card], [cancel]]
    else:
        return None  # yakuniy holat — tugmalar olib tashlanadi
    return InlineKeyboardMarkup(inline_keyboard=rows)


def reasons_keyboard(order_id: int) -> InlineKeyboardMarkup:
    rows = [[_button(reason, "rsn", order_id, str(n))] for n, reason in enumerate(CANCEL_REASONS)]
    rows.append([_button("⬅️ Orqaga", "back", order_id)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _status_line(order: Order, actor: str | None) -> str:
    who = f" — {actor}" if actor else ""

    def clock(moment: object) -> str:
        return f" ({moment.astimezone(TASHKENT):%H:%M})" if moment else ""

    match order.status:
        case OrderStatus.confirmed:
            return f"☑️ Tasdiqlandi{who}"
        case OrderStatus.delivering:
            return f"🚚 Qabul qilindi, yetkazilmoqda{who}{clock(order.delivering_at)}"
        case OrderStatus.delivered:
            payment = PAYMENT_NAMES.get(order.payment_method or "", "").lower()
            return f"🎉 Yetkazildi ({payment}){who}{clock(order.delivered_at)}"
        case OrderStatus.cancelled:
            reason = f": {order.cancel_reason}" if order.cancel_reason else ""
            return f"❌ Bekor qilindi{reason}{who}"
    return ""


MAX_ORDER_LINES = 30  # Telegram xabari 4096 belgidan oshmasin


def _items(order: Order) -> str:
    """Har mahsulot ikki qatorda: `1) Lip Tint (Qizil)` va `   └ 3 ta × 59 000 = 177 000 so'm`."""
    lines = []
    for number, item in enumerate(order.items[:MAX_ORDER_LINES], start=1):
        price = f"{item.quantity} ta × {money(item.price)}"
        if item.quantity > 1:
            price += f" = {money(item.price * item.quantity)}"
        color = f" ({item.color})" if item.color else ""
        lines.append(f"{number}) {item.product_name}{color}\n   └ {price} so'm")
    if (rest := len(order.items) - MAX_ORDER_LINES) > 0:
        lines.append(f"… yana {rest} ta mahsulot")
    return "\n".join(lines)


def order_text(order: Order, actor: str | None = None) -> str:
    """`order.items` yuklangan bo'lishi kerak."""
    text = ADMIN_NEW_ORDER.format(
        id=order.id,
        name=order.full_name,
        phone=order.phone,
        phone2=f", {order.phone2}" if order.phone2 else "",
        total=money(order.total),
        items=_items(order),
        units=sum(item.quantity for item in order.items),
        location=f"\n📍 {order.map_url}" if order.map_url else "",
        comment=f"\n💬 {order.comment}" if order.comment else "",
    ).strip()
    line = _status_line(order, actor)
    return f"{text}\n\n{line}" if line else text
