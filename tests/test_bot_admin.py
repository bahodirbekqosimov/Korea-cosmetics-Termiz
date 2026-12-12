"""Bot adminlari: dashboard'da qo'shish/o'chirish va botdagi admin menyusi (hisobot, Excel, e'lon)."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from conftest import API, bearer
from factories import shop

from app.bot import admin as bot_admin
from app.bot import handlers
from app.core.db import SessionLocal
from app.models import Broadcast, Role

ADMIN_TG = 42


def message(text: str | None = None, message_id: int = 7) -> SimpleNamespace:
    user = SimpleNamespace(id=ADMIN_TG, first_name="Ali", last_name=None, username=None)
    user.language_code = "uz"
    return SimpleNamespace(
        from_user=user,
        chat=SimpleNamespace(id=ADMIN_TG),
        message_id=message_id,
        text=text,
        answer=AsyncMock(),
        answer_document=AsyncMock(),
    )


def fsm() -> FSMContext:
    key = StorageKey(bot_id=1, chat_id=ADMIN_TG, user_id=ADMIN_TG)
    return FSMContext(storage=MemoryStorage(), key=key)


async def add_bot_admin(client, admin) -> dict:
    body = {"telegram_id": ADMIN_TG, "name": "Ali (sotuvchi)"}
    response = await client.post(f"{API}/admin/bot-admins", json=body, headers=admin)
    assert response.status_code == 201, response.text
    return response.json()


async def test_bot_admins_managed_from_dashboard(client, admin, staff_token):
    created = await add_bot_admin(client, admin)
    assert created["telegram_id"] == ADMIN_TG and created["name"] == "Ali (sotuvchi)"
    body = {"telegram_id": ADMIN_TG, "name": "Takror"}
    response = await client.post(f"{API}/admin/bot-admins", json=body, headers=admin)
    assert response.status_code == 409 and response.json()["code"] == "conflict"
    assert [
        a["id"] for a in (await client.get(f"{API}/admin/bot-admins", headers=admin)).json()
    ] == [created["id"]]
    operator = bearer(await staff_token("operator", Role.operator))
    assert (await client.get(f"{API}/admin/bot-admins", headers=operator)).status_code == 403

    assert await bot_admin.IsBotAdmin()(message())
    url = f"{API}/admin/bot-admins/{created['id']}"
    assert (await client.delete(url, headers=admin)).status_code == 204
    assert (await client.delete(url, headers=admin)).status_code == 404
    assert not await bot_admin.IsBotAdmin()(message())


async def test_report_and_excel_files(client, admin):
    await shop(client, admin)
    msg = message()
    await bot_admin.menu(msg, fsm())
    keyboard = msg.answer.await_args.kwargs["reply_markup"].keyboard
    assert keyboard[0][0].text == bot_admin.REPORT

    await bot_admin.report(msg)
    text = msg.answer.await_args.args[0]
    assert text.startswith("📊 Hisobot") and "Oxirgi 30 kun: 0 ta buyurtma" in text

    for label, name in ((bot_admin.PRODUCTS, "mahsulotlar-"), (bot_admin.ORDERS, "buyurtmalar-")):
        msg = message(label)
        await bot_admin.excel_file(msg)
        document = msg.answer_document.await_args.args[0]
        assert document.filename.startswith(name) and document.data[:2] == b"PK"  # .xlsx (zip)


async def test_broadcast_from_bot(client, admin, user_login):
    for user_id in (1001, 1002):
        await user_login(user_id=user_id)
    state = fsm()
    await bot_admin.broadcast_start(message(bot_admin.BROADCAST), state)
    assert await state.get_state() == bot_admin.BroadcastForm.message.state

    content = message("Yangi mahsulotlar keldi!", message_id=99)
    await bot_admin.broadcast_preview(content, state)
    assert content.answer.await_args.args[0].startswith("Shu xabar 2 ta mijozga yuboriladi")
    callback = SimpleNamespace(
        from_user=SimpleNamespace(id=ADMIN_TG),
        message=SimpleNamespace(edit_text=AsyncMock()),
        answer=AsyncMock(),
    )
    await bot_admin.broadcast_confirm(callback, bot_admin.BroadcastCb(send=True), state)
    assert callback.message.edit_text.await_args.args[0].startswith("✅ E'lon #1 navbatga")
    assert await state.get_state() is None
    async with SessionLocal() as db:
        broadcast = await db.get(Broadcast, 1)
    assert (broadcast.source_chat_id, broadcast.source_message_id) == (ADMIN_TG, 99)
    assert (broadcast.total, broadcast.telegram_id, broadcast.status) == (2, ADMIN_TG, "pending")


async def test_my_id_command():
    msg = message("/id")
    await handlers.my_id(msg)
    assert msg.answer.await_args.args[0] == f"🆔 Telegram ID raqamingiz: {ADMIN_TG}"
