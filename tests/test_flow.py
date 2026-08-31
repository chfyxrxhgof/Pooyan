"""تست‌های منطق دیتابیس و فروش (بدون نیاز به توکن تلگرام)."""
from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot.db import Database  # noqa: E402
from bot.services.shop import purchase  # noqa: E402


async def scenario() -> None:
    tmp = Path(tempfile.mkdtemp()) / "test.db"
    db = Database(tmp)
    await db.connect()

    # کاربران و معرف
    await db.ensure_user(1, "ali", "Ali")
    await db.ensure_user(2, "sara", "Sara", referrer_id=1)
    assert await db.count_users() == 2
    assert await db.count_referrals(1) == 1
    print("✅ ثبت کاربر و زیرمجموعه")

    # پلن و انبار
    plan_id = await db.add_plan("یک ماهه ۵۰ گیگ", 150_000, 30, 50, "تست")
    added = await db.add_configs(plan_id, ["vless://cfg1", "vless://cfg2", "  ", ""])
    assert added == 2, added
    assert await db.stock_count(plan_id) == 2
    print("✅ ساخت پلن و افزودن کانفیگ")

    # خرید بدون موجودی
    res = await purchase(db, 2, plan_id, referral_percent=10)
    assert not res.ok and res.reason == "low_balance", res
    print("✅ جلوگیری از خرید با موجودی ناکافی")

    # شارژ کیف پول با تایید ادمین
    pay_id = await db.create_payment(2, 200_000, None)
    assert await db.decide_payment(pay_id, True, admin_id=99)
    assert await db.get_balance(2) == 200_000
    assert not await db.decide_payment(pay_id, True, admin_id=99)  # دوباره تایید نشود
    print("✅ شارژ کیف پول و جلوگیری از تایید دوباره")

    # خرید موفق + پورسانت معرف
    res = await purchase(db, 2, plan_id, referral_percent=10)
    assert res.ok, res
    assert res.new_balance == 50_000, res.new_balance
    assert res.config_payload.startswith("vless://")
    assert res.referrer_id == 1 and res.referral_bonus == 15_000
    assert await db.get_balance(1) == 15_000
    assert await db.stock_count(plan_id) == 1
    print("✅ خرید موفق، تحویل کانفیگ و پورسانت معرف")

    # عدم فروش کانفیگ تکراری
    await db.add_balance(2, 200_000)
    res2 = await purchase(db, 2, plan_id, referral_percent=10)
    assert res2.ok and res2.config_payload != res.config_payload
    assert await db.stock_count(plan_id) == 0
    print("✅ هر کانفیگ فقط یک بار فروخته می‌شود")

    # اتمام موجودی انبار
    await db.add_balance(2, 200_000)
    res3 = await purchase(db, 2, plan_id)
    assert not res3.ok and res3.reason == "out_of_stock", res3
    print("✅ مدیریت اتمام انبار")

    # پلن غیرفعال
    await db.toggle_plan(plan_id)
    res4 = await purchase(db, 2, plan_id)
    assert not res4.ok and res4.reason == "inactive"
    await db.toggle_plan(plan_id)
    print("✅ پلن غیرفعال قابل خرید نیست")

    # سفارش‌ها و آمار
    orders = await db.user_orders(2)
    assert len(orders) == 2
    stats = await db.sales_stats()
    assert stats["count"] == 2 and stats["revenue"] == 300_000, stats
    print("✅ سفارش‌های کاربر و آمار فروش")

    # تیکت
    tk = await db.create_ticket(2, "سرویس وصل نمی‌شود")
    assert len(await db.open_tickets()) == 1
    row = await db.answer_ticket(tk, "تنظیمات را بررسی کنید")
    assert row is not None and len(await db.open_tickets()) == 0
    print("✅ تیکت پشتیبانی")

    # تنظیمات کلید-مقدار
    await db.kv_set("card_number", "6037-1111")
    assert await db.kv_get("card_number") == "6037-1111"
    print("✅ تنظیمات شماره کارت")

    # بلاک کاربر
    await db.set_blocked(2, True)
    assert 2 not in await db.all_user_ids()
    print("✅ بلاک کاربر")

    await db.close()
    print("\n🎉 همه تست‌ها با موفقیت پاس شدند.")


if __name__ == "__main__":
    asyncio.run(scenario())
