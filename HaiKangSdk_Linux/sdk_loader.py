"""Locate and import the official Hikrobot MVS Python SDK (MvImport)."""

from __future__ import annotations

import json
import os
import platform
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_FILE = PROJECT_ROOT / "mvs_config.json"
_CONFIG_CACHE: dict[str, str] | None = None


def _load_file_config() -> dict[str, str]:
    global _CONFIG_CACHE
    if _CONFIG_CACHE is not None:
        return _CONFIG_CACHE

    _CONFIG_CACHE = {}
    if not CONFIG_FILE.is_file():
        return _CONFIG_CACHE

    try:
        with CONFIG_FILE.open(encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Failed to read {CONFIG_FILE}: {exc}") from exc

    if not isinstance(raw, dict):
        raise RuntimeError(f"{CONFIG_FILE} must be a JSON object")

    for key in (
        "mvimport_path",
        "runtime_root",
        "camera_ip",
        "net_export_ip",
        "enum_timeout_ms",
        "gige_packet_delay",
        "gige_stagger_delay",
        "gige_image_node_num",
        "gige_warmup_frames",
    ):
        value = raw.get(key)
        if value is not None and str(value).strip():
            _CONFIG_CACHE[key] = str(value).strip()

    return _CONFIG_CACHE


def load_mvs_config() -> dict[str, str]:
    """Return merged settings from mvs_config.json."""
    return dict(_load_file_config())


def _config_value(key: str) -> str | None:
    return _load_file_config().get(key)


def _candidate_mvimport_dirs() -> list[Path]:
    candidates: list[Path] = []

    env_path = os.environ.get("MVS_MVIMPORT_PATH")
    if env_path:
        candidates.append(Path(env_path))

    config_path = _config_value("mvimport_path")
    if config_path:
        candidates.append(Path(config_path))

    candidates.append(PROJECT_ROOT / "MvImport")

    system = platform.system()
    if system == "Linux":
        candidates.extend(
            [
                Path("/opt/MVS/Samples/64/Python/MvImport"),
                Path("/opt/MVS/Development/Samples/Python/MvImport"),
            ]
        )
    elif system == "Windows":
        candidates.extend(
            [
                Path(r"C:\Program Files (x86)\MVS\Development\Samples\Python\MvImport"),
                Path(r"C:\Program Files\MVS\Development\Samples\Python\MvImport"),
                Path(r"C:\Program Files (x86)\MVS\Samples\64\Python\MvImport"),
            ]
        )

    return candidates


def _candidate_runtime_dirs() -> list[Path]:
    candidates: list[Path] = []

    runtime_roots: list[Path] = []
    env_root = os.environ.get("MVCAM_COMMON_RUNENV")
    if env_root:
        runtime_roots.append(Path(env_root))

    config_root = _config_value("runtime_root")
    if config_root:
        runtime_roots.append(Path(config_root))

    for root in runtime_roots:
        candidates.extend(
            [
                root / "lib" / "64",
                root / "Runtime" / "Win64_x64",
                root / "Runtime" / "Win32",
            ]
        )

    system = platform.system()
    if system == "Linux":
        candidates.extend(
            [
                Path("/opt/MVS/lib/64"),
                Path("/opt/MVS/lib/32"),
            ]
        )
    elif system == "Windows":
        candidates.extend(
            [
                Path(r"C:\Program Files (x86)\Common Files\MVS\Runtime\Win64_x64"),
                Path(r"C:\Program Files (x86)\Common Files\MVS\Runtime\Win32"),
                Path(r"C:\Program Files\Common Files\MVS\Runtime\Win64_x64"),
            ]
        )

    return candidates


def _prepend_env_path(key: str, directory: Path) -> None:
    directory_str = str(directory)
    current = os.environ.get(key, "")
    parts = current.split(os.pathsep) if current else []
    if directory_str not in parts:
        os.environ[key] = directory_str + (os.pathsep + current if current else "")


def _ensure_mvcam_common_runenv() -> None:
    """Set MVCAM_COMMON_RUNENV before importing official MvImport."""
    if os.environ.get("MVCAM_COMMON_RUNENV"):
        return

    roots: list[Path] = []
    config_root = _config_value("runtime_root")
    if config_root:
        roots.extend([Path(config_root), Path(config_root) / "lib"])

    if platform.system() == "Linux":
        roots.extend([Path("/opt/MVS/lib"), Path("/opt/MVS")])

    seen: set[str] = set()
    for root in roots:
        root_str = str(root)
        if root_str in seen:
            continue
        seen.add(root_str)
        if (root / "64" / "libMvCameraControl.so").is_file():
            os.environ["MVCAM_COMMON_RUNENV"] = root_str
            return


def _configure_runtime_library() -> None:
    system = platform.system()
    for directory in _candidate_runtime_dirs():
        if not directory.is_dir():
            continue

        if system == "Windows":
            _prepend_env_path("PATH", directory)
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(str(directory))
        elif system == "Linux":
            _prepend_env_path("LD_LIBRARY_PATH", directory)


def find_mvimport_dir() -> Path:
    for directory in _candidate_mvimport_dirs():
        if (directory / "MvCameraControl_class.py").is_file():
            return directory
    raise FileNotFoundError(
        "MvImport not found. Install MVS first, then either:\n"
        "  1) copy mvs_config.example.json to mvs_config.json and set mvimport_path, or\n"
        "  2) copy MvImport into this project, or\n"
        "  3) set MVS_MVIMPORT_PATH to the MvImport directory.\n"
        "Config example: D:/software/MVS/Development/Samples/Python/MvImport\n"
        "Linux example: /opt/MVS/Samples/64/Python/MvImport\n"
        "Windows example: C:\\Program Files (x86)\\MVS\\Development\\Samples\\Python\\MvImport"
    )


def import_mv_sdk() -> Any:
    """Import MvCameraControl_class after configuring SDK paths."""
    mvimport_dir = find_mvimport_dir()
    mvimport_str = str(mvimport_dir)
    if mvimport_str not in sys.path:
        sys.path.insert(0, mvimport_str)

    _ensure_mvcam_common_runenv()
    _configure_runtime_library()

    import MvCameraControl_class as mv_sdk

    return mv_sdk
