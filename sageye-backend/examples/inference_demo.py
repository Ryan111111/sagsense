#!/usr/bin/env python3
"""
InferenceService.predict() 调用示例：

  演示模型加载、单张推理、自定义检测参数，以及置信度转「检测精度」。

运行：
    cd /data/server/SagSense/sageye-backend
    python examples/inference_demo.py
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import DATA_DIR  # noqa: E402
from models.schemas import DetectionParams  # noqa: E402
from services.inference import get_inference_service  # noqa: E402


def confidence_to_accuracy(confidence: float) -> float:
    """推理 confidence(0~1) 转为前端展示的检测精度（%）。"""
    value = confidence * 100 if confidence <= 1 else confidence
    return round(value, 2)


def print_result(label: str, result) -> None:
    accuracy = confidence_to_accuracy(result.confidence)
    print(f"[{label}] result={result.result} defect={result.defectType}")
    print(f"  confidence={result.confidence} 检测精度={accuracy}%")
    print(f"  modelScores={result.modelScores}")


def main() -> None:
    inference = get_inference_service()
    inference.load_models()

    print("=== 1. 默认参数 predict()（Mock 随机判定）===")
    result = inference.predict()
    print_result("默认", result)

    sample_images = sorted(DATA_DIR.glob("*.jpg"))
    if sample_images:
        image_path = str(sample_images[0])
        print(f"\n=== 2. 指定图片 predict(image_path=...) ===")
        print(f"image_path={image_path}")
        result = inference.predict(image_path=image_path)
        print_result("单张", result)
    else:
        print(f"\n=== 2. 跳过：{DATA_DIR} 下无 JPG 样例 ===")

    print("\n=== 3. 自定义阈值 DetectionParams ===")
    strict_params = DetectionParams(
        crackThreshold=30,
        chipThreshold=30,
        surfaceDefectThreshold=30,
        sizeDeviationThreshold=0.2,
    )
    result = inference.predict(
        image_path=str(sample_images[0]) if sample_images else None,
        params=strict_params,
    )
    print_result("严格阈值", result)

    print("\n=== 4. 与抓图串联（示意）===")
    print(
        "  capture = camera.capture(...)\n"
        "  infer = inference.predict(image_path=capture.image_path, params=params)\n"
        "  accuracy = confidence_to_accuracy(infer.confidence)"
    )
    print("\n演示结束。")


if __name__ == "__main__":
    main()
