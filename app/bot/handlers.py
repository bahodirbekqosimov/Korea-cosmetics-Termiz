"""Bot: /start, telefon (kontakt) va yetkazish manzilini qabul qilish, boshqa xabarlarga javob."""

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove

from app.bot.texts import t
from app.bot.views import shop_keyboard
from app.core.db import SessionLocal
from app.models import User
from app.services.users import (
    TelegramProfile,
    normalize_phone,
    save_delivery_location,
    save_phone,
    touch_user,
)

router = Router()
router.message.filter(F.chat.type == "private")


def request_keyboard(text: str, **request: bool) -> ReplyKeyboardMarkup:
    """Telefon (`request_contact`) yoki joylashuv (`request_location`) so'raydigan tugma."""
    button = KeyboardButton(text=text, **request)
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
    """`/start location` — ilova buyurtma uchun yangi manzil so'raganda (`?start=location`)."""
    user = await _touch(message.from_user)
    lang = user.language
    if command.args == "location":
        button = request_keyboard(t("send_location", lang), request_location=True)
        await message.answer(t("ask_location", lang), reply_markup=button)
        return
    await message.answer(
        t("welcome", lang, name=user.full_name), reply_markup=shop_keyboard(lang, command.args)
    )
    if user.phone is None:
        button = request_keyboard(t("send_phone", lang), request_contact=True)
        await message.answer(t("ask_phone", lang), reply_markup=button)


@router.message(Command("id"))
async def my_id(message: Message) -> None:
    """Admin o'z Telegram ID sini bilib, dashboard'da bot adminlariga qo'shishi uchun."""
    user = await _touch(message.from_user)
    await message.answer(t("your_id", user.language, id=str(message.from_user.id)))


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


@router.message(F.location)
async def location(message: Message) -> None:
    """Tugma yoki 📎 orqali yuborilgan joylashuv — keyingi buyurtmaning yangi manzili."""
    point = message.location
    async with SessionLocal() as db:
        user = await save_delivery_location(db, message.from_user, point.latitude, point.longitude)
    await message.answer(t("location_saved", user.language), reply_markup=ReplyKeyboardRemove())
    if (keyboard := shop_keyboard(user.language, "checkout", "open_order")) is not None:
        await message.answer(t("back_to_order", user.language), reply_markup=keyboard)


@router.message()
async def fallback(message: Message) -> None:
    await _reply(message, "help", with_shop=True)
