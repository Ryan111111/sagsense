#!/usr/bin/env python3
"""
CameraService Mock 用法示例。

在 sageye-backend 目录下运行：
    python examples/camera_demo.py
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.camera import get_camera_service  # noqa: E402


def main() -> None:
    camera = get_camera_service()
    camera.connect()

    print("=== 单路抓图 capture() ===")
    result = camera.capture(
        camera_id="cam-2",
        ip="192.168.1.102",
        exposure_us=1000,
        timeout_sec=2,
    )
    print(f"success={result.success}")
    print(f"camera={result.camera_name} ({result.position})")
    print(f"timestamp={result.timestamp}")
    print(f"image_path={result.image_path}")
    if result.error:
        print(f"error={result.error}")

    print("\n=== 一轮 5 路 capture_round() ===")
    round_results = camera.capture_round(exposure_us=1000)
    for item in round_results:
        status = "OK" if item.success else f"FAIL: {item.error}"
        print(f"  {item.camera_name}: {status} -> {item.image_path}")

    camera.disconnect()
    print("\n演示结束。")


if __name__ == "__main__":
    main()
