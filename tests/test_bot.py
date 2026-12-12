"""Bot: /start, telefon va yetkazish manzilini qabul qilish, raqamni tekshirish."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from app.bot import handlers
from app.core.db import SessionLocal
from app.models import User
from app.services.users import normalize_phone, save_phone


def tg_user(user_id: int = 5001, language_code: str = "ru") -> SimpleNamespace:
    return SimpleNamespace(
        id=user_id, first_name="Vali", last_name=None, username="vali", language_code=language_code
    )


def message(
    user: SimpleNamespace, contact: SimpleNamespace | None = None, **extra
) -> SimpleNamespace:
    return SimpleNamespace(from_user=user, contact=contact, answer=AsyncMock(), **extra)


def contact(user_id: int, phone: str) -> SimpleNamespace:
    return SimpleNamespace(user_id=user_id, phone_number=phone)


def answers(msg: SimpleNamespace) -> list[str]:
    return [call.args[0] for call in msg.answer.await_args_list]


async def get_user(telegram_id: int) -> User | None:
    async with SessionLocal() as db:
        return await db.scalar(select(User).where(User.telegram_id == telegram_id))


async def test_start_creates_user_and_asks_phone():
    msg = message(tg_user())
    await handlers.start(msg, SimpleNamespace(args="p_12"))
    user = await get_user(5001)
    assert user is not None and user.language == "uz" and user.phone is None  # Telegram'i ruscha
    welcome, ask_phone = answers(msg)
    assert welcome.startswith("Assalomu alaykum, Vali") and "raqamingizni" in ask_phone
    shop = msg.answer.await_args_list[0].kwargs["reply_markup"]
    assert shop.inline_keyboard[0][0].web_app.url == "https://shop.example.uz?start=p_12"


async def test_start_ignores_unsafe_payload_and_skips_phone_for_registered():
    tg = tg_user(language_code="uz")
    async with SessionLocal() as db:
        await save_phone(db, tg, "+998901234567")
    msg = message(tg)
    await handlers.start(msg, SimpleNamespace(args="x?y=<script>"))
    assert len(answers(msg)) == 1 and answers(msg)[0].startswith("Assalomu alaykum")
    shop = msg.answer.await_args_list[0].kwargs["reply_markup"]
    assert shop.inline_keyboard[0][0].web_app.url == "https://shop.example.uz"


async def test_contact_saves_own_phone():
    tg = tg_user()
    msg = message(tg, contact(tg.id, "998 90 123-45-67"))
    await handlers.contact(msg)
    assert (await get_user(tg.id)).phone == "+998901234567"
    assert answers(msg)[0].startswith("Rahmat")


async def test_contact_of_someone_else_is_rejected():
    tg = tg_user()
    msg = message(tg, contact(777, "+998901234567"))
    await handlers.contact(msg)
    assert (await get_user(tg.id)).phone is None
    assert "o'z raqamingizni" in answers(msg)[0]


async def test_phone_moves_to_new_account():
    old, new = tg_user(1), tg_user(2)
    await handlers.contact(message(old, contact(1, "+998901234567")))
    await handlers.contact(message(new, contact(2, "+998901234567")))
    assert (await get_user(1)).phone is None
    assert (await get_user(2)).phone == "+998901234567"


async def test_location_request_and_new_delivery_location():
    tg = tg_user(language_code="uz")
    msg = message(tg)
    await handlers.start(msg, SimpleNamespace(args="location"))
    assert answers(msg)[0].startswith("📍 Buyurtma qayerga yetkazilsin?")
    button = msg.answer.await_args_list[0].kwargs["reply_markup"].keyboard[0][0]
    assert button.request_location is True

    point = SimpleNamespace(latitude=37.2301, longitude=67.2897)
    msg = message(tg, location=point)
    await handlers.location(msg)
    user = await get_user(tg.id)
    assert (
        user.delivery_location["latitude"] == 37.2301 and user.location is None
    )  # ro'yxatdagi emas
    saved, back = answers(msg)
    assert saved.startswith("✅ Manzil qabul qilindi") and back.startswith("Buyurtmani davom")
    shop = msg.answer.await_args_list[1].kwargs["reply_markup"]
    assert shop.inline_keyboard[0][0].web_app.url == "https://shop.example.uz?start=checkout"


async def test_fallback_answers_with_shop_button():
    msg = message(tg_user(language_code="uz"))
    await handlers.fallback(msg)
    assert answers(msg) == ["Do'konni ochish uchun tugmani bosing 👇"]
    assert msg.answer.await_args_list[0].kwargs["reply_markup"] is not None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("+998901234567", "+998901234567"),
        ("998901234567", "+998901234567"),
        ("90 123 45 67", "+998901234567"),
        ("(90) 123-45-67", "+998901234567"),
        ("79161234567", "+79161234567"),
    ],
)
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw) == expected


@pytest.mark.parametrize("raw", ["", "12345", "+99890abc4567", "+1234567890123456"])
def test_normalize_phone_rejects_bad_numbers(raw):
    with pytest.raises(ValueError):
        normalize_phone(raw)
