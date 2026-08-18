from __future__ import annotations

import uuid
from collections import deque
from typing import Any

from models.schemas import (
    DetectionParams,
    DetectionRecord,
    DeviceStatus,
    RealtimeDetectRequest,
    RealtimeDetectResponse,
)
from services.inference import InferenceService
from utils.detection_results import normalize_inference_result
from utils.time_utils import app_now_iso, app_now_time_str

DEFAULT_IMAGE_URL = (
    "https://modao.cc/agent-py/media/generated_images/2026-06-08/"
    "642b096bba984d909bb627f31e1f982f.jpg"
)

MAX_RECENT_ROUNDS = 100
MAX_DETECTION_ELAPSED_SAMPLES = 200

_runtime: dict[str, Any] = {
    "running": False,
    "detecting": False,
    "last_detection_time": None,
    "last_round_id": None,
    "last_saggar_id": None,
    "last_result_code": None,
    "last_record_count": 0,
    "round_count": 0,
    "avg_detection_time": 0.0,
    "avg_time_deviation": 0.0,
    "last_detection_elapsed_s": 0.0,
    "params": DetectionParams(),
    "recent_rounds": deque(maxlen=MAX_RECENT_ROUNDS),
}

_detection_elapsed_samples: deque[float] = deque(maxlen=MAX_DETECTION_ELAPSED_SAMPLES)


def get_params() -> DetectionParams:
    return _runtime["params"]


def update_params(params: DetectionParams) -> DetectionParams:
    _runtime["params"] = params
    return _runtime["params"]


def update_worker_runtime(**kwargs: Any) -> None:
    """检测 worker 更新运行时状态，供 API 查询。"""
    _runtime.update(kwargs)


def record_detection_elapsed(elapsed_s: float) -> None:
    """记录一轮检测耗时（触发 → 拍照 → 推理 → 写入结果），并更新均值与偏差。"""
    elapsed_s = max(float(elapsed_s), 0.0)
    _detection_elapsed_samples.append(elapsed_s)
    avg = sum(_detection_elapsed_samples) / len(_detection_elapsed_samples)
    deviation = elapsed_s - avg
    update_worker_runtime(
        avg_detection_time=round(avg, 2),
        avg_time_deviation=round(deviation, 2),
        last_detection_elapsed_s=round(elapsed_s, 2),
    )


def append_round_summary(summary: dict[str, Any]) -> None:
    """记录一轮检测汇总，供最近监测面板展示。"""
    rounds: deque = _runtime["recent_rounds"]
    saggar_id = summary.get("saggarId")
    if saggar_id:
        filtered = deque(item for item in rounds if item.get("saggarId") != saggar_id)
        _runtime["recent_rounds"] = deque(filtered, maxlen=MAX_RECENT_ROUNDS)
    _runtime["recent_rounds"].appendleft(summary)


def get_recent_round_summaries(limit: int = 50) -> list[dict[str, Any]]:
    rounds: deque = _runtime["recent_rounds"]
    return list(rounds)[:limit]


def get_round_summary(saggar_id: str) -> dict[str, Any] | None:
    for item in _runtime["recent_rounds"]:
        if item.get("saggarId") == saggar_id:
            return item
    return None


def get_device_status() -> DeviceStatus:
    now = app_now_time_str()
    return DeviceStatus(
        running=_runtime["running"],
        detecting=_runtime["detecting"],
        lastDetectionTime=_runtime["last_detection_time"],
        lastSaggarId=_runtime["last_saggar_id"],
        lastRecordCount=int(_runtime["last_record_count"]),
        avgDetectionTime=float(_runtime.get("avg_detection_time", 0.0)),
        avgTimeDeviation=float(_runtime.get("avg_time_deviation", 0.0)),
        updateTime=now,
    )


def start_detection() -> DeviceStatus:
    from services.detection_worker import get_detection_worker

    worker = get_detection_worker()
    if not worker.is_running:
        worker.start()
    else:
        update_worker_runtime(running=True)
    return get_device_status()


def stop_detection() -> DeviceStatus:
    from services.detection_worker import get_detection_worker

    worker = get_detection_worker()
    worker.stop(wait=False)
    update_worker_runtime(running=False, detecting=False)
    return get_device_status()


def run_realtime_detection(request: RealtimeDetectRequest) -> RealtimeDetectResponse:
    inference = InferenceService.get_instance()
    params = get_params()
    result = normalize_inference_result(
        inference.predict(
            params=params,
            camera_position=request.cameraPosition,
            object_id=request.objectId,
        )
    )

    now_iso = app_now_iso()
    now_display = app_now_time_str()

    record = DetectionRecord(
        id=uuid.uuid4().hex[:9],
        industrialPcId=request.industrialPcId,
        cameraPosition=request.cameraPosition,
        timestamp=now_iso,
        result=result.result,
        defectType=result.defectType,
        vesselType=result.vesselType,
        objectId=request.objectId or f"OBJ-{uuid.uuid4().hex[:5].upper()}",
        imageUrl=DEFAULT_IMAGE_URL,
    )

    update_worker_runtime(detecting=True, last_detection_time=now_display)

    return RealtimeDetectResponse(
        record=record,
        status=get_device_status(),
    )
