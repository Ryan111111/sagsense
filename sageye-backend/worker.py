#!/usr/bin/env python3
"""仅启动检测主循环（不含 FastAPI）。"""

from __future__ import annotations

import logging
import signal
import sys
import time

from config import DETECTION_WORKER_ENABLED
from services.detection_worker import get_detection_worker
from utils.logging_config import setup_logging
from utils.plc_logging import setup_plc_logging

setup_logging(level=logging.INFO)
setup_plc_logging()


def main() -> None:
    if not DETECTION_WORKER_ENABLED:
        print("DETECTION_WORKER_ENABLED=false，未启动 worker。")
        sys.exit(0)

    worker = get_detection_worker()
    worker.start()
    print("DetectionWorker 已启动，Ctrl+C 退出。")

    def _handle_sigterm(*_args) -> None:
        worker.stop()

    signal.signal(signal.SIGINT, _handle_sigterm)
    signal.signal(signal.SIGTERM, _handle_sigterm)

    while worker.is_running:
        time.sleep(1)


if __name__ == "__main__":
    main()
