"""Admin guruhi: buyurtma xabaridagi tugmalar — qabul qilish, yetkazildi, bekor qilish."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from conftest import API
from factories import put, register, shop, stock
from sqlalchemy import select

from app.bot import group
from app.bot.views import OrderCb
from app.core.db import SessionLocal
from app.models import AuditLog, Order


def press(action: str, arg: str = "", chat_id: int = -100) -> tuple[SimpleNamespace, OrderCb]:
    message = SimpleNamespace(chat=SimpleNamespace(id=chat_id), edit_reply_markup=AsyncMock())
    callback = SimpleNamespace(
        from_user=SimpleNamespace(id=42, full_name="Operator Ali"),
        message=message,
        answer=AsyncMock(),
    )
    return callback, OrderCb(action=action, order_id=1001, arg=arg)


def buttons(markup) -> list[str]:
    return [button.text for row in markup.inline_keyboard for button in row] if markup else []


async def place(client, admin, user_login) -> dict:
    """#1001: Lip Tint (Yashil) × 2 — qoldiq 3 → 1."""
    v = await shop(client, admin)
    headers = await register(client, user_login)
    await put(client, headers, v["green"], quantity=2)
    await client.post(f"{API}/orders", json={}, headers=headers)
    return {**v, "headers": headers}


async def saved_order() -> Order:
    async with SessionLocal() as db:
        return await db.get(Order, 1001)


async def test_accept_and_deliver_from_group(client, admin, user_login, messages):
    await place(client, admin, user_login)
    chat_id, text, markup = messages.await_args.args
    assert chat_id == -100 and "#1001" in text
    assert "🛍 Mahsulotlar:\n1) Lip Tint (Yashil)\n   └ 2 ta × 50 000 = 100 000 so'm\n\n" in text
    assert "💰 Jami: 100 000 so'm · 2 dona" in text and "admin.example.uz" not in text  # havolasiz
    assert buttons(markup) == ["✅ Qabul qilish", "❌ Bekor qilish"]
    assert (await saved_order()).admin_message_id == 555

    callback, data = press("acc")
    await group.order_action(callback, data)
    callback.answer.assert_awaited_with("Saqlandi ✅")
    order = await saved_order()
    assert order.status == "delivering" and order.confirmed_at and order.delivering_at
    chat_id, message_id, text, markup = messages.edits.await_args.args
    assert (chat_id, message_id) == (-100, 555)
    assert "🚚 Qabul qilindi, yetkazilmoqda — Operator Ali" in text
    assert buttons(markup) == ["💵 Yetkazildi — naqd", "💳 Yetkazildi — karta", "❌ Bekor qilish"]
    assert "qabul qilindi va yetkazilmoqda" in messages.await_args.args[1]  # mijozga

    callback, data = press("dlv", "card")
    await group.order_action(callback, data)
    order = await saved_order()
    assert (order.status, order.payment_method, order.paid_amount) == ("delivered", "card", 100000)
    _, _, text, markup = messages.edits.await_args.args
    assert "🎉 Yetkazildi (karta) — Operator Ali" in text and markup is None

    callback, data = press("acc")  # ikkinchi marta bosilsa
    await group.order_action(callback, data)
    callback.answer.assert_awaited_with(
        "Bu buyurtmaning holati allaqachon o'zgargan", show_alert=True
    )
    async with SessionLocal() as db:
        logs = (await db.scalars(select(AuditLog).where(AuditLog.entity == "order"))).all()
    assert [log.action for log in logs] == ["order.delivering", "order.delivered"]
    assert logs[0].staff_id is None and logs[0].details["telegram_id"] == 42


async def test_cancel_with_prepared_reason(client, admin, user_login, messages):
    v = await place(client, admin, user_login)
    callback, data = press("can")
    await group.order_action(callback, data)
    reasons = buttons(callback.message.edit_reply_markup.await_args.kwargs["reply_markup"])
    assert reasons[0] == "Masofa uzoq" and reasons[-1] == "⬅️ Orqaga"
    callback, data = press("back")
    await group.order_action(callback, data)
    markup = callback.message.edit_reply_markup.await_args.kwargs["reply_markup"]
    assert buttons(markup) == ["✅ Qabul qilish", "❌ Bekor qilish"]

    callback, data = press("rsn", "0")
    await group.order_action(callback, data)
    order = await saved_order()
    assert (order.status, order.cancel_reason, order.cancelled_by) == (
        "cancelled", "Masofa uzoq", "staff",
    )  # fmt: skip
    assert await stock(v["tint_id"]) == 3  # qoldiq qaytdi
    _, _, text, markup = messages.edits.await_args.args
    assert "❌ Bekor qilindi: Masofa uzoq — Operator Ali" in text and markup is None
    assert "Sabab: Masofa uzoq" in messages.await_args.args[1]


async def test_buttons_only_in_admin_group_and_panel_sync(client, admin, user_login, messages):
    v = await place(client, admin, user_login)
    callback, data = press("acc", chat_id=12345)  # boshqa chatdan
    await group.order_action(callback, data)
    assert (await saved_order()).status == "new" and not messages.edits.await_count

    url = f"{API}/admin/orders/1001/status"
    await client.post(url, json={"status": "confirmed"}, headers=admin)
    _, _, text, markup = messages.edits.await_args.args
    assert "☑️ Tasdiqlandi — Xodim" in text and buttons(markup)[0] == "✅ Qabul qilish"

    await put(client, v["headers"], v["cream"], quantity=1)
    second = (await client.post(f"{API}/orders", json={}, headers=v["headers"])).json()
    async with SessionLocal() as db:  # #1002 xabari ham guruhda
        assert (await db.get(Order, second["id"])).admin_message_id == 555
    url = f"{API}/orders/{second['id']}/cancel"
    await client.post(url, json={"reason": "Adashdim"}, headers=v["headers"])
    _, _, text, markup = messages.edits.await_args.args
    assert "❌ Bekor qilindi: Adashdim — mijoz" in text and markup is None


async def test_group_id_command_and_membership_log(caplog):
    chat = SimpleNamespace(id=-1001234567890, title="Buyurtmalar", type="supergroup")
    message = SimpleNamespace(chat=chat, answer=AsyncMock())
    await group.group_id(message)
    message.answer.assert_awaited_with("🆔 Guruh ID: -1001234567890")
    event = SimpleNamespace(chat=chat, new_chat_member=SimpleNamespace(status="member"))
    with caplog.at_level("INFO"):
        await group.membership(event)
    assert "Buyurtmalar (ID -1001234567890) — member" in caplog.text
