#!/usr/bin/env python3
"""
RecordRepository.insert() 调用示例：

  模拟「抓图 → 推理 → 落库」完整写入一条检测记录。

运行：
    cd /data/server/SagSense/sageye-backend
    python examples/record_demo.py
"""

from __future__ import annotations

import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from models.schemas import DetectionRecordInsert  # noqa: E402
from services.camera import get_camera_service  # noqa: E402
from services.inference import InferenceService  # noqa: E402
from services.record_repository import get_record_repository  # noqa: E402
from utils.saggar_id import build_saggar_id  # noqa: E402


def confidence_to_accuracy(confidence: float) -> float:
    """推理 confidence(0~1) 转为前端展示的检测精度。"""
    value = confidence * 100 if confidence <= 1 else confidence
    return round(value, 2)


def main() -> None:
    industrial_pc_id = "15#-1-1"
    round_id = uuid.uuid4().hex
    saggar_id = build_saggar_id(industrial_pc_id, datetime.now(), sequence=1)

    camera = get_camera_service()
    inference = InferenceService.get_instance()
    repo = get_record_repository()

    camera.connect()
    inference.load_models()
    repo.init_db()

    print(f"本轮 round_id={round_id}")
    print(f"钵体编码 saggar_id={saggar_id}\n")

    captures = camera.capture_round(exposure_us=1000)
    for capture in captures:
        if not capture.success:
            print(f"[跳过] {capture.camera_name}: {capture.error}")
            continue

        infer = inference.predict(image_path=capture.image_path)

        saved = repo.insert(
            DetectionRecordInsert(
                industrialPcId=industrial_pc_id,
                saggarId=saggar_id,
                cameraPosition=capture.position,  # type: ignore[arg-type]
                cameraName=capture.camera_name,
                timestamp=capture.timestamp,
                result=infer.result,
                defectType=infer.defectType,
                detectionAccuracy=confidence_to_accuracy(infer.confidence),
                imagePath=capture.image_path or "",
                roundId=round_id,
                plcResultCode=None,
            )
        )

        print(
            f"[落库] {saved.objectId} | {capture.camera_name} | "
            f"{saved.result} | 精度={saved.detectionAccuracy} | id={saved.id}"
        )

    recent = repo.list_recent(limit=5)
    print(f"\n最近 {len(recent)} 条记录已写入数据库。")

    camera.disconnect()
    print("演示结束。")


if __name__ == "__main__":
    main()
