"""هندلرهای عمومی: شروع، راهنما، پشتیبانی، زیرمجموعه‌گیری."""
from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from ..config import settings
from ..db import Database
from ..keyboards import (
    BTN_HELP,
    BTN_REFERRAL,
    BTN_SUPPORT,
    cancel_kb,
    main_menu,
    ticket_reply_kb,
)
from ..texts import CANCELLED, HELP, WELCOME

router = Router(name="common")


class SupportSG(StatesGroup):
    text = State()


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, is_admin: bool = False) -> None:
    await state.clear()
    await message.answer(WELCOME, reply_markup=main_menu(is_admin))


@router.message(Command("help"))
@router.message(F.text == BTN_HELP)
async def cmd_help(message: Message) -> None:
    await message.answer(HELP)


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(CANCELLED)


@router.callback_query(F.data == "cancel")
async def cb_cancel(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.message.edit_text(CANCELLED)
    await call.answer()


@router.callback_query(F.data == "check_join")
async def cb_check_join(call: CallbackQuery, is_admin: bool = False) -> None:
    await call.message.answer("✅ عضویت تایید شد. خوش آمدید!", reply_markup=main_menu(is_admin))
    await call.answer()


@router.message(F.text == BTN_REFERRAL)
async def referral(message: Message, db: Database) -> None:
    me = await message.bot.me()
    link = f"https://t.me/{me.username}?start={message.from_user.id}"
    count = await db.count_referrals(message.from_user.id)
    await message.answer(
        "🎁 <b>زیرمجموعه‌گیری</b>\n\n"
        f"با هر خرید زیرمجموعه‌هایتان <b>{settings.referral_percent}%</b> مبلغ خرید"
        " به کیف پول شما اضافه می‌شود.\n\n"
        f"👥 تعداد زیرمجموعه‌ها: <b>{count}</b>\n\n"
        f"🔗 لینک اختصاصی شما:\n<code>{link}</code>"
    )


@router.message(F.text == BTN_SUPPORT)
async def support_start(message: Message, state: FSMContext) -> None:
    extra = (
        f"\n\nیا مستقیماً به {settings.support_username} پیام دهید."
        if settings.support_username
        else ""
    )
    await state.set_state(SupportSG.text)
    await message.answer(
        "🎧 <b>پشتیبانی</b>\n\nپیام خود را بنویسید و ارسال کنید؛"
        f" در اولین فرصت پاسخ داده می‌شود.{extra}",
        reply_markup=cancel_kb(),
    )


@router.message(SupportSG.text, F.text)
async def support_receive(message: Message, state: FSMContext, db: Database) -> None:
    await state.clear()
    ticket_id = await db.create_ticket(message.from_user.id, message.text)
    await message.answer("✅ پیام شما ثبت شد. به‌زودی پاسخ می‌دهیم.")

    uname = f"@{message.from_user.username}" if message.from_user.username else "—"
    text = (
        f"🎧 <b>تیکت جدید #{ticket_id}</b>\n"
        f"کاربر: <code>{message.from_user.id}</code> ({html.escape(uname)})\n\n"
        f"{html.escape(message.text)}"
    )
    for admin_id in settings.admin_ids:
        try:
            await message.bot.send_message(
                admin_id, text, reply_markup=ticket_reply_kb(ticket_id)
            )
        except Exception:
            continue
