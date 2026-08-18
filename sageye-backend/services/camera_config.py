from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from config import DATA_DIR, INDUSTRIAL_PC_ID, ROOT_DIR

logger = logging.getLogger(__name__)

CAMERAS_JSON_PATH = Path(
    __import__("os").environ.get("CAMERAS_CONFIG_PATH", str(DATA_DIR / "cameras.json"))
)
EXPOSURE_CONFIG_PATH = ROOT_DIR / "HaiKangSdk_Linux" / "camera_exposure.json"

DEFAULT_CAMERAS: list[dict[str, str]] = [
    {"id": "cam-1", "name": "顶部相机", "position": "上", "ip": "192.168.2.101"},
    {"id": "cam-2", "name": "进线相机", "position": "左上", "ip": "192.168.2.102"},
    {"id": "cam-3", "name": "出线相机", "position": "右下", "ip": ""},
    {"id": "cam-4", "name": "内线相机", "position": "中", "ip": "192.168.2.104"},
    {"id": "cam-5", "name": "外线相机", "position": "下", "ip": "192.168.2.105"},
]

DEFAULT_EXPOSURE = {"exposure_us": 60000, "gain": 5.0}

_lock = threading.RLock()
_cache: dict[str, Any] | None = None


@dataclass(frozen=True)
class CameraConfigEntry:
    id: str
    name: str
    position: str
    ip: str


def _default_payload() -> dict[str, Any]:
    return {
        "industrialPcId": INDUSTRIAL_PC_ID,
        "cameras": [dict(item) for item in DEFAULT_CAMERAS],
    }


def _normalize_camera(raw: dict[str, Any]) -> CameraConfigEntry:
    return CameraConfigEntry(
        id=str(raw.get("id", "")).strip(),
        name=str(raw.get("name", "")).strip(),
        position=str(raw.get("position", "")).strip(),
        ip=str(raw.get("ip", "")).strip(),
    )


def _load_unlocked() -> dict[str, Any]:
    global _cache
    if _cache is not None:
        return _cache

    CAMERAS_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not CAMERAS_JSON_PATH.is_file():
        payload = _default_payload()
        _save_unlocked(payload)
        _cache = payload
        return payload

    with CAMERAS_JSON_PATH.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise RuntimeError(f"{CAMERAS_JSON_PATH} must be a JSON object")

    cameras = payload.get("cameras")
    if not isinstance(cameras, list) or not cameras:
        payload = _default_payload()
        _save_unlocked(payload)
    else:
        payload.setdefault("industrialPcId", INDUSTRIAL_PC_ID)
        payload["cameras"] = [
            {
                "id": item.get("id", DEFAULT_CAMERAS[index]["id"]),
                "name": item.get("name", DEFAULT_CAMERAS[index]["name"]),
                "position": item.get("position", DEFAULT_CAMERAS[index]["position"]),
                "ip": str(item.get("ip", "")).strip(),
            }
            for index, item in enumerate(cameras)
            if isinstance(item, dict)
        ]

    _cache = payload
    return payload


def _save_unlocked(payload: dict[str, Any]) -> None:
    CAMERAS_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    CAMERAS_JSON_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def reload_camera_config() -> None:
    global _cache
    with _lock:
        _cache = None
        _load_unlocked()


def get_industrial_pc_id() -> str:
    with _lock:
        payload = _load_unlocked()
    return str(payload.get("industrialPcId") or INDUSTRIAL_PC_ID)


def get_camera_config_entries(*, active_only: bool = False) -> list[CameraConfigEntry]:
    with _lock:
        payload = _load_unlocked()
    entries = [_normalize_camera(item) for item in payload.get("cameras", []) if isinstance(item, dict)]
    if active_only:
        return [item for item in entries if item.ip]
    return entries


def get_system_config_payload() -> dict[str, Any]:
    with _lock:
        payload = _load_unlocked()
    return {
        "industrialPcId": str(payload.get("industrialPcId") or INDUSTRIAL_PC_ID),
        "cameras": [
            {
                "id": item.id,
                "name": item.name,
                "position": item.position,
                "ip": item.ip,
            }
            for item in get_camera_config_entries()
        ],
    }


def save_system_config_payload(
    *,
    industrial_pc_id: str,
    cameras: list[dict[str, str]],
) -> dict[str, Any]:
    normalized_entries: list[CameraConfigEntry] = []
    defaults_by_id = {item["id"]: item for item in DEFAULT_CAMERAS}

    for index, raw in enumerate(cameras):
        default = DEFAULT_CAMERAS[index] if index < len(DEFAULT_CAMERAS) else DEFAULT_CAMERAS[-1]
        camera_id = str(raw.get("id") or default["id"]).strip()
        fallback = defaults_by_id.get(camera_id, default)
        normalized_entries.append(
            CameraConfigEntry(
                id=camera_id,
                name=str(raw.get("name") or fallback["name"]).strip(),
                position=str(raw.get("position") or fallback["position"]).strip(),
                ip=str(raw.get("ip", "")).strip(),
            )
        )

    while len(normalized_entries) < len(DEFAULT_CAMERAS):
        fallback = DEFAULT_CAMERAS[len(normalized_entries)]
        normalized_entries.append(_normalize_camera(fallback))

    payload = {
        "industrialPcId": industrial_pc_id.strip() or INDUSTRIAL_PC_ID,
        "cameras": [
            {
                "id": item.id,
                "name": item.name,
                "position": item.position,
                "ip": item.ip,
            }
            for item in normalized_entries
        ],
    }

    with _lock:
        _save_unlocked(payload)
        global _cache
        _cache = payload

    discovered_ips = {item["ip"] for item in discover_cameras()}
    configured_ips = [item.ip for item in normalized_entries if item.ip]
    matched_ips = [ip for ip in configured_ips if ip in discovered_ips]
    sync_exposure_config(matched_ips if matched_ips else configured_ips)
    logger.info("Camera config saved to %s", CAMERAS_JSON_PATH)
    return get_system_config_payload()


def sync_exposure_config(active_ips: list[str]) -> None:
    """Keep camera_exposure.json aligned with configured active camera IPs."""
    ips = [ip.strip() for ip in active_ips if ip.strip()]
    if not ips:
        return

    existing: dict[str, dict[str, float]] = {}
    if EXPOSURE_CONFIG_PATH.is_file():
        try:
            raw = json.loads(EXPOSURE_CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                existing = {
                    str(ip): {
                        "exposure_us": float(entry.get("exposure_us", DEFAULT_EXPOSURE["exposure_us"])),
                        "gain": float(entry.get("gain", DEFAULT_EXPOSURE["gain"])),
                    }
                    for ip, entry in raw.items()
                    if isinstance(entry, dict)
                }
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            logger.warning("Failed to read exposure config, recreating from defaults")

    fallback = next(iter(existing.values()), DEFAULT_EXPOSURE)
    payload = {
        ip: existing.get(ip, fallback)
        for ip in sorted(set(ips))
    }
    EXPOSURE_CONFIG_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    logger.info("Synced exposure config for IPs: %s", ", ".join(sorted(payload)))


def discover_cameras() -> list[dict[str, str]]:
    try:
        import sys

        sdk_dir = ROOT_DIR / "HaiKangSdk_Linux"
        if str(sdk_dir) not in sys.path:
            sys.path.insert(0, str(sdk_dir))
        from hik_camera import HikCamera
    except Exception as exc:
        logger.warning("Camera discovery unavailable: %s", exc)
        return []

    devices = [
        device
        for device in HikCamera.list_devices()
        if device.ip_address and not device.ip_address.startswith("169.254.")
    ]
    return [
        {
            "ip": device.ip_address,
            "serialNumber": getattr(device, "serial_number", "") or "",
            "modelName": getattr(device, "model_name", "") or "",
        }
        for device in sorted(devices, key=lambda item: item.ip_address or "")
    ]


def get_camera_sync_status() -> dict[str, Any]:
    configured = get_camera_config_entries()
    configured_ips = [item.ip for item in configured if item.ip]
    discovered = discover_cameras()
    discovered_ips = [item["ip"] for item in discovered]
    configured_set = set(configured_ips)
    discovered_set = set(discovered_ips)

    per_camera = []
    for item in configured:
        status = "disabled"
        if item.ip:
            if item.ip in discovered_set:
                status = "online"
            else:
                status = "offline"
        per_camera.append(
            {
                "id": item.id,
                "name": item.name,
                "position": item.position,
                "ip": item.ip,
                "status": status,
            }
        )

    return {
        "configured": [
            {
                "id": item.id,
                "name": item.name,
                "position": item.position,
                "ip": item.ip,
            }
            for item in configured
        ],
        "discovered": discovered,
        "matched": sorted(configured_set & discovered_set),
        "missing": sorted(configured_set - discovered_set),
        "extra": sorted(discovered_set - configured_set),
        "perCamera": per_camera,
    }


def filter_discovered_devices(devices: list[Any]) -> list[Any]:
    """Filter SDK devices to configured active IPs, preserving UI order."""
    entries = get_camera_config_entries(active_only=True)
    if not entries:
        return list(devices)

    by_ip = {
        device.ip_address: device
        for device in devices
        if getattr(device, "ip_address", None)
    }
    filtered = []
    missing: list[str] = []
    for entry in entries:
        device = by_ip.get(entry.ip)
        if device is not None:
            filtered.append(device)
        else:
            missing.append(entry.ip)

    if missing:
        logger.warning("Configured camera IP(s) not discovered: %s", ", ".join(missing))
    if not filtered:
        raise RuntimeError(
            "No configured camera matched discovered devices. "
            f"configured={ [item.ip for item in entries] } "
            f"discovered={sorted(by_ip)}"
        )
    return filtered


def sync_exposure_for_devices(devices: list[Any]) -> None:
    """Trim camera_exposure.json to match the devices about to be opened."""
    ips = [
        str(getattr(device, "ip_address", "") or "").strip()
        for device in devices
        if getattr(device, "ip_address", None)
    ]
    if ips:
        sync_exposure_config(ips)
