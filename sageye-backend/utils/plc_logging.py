"""Dedicated file logging for PLC interaction traces."""

from __future__ import annotations

import logging
from pathlib import Path

from config import APP_TIMEZONE, PLC_LOG_PATH
from utils.logging_config import AppTimezoneFormatter

_CONFIGURED = False


def setup_plc_logging(log_path: Path | str | None = None) -> Path:
    """
    Attach a file handler to ``services.plc`` logger.

    Logs are written to ``logs/sageye-plc.log`` by default (also mirrored in backend log).
    """
    global _CONFIGURED
    target = Path(log_path) if log_path is not None else PLC_LOG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)

    plc_logger = logging.getLogger("services.plc")
    plc_logger.setLevel(logging.DEBUG)

    abs_path = str(target.resolve())
    for handler in plc_logger.handlers:
        if isinstance(handler, logging.FileHandler) and handler.baseFilename == abs_path:
            return target

    handler = logging.FileHandler(target, encoding="utf-8")
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(
        AppTimezoneFormatter("[%(asctime)s] %(levelname)s %(message)s", APP_TIMEZONE)
    )
    plc_logger.addHandler(handler)
    _CONFIGURED = True
    plc_logger.info("PLC interaction log started path=%s", target)
    return target
