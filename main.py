#!/usr/bin/env python3
"""نقطه شروع ربات فروش کانفیگ (Long Polling)."""
from __future__ import annotations

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from bot.config import settings
from bot.db import Database
from bot.handlers import setup_routers
from bot.middlewares import ForceJoinMiddleware, UserMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("bot")


async def set_commands(bot: Bot) -> None:
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="شروع / منوی اصلی"),
            BotCommand(command="help", description="راهنمای اتصال"),
            BotCommand(command="cancel", description="لغو عملیات"),
            BotCommand(command="admin", description="پنل مدیریت (ادمین)"),
        ]
    )


async def main() -> None:
    if not settings.bot_token or settings.bot_token.startswith("123456:"):
        logger.error("BOT_TOKEN تنظیم نشده است. فایل .env را بسازید (از .env.example کپی کنید).")
        sys.exit(1)
    if not settings.admin_ids:
        logger.warning("ADMIN_IDS خالی است؛ پنل مدیریت در دسترس نخواهد بود.")

    db = Database(settings.abs_db_path)
    await db.connect()
    logger.info("دیتابیس آماده شد: %s", settings.abs_db_path)

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    user_mw = UserMiddleware(db)
    dp.message.middleware(user_mw)
    dp.callback_query.middleware(user_mw)

    if settings.force_join_channel:
        join_mw = ForceJoinMiddleware(settings.force_join_channel)
        dp.message.middleware(join_mw)
        dp.callback_query.middleware(join_mw)

    dp.include_router(setup_routers())

    await set_commands(bot)
    me = await bot.me()
    logger.info("ربات @%s راه‌اندازی شد", me.username)

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    finally:
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("ربات متوقف شد.")
