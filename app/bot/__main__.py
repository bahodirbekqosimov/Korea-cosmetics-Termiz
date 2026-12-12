"""Botni ishga tushirish (long polling): `python -m app.bot`."""

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.types import MenuButtonWebApp, WebAppInfo

from app.bot.handlers import router
from app.bot.texts import t
from app.core.config import get_settings


async def set_menu_button(bot: Bot) -> None:
    """Chat pastidagi menyu tugmasi Mini App'ni ochadi (WEBAPP_URL https bo'lishi shart)."""
    url = get_settings().webapp_url
    if url:
        button = MenuButtonWebApp(text=t("menu_button", "uz"), web_app=WebAppInfo(url=url))
        await bot.set_chat_menu_button(menu_button=button)


async def main() -> None:
    token = get_settings().bot_token
    if not token:
        raise SystemExit("BOT_TOKEN .env faylida ko'rsatilmagan")
    logging.basicConfig(level=logging.INFO)
    bot = Bot(token)
    dispatcher = Dispatcher()
    dispatcher.include_router(router)
    dispatcher.startup.register(set_menu_button)
    await dispatcher.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
