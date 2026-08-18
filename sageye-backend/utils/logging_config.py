"""Logging setup with application timezone timestamps."""

from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from config import APP_TIMEZONE


class AppTimezoneFormatter(logging.Formatter):
    def __init__(self, fmt: str, timezone_name: str = APP_TIMEZONE) -> None:
        super().__init__(fmt)
        self._tz = ZoneInfo(timezone_name)

    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:
        dt = datetime.fromtimestamp(record.created, tz=self._tz)
        if datefmt:
            return dt.strftime(datefmt)
        return dt.strftime("%Y-%m-%d %H:%M:%S")


def setup_logging(level: int = logging.INFO) -> None:
    root = logging.getLogger()
    root.setLevel(level)
    formatter = AppTimezoneFormatter("[%(asctime)s] %(levelname)s %(name)s: %(message)s")

    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(formatter)
        root.addHandler(handler)
        return

    for handler in root.handlers:
        handler.setFormatter(formatter)
