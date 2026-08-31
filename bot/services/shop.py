"""منطق فروش: خرید از کیف پول و تحویل کانفیگ + پورسانت معرف."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from ..db import Database


@dataclass
class PurchaseResult:
    ok: bool
    reason: str = ""            # ok | no_plan | inactive | low_balance | out_of_stock
    config_payload: str = ""
    order_id: int = 0
    new_balance: int = 0
    price: int = 0
    plan_title: str = ""
    referrer_id: Optional[int] = None
    referral_bonus: int = 0


async def purchase(
    db: Database, user_id: int, plan_id: int, referral_percent: int = 0
) -> PurchaseResult:
    """خرید یک پلن با کسر از کیف پول. اتمیک و قابل تست."""
    plan = await db.get_plan(plan_id)
    if plan is None:
        return PurchaseResult(False, "no_plan")
    if not plan["is_active"]:
        return PurchaseResult(False, "inactive")

    price = int(plan["price"])
    balance = await db.get_balance(user_id)
    if balance < price:
        return PurchaseResult(False, "low_balance", price=price, new_balance=balance)

    if await db.stock_count(plan_id) <= 0:
        return PurchaseResult(False, "out_of_stock", price=price)

    config = await db.take_config(plan_id, user_id)
    if config is None:
        return PurchaseResult(False, "out_of_stock", price=price)

    new_balance = await db.add_balance(user_id, -price)
    order_id = await db.create_order(user_id, plan_id, int(config["id"]), price)

    # پورسانت معرف
    referrer_id = None
    bonus = 0
    user = await db.get_user(user_id)
    if user and user["referrer_id"] and referral_percent > 0:
        referrer_id = int(user["referrer_id"])
        bonus = price * referral_percent // 100
        if bonus > 0:
            await db.add_balance(referrer_id, bonus)
        else:
            referrer_id = None

    return PurchaseResult(
        ok=True,
        reason="ok",
        config_payload=str(config["payload"]),
        order_id=order_id,
        new_balance=new_balance,
        price=price,
        plan_title=str(plan["title"]),
        referrer_id=referrer_id,
        referral_bonus=bonus,
    )
