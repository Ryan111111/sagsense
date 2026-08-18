"""Application timezone helpers (default Asia/Shanghai, UTC+8)."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from config import APP_TIMEZONE

_APP_TZ = ZoneInfo(APP_TIMEZONE)


def app_now() -> datetime:
    return datetime.now(_APP_TZ)


def app_now_iso(*, timespec: str = "milliseconds") -> str:
    return app_now().isoformat(timespec=timespec)


def app_now_time_str() -> str:
    return app_now().strftime("%H:%M:%S")


def app_now_date_str() -> str:
    return app_now().strftime("%Y-%m-%d")
