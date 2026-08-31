"""تنظیمات ربات - از فایل .env خوانده می‌شود."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _parse_admins(raw: str) -> list[int]:
    ids: list[int] = []
    for part in raw.replace(" ", "").split(","):
        if part.isdigit() or (part.startswith("-") and part[1:].isdigit()):
            ids.append(int(part))
    return ids


@dataclass
class Settings:
    bot_token: str = os.getenv("BOT_TOKEN", "")
    admin_ids: list[int] = field(
        default_factory=lambda: _parse_admins(os.getenv("ADMIN_IDS", ""))
    )
    db_path: str = os.getenv("DB_PATH", "data/bot.db")
    force_join_channel: str = os.getenv("FORCE_JOIN_CHANNEL", "").strip()
    card_number: str = os.getenv("CARD_NUMBER", "----")
    card_holder: str = os.getenv("CARD_HOLDER", "----")
    support_username: str = os.getenv("SUPPORT_USERNAME", "")
    referral_percent: int = int(os.getenv("REFERRAL_PERCENT", "10") or 0)

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.admin_ids

    @property
    def abs_db_path(self) -> Path:
        p = Path(self.db_path)
        if not p.is_absolute():
            p = BASE_DIR / p
        p.parent.mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()
