"""Mijozlarga xabarlar: e'lonlar navbati va "sevimli mahsulot yana sotuvda" (worker ichida).
Telegram cheklovi uchun xabarlar orasida pauza; `RetryAfter` bo'lsa kutib, qayta yuboradi."""

import asyncio
import io
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.types import BufferedInputFile, InlineKeyboardMarkup
from PIL import Image

from app.bot import sender
from app.bot.texts import t
from app.bot.views import shop_keyboard
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.storage import media_dir
from app.models import Broadcast, BroadcastStatus, MediaKind
from app.services import alerts, broadcasts

logger = logging.getLogger("worker.notify")
POLL_SECONDS = 10
RESTOCK_SECONDS = 300
SEND_INTERVAL = 0.05  # ~20 xabar/soniya (Telegram chegarasi — 30)
BATCH = 200


def _jpeg(image_id: int) -> BufferedInputFile:
    """Rasm (WebP) Telegram'ga JPEG bo'lib yuklanadi; keyin `file_id` qayta ishlatiladi."""
    with Image.open(media_dir(MediaKind.image, image_id) / "l.webp") as image:
        buffer = io.BytesIO()
        image.convert("RGB").save(buffer, "JPEG", quality=88)
    return BufferedInputFile(buffer.getvalue(), filename="elon.jpg")


async def _deliver(
    bot: Bot,
    chat_id: int,
    broadcast: Broadcast,
    photo: str | BufferedInputFile | None,
    markup: InlineKeyboardMarkup | None,
) -> object | None:
    """Telegram javobi (xabar yoki nusxa raqami); yuborilmasa `None`."""
    for _ in range(3):
        try:
            if broadcast.source_message_id is not None:
                source = (broadcast.source_chat_id, broadcast.source_message_id)
                return await bot.copy_message(chat_id, *source, reply_markup=markup)
            if photo is not None:
                return await bot.send_photo(
                    chat_id, photo, caption=broadcast.text, reply_markup=markup
                )
            return await bot.send_message(chat_id, broadcast.text, reply_markup=markup)
        except TelegramRetryAfter as error:
            await asyncio.sleep(error.retry_after)
        except TelegramAPIError:
            return None  # mijoz botni bloklagan yoki hech ochmagan
    return None


async def send_broadcast(bot: Bot, broadcast_id: int) -> None:
    async with SessionLocal() as db:
        broadcast = await db.get(Broadcast, broadcast_id)
    photo = _jpeg(broadcast.image_id) if broadcast.image_id else None
    last_user_id = broadcast.last_user_id
    while True:
        async with SessionLocal() as db:
            current = await db.get(Broadcast, broadcast_id)
            if current.status == BroadcastStatus.cancelled:
                return
            batch = (await db.execute(broadcasts.recipients(last_user_id).limit(BATCH))).all()
        if not batch:
            break
        sent = 0
        for _, chat_id, language in batch:
            result = await _deliver(bot, chat_id, broadcast, photo, shop_keyboard(language))
            sent += result is not None
            if photo is not None and getattr(result, "photo", None):
                photo = result.photo[-1].file_id  # keyingilariga qayta yuklamasdan
            await asyncio.sleep(SEND_INTERVAL)
        last_user_id = batch[-1][0]
        async with SessionLocal() as db:
            await broadcasts.save_progress(db, broadcast_id, last_user_id, sent, len(batch) - sent)
    async with SessionLocal() as db:
        done = await broadcasts.finish(db, broadcast_id)
    if done.telegram_id is not None:
        report = f"📢 E'lon #{done.id} yuborildi: {done.sent} ta, yetkazilmadi: {done.failed} ta."
        await sender.send(done.telegram_id, report)


async def send_restock_alerts(bot: Bot) -> None:
    async with SessionLocal() as db:
        found = await alerts.restock_alerts(db)
    for alert in found:
        markup = shop_keyboard(alert.language, f"p_{alert.product_id}", "view_product")
        text = t("restock", alert.language, name=alert.name)
        try:
            await bot.send_message(alert.telegram_id, text, reply_markup=markup)
        except TelegramAPIError:
            logger.info("Sotuvga qaytgan mahsulot xabari yetmadi (chat %s)", alert.telegram_id)
        await asyncio.sleep(SEND_INTERVAL)


async def run_forever() -> None:
    token = get_settings().bot_token
    if not token:
        logger.warning("BOT_TOKEN yo'q — e'lon va xabarlar yuborilmaydi")
        return
    bot = Bot(token)
    async with SessionLocal() as db:
        await broadcasts.requeue_stuck(db)
    loop, last_scan = asyncio.get_running_loop(), float("-inf")
    while True:
        try:
            if loop.time() - last_scan >= RESTOCK_SECONDS:
                last_scan = loop.time()
                await send_restock_alerts(bot)
            async with SessionLocal() as db:
                broadcast = await broadcasts.claim(db)
            if broadcast is not None:
                await send_broadcast(bot, broadcast.id)
                continue
        except Exception:
            logger.exception("Xabarlarni yuborishda xato")
        await asyncio.sleep(POLL_SECONDS)
