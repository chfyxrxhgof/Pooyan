"""پنل مدیریت: پلن‌ها، انبار کانفیگ، پرداخت‌ها، تیکت‌ها، آمار، پیام همگانی."""
from __future__ import annotations

import asyncio
import html

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from ..config import settings
from ..db import Database
from ..keyboards import (
    BTN_ADMIN,
    admin_menu,
    admin_plan_kb,
    admin_plans_kb,
    cancel_kb,
    choose_plan_kb,
    payment_review_kb,
)
from ..texts import ADMIN_ONLY, money

router = Router(name="admin")


class AdminSG(StatesGroup):
    plan_new = State()
    cfg_plan = State()
    cfg_payload = State()
    broadcast = State()
    balance = State()
    card = State()
    ticket_answer = State()


def _admin_only(user_id: int) -> bool:
    return settings.is_admin(user_id)


@router.message(Command("admin"))
@router.message(F.text == BTN_ADMIN)
async def admin_home(message: Message, state: FSMContext) -> None:
    if not _admin_only(message.from_user.id):
        await message.answer(ADMIN_ONLY)
        return
    await state.clear()
    await message.answer("⚙️ <b>پنل مدیریت</b>", reply_markup=admin_menu())


@router.callback_query(F.data == "adm:home")
async def cb_home(call: CallbackQuery, state: FSMContext) -> None:
    if not _admin_only(call.from_user.id):
        await call.answer(ADMIN_ONLY, show_alert=True)
        return
    await state.clear()
    await call.message.edit_text("⚙️ <b>پنل مدیریت</b>", reply_markup=admin_menu())
    await call.answer()


# ---------------- plans ----------------
@router.callback_query(F.data == "adm:plans")
async def cb_plans(call: CallbackQuery, db: Database) -> None:
    if not _admin_only(call.from_user.id):
        await call.answer(ADMIN_ONLY, show_alert=True)
        return
    plans = await db.list_plans(only_active=False)
    if not plans:
        await call.answer("هیچ پلنی ثبت نشده", show_alert=True)
        return
    stocks = {int(p["id"]): await db.stock_count(int(p["id"])) for p in plans}
    await call.message.edit_text("📋 <b>پلن‌ها</b>", reply_markup=admin_plans_kb(plans, stocks))
    await call.answer()


@router.callback_query(F.data.startswith("adm:plan:"))
async def cb_plan(call: CallbackQuery, db: Database) -> None:
    plan_id = int(call.data.split(":")[2])
    plan = await db.get_plan(plan_id)
    if plan is None:
        await call.answer("یافت نشد", show_alert=True)
        return
    stock = await db.stock_count(plan_id)
    await call.message.edit_text(
        f"📦 <b>{html.escape(plan['title'])}</b>\n"
        f"💵 {money(int(plan['price']))} | ⏳ {plan['days']} روز | "
        f"📶 {plan['traffic_gb'] or 'نامحدود'}\n"
        f"🗃 انبار: <b>{stock}</b>\n"
        f"وضعیت: {'🟢 فعال' if plan['is_active'] else '🔴 غیرفعال'}",
        reply_markup=admin_plan_kb(plan_id),
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:ptoggle:"))
async def cb_plan_toggle(call: CallbackQuery, db: Database) -> None:
    plan_id = int(call.data.split(":")[2])
    await db.toggle_plan(plan_id)
    await call.answer("تغییر کرد ✅")
    await cb_plan(call, db)


@router.callback_query(F.data.startswith("adm:pdel:"))
async def cb_plan_delete(call: CallbackQuery, db: Database) -> None:
    plan_id = int(call.data.split(":")[2])
    await db.delete_plan(plan_id)
    await call.answer("حذف شد ✅")
    await cb_plans(call, db)


@router.callback_query(F.data == "adm:plan_new")
async def cb_plan_new(call: CallbackQuery, state: FSMContext) -> None:
    if not _admin_only(call.from_user.id):
        await call.answer(ADMIN_ONLY, show_alert=True)
        return
    await state.set_state(AdminSG.plan_new)
    await call.message.answer(
        "➕ <b>پلن جدید</b>\n\nاطلاعات را در یک خط و با <code>|</code> جدا کنید:\n\n"
        "<code>عنوان | قیمت | روز | حجم(GB) | توضیح</code>\n\n"
        "مثال:\n<code>یک ماهه ۵۰ گیگ | 150000 | 30 | 50 | مناسب موبایل</code>\n"
        "برای حجم نامحدود عدد 0 بگذارید.",
        reply_markup=cancel_kb(),
    )
    await call.answer()


@router.message(AdminSG.plan_new, F.text)
async def plan_new_save(message: Message, state: FSMContext, db: Database) -> None:
    parts = [p.strip() for p in message.text.split("|")]
    if len(parts) < 4:
        await message.answer("❌ فرمت اشتباه است. حداقل ۴ بخش لازم است.")
        return
    title, price_s, days_s, traffic_s = parts[0], parts[1], parts[2], parts[3]
    desc = parts[4] if len(parts) > 4 else ""
    tr = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
    try:
        price = int(price_s.translate(tr).replace(",", ""))
        days = int(days_s.translate(tr))
        traffic = int(traffic_s.translate(tr))
    except ValueError:
        await message.answer("❌ قیمت/روز/حجم باید عدد باشند.")
        return

    plan_id = await db.add_plan(title, price, days, traffic, desc)
    await state.clear()
    await message.answer(
        f"✅ پلن «{html.escape(title)}» با کد <code>{plan_id}</code> ساخته شد.\n"
        "حالا از «افزودن کانفیگ» موجودی انبار را پر کنید.",
        reply_markup=admin_menu(),
    )


# ---------------- config stock ----------------
@router.callback_query(F.data == "adm:cfg_add")
async def cb_cfg_add(call: CallbackQuery, db: Database) -> None:
    if not _admin_only(call.from_user.id):
        await call.answer(ADMIN_ONLY, show_alert=True)
        return
    plans = await db.list_plans(only_active=False)
    if not plans:
        await call.answer("ابتدا یک پلن بسازید", show_alert=True)
        return
    await call.message.edit_text(
        "📥 برای کدام پلن کانفیگ اضافه می‌کنید؟",
        reply_markup=choose_plan_kb(plans, "adm:cfg"),
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:cfg:"))
async def cb_cfg_plan(call: CallbackQuery, state: FSMContext) -> None:
    plan_id = int(call.data.split(":")[2])
    await state.update_data(plan_id=plan_id)
    await state.set_state(AdminSG.cfg_payload)
    await call.message.answer(
        "📥 کانفیگ‌ها را ارسال کنید (هر خط یک کانفیگ).\n"
        "می‌توانید چند vless/vmess/trojan/ss را یکجا پیست کنید.",
        reply_markup=cancel_kb(),
    )
    await call.answer()


@router.message(AdminSG.cfg_payload, F.text)
async def cfg_save(message: Message, state: FSMContext, db: Database) -> None:
    data = await state.get_data()
    plan_id = int(data.get("plan_id", 0))
    lines = [ln.strip() for ln in message.text.splitlines() if ln.strip()]
    added = await db.add_configs(plan_id, lines)
    stock = await db.stock_count(plan_id)
    await state.clear()
    await message.answer(
        f"✅ {added} کانفیگ اضافه شد.\n🗃 موجودی فعلی انبار: <b>{stock}</b>",
        reply_markup=admin_menu(),
    )


# ---------------- stats ----------------
@router.callback_query(F.data == "adm:stats")
async def cb_stats(call: CallbackQuery, db: Database) -> None:
    if not _admin_only(call.from_user.id):
        await call.answer(ADMIN_ONLY, show_alert=True)
        return
    users = await db.count_users()
    sales = await db.sales_stats()
    plans = await db.list_plans(only_active=False)
    stock_total = sum([await db.stock_count(int(p["id"])) for p in plans]) if plans else 0
    pending = len(await db.pending_payments())
    tickets = len(await db.open_tickets())
    await call.message.edit_text(
        "📊 <b>آمار ربات</b>\n\n"
        f"👥 کاربران: <b>{users}</b>\n"
        f"🧾 فروش‌ها: <b>{sales['count']}</b>\n"
        f"💰 درآمد کل: <b>{money(sales['revenue'])}</b>\n"
        f"📋 پلن‌ها: <b>{len(plans)}</b>\n"
        f"🗃 کانفیگ موجود: <b>{stock_total}</b>\n"
        f"💳 پرداخت در انتظار: <b>{pending}</b>\n"
        f"🎧 تیکت باز: <b>{tickets}</b>",
        reply_markup=admin_menu(),
    )
    await call.answer()


# ---------------- payments ----------------
@router.callback_query(F.data == "adm:pays")
async def cb_pays(call: CallbackQuery, db: Database) -> None:
    if not _admin_only(call.from_user.id):
        await call.answer(ADMIN_ONLY, show_alert=True)
        return
    rows = await db.pending_payments()
    if not rows:
        await call.answer("پرداخت در انتظاری وجود ندارد ✅", show_alert=True)
        return
    for r in rows[:15]:
        text = (
            f"💳 <b>درخواست #{r['id']}</b>\n"
            f"کاربر: <code>{r['user_id']}</code>\n"
            f"مبلغ: <b>{money(int(r['amount']))}</b>"
        )
        if r["receipt_file"]:
            await call.message.answer_photo(
                r["receipt_file"], caption=text,
                reply_markup=payment_review_kb(int(r["id"])),
            )
        else:
            await call.message.answer(text, reply_markup=payment_review_kb(int(r["id"])))
    await call.answer()


@router.callback_query(F.data.startswith("pay:"))
async def cb_pay_decide(call: CallbackQuery, db: Database) -> None:
    if not _admin_only(call.from_user.id):
        await call.answer(ADMIN_ONLY, show_alert=True)
        return
    _, action, pid_s = call.data.split(":")
    payment_id = int(pid_s)
    row = await db.get_payment(payment_id)
    if row is None:
        await call.answer("یافت نشد", show_alert=True)
        return
    approve = action == "ok"
    done = await db.decide_payment(payment_id, approve, call.from_user.id)
    if not done:
        await call.answer("این درخواست قبلاً بررسی شده", show_alert=True)
        return

    verdict = "✅ تایید شد" if approve else "❌ رد شد"
    try:
        if call.message.photo:
            await call.message.edit_caption(caption=(call.message.caption or "") + f"\n\n{verdict}")
        else:
            await call.message.edit_text((call.message.text or "") + f"\n\n{verdict}")
    except Exception:
        pass

    user_id = int(row["user_id"])
    amount = int(row["amount"])
    try:
        if approve:
            balance = await db.get_balance(user_id)
            await call.bot.send_message(
                user_id,
                f"✅ شارژ <b>{money(amount)}</b> تایید شد.\n"
                f"👛 موجودی جدید: <b>{money(balance)}</b>",
            )
        else:
            await call.bot.send_message(
                user_id,
                f"❌ درخواست شارژ <b>{money(amount)}</b> تایید نشد.\n"
                "در صورت اشتباه با پشتیبانی تماس بگیرید.",
            )
    except Exception:
        pass
    await call.answer(verdict)


# ---------------- tickets ----------------
@router.callback_query(F.data == "adm:tickets")
async def cb_tickets(call: CallbackQuery, db: Database) -> None:
    if not _admin_only(call.from_user.id):
        await call.answer(ADMIN_ONLY, show_alert=True)
        return
    from ..keyboards import ticket_reply_kb

    rows = await db.open_tickets()
    if not rows:
        await call.answer("تیکت بازی وجود ندارد ✅", show_alert=True)
        return
    for r in rows[:15]:
        await call.message.answer(
            f"🎧 <b>تیکت #{r['id']}</b>\n"
            f"کاربر: <code>{r['user_id']}</code>\n\n{html.escape(str(r['text']))}",
            reply_markup=ticket_reply_kb(int(r["id"])),
        )
    await call.answer()


@router.callback_query(F.data.startswith("tk:reply:"))
async def cb_ticket_reply(call: CallbackQuery, state: FSMContext) -> None:
    if not _admin_only(call.from_user.id):
        await call.answer(ADMIN_ONLY, show_alert=True)
        return
    ticket_id = int(call.data.split(":")[2])
    await state.update_data(ticket_id=ticket_id)
    await state.set_state(AdminSG.ticket_answer)
    await call.message.answer(
        f"✍️ پاسخ خود را برای تیکت #{ticket_id} بنویسید:", reply_markup=cancel_kb()
    )
    await call.answer()


@router.message(AdminSG.ticket_answer, F.text)
async def ticket_answer_save(message: Message, state: FSMContext, db: Database) -> None:
    data = await state.get_data()
    ticket_id = int(data.get("ticket_id", 0))
    row = await db.answer_ticket(ticket_id, message.text)
    await state.clear()
    if row is None:
        await message.answer("❌ تیکت یافت نشد.", reply_markup=admin_menu())
        return
    try:
        await message.bot.send_message(
            int(row["user_id"]),
            f"🎧 <b>پاسخ پشتیبانی</b>\n\n{html.escape(message.text)}",
        )
        await message.answer("✅ پاسخ ارسال شد.", reply_markup=admin_menu())
    except Exception:
        await message.answer("⚠️ ارسال به کاربر ناموفق بود (احتمالاً ربات را بلاک کرده).")


# ---------------- balance ----------------
@router.callback_query(F.data == "adm:balance")
async def cb_balance(call: CallbackQuery, state: FSMContext) -> None:
    if not _admin_only(call.from_user.id):
        await call.answer(ADMIN_ONLY, show_alert=True)
        return
    await state.set_state(AdminSG.balance)
    await call.message.answer(
        "💰 آیدی کاربر و مبلغ را بفرستید (مبلغ منفی = کاهش):\n\n"
        "<code>123456789 50000</code>",
        reply_markup=cancel_kb(),
    )
    await call.answer()


@router.message(AdminSG.balance, F.text)
async def balance_save(message: Message, state: FSMContext, db: Database) -> None:
    parts = message.text.split()
    if len(parts) != 2:
        await message.answer("❌ فرمت اشتباه. مثال: <code>123456789 50000</code>")
        return
    try:
        user_id, amount = int(parts[0]), int(parts[1])
    except ValueError:
        await message.answer("❌ اعداد نامعتبر.")
        return
    if await db.get_user(user_id) is None:
        await message.answer("❌ این کاربر در ربات ثبت نشده است.")
        return
    new_balance = await db.add_balance(user_id, amount)
    await state.clear()
    await message.answer(
        f"✅ انجام شد. موجودی جدید کاربر: <b>{money(new_balance)}</b>",
        reply_markup=admin_menu(),
    )
    try:
        verb = "افزایش" if amount >= 0 else "کاهش"
        await message.bot.send_message(
            user_id,
            f"ℹ️ موجودی کیف پول شما {verb} یافت.\n"
            f"👛 موجودی جدید: <b>{money(new_balance)}</b>",
        )
    except Exception:
        pass


# ---------------- card ----------------
@router.callback_query(F.data == "adm:card")
async def cb_card(call: CallbackQuery, state: FSMContext) -> None:
    if not _admin_only(call.from_user.id):
        await call.answer(ADMIN_ONLY, show_alert=True)
        return
    await state.set_state(AdminSG.card)
    await call.message.answer(
        "🏦 شماره کارت و نام صاحب حساب را با <code>|</code> بفرستید:\n\n"
        "<code>6037991234567890 | علی رضایی</code>",
        reply_markup=cancel_kb(),
    )
    await call.answer()


@router.message(AdminSG.card, F.text)
async def card_save(message: Message, state: FSMContext, db: Database) -> None:
    parts = [p.strip() for p in message.text.split("|")]
    if len(parts) < 2:
        await message.answer("❌ فرمت اشتباه است.")
        return
    await db.kv_set("card_number", parts[0])
    await db.kv_set("card_holder", parts[1])
    await state.clear()
    await message.answer("✅ اطلاعات کارت ذخیره شد.", reply_markup=admin_menu())


# ---------------- broadcast ----------------
@router.callback_query(F.data == "adm:broadcast")
async def cb_broadcast(call: CallbackQuery, state: FSMContext) -> None:
    if not _admin_only(call.from_user.id):
        await call.answer(ADMIN_ONLY, show_alert=True)
        return
    await state.set_state(AdminSG.broadcast)
    await call.message.answer(
        "📣 پیام همگانی خود را ارسال کنید (متن پشتیبانی از HTML):",
        reply_markup=cancel_kb(),
    )
    await call.answer()


@router.message(AdminSG.broadcast, F.text)
async def broadcast_send(message: Message, state: FSMContext, db: Database) -> None:
    await state.clear()
    user_ids = await db.all_user_ids()
    sent = failed = 0
    status = await message.answer(f"⏳ در حال ارسال به {len(user_ids)} کاربر...")
    for i, uid in enumerate(user_ids, 1):
        try:
            await message.bot.send_message(uid, message.text)
            sent += 1
        except Exception:
            failed += 1
        if i % 25 == 0:
            await asyncio.sleep(1)
    await status.edit_text(
        f"📣 <b>پیام همگانی ارسال شد</b>\n✅ موفق: {sent}\n❌ ناموفق: {failed}"
    )
