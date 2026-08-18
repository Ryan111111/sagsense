from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from config import CAMERA_CAPTURE_DIR, DATA_DIR

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".gif"}


def _iter_image_dirs() -> list[Path]:
    dirs: list[Path] = []
    for path in (CAMERA_CAPTURE_DIR, DATA_DIR):
        if path.is_dir():
            dirs.append(path)
    return dirs


def _is_safe_relative_path(relative_path: str) -> bool:
    if not relative_path or relative_path in {".", ".."}:
        return False
    parts = Path(relative_path.replace("\\", "/")).parts
    return ".." not in parts


def list_images() -> list[str]:
    """列出 captures/ 与 data/ 下所有图片（含日期子目录）。"""
    names: set[str] = set()
    for directory in _iter_image_dirs():
        for item in directory.rglob("*"):
            if item.is_file() and item.suffix.lower() in IMAGE_EXTENSIONS:
                names.add(str(item.relative_to(directory)).replace("\\", "/"))
    return sorted(names)


def resolve_image_path(relative_path: str) -> Path | None:
    """解析相对路径或纯文件名，支持 captures/2026-07-31/xxx_top.jpg。"""
    relative_path = relative_path.lstrip("/")
    if not _is_safe_relative_path(relative_path):
        return None

    for directory in _iter_image_dirs():
        path = (directory / relative_path).resolve()
        root = directory.resolve()
        if root not in path.parents and path != root:
            continue
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS:
            return path

    # 兼容旧数据：仅传文件名时在根目录查找
    if "/" not in relative_path and "\\" not in relative_path:
        for directory in _iter_image_dirs():
            path = (directory / relative_path).resolve()
            if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS:
                return path
    return None


def image_path_to_url(image_path: str) -> str:
    """本地绝对/相对路径 → /api/images/...（支持日期子目录）。"""
    path = Path(image_path)
    for directory in _iter_image_dirs():
        try:
            rel = path.resolve().relative_to(directory.resolve())
            rel_str = str(rel).replace("\\", "/")
            return f"/api/images/{quote(rel_str, safe='/')}"
        except ValueError:
            continue
    return f"/api/images/{quote(path.name, safe='')}"
