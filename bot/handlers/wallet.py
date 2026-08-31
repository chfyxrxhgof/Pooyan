"""کیف پول: نمایش موجودی و شارژ کارت‌به‌کارت با تایید ادمین."""
from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from ..config import settings
from ..db import Database
from ..keyboards import BTN_WALLET, cancel_kb, payment_review_kb, wallet_kb
from ..texts import money

router = Router(name="wallet")

MIN_TOPUP = 10_000


class TopUpSG(StatesGroup):
    amount = State()
    receipt = State()


async def card_info(db: Database) -> tuple[str, str]:
    number = await db.kv_get("card_number", settings.card_number) or settings.card_number
    holder = await db.kv_get("card_holder", settings.card_holder) or settings.card_holder
    return number, holder


@router.message(F.text == BTN_WALLET)
async def wallet_view(message: Message, db: Database) -> None:
    balance = await db.get_balance(message.from_user.id)
    await message.answer(
        "👛 <b>کیف پول</b>\n\n"
        f"موجودی فعلی: <b>{money(balance)}</b>\n\n"
        "برای خرید سرویس ابتدا کیف پول خود را شارژ کنید.",
        reply_markup=wallet_kb(),
    )


@router.callback_query(F.data == "wallet:topup")
async def topup_start(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(TopUpSG.amount)
    await call.message.answer(
        "💰 مبلغ مورد نظر برای شارژ را به <b>تومان</b> و فقط با عدد بفرستید.\n"
        f"حداقل مبلغ: <b>{money(MIN_TOPUP)}</b>",
        reply_markup=cancel_kb(),
    )
    await call.answer()


@router.message(TopUpSG.amount, F.text)
async def topup_amount(message: Message, state: FSMContext, db: Database) -> None:
    raw = message.text.strip().replace(",", "").replace("،", "")
    raw = raw.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
    if not raw.isdigit():
        await message.answer("❌ لطفاً فقط عدد ارسال کنید.")
        return
    amount = int(raw)
    if amount < MIN_TOPUP:
        await message.answer(f"❌ حداقل مبلغ شارژ {money(MIN_TOPUP)} است.")
        return

    number, holder = await card_info(db)
    await state.update_data(amount=amount)
    await state.set_state(TopUpSG.receipt)
    await message.answer(
        f"💳 مبلغ <b>{money(amount)}</b> را به کارت زیر واریز کنید:\n\n"
        f"<code>{html.escape(number)}</code>\n"
        f"👤 به نام: <b>{html.escape(holder)}</b>\n\n"
        "سپس <b>عکس رسید</b> یا متن شماره پیگیری را ارسال کنید.",
        reply_markup=cancel_kb(),
    )


@router.message(TopUpSG.receipt, F.photo | F.text)
async def topup_receipt(message: Message, state: FSMContext, db: Database) -> None:
    data = await state.get_data()
    amount = int(data.get("amount", 0))
    await state.clear()

    file_id = message.photo[-1].file_id if message.photo else None
    payment_id = await db.create_payment(message.from_user.id, amount, file_id)

    await message.answer(
        f"✅ درخواست شارژ <b>{money(amount)}</b> ثبت شد (کد {payment_id}).\n"
        "پس از بررسی و تایید ادمین، موجودی شما شارژ می‌شود."
    )

    uname = f"@{message.from_user.username}" if message.from_user.username else "—"
    caption = (
        f"💳 <b>درخواست شارژ #{payment_id}</b>\n"
        f"کاربر: <code>{message.from_user.id}</code> ({html.escape(uname)})\n"
        f"مبلغ: <b>{money(amount)}</b>"
    )
    if not file_id and message.text:
        caption += f"\nتوضیح کاربر: {html.escape(message.text)}"

    for admin_id in settings.admin_ids:
        try:
            if file_id:
                await message.bot.send_photo(
                    admin_id, file_id, caption=caption,
                    reply_markup=payment_review_kb(payment_id),
                )
            else:
                await message.bot.send_message(
                    admin_id, caption, reply_markup=payment_review_kb(payment_id)
                )
        except Exception:
            continue
