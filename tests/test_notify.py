"""E'lonlar (dashboard API va worker) va "sevimli mahsulot yana sotuvda" xabari."""

from types import SimpleNamespace

import pytest
from aiogram.exceptions import TelegramForbiddenError
from aiogram.types import BufferedInputFile
from conftest import API
from factories import register, shop, upload_image

from app.core.db import SessionLocal
from app.services import alerts, broadcasts
from app.worker import notify


class FakeBot:
    """Telegram o'rniga: yuborilganlarni yozib boradi; `blocked` dagilarga — 403."""

    def __init__(self, blocked: set[int] = frozenset()) -> None:
        self.sent: list[tuple] = []
        self.blocked = blocked

    async def _record(self, kind: str, chat_id: int, payload: object, markup: object) -> object:
        if chat_id in self.blocked:
            raise TelegramForbiddenError(method=None, message="Forbidden: bot was blocked")
        self.sent.append((kind, chat_id, payload, markup))
        return SimpleNamespace(
            photo=[SimpleNamespace(file_id="FILE-1")] if kind == "photo" else None
        )

    async def send_photo(self, chat_id, photo, caption=None, reply_markup=None):
        return await self._record("photo", chat_id, photo, reply_markup)

    async def send_message(self, chat_id, text, reply_markup=None):
        return await self._record("text", chat_id, text, reply_markup)


@pytest.fixture(autouse=True)
def no_pause(monkeypatch):
    monkeypatch.setattr(notify, "SEND_INTERVAL", 0)


async def run_next(bot: FakeBot) -> None:
    async with SessionLocal() as db:
        broadcast = await broadcasts.claim(db)
    await notify.send_broadcast(bot, broadcast.id)


async def test_broadcast_from_dashboard(client, admin, user_login):
    for user_id in (1001, 1002, 1003):
        await user_login(user_id=user_id)
    await client.post(f"{API}/admin/users/3/block", headers=admin)
    image = await upload_image(client, admin)
    url = f"{API}/admin/broadcasts"
    response = await client.post(url, json={"text": "x" * 1025, "image_id": image}, headers=admin)
    assert response.status_code == 422
    body = {"text": "Yangi mahsulotlar keldi!", "image_id": image}
    created = (await client.post(url, json=body, headers=admin)).json()
    assert (created["total"], created["status"], created["from_bot"]) == (2, "pending", False)

    bot = FakeBot(blocked={1002})
    await run_next(bot)
    ((kind, chat_id, photo, markup),) = bot.sent
    assert (kind, chat_id) == ("photo", 1001) and isinstance(photo, BufferedInputFile)
    assert markup.inline_keyboard[0][0].web_app.url == "https://shop.example.uz"
    item = (await client.get(url, headers=admin)).json()["items"][0]
    assert (item["status"], item["sent"], item["failed"]) == ("done", 1, 1)
    assert (await client.post(f"{url}/{item['id']}/cancel", headers=admin)).status_code == 409

    second = (await client.post(url, json={"text": "Bekor qilinadi"}, headers=admin)).json()
    cancelled = (await client.post(f"{url}/{second['id']}/cancel", headers=admin)).json()
    assert cancelled["status"] == "cancelled"
    async with SessionLocal() as db:
        assert await broadcasts.claim(db) is None  # navbatda hech narsa yo'q


async def test_photo_uploaded_once_then_file_id(client, admin, user_login):
    for user_id in (1001, 1002):
        await user_login(user_id=user_id)
    image = await upload_image(client, admin)
    await client.post(
        f"{API}/admin/broadcasts", json={"text": "Rasm", "image_id": image}, headers=admin
    )
    bot = FakeBot()
    await run_next(bot)
    assert isinstance(bot.sent[0][2], BufferedInputFile) and bot.sent[1][2] == "FILE-1"


async def test_restock_alert_for_liked_product(client, admin, user_login):
    v = await shop(client, admin)
    headers = await register(client, user_login)
    await client.post(f"{API}/products/{v['cream_id']}/like", headers=headers)
    variant = f"{API}/admin/variants/{v['cream']}"
    await client.patch(variant, json={"stock": 0}, headers=admin)
    async with SessionLocal() as db:
        assert await alerts.restock_alerts(db) == []  # tugagani belgilandi

    await client.patch(variant, json={"stock": 4}, headers=admin)
    bot = FakeBot()
    await notify.send_restock_alerts(bot)
    ((kind, chat_id, text, markup),) = bot.sent
    assert (kind, chat_id, text) == ("text", 1001, "🔔 Siz yoqtirgan «Krem» yana sotuvda!")
    assert markup.inline_keyboard[0][0].web_app.url.endswith(f"?start=p_{v['cream_id']}")
    async with SessionLocal() as db:
        assert await alerts.restock_alerts(db) == []  # bir marta
