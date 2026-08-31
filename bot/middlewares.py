"""میدلورها: ثبت کاربر، بررسی بلاک، و عضویت اجباری کانال."""
from __future__ import annotations

from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from .config import settings
from .db import Database
from .keyboards import join_channel_kb
from .texts import BLOCKED


class UserMiddleware(BaseMiddleware):
    """کاربر را در دیتابیس ثبت/به‌روزرسانی می‌کند و به هندلرها تزریق می‌کند."""

    def __init__(self, db: Database):
        self.db = db

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        data["db"] = self.db
        user = data.get("event_from_user")
        if user is None or user.is_bot:
            return await handler(event, data)

        referrer_id = None
        if isinstance(event, Message) and event.text and event.text.startswith("/start"):
            parts = event.text.split(maxsplit=1)
            if len(parts) == 2 and parts[1].strip().isdigit():
                referrer_id = int(parts[1].strip())

        row = await self.db.ensure_user(
            user.id, user.username, user.first_name, referrer_id
        )
        data["user_row"] = row
        data["is_admin"] = settings.is_admin(user.id)

        if row["is_blocked"]:
            if isinstance(event, Message):
                await event.answer(BLOCKED)
            elif isinstance(event, CallbackQuery):
                await event.answer(BLOCKED, show_alert=True)
            return None

        return await handler(event, data)


class ForceJoinMiddleware(BaseMiddleware):
    """اگر کانال اجباری تنظیم شده باشد، عضویت کاربر را چک می‌کند."""

    ALLOWED_CALLBACKS = {"check_join"}

    def __init__(self, channel: str):
        self.channel = channel

    async def _is_member(self, bot, user_id: int) -> bool:
        try:
            member = await bot.get_chat_member(self.channel, user_id)
            return member.status not in ("left", "kicked")
        except Exception:
            # اگر ربات ادمین کانال نباشد، مانع استفاده کاربران نمی‌شویم
            return True

    async def __call__(self, handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        if not self.channel:
            return await handler(event, data)
        user = data.get("event_from_user")
        if user is None or settings.is_admin(user.id):
            return await handler(event, data)

        if isinstance(event, CallbackQuery) and event.data in self.ALLOWED_CALLBACKS:
            return await handler(event, data)

        bot = data["bot"]
        if await self._is_member(bot, user.id):
            return await handler(event, data)

        text = (
            "📢 برای استفاده از ربات ابتدا در کانال ما عضو شوید،"
            " سپس دکمه «عضو شدم» را بزنید."
        )
        if isinstance(event, Message):
            await event.answer(text, reply_markup=join_channel_kb(self.channel))
        elif isinstance(event, CallbackQuery):
            await event.answer("ابتدا در کانال عضو شوید", show_alert=True)
        return None
