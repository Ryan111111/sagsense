from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

CameraPosition = Literal["上", "左上", "中", "右下", "下"]
DetectionResult = Literal["OK", "NG"]
DefectType = Literal["裂纹", "缺角", "表面瑕疵", "尺寸偏差", "无缺陷"]
VesselType = Literal["上钵", "下钵"]


class DetectionParams(BaseModel):
    crackThreshold: float = Field(85, ge=0, le=100)
    chipThreshold: float = Field(75, ge=0, le=100)
    surfaceDefectThreshold: float = Field(90, ge=0, le=100)
    sizeDeviationThreshold: float = Field(0.5, ge=0)
    sensitivity: float = Field(8, ge=1, le=10)
    minDefectArea: float = Field(2.5, ge=0)
    detectionTimeout: float = Field(2, ge=0)
    cameraExposure: float = Field(1000, ge=0)
    captureInterval: float = Field(3, ge=0.5)


class DetectionRecord(BaseModel):
    id: str
    industrialPcId: str
    cameraPosition: CameraPosition
    timestamp: str
    result: DetectionResult
    defectType: Optional[DefectType] = None
    vesselType: Optional[VesselType] = None
    objectId: Optional[str] = None
    detectionAccuracy: Optional[float] = None
    imageUrl: str


class DetectionRecordInsert(BaseModel):
    """写入 detection_records 表的入参。"""

    industrialPcId: str
    saggarId: str
    cameraPosition: CameraPosition
    cameraName: Optional[str] = None
    timestamp: str
    result: DetectionResult
    defectType: Optional[DefectType] = None
    vesselType: Optional[VesselType] = None
    detectionAccuracy: Optional[float] = None
    imagePath: str
    roundId: Optional[str] = None
    plcResultCode: Optional[int] = None
    id: Optional[str] = None


class DeviceStatus(BaseModel):
    running: bool
    detecting: bool
    lastDetectionTime: Optional[str] = None
    lastSaggarId: Optional[str] = None
    lastRecordCount: int = 0
    avgDetectionTime: float = 0.0
    avgTimeDeviation: float = 0.0
    updateTime: str


class CameraStatus(BaseModel):
    id: str
    name: str
    position: str
    online: bool
    fault: bool
    todayDetections: int
    todayNgCount: int
    currentStatus: Literal["检测中", "待机"]
    lastDetectionTime: Optional[str] = None


class DailyStats(BaseModel):
    date: str
    total: int
    ngCount: int


class WeeklyStats(BaseModel):
    week: str
    total: int
    ngCount: int


class OverviewStats(BaseModel):
    stationStatus: Literal["运行中", "停止", "报错"]
    totalDetections: int
    ngCount: int
    ngRate: float
    onlineDevices: int
    dailyStats: list[DailyStats]
    weeklyStats: list[WeeklyStats]
    cameraStatuses: list[CameraStatus]
    latestRecords: list[DetectionRecord]


class RealtimeDetectRequest(BaseModel):
    cameraPosition: CameraPosition
    industrialPcId: str = "IPC-001"
    objectId: Optional[str] = None


class RealtimeDetectResponse(BaseModel):
    record: DetectionRecord
    status: DeviceStatus


class InferenceResult(BaseModel):
    result: DetectionResult
    defectType: DefectType
    vesselType: VesselType
    confidence: float
    modelScores: dict[str, float] = Field(default_factory=dict)


class CameraIpConfig(BaseModel):
    id: str
    name: str
    ip: str = ""
    position: Optional[str] = None


class SystemConfig(BaseModel):
    industrialPcId: str
    cameras: list[CameraIpConfig]


class DiscoveredCamera(BaseModel):
    ip: str
    serialNumber: str = ""
    modelName: str = ""


class CameraRuntimeStatus(BaseModel):
    id: str
    name: str
    position: str
    ip: str
    status: Literal["online", "offline", "disabled"]


class CameraSyncStatus(BaseModel):
    configured: list[CameraIpConfig]
    discovered: list[DiscoveredCamera]
    matched: list[str]
    missing: list[str]
    extra: list[str]
    perCamera: list[CameraRuntimeStatus]
