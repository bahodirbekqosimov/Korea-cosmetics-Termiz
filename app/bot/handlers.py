"""Bot: /start, telefon (kontakt) qabul qilish va boshqa xabarlarga javob."""

import re

from aiogram import F, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    WebAppInfo,
)

from app.bot.texts import t
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import User
from app.services.users import TelegramProfile, normalize_phone, save_phone, touch_user

router = Router()
router.message.filter(F.chat.type == "private")

_START_PAYLOAD = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def shop_keyboard(lang: str, payload: str | None = None) -> InlineKeyboardMarkup | None:
    """Mini App'ni ochadigan tugma. `/start p_12` bo'lsa, ilovaga `?start=p_12` uzatiladi."""
    url = get_settings().webapp_url
    if not url:
        return None
    if payload and _START_PAYLOAD.fullmatch(payload):
        url = f"{url}{'&' if '?' in url else '?'}start={payload}"
    button = InlineKeyboardButton(text=t("open_shop", lang), web_app=WebAppInfo(url=url))
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


def phone_keyboard(lang: str) -> ReplyKeyboardMarkup:
    button = KeyboardButton(text=t("send_phone", lang), request_contact=True)
    return ReplyKeyboardMarkup(keyboard=[[button]], resize_keyboard=True, one_time_keyboard=True)


async def _touch(tg: TelegramProfile) -> User:
    async with SessionLocal() as db:
        return await touch_user(db, tg)


async def _reply(message: Message, key: str, with_shop: bool = False) -> None:
    """Mijoz tilida qisqa javob; kerak bo'lsa do'kon tugmasi bilan."""
    user = await _touch(message.from_user)
    markup = shop_keyboard(user.language) if with_shop else None
    await message.answer(t(key, user.language), reply_markup=markup)


@router.message(CommandStart())
async def start(message: Message, command: CommandObject) -> None:
    user = await _touch(message.from_user)
    lang = user.language
    await message.answer(
        t("welcome", lang, name=user.full_name), reply_markup=shop_keyboard(lang, command.args)
    )
    if user.phone is None:
        await message.answer(t("ask_phone", lang), reply_markup=phone_keyboard(lang))


@router.message(F.contact)
async def contact(message: Message) -> None:
    tg, shared = message.from_user, message.contact
    if shared.user_id != tg.id:
        await _reply(message, "own_phone_only")
        return
    try:
        phone = normalize_phone(shared.phone_number)
    except ValueError:
        await _reply(message, "bad_phone")
        return
    async with SessionLocal() as db:
        user = await save_phone(db, tg, phone)
    await message.answer(t("phone_saved", user.language), reply_markup=ReplyKeyboardRemove())
    if (keyboard := shop_keyboard(user.language)) is not None:
        await message.answer(t("help", user.language), reply_markup=keyboard)


@router.message()
async def fallback(message: Message) -> None:
    await _reply(message, "help", with_shop=True)
