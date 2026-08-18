"""Per-camera exposure and gain configuration keyed by GigE IP."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hik_camera import DeviceInfo, HikCamera

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_CAMERA_EXPOSURE_CONFIG = PROJECT_ROOT / "camera_exposure.json"
EXAMPLE_CAMERA_EXPOSURE_CONFIG = PROJECT_ROOT / "camera_exposure.example.json"


@dataclass(frozen=True)
class CameraExposureParams:
    exposure_us: float
    gain: float


def _parse_entry(ip: str, raw: Any) -> CameraExposureParams:
    if not isinstance(raw, dict):
        raise ValueError(f"Config entry for {ip!r} must be a JSON object")

    if "exposure_us" not in raw:
        raise ValueError(f"Config entry for {ip!r} missing 'exposure_us'")
    if "gain" not in raw:
        raise ValueError(f"Config entry for {ip!r} missing 'gain'")

    try:
        exposure_us = float(raw["exposure_us"])
        gain = float(raw["gain"])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid numeric values for camera {ip!r}") from exc

    if exposure_us <= 0:
        raise ValueError(f"exposure_us for {ip!r} must be > 0")
    if gain < 0:
        raise ValueError(f"gain for {ip!r} must be >= 0")

    return CameraExposureParams(exposure_us=exposure_us, gain=gain)


def load_camera_exposure_config(
    path: Path | str | None = None,
) -> dict[str, CameraExposureParams]:
    """Load ``{ip: {exposure_us, gain}}`` from JSON."""
    config_path = Path(path) if path is not None else DEFAULT_CAMERA_EXPOSURE_CONFIG
    if not config_path.is_file():
        raise FileNotFoundError(
            f"Camera exposure config not found: {config_path}\n"
            f"Run `python tune_cameras.py` to create one, or copy "
            f"{EXAMPLE_CAMERA_EXPOSURE_CONFIG.name} to {config_path.name}."
        )

    try:
        with config_path.open(encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Failed to read {config_path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise RuntimeError(f"{config_path} must contain a JSON object")

    config: dict[str, CameraExposureParams] = {}
    for ip, entry in raw.items():
        if not isinstance(ip, str) or not ip.strip():
            raise ValueError(f"Invalid camera IP key in {config_path}: {ip!r}")
        config[ip.strip()] = _parse_entry(ip.strip(), entry)

    if not config:
        raise RuntimeError(f"{config_path} contains no camera entries")

    logger.info(
        "Loaded camera exposure config: %s (%d camera(s))",
        config_path.resolve(),
        len(config),
    )
    for ip, params in sorted(config.items()):
        logger.info(
            "  [%s] exposure_us=%.0f gain=%.1f",
            ip,
            params.exposure_us,
            params.gain,
        )

    return config


def save_camera_exposure_config(
    config: dict[str, CameraExposureParams],
    path: Path | str | None = None,
) -> Path:
    """Write exposure/gain config to JSON."""
    config_path = Path(path) if path is not None else DEFAULT_CAMERA_EXPOSURE_CONFIG
    payload = {
        ip: {
            "exposure_us": params.exposure_us,
            "gain": params.gain,
        }
        for ip, params in sorted(config.items())
    }
    config_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return config_path


def validate_camera_exposure_config(
    config: dict[str, CameraExposureParams],
    devices: list[DeviceInfo],
) -> None:
    """Ensure every discovered GigE camera IP has config."""
    missing_ips: list[str] = []
    for device in devices:
        if not device.ip_address:
            raise RuntimeError(
                f"Camera {device.serial_number!r} has no IP address; "
                "exposure config requires GigE IP keys."
            )
        if device.ip_address not in config:
            missing_ips.append(device.ip_address)

    if missing_ips:
        raise RuntimeError(
            "Missing exposure/gain config for camera IP(s): "
            + ", ".join(missing_ips)
            + f". Edit {DEFAULT_CAMERA_EXPOSURE_CONFIG.name} or run tune_cameras.py."
        )

    extra_ips = set(config) - {device.ip_address for device in devices}
    if extra_ips:
        raise RuntimeError(
            "Exposure config contains IP(s) not in current camera list: "
            + ", ".join(sorted(extra_ips))
        )


def apply_exposure_params(camera: HikCamera, params: CameraExposureParams) -> None:
    camera.set_exposure_us(params.exposure_us)
    camera.set_gain(params.gain)


def config_to_plain_dict(
    config: dict[str, CameraExposureParams],
) -> dict[str, dict[str, float]]:
    return {
        ip: {"exposure_us": params.exposure_us, "gain": params.gain}
        for ip, params in config.items()
    }
