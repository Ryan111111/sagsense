from __future__ import annotations

from datetime import datetime
from pathlib import Path

from utils.time_utils import app_now

# 相机位置 → 英文文件名后缀（top / inline / outline / indoor / outdoor）
CAMERA_POSITION_SLUGS: dict[str, str] = {
    "上": "top",
    "左上": "inline",
    "右下": "outline",
    "中": "indoor",
    "下": "outdoor",
}


def position_to_slug(position: str) -> str:
    return CAMERA_POSITION_SLUGS.get(position, position)


def build_capture_dir(base_dir: Path, when: datetime | None = None) -> Path:
    """按日期分子目录，例如 captures/2026-07-31/。"""
    moment = when or app_now()
    return base_dir / moment.strftime("%Y-%m-%d")


def build_capture_filename(saggar_id: str, position: str) -> str:
    """闸钵编号 + 相机位置，例如 15#-1-1-20260731-001_top.jpg。"""
    slug = position_to_slug(position)
    return f"{saggar_id}_{slug}.jpg"


def build_capture_path(
    base_dir: Path,
    saggar_id: str,
    position: str,
    *,
    when: datetime | None = None,
) -> Path:
    return build_capture_dir(base_dir, when) / build_capture_filename(saggar_id, position)
