from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from models.schemas import (
    CameraSyncStatus,
    DetectionParams,
    DetectionRecord,
    DeviceStatus,
    OverviewStats,
    RealtimeDetectRequest,
    RealtimeDetectResponse,
    SystemConfig,
)
from services.camera_config import (
    get_camera_sync_status,
    get_system_config_payload,
    reload_camera_config,
    save_system_config_payload,
)
from services.detection import (
    get_device_status,
    get_params,
    run_realtime_detection,
    start_detection,
    stop_detection,
    update_params,
)
from services.inference import InferenceService
from services.images import list_images, resolve_image_path
from services.overview import get_history, get_overview_stats
from services.recent_monitor import build_recent_feed
from services.record_repository import get_record_repository

router = APIRouter(prefix="/api")


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/images")
def images_list() -> dict[str, list[dict[str, str]]]:
    return {
        "images": [
            {"name": name, "url": f"/api/images/{name}"}
            for name in list_images()
        ]
    }


@router.get("/images/{filepath:path}")
def images_get(filepath: str) -> FileResponse:
    path = resolve_image_path(filepath)
    if path is None:
        raise HTTPException(status_code=404, detail="Image not found")
    # 文件名含时间戳+随机后缀，内容不可变，可长期缓存
    return FileResponse(
        path,
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


@router.get("/overview", response_model=OverviewStats)
def overview() -> OverviewStats:
    return get_overview_stats()


@router.get("/detection/history", response_model=list[DetectionRecord])
def history(limit: int = 500) -> list[DetectionRecord]:
    return get_history(limit=limit)


@router.get("/detection/recent")
def detection_recent(limit: int = 50) -> dict:
    return {"items": build_recent_feed(limit=limit)}


@router.get("/detection/latest-round", response_model=list[DetectionRecord])
def detection_latest_round() -> list[DetectionRecord]:
    return get_record_repository().get_latest_round_records()


@router.get("/detection/status", response_model=DeviceStatus)
def detection_status() -> DeviceStatus:
    return get_device_status()


@router.post("/detection/start", response_model=DeviceStatus)
def detection_start() -> DeviceStatus:
    return start_detection()


@router.post("/detection/stop", response_model=DeviceStatus)
def detection_stop() -> DeviceStatus:
    return stop_detection()


@router.post("/detection/realtime", response_model=RealtimeDetectResponse)
def detection_realtime(body: RealtimeDetectRequest) -> RealtimeDetectResponse:
    return run_realtime_detection(body)


@router.get("/params", response_model=DetectionParams)
def params_get() -> DetectionParams:
    return get_params()


@router.put("/params", response_model=DetectionParams)
def params_update(body: DetectionParams) -> DetectionParams:
    return update_params(body)


@router.get("/system/config", response_model=SystemConfig)
def system_config_get() -> SystemConfig:
    payload = get_system_config_payload()
    return SystemConfig(**payload)


@router.put("/system/config", response_model=SystemConfig)
def system_config_update(body: SystemConfig) -> SystemConfig:
    payload = save_system_config_payload(
        industrial_pc_id=body.industrialPcId,
        cameras=[camera.model_dump() for camera in body.cameras],
    )
    reload_camera_config()
    InferenceService.get_instance().reload_cameras()
    return SystemConfig(**payload)


@router.get("/cameras/sync-status", response_model=CameraSyncStatus)
def cameras_sync_status() -> CameraSyncStatus:
    return CameraSyncStatus(**get_camera_sync_status())


@router.post("/system/pixel-scale/reload")
def pixel_scale_reload() -> dict[str, str]:
    """热加载 camera_pixel_scale.json，无需重启服务或重连相机。"""
    try:
        InferenceService.get_instance().reload_pixel_scale_config()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Reload failed: {exc}") from exc
    return {"status": "ok"}
