"""لایه دیتابیس (SQLite با aiosqlite)."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Iterable, Optional

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id       INTEGER PRIMARY KEY,
    username      TEXT,
    first_name    TEXT,
    balance       INTEGER NOT NULL DEFAULT 0,
    referrer_id   INTEGER,
    is_blocked    INTEGER NOT NULL DEFAULT 0,
    created_at    INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS plans (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT    NOT NULL,
    description   TEXT    DEFAULT '',
    price         INTEGER NOT NULL,
    days          INTEGER NOT NULL DEFAULT 30,
    traffic_gb    INTEGER NOT NULL DEFAULT 0,
    is_active     INTEGER NOT NULL DEFAULT 1,
    created_at    INTEGER NOT NULL
);

-- انبار کانفیگ‌ها: هر ردیف یک کانفیگ آماده فروش برای یک پلن
CREATE TABLE IF NOT EXISTS configs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id       INTEGER NOT NULL,
    payload       TEXT    NOT NULL,
    is_sold       INTEGER NOT NULL DEFAULT 0,
    sold_to       INTEGER,
    sold_at       INTEGER,
    created_at    INTEGER NOT NULL,
    FOREIGN KEY (plan_id) REFERENCES plans (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS orders (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL,
    plan_id       INTEGER NOT NULL,
    config_id     INTEGER,
    price         INTEGER NOT NULL,
    status        TEXT    NOT NULL DEFAULT 'paid',  -- paid | failed
    created_at    INTEGER NOT NULL
);

-- درخواست شارژ کیف پول (کارت به کارت با تایید ادمین)
CREATE TABLE IF NOT EXISTS payments (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL,
    amount        INTEGER NOT NULL,
    receipt_file  TEXT,
    status        TEXT    NOT NULL DEFAULT 'pending', -- pending | approved | rejected
    admin_id      INTEGER,
    created_at    INTEGER NOT NULL,
    decided_at    INTEGER
);

CREATE TABLE IF NOT EXISTS tickets (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL,
    text          TEXT    NOT NULL,
    answer        TEXT,
    status        TEXT    NOT NULL DEFAULT 'open',  -- open | answered
    created_at    INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS settings_kv (
    key           TEXT PRIMARY KEY,
    value         TEXT
);

CREATE INDEX IF NOT EXISTS idx_configs_plan ON configs (plan_id, is_sold);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders (user_id);
CREATE INDEX IF NOT EXISTS idx_payments_status ON payments (status);
"""


def now() -> int:
    return int(time.time())


class Database:
    def __init__(self, path: str | Path):
        self.path = str(path)
        self._conn: Optional[aiosqlite.Connection] = None

    # ---------- infra ----------
    async def connect(self) -> None:
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA foreign_keys = ON")
        await self._conn.executescript(SCHEMA)
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database is not connected. call connect() first")
        return self._conn

    async def execute(self, sql: str, params: Iterable[Any] = ()) -> int:
        cur = await self.conn.execute(sql, tuple(params))
        await self.conn.commit()
        return cur.lastrowid or 0

    async def fetchone(self, sql: str, params: Iterable[Any] = ()) -> Optional[aiosqlite.Row]:
        cur = await self.conn.execute(sql, tuple(params))
        row = await cur.fetchone()
        await cur.close()
        return row

    async def fetchall(self, sql: str, params: Iterable[Any] = ()) -> list[aiosqlite.Row]:
        cur = await self.conn.execute(sql, tuple(params))
        rows = await cur.fetchall()
        await cur.close()
        return list(rows)

    # ---------- users ----------
    async def ensure_user(
        self,
        user_id: int,
        username: str | None = None,
        first_name: str | None = None,
        referrer_id: int | None = None,
    ) -> aiosqlite.Row:
        row = await self.fetchone("SELECT * FROM users WHERE user_id = ?", (user_id,))
        if row is None:
            if referrer_id == user_id:
                referrer_id = None
            if referrer_id is not None:
                exists = await self.fetchone(
                    "SELECT 1 FROM users WHERE user_id = ?", (referrer_id,)
                )
                if exists is None:
                    referrer_id = None
            await self.execute(
                "INSERT INTO users (user_id, username, first_name, referrer_id, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (user_id, username, first_name, referrer_id, now()),
            )
            row = await self.fetchone("SELECT * FROM users WHERE user_id = ?", (user_id,))
        else:
            await self.execute(
                "UPDATE users SET username = ?, first_name = ? WHERE user_id = ?",
                (username, first_name, user_id),
            )
        assert row is not None
        return row

    async def get_user(self, user_id: int) -> Optional[aiosqlite.Row]:
        return await self.fetchone("SELECT * FROM users WHERE user_id = ?", (user_id,))

    async def get_balance(self, user_id: int) -> int:
        row = await self.fetchone("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        return int(row["balance"]) if row else 0

    async def add_balance(self, user_id: int, amount: int) -> int:
        await self.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id)
        )
        return await self.get_balance(user_id)

    async def set_blocked(self, user_id: int, blocked: bool) -> None:
        await self.execute(
            "UPDATE users SET is_blocked = ? WHERE user_id = ?", (1 if blocked else 0, user_id)
        )

    async def count_users(self) -> int:
        row = await self.fetchone("SELECT COUNT(*) AS c FROM users")
        return int(row["c"]) if row else 0

    async def all_user_ids(self) -> list[int]:
        rows = await self.fetchall("SELECT user_id FROM users WHERE is_blocked = 0")
        return [int(r["user_id"]) for r in rows]

    async def count_referrals(self, user_id: int) -> int:
        row = await self.fetchone(
            "SELECT COUNT(*) AS c FROM users WHERE referrer_id = ?", (user_id,)
        )
        return int(row["c"]) if row else 0

    # ---------- plans ----------
    async def add_plan(
        self, title: str, price: int, days: int, traffic_gb: int, description: str = ""
    ) -> int:
        return await self.execute(
            "INSERT INTO plans (title, description, price, days, traffic_gb, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (title, description, price, days, traffic_gb, now()),
        )

    async def get_plan(self, plan_id: int) -> Optional[aiosqlite.Row]:
        return await self.fetchone("SELECT * FROM plans WHERE id = ?", (plan_id,))

    async def list_plans(self, only_active: bool = True) -> list[aiosqlite.Row]:
        sql = "SELECT * FROM plans"
        if only_active:
            sql += " WHERE is_active = 1"
        sql += " ORDER BY price ASC"
        return await self.fetchall(sql)

    async def toggle_plan(self, plan_id: int) -> None:
        await self.execute(
            "UPDATE plans SET is_active = 1 - is_active WHERE id = ?", (plan_id,)
        )

    async def delete_plan(self, plan_id: int) -> None:
        await self.execute("DELETE FROM plans WHERE id = ?", (plan_id,))

    # ---------- configs (stock) ----------
    async def add_configs(self, plan_id: int, payloads: list[str]) -> int:
        added = 0
        for payload in payloads:
            payload = payload.strip()
            if not payload:
                continue
            await self.execute(
                "INSERT INTO configs (plan_id, payload, created_at) VALUES (?, ?, ?)",
                (plan_id, payload, now()),
            )
            added += 1
        return added

    async def stock_count(self, plan_id: int) -> int:
        row = await self.fetchone(
            "SELECT COUNT(*) AS c FROM configs WHERE plan_id = ? AND is_sold = 0", (plan_id,)
        )
        return int(row["c"]) if row else 0

    async def take_config(self, plan_id: int, user_id: int) -> Optional[aiosqlite.Row]:
        """یک کانفیگ آزاد را به کاربر اختصاص می‌دهد (اتمیک)."""
        row = await self.fetchone(
            "SELECT * FROM configs WHERE plan_id = ? AND is_sold = 0 ORDER BY id ASC LIMIT 1",
            (plan_id,),
        )
        if row is None:
            return None
        cur = await self.conn.execute(
            "UPDATE configs SET is_sold = 1, sold_to = ?, sold_at = ?"
            " WHERE id = ? AND is_sold = 0",
            (user_id, now(), row["id"]),
        )
        await self.conn.commit()
        if cur.rowcount == 0:  # مسابقه‌ی همزمانی -> تلاش مجدد
            return await self.take_config(plan_id, user_id)
        return await self.fetchone("SELECT * FROM configs WHERE id = ?", (row["id"],))

    # ---------- orders ----------
    async def create_order(
        self, user_id: int, plan_id: int, config_id: int | None, price: int, status: str = "paid"
    ) -> int:
        return await self.execute(
            "INSERT INTO orders (user_id, plan_id, config_id, price, status, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, plan_id, config_id, price, status, now()),
        )

    async def user_orders(self, user_id: int) -> list[aiosqlite.Row]:
        return await self.fetchall(
            "SELECT o.*, p.title, p.days, p.traffic_gb, c.payload"
            " FROM orders o"
            " LEFT JOIN plans p ON p.id = o.plan_id"
            " LEFT JOIN configs c ON c.id = o.config_id"
            " WHERE o.user_id = ? AND o.status = 'paid'"
            " ORDER BY o.id DESC",
            (user_id,),
        )

    async def sales_stats(self) -> dict[str, int]:
        row = await self.fetchone(
            "SELECT COUNT(*) AS c, COALESCE(SUM(price), 0) AS s FROM orders WHERE status = 'paid'"
        )
        return {"count": int(row["c"]), "revenue": int(row["s"])} if row else {"count": 0, "revenue": 0}

    # ---------- payments ----------
    async def create_payment(self, user_id: int, amount: int, receipt_file: str | None) -> int:
        return await self.execute(
            "INSERT INTO payments (user_id, amount, receipt_file, created_at)"
            " VALUES (?, ?, ?, ?)",
            (user_id, amount, receipt_file, now()),
        )

    async def get_payment(self, payment_id: int) -> Optional[aiosqlite.Row]:
        return await self.fetchone("SELECT * FROM payments WHERE id = ?", (payment_id,))

    async def decide_payment(self, payment_id: int, approve: bool, admin_id: int) -> bool:
        """تایید/رد پرداخت. در صورت تایید، موجودی کاربر شارژ می‌شود."""
        row = await self.get_payment(payment_id)
        if row is None or row["status"] != "pending":
            return False
        await self.execute(
            "UPDATE payments SET status = ?, admin_id = ?, decided_at = ? WHERE id = ?",
            ("approved" if approve else "rejected", admin_id, now(), payment_id),
        )
        if approve:
            await self.add_balance(int(row["user_id"]), int(row["amount"]))
        return True

    async def pending_payments(self) -> list[aiosqlite.Row]:
        return await self.fetchall(
            "SELECT * FROM payments WHERE status = 'pending' ORDER BY id ASC"
        )

    # ---------- tickets ----------
    async def create_ticket(self, user_id: int, text: str) -> int:
        return await self.execute(
            "INSERT INTO tickets (user_id, text, created_at) VALUES (?, ?, ?)",
            (user_id, text, now()),
        )

    async def answer_ticket(self, ticket_id: int, answer: str) -> Optional[aiosqlite.Row]:
        row = await self.fetchone("SELECT * FROM tickets WHERE id = ?", (ticket_id,))
        if row is None:
            return None
        await self.execute(
            "UPDATE tickets SET answer = ?, status = 'answered' WHERE id = ?",
            (answer, ticket_id),
        )
        return row

    async def open_tickets(self) -> list[aiosqlite.Row]:
        return await self.fetchall("SELECT * FROM tickets WHERE status = 'open' ORDER BY id ASC")

    # ---------- kv settings ----------
    async def kv_get(self, key: str, default: str | None = None) -> str | None:
        row = await self.fetchone("SELECT value FROM settings_kv WHERE key = ?", (key,))
        return row["value"] if row else default

    async def kv_set(self, key: str, value: str) -> None:
        await self.execute(
            "INSERT INTO settings_kv (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
