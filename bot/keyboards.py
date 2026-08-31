"""کیبوردهای ربات."""
from __future__ import annotations

from typing import Iterable, Sequence

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from .texts import money

BTN_BUY = "🛒 خرید سرویس"
BTN_WALLET = "👛 کیف پول"
BTN_MY_SERVICES = "📦 سرویس‌های من"
BTN_SUPPORT = "🎧 پشتیبانی"
BTN_HELP = "❓ راهنما"
BTN_REFERRAL = "🎁 زیرمجموعه‌گیری"
BTN_ADMIN = "⚙️ پنل مدیریت"


def main_menu(is_admin: bool = False) -> ReplyKeyboardMarkup:
    rows: list[list[KeyboardButton]] = [
        [KeyboardButton(text=BTN_BUY), KeyboardButton(text=BTN_MY_SERVICES)],
        [KeyboardButton(text=BTN_WALLET), KeyboardButton(text=BTN_REFERRAL)],
        [KeyboardButton(text=BTN_SUPPORT), KeyboardButton(text=BTN_HELP)],
    ]
    if is_admin:
        rows.append([KeyboardButton(text=BTN_ADMIN)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def plans_kb(plans: Sequence, stocks: dict[int, int]) -> InlineKeyboardMarkup:
    rows = []
    for p in plans:
        stock = stocks.get(int(p["id"]), 0)
        mark = "" if stock > 0 else " (ناموجود)"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{p['title']} • {money(int(p['price']))}{mark}",
                    callback_data=f"plan:{p['id']}",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def plan_confirm_kb(plan_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ پرداخت از کیف پول", callback_data=f"buy:{plan_id}")],
            [InlineKeyboardButton(text="👛 شارژ کیف پول", callback_data="wallet:topup")],
            [InlineKeyboardButton(text="🔙 بازگشت", callback_data="buy:list")],
        ]
    )


def wallet_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ شارژ کیف پول", callback_data="wallet:topup")],
        ]
    )


def cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="❌ انصراف", callback_data="cancel")]]
    )


def payment_review_kb(payment_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ تایید", callback_data=f"pay:ok:{payment_id}"),
                InlineKeyboardButton(text="❌ رد", callback_data=f"pay:no:{payment_id}"),
            ]
        ]
    )


def ticket_reply_kb(ticket_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✍️ پاسخ", callback_data=f"tk:reply:{ticket_id}")]
        ]
    )


def admin_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📋 پلن‌ها", callback_data="adm:plans"),
                InlineKeyboardButton(text="➕ پلن جدید", callback_data="adm:plan_new"),
            ],
            [
                InlineKeyboardButton(text="📥 افزودن کانفیگ", callback_data="adm:cfg_add"),
                InlineKeyboardButton(text="📊 آمار", callback_data="adm:stats"),
            ],
            [
                InlineKeyboardButton(text="💳 پرداخت‌های در انتظار", callback_data="adm:pays"),
                InlineKeyboardButton(text="🎧 تیکت‌ها", callback_data="adm:tickets"),
            ],
            [
                InlineKeyboardButton(text="💰 تغییر موجودی کاربر", callback_data="adm:balance"),
                InlineKeyboardButton(text="📣 پیام همگانی", callback_data="adm:broadcast"),
            ],
            [InlineKeyboardButton(text="🏦 تنظیم شماره کارت", callback_data="adm:card")],
        ]
    )


def admin_plans_kb(plans: Iterable, stocks: dict[int, int]) -> InlineKeyboardMarkup:
    rows = []
    for p in plans:
        pid = int(p["id"])
        state = "🟢" if p["is_active"] else "🔴"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{state} {p['title']} | {money(int(p['price']))} | انبار: {stocks.get(pid, 0)}",
                    callback_data=f"adm:plan:{pid}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="🔙 بازگشت", callback_data="adm:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_plan_kb(plan_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔄 فعال/غیرفعال", callback_data=f"adm:ptoggle:{plan_id}"),
                InlineKeyboardButton(text="🗑 حذف", callback_data=f"adm:pdel:{plan_id}"),
            ],
            [InlineKeyboardButton(text="📥 افزودن کانفیگ", callback_data=f"adm:cfg:{plan_id}")],
            [InlineKeyboardButton(text="🔙 بازگشت", callback_data="adm:plans")],
        ]
    )


def choose_plan_kb(plans: Iterable, prefix: str) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"{p['title']}", callback_data=f"{prefix}:{p['id']}")]
        for p in plans
    ]
    rows.append([InlineKeyboardButton(text="🔙 بازگشت", callback_data="adm:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def join_channel_kb(channel: str) -> InlineKeyboardMarkup:
    url = channel if channel.startswith("http") else f"https://t.me/{channel.lstrip('@')}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📢 عضویت در کانال", url=url)],
            [InlineKeyboardButton(text="✅ عضو شدم", callback_data="check_join")],
        ]
    )
