"""هندلرهای خرید سرویس و مشاهده سرویس‌های خریداری‌شده."""
from __future__ import annotations

import html
from datetime import datetime, timedelta

from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from ..config import settings
from ..db import Database
from ..keyboards import BTN_BUY, BTN_MY_SERVICES, plan_confirm_kb, plans_kb
from ..services.shop import purchase
from ..texts import NOT_ENOUGH_BALANCE, NO_PLANS, OUT_OF_STOCK, money

router = Router(name="shop")


def _fmt_plan(plan, stock: int) -> str:
    traffic = f"{plan['traffic_gb']} گیگابایت" if plan["traffic_gb"] else "نامحدود"
    desc = f"\n\n📝 {html.escape(plan['description'])}" if plan["description"] else ""
    return (
        f"📦 <b>{html.escape(plan['title'])}</b>\n\n"
        f"⏳ مدت: <b>{plan['days']} روز</b>\n"
        f"📶 حجم: <b>{traffic}</b>\n"
        f"💵 قیمت: <b>{money(int(plan['price']))}</b>\n"
        f"🗃 موجودی: <b>{stock}</b>{desc}"
    )


async def _send_plan_list(target: Message, db: Database, edit: bool = False) -> None:
    plans = await db.list_plans(only_active=True)
    if not plans:
        await target.answer(NO_PLANS)
        return
    stocks = {int(p["id"]): await db.stock_count(int(p["id"])) for p in plans}
    text = "🛒 <b>لیست سرویس‌ها</b>\n\nیکی از پلن‌های زیر را انتخاب کنید:"
    kb = plans_kb(plans, stocks)
    if edit:
        await target.edit_text(text, reply_markup=kb)
    else:
        await target.answer(text, reply_markup=kb)


@router.message(F.text == BTN_BUY)
async def buy_menu(message: Message, db: Database) -> None:
    await _send_plan_list(message, db)


@router.callback_query(F.data == "buy:list")
async def buy_list(call: CallbackQuery, db: Database) -> None:
    await _send_plan_list(call.message, db, edit=True)
    await call.answer()


@router.callback_query(F.data.startswith("plan:"))
async def plan_details(call: CallbackQuery, db: Database) -> None:
    plan_id = int(call.data.split(":")[1])
    plan = await db.get_plan(plan_id)
    if plan is None:
        await call.answer("پلن یافت نشد", show_alert=True)
        return
    stock = await db.stock_count(plan_id)
    balance = await db.get_balance(call.from_user.id)
    text = _fmt_plan(plan, stock) + f"\n\n👛 موجودی شما: <b>{money(balance)}</b>"
    await call.message.edit_text(text, reply_markup=plan_confirm_kb(plan_id))
    await call.answer()


@router.callback_query(F.data.startswith("buy:") & ~F.data.contains("list"))
async def do_buy(call: CallbackQuery, db: Database) -> None:
    plan_id = int(call.data.split(":")[1])
    result = await purchase(db, call.from_user.id, plan_id, settings.referral_percent)

    if not result.ok:
        messages = {
            "no_plan": "پلن یافت نشد",
            "inactive": "این پلن غیرفعال است",
            "low_balance": NOT_ENOUGH_BALANCE,
            "out_of_stock": OUT_OF_STOCK,
        }
        await call.answer(messages.get(result.reason, "خطا در خرید"), show_alert=True)
        return

    plan = await db.get_plan(plan_id)
    expire = (datetime.now() + timedelta(days=int(plan["days"]))).strftime("%Y-%m-%d")
    await call.message.edit_text(
        "✅ <b>خرید با موفقیت انجام شد</b>\n\n"
        f"📦 سرویس: <b>{html.escape(result.plan_title)}</b>\n"
        f"🧾 شماره سفارش: <code>{result.order_id}</code>\n"
        f"📅 اعتبار تا: <b>{expire}</b>\n"
        f"👛 موجودی جدید: <b>{money(result.new_balance)}</b>\n\n"
        "🔽 کانفیگ شما در پیام بعدی ارسال می‌شود."
    )
    await call.message.answer(
        f"<code>{html.escape(result.config_payload)}</code>\n\n"
        "📌 روی متن بالا بزنید تا کپی شود، سپس در برنامه‌ی خود Import کنید.\n"
        "برای راهنمای اتصال دکمه «راهنما» را بزنید."
    )
    await call.answer("خرید موفق ✅")

    if result.referrer_id and result.referral_bonus:
        try:
            await call.bot.send_message(
                result.referrer_id,
                f"🎁 پورسانت زیرمجموعه: <b>{money(result.referral_bonus)}</b>"
                " به کیف پول شما اضافه شد.",
            )
        except Exception:
            pass

    for admin_id in settings.admin_ids:
        try:
            await call.bot.send_message(
                admin_id,
                f"💸 فروش جدید #{result.order_id}\n"
                f"کاربر: <code>{call.from_user.id}</code>\n"
                f"پلن: {html.escape(result.plan_title)}\n"
                f"مبلغ: {money(result.price)}",
            )
        except Exception:
            continue


@router.message(F.text == BTN_MY_SERVICES)
async def my_services(message: Message, db: Database) -> None:
    orders = await db.user_orders(message.from_user.id)
    if not orders:
        await message.answer("📭 هنوز سرویسی خریداری نکرده‌اید.")
        return

    await message.answer(f"📦 <b>سرویس‌های شما ({len(orders)})</b>")
    for o in orders[:10]:
        created = datetime.fromtimestamp(int(o["created_at"]))
        expire = created + timedelta(days=int(o["days"] or 30))
        remaining = (expire - datetime.now()).days
        status = f"{remaining} روز باقی‌مانده" if remaining >= 0 else "منقضی شده"
        payload = html.escape(str(o["payload"] or "—"))
        await message.answer(
            f"🧾 سفارش <code>{o['id']}</code>\n"
            f"📦 {html.escape(str(o['title'] or '—'))}\n"
            f"📅 خرید: {created.strftime('%Y-%m-%d')} | ⏳ {status}\n\n"
            f"<code>{payload}</code>"
        )
