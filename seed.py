#!/usr/bin/env python3
"""ساخت پلن‌های نمونه و چند کانفیگ تستی برای شروع سریع.

اجرا:  python3 seed.py
"""
from __future__ import annotations

import asyncio

from bot.config import settings
from bot.db import Database

SAMPLE_PLANS = [
    ("🥉 یک ماهه ۳۰ گیگ", 120_000, 30, 30, "مناسب گشت‌وگذار و شبکه‌های اجتماعی"),
    ("🥈 یک ماهه ۶۰ گیگ", 200_000, 30, 60, "مناسب استریم و دانلود متوسط"),
    ("🥇 سه ماهه نامحدود", 550_000, 90, 0, "بدون محدودیت حجم، پرسرعت"),
]


async def main() -> None:
    db = Database(settings.abs_db_path)
    await db.connect()

    if await db.list_plans(only_active=False):
        print("ℹ️ پلن‌ها از قبل وجود دارند؛ کاری انجام نشد.")
        await db.close()
        return

    for title, price, days, traffic, desc in SAMPLE_PLANS:
        plan_id = await db.add_plan(title, price, days, traffic, desc)
        demo = [f"vless://demo-{plan_id}-{i}@example.com:443?security=tls#Sample" for i in range(1, 4)]
        added = await db.add_configs(plan_id, demo)
        print(f"✅ پلن «{title}» ساخته شد (کد {plan_id}) با {added} کانفیگ نمونه")

    print("\n🎉 آماده است. کانفیگ‌های نمونه را از پنل مدیریت با کانفیگ‌های واقعی جایگزین کنید.")
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
