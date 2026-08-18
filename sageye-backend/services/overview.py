from __future__ import annotations

from services.camera_config import get_camera_config_entries, get_camera_sync_status
from services.detection import get_device_status
from services.record_repository import get_record_repository


def get_overview_stats():
    from models.schemas import CameraStatus, DailyStats, OverviewStats, WeeklyStats

    repo = get_record_repository()
    today = repo.get_today_stats()
    latest = repo.list_recent(limit=10)
    camera_stats = {
        item["position"]: item for item in repo.get_camera_stats_today()
    }
    device = get_device_status()
    sync_status = get_camera_sync_status()
    online_ips = set(sync_status.get("matched", []))

    cameras = []
    for entry in get_camera_config_entries():
        stat = camera_stats.get(entry.position, {})
        online = bool(entry.ip and entry.ip in online_ips)
        cameras.append(
            CameraStatus(
                id=entry.id,
                name=entry.name,
                position=entry.position,
                online=online if entry.ip else False,
                fault=bool(entry.ip and not online),
                todayDetections=int(stat.get("todayDetections", 0)),
                todayNgCount=int(stat.get("todayNgCount", 0)),
                currentStatus="检测中" if device.detecting else "待机",
                lastDetectionTime=stat.get("lastDetectionTime"),  # type: ignore[arg-type]
            )
        )

    station_status = "运行中" if device.running else "停止"
    online_devices = sum(1 for item in cameras if item.online)

    return OverviewStats(
        stationStatus=station_status,  # type: ignore[arg-type]
        totalDetections=int(today["total"]),
        ngCount=int(today["ngCount"]),
        ngRate=float(today["ngRate"]),
        onlineDevices=online_devices,
        dailyStats=[DailyStats(date="—", total=int(today["total"]), ngCount=int(today["ngCount"]))],
        weeklyStats=[WeeklyStats(week="本周", total=int(today["total"]), ngCount=int(today["ngCount"]))],
        cameraStatuses=cameras,
        latestRecords=latest,
    )


def get_history(limit: int = 500) -> list:
    repo = get_record_repository()
    return repo.list_all(limit=limit)
