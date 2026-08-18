"""Per-camera pixel-to-cm calibration, keyed by GigE camera IP.

同一路相机（同一个 IP）的安装距离、角度、分辨率通常是固定的，
因此可以离线标定一次「每像素对应的实际厘米数」，写入本配置文件，
推理时按图片来源相机的 IP 直接查表使用，无需每轮都用钵体检测框反推。

每个条目支持的字段：
    cm_per_px            各向同性比例尺（简写，等价于 x/y 同值）
    cm_per_px_x / _y     分轴比例尺
    top_view             是否俯视相机（true = 正上方俯拍钵体顶面）。
                         该 IP 未配置比例尺、需按检测框动态估算时，
                         俯视按顶面正方形计算对角线，侧视按侧面矩形计算。

未在此文件中配置比例尺的 IP，会回退到「用当轮 classA/classB 检测框动态估算」，
再回退到 ``fallback_cm_per_px``（若配置），最后才放弃物理判定。
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PixelScaleEntry:
    """一路相机的标定条目：比例尺可缺省（此时仅提供视角信息）。"""

    cm_per_px_x: float | None = None
    cm_per_px_y: float | None = None
    top_view: bool = False

    @property
    def has_scale(self) -> bool:
        return (
            self.cm_per_px_x is not None
            and self.cm_per_px_y is not None
            and self.cm_per_px_x > 0
            and self.cm_per_px_y > 0
        )


def _parse_entry(ip: str, raw: Any) -> PixelScaleEntry:
    if not isinstance(raw, dict):
        raise ValueError(f"Pixel scale entry for {ip!r} must be a JSON object")

    top_view = bool(raw.get("top_view", False))

    # 支持各向同性简写 {"cm_per_px": 0.05} 或分轴 {"cm_per_px_x":..,"cm_per_px_y":..}
    isotropic = raw.get("cm_per_px")
    x_raw = raw.get("cm_per_px_x", isotropic)
    y_raw = raw.get("cm_per_px_y", isotropic)

    if x_raw is None and y_raw is None:
        # 允许只配置 top_view、不配置比例尺（比例尺走动态估算）
        return PixelScaleEntry(top_view=top_view)

    try:
        cm_per_px_x = float(x_raw)
        cm_per_px_y = float(y_raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid numeric values for camera {ip!r}") from exc

    if cm_per_px_x <= 0 or cm_per_px_y <= 0:
        raise ValueError(f"cm_per_px for {ip!r} must be > 0")

    return PixelScaleEntry(cm_per_px_x=cm_per_px_x, cm_per_px_y=cm_per_px_y, top_view=top_view)


def load_pixel_scale_config(path: Path | str) -> dict[str, PixelScaleEntry]:
    """Load ``{ip: {cm_per_px[, top_view]}}`` from JSON.

    Missing file or invalid entries are logged and skipped (non-fatal):
    callers should fall back to dynamic bbox-based estimation.
    """
    config_path = Path(path)
    if not config_path.is_file():
        logger.info(
            "Pixel scale config not found: %s (will estimate cm/px from vessel bbox per round)",
            config_path,
        )
        return {}

    try:
        with config_path.open(encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Failed to read pixel scale config %s: %s", config_path, exc)
        return {}

    if not isinstance(raw, dict):
        logger.warning("%s must contain a JSON object; ignoring", config_path)
        return {}

    config: dict[str, PixelScaleEntry] = {}
    for ip, entry in raw.items():
        if not isinstance(ip, str) or not ip.strip() or ip.strip().startswith("_"):
            continue
        try:
            config[ip.strip()] = _parse_entry(ip.strip(), entry)
        except ValueError as exc:
            logger.warning("Skipping invalid pixel scale entry: %s", exc)

    logger.info(
        "Loaded camera pixel-scale config: %s (%d camera(s))",
        config_path.resolve(),
        len(config),
    )
    for ip, params in sorted(config.items()):
        if params.has_scale:
            logger.info(
                "  [%s] cm_per_px_x=%.5f cm_per_px_y=%.5f top_view=%s",
                ip,
                params.cm_per_px_x,
                params.cm_per_px_y,
                params.top_view,
            )
        else:
            logger.info("  [%s] cm_per_px=<dynamic> top_view=%s", ip, params.top_view)
    return config
