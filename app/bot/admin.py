"""Botdagi admin menyusi (faqat dashboard'da qo'shilgan bot adminlari): hisobot, Excel fayllar
va mijozlarga e'lon. Menyu — /admin. E'lon: istalgan xabar (matn, rasm, video) → tasdiq → navbat."""

from aiogram import F, Router
from aiogram.filters import BaseFilter, Command
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)

from app.bot.texts import money
from app.core.db import SessionLocal
from app.core.timeutil import tashkent_date
from app.schemas.orders import OrderQuery
from app.schemas.reports import Period
from app.services import backoffice, bot_admins, broadcasts, excel, reports

REPORT, PRODUCTS, ORDERS = "📊 Hisobot", "📦 Mahsulotlar (Excel)", "🧾 Buyurtmalar (Excel)"
BROADCAST, CLOSE = "📢 E'lon yuborish", "✖️ Menyuni yopish"


class IsBotAdmin(BaseFilter):
    async def __call__(self, event: Message | CallbackQuery) -> bool:
        async with SessionLocal() as db:
            return await bot_admins.is_admin(db, event.from_user.id)


class BroadcastForm(StatesGroup):
    message = State()


class BroadcastCb(CallbackData, prefix="bc"):
    send: bool


router = Router()
router.message.filter(F.chat.type == "private", IsBotAdmin())
router.callback_query.filter(IsBotAdmin())


def menu_keyboard() -> ReplyKeyboardMarkup:
    rows = [[REPORT], [PRODUCTS, ORDERS], [BROADCAST], [CLOSE]]
    keyboard = [[KeyboardButton(text=text) for text in row] for row in rows]
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)


@router.message(Command("admin"))
async def menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Admin menyu 👇", reply_markup=menu_keyboard())


@router.message(F.text == CLOSE)
async def close(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Menyu yopildi. Qayta ochish: /admin", reply_markup=ReplyKeyboardRemove())


@router.message(F.text == REPORT)
async def report(message: Message) -> None:
    async with SessionLocal() as db:
        today = await backoffice.dashboard(db)
        month = await reports.sales(db, Period())
    await message.answer(
        "📊 Hisobot\n\n"
        f"Bugun: {today.today_orders} ta buyurtma, tushum {money(today.today_revenue)} so'm\n"
        f"Hozir: yangi {today.new_orders}, tasdiqlangan {today.confirmed}, "
        f"yo'lda {today.delivering}\n\n"
        f"Oxirgi 30 kun: {month.orders.total} ta buyurtma, yetkazildi {month.delivered}\n"
        f"Tushum: {money(month.revenue)} so'm (naqd {money(month.cash)}, "
        f"karta {money(month.card)})\n"
        f"O'rtacha chek: {money(month.average_check)} so'm"
    )


@router.message(F.text.in_({PRODUCTS, ORDERS}))
async def excel_file(message: Message) -> None:
    async with SessionLocal() as db:
        if message.text == PRODUCTS:
            name, content = "mahsulotlar", await excel.products_xlsx(db)
        else:
            name, content = "buyurtmalar", await excel.orders_xlsx(db, OrderQuery())
    filename = f"{name}-{tashkent_date().isoformat()}.xlsx"
    await message.answer_document(BufferedInputFile(content, filename=filename))


@router.message(F.text == BROADCAST)
async def broadcast_start(message: Message, state: FSMContext) -> None:
    await state.set_state(BroadcastForm.message)
    await message.answer(
        "E'lon xabarini yuboring: matn, rasm yoki video (izohi bilan). Bekor qilish — /admin"
    )


@router.message(BroadcastForm.message, ~F.text.startswith("/"))
async def broadcast_preview(message: Message, state: FSMContext) -> None:
    await state.update_data(chat_id=message.chat.id, message_id=message.message_id)
    async with SessionLocal() as db:
        total = await broadcasts.count_recipients(db)
    buttons = [
        InlineKeyboardButton(text="✅ Yuborish", callback_data=BroadcastCb(send=True).pack()),
        InlineKeyboardButton(text="❌ Bekor qilish", callback_data=BroadcastCb(send=False).pack()),
    ]
    await message.answer(
        f"Shu xabar {total} ta mijozga yuboriladi. Tasdiqlaysizmi?\n"
        "Yuborib bo'lingunicha xabarni o'chirmang.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[buttons]),
    )


@router.callback_query(BroadcastCb.filter())
async def broadcast_confirm(
    callback: CallbackQuery, callback_data: BroadcastCb, state: FSMContext
) -> None:
    data = await state.get_data()
    await state.clear()
    if not callback_data.send or "message_id" not in data:
        await callback.message.edit_text("E'lon bekor qilindi.")
        await callback.answer()
        return
    async with SessionLocal() as db:
        broadcast = await broadcasts.create_broadcast(
            db, source=(data["chat_id"], data["message_id"]), telegram_id=callback.from_user.id
        )
    await callback.message.edit_text(
        f"✅ E'lon #{broadcast.id} navbatga qo'yildi ({broadcast.total} ta mijoz). "
        "Yuborib bo'lingach xabar beraman."
    )
    await callback.answer()
