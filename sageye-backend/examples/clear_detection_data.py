#!/usr/bin/env python3
"""清空检测相关数据：SQLite 记录、抓图、PLC 共享状态。"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import CAMERA_CAPTURE_DIR, DATABASE_PATH, PLC_SHARED_DB_PATH  # noqa: E402


def main() -> None:
    removed: list[str] = []

    if DATABASE_PATH.exists():
        DATABASE_PATH.unlink()
        removed.append(str(DATABASE_PATH))

    if PLC_SHARED_DB_PATH.exists():
        PLC_SHARED_DB_PATH.unlink()
        removed.append(str(PLC_SHARED_DB_PATH))

    capture_dir = Path(CAMERA_CAPTURE_DIR)
    if capture_dir.is_dir():
        for path in capture_dir.glob("*"):
            if path.is_file():
                path.unlink()
                removed.append(str(path))

    if not removed:
        print("没有需要清理的数据文件。")
        return

    print(f"已清理 {len(removed)} 个文件：")
    for item in removed:
        print(f"  - {item}")
    print("请重启后端以重新初始化数据库。")


if __name__ == "__main__":
    main()
