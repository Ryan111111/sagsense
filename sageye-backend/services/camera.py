from __future__ import annotations

import logging
import threading
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from config import (
    CAMERA_CAPTURE_DIR,
    CAMERA_CAPTURE_TIMEOUT_SEC,
    DATA_DIR,
    MOCK_CAPTURE_DELAY_SEC,
    USE_MOCK_CAMERA,
)
from services.camera_config import get_camera_config_entries
from services.images import list_images, resolve_image_path
from utils.time_utils import app_now, app_now_iso

logger = logging.getLogger(__name__)

CAMERA_ORDER = ["cam-1", "cam-2", "cam-3", "cam-4", "cam-5"]


@dataclass(frozen=True)
class CameraConfig:
    """单路相机配置。"""

    id: str
    name: str
    ip: str
    position: str


DEFAULT_CAMERA_CONFIGS = [
    CameraConfig(
        id=item.id,
        name=item.name,
        ip=item.ip,
        position=item.position,
    )
    for item in get_camera_config_entries()
]


def reload_default_camera_configs() -> list[CameraConfig]:
    """Reload camera list from data/cameras.json."""
    return [
        CameraConfig(
            id=item.id,
            name=item.name,
            ip=item.ip,
            position=item.position,
        )
        for item in get_camera_config_entries()
    ]


@dataclass(frozen=True)
class CaptureResult:
    """单次抓图结果。"""

    success: bool
    camera_id: str
    camera_name: str
    position: str
    ip: str
    timestamp: str
    image_path: str | None = None
    image_bytes: bytes | None = None
    exposure_us: int = 0
    error: str | None = None


class CameraError(Exception):
    """相机模块基础异常。"""


class CameraNotConnectedError(CameraError):
    """未 connect() 时调用 capture。"""


class CameraCaptureError(CameraError):
    """抓图失败。"""


class CameraTimeoutError(CameraCaptureError):
    """抓图超时。"""


class CameraService(ABC):
    """工业相机 / 流媒体 SDK 抽象层。"""

    @abstractmethod
    def connect(self) -> None:
        """初始化 SDK、登录设备等（可选，视厂商 SDK 而定）。"""

    @abstractmethod
    def disconnect(self) -> None:
        """释放 SDK 资源。"""

    @abstractmethod
    def is_connected(self) -> bool:
        """是否已完成 SDK 初始化。"""

    @abstractmethod
    def capture(
        self,
        camera_id: str,
        ip: str,
        *,
        exposure_us: int | None = None,
        timeout_sec: float | None = None,
        save_dir: Path | str | None = None,
        saggar_id: str | None = None,
    ) -> CaptureResult:
        """
        从指定相机抓取一帧图像。

        Args:
            camera_id: 相机 ID，如 cam-1
            ip: 相机 IP 或 RTSP/设备地址
            exposure_us: 曝光时间（微秒），None 使用 SDK 默认
            timeout_sec: 抓图超时（秒）
            save_dir: 图片保存根目录，None 使用 CAMERA_CAPTURE_DIR
            saggar_id: 闸钵编号；提供时按 日期/闸钵编号_位置.jpg 保存
        """

    def capture_by_config(
        self,
        config: CameraConfig,
        *,
        exposure_us: int | None = None,
        timeout_sec: float | None = None,
        save_dir: Path | str | None = None,
        saggar_id: str | None = None,
    ) -> CaptureResult:
        """按 CameraConfig 抓图。"""
        return self.capture(
            config.id,
            config.ip,
            exposure_us=exposure_us,
            timeout_sec=timeout_sec,
            save_dir=save_dir,
            saggar_id=saggar_id,
        )

    def capture_round(
        self,
        cameras: list[CameraConfig] | None = None,
        *,
        exposure_us: int | None = None,
        timeout_sec: float | None = None,
        save_dir: Path | str | None = None,
    ) -> list[CaptureResult]:
        """按顺序抓取一轮 5 路图像。"""
        configs = cameras or DEFAULT_CAMERA_CONFIGS
        ordered = sorted(
            configs,
            key=lambda item: CAMERA_ORDER.index(item.id)
            if item.id in CAMERA_ORDER
            else 999,
        )
        return [
            self.capture_by_config(
                cam,
                exposure_us=exposure_us,
                timeout_sec=timeout_sec,
                save_dir=save_dir,
            )
            for cam in ordered
        ]


class MockCameraService(CameraService):
    """
    Mock 实现：从 DATA_DIR 循环读取本地图片，模拟 SDK 抓图。

    用于无相机 / 无 SDK 环境下的流水线联调。
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._connected = False
        self._image_index = 0

    def connect(self) -> None:
        with self._lock:
            self._connected = True
            self._image_index = 0
            logger.info("MockCameraService connected, data_dir=%s", DATA_DIR)

    def disconnect(self) -> None:
        with self._lock:
            self._connected = False
            logger.info("MockCameraService disconnected")

    def is_connected(self) -> bool:
        with self._lock:
            return self._connected

    def capture(
        self,
        camera_id: str,
        ip: str,
        *,
        exposure_us: int | None = None,
        timeout_sec: float | None = None,
        save_dir: Path | str | None = None,
        saggar_id: str | None = None,
    ) -> CaptureResult:
        del timeout_sec  # Mock 不使用超时

        config = _find_camera_config(camera_id)
        name = config.name if config else camera_id
        position = config.position if config else "上"
        exposure = exposure_us or 0
        timestamp = _now_iso()

        with self._lock:
            self._ensure_connected_unlocked()
            images = list_images()
            if not images:
                return CaptureResult(
                    success=False,
                    camera_id=camera_id,
                    camera_name=name,
                    position=position,
                    ip=ip,
                    timestamp=timestamp,
                    exposure_us=exposure,
                    error=f"Mock 图片目录为空: {DATA_DIR}",
                )

            source_name = images[self._image_index % len(images)]
            self._image_index += 1

        if MOCK_CAPTURE_DELAY_SEC > 0:
            time.sleep(MOCK_CAPTURE_DELAY_SEC)

        source_path = resolve_image_path(source_name)
        if source_path is None:
            return CaptureResult(
                success=False,
                camera_id=camera_id,
                camera_name=name,
                position=position,
                ip=ip,
                timestamp=timestamp,
                exposure_us=exposure,
                error=f"无法读取图片: {source_name}",
            )

        target_dir = Path(save_dir) if save_dir else CAMERA_CAPTURE_DIR
        target_dir.mkdir(parents=True, exist_ok=True)
        suffix = source_path.suffix.lower() if source_path.suffix else ".jpg"
        if saggar_id:
            target_path = build_capture_path(target_dir, saggar_id, position)
            target_path.parent.mkdir(parents=True, exist_ok=True)
        else:
            target_name = (
                f"{camera_id}_{app_now().strftime('%Y%m%d_%H%M%S_%f')}_"
                f"{uuid.uuid4().hex[:6]}{suffix}"
            )
            target_path = target_dir / target_name

        image_bytes = source_path.read_bytes()
        target_path.write_bytes(image_bytes)

        logger.info(
            "MockCamera capture ok camera=%s ip=%s path=%s delay=%ss",
            camera_id,
            ip,
            target_path,
            MOCK_CAPTURE_DELAY_SEC,
        )
        return CaptureResult(
            success=True,
            camera_id=camera_id,
            camera_name=name,
            position=position,
            ip=ip,
            timestamp=timestamp,
            image_path=str(target_path),
            image_bytes=image_bytes,
            exposure_us=exposure,
        )

    def _ensure_connected_unlocked(self) -> None:
        if not self._connected:
            raise CameraNotConnectedError("相机 SDK 未连接，请先调用 connect()")


class SdkCameraService(CameraService):
    """
    流媒体 SDK 真实实现占位。

    接入步骤：
    1. 引入厂商 SDK（海康 / 大华 / Basler 等）
    2. 在 connect() 中初始化 SDK
    3. 在 capture() 中按 ip 登录设备、设置 exposure_us、抓图并保存到 save_dir
    4. 设置 USE_MOCK_CAMERA=false
    """

    def __init__(self) -> None:
        self._connected = False
        self._sdk: object | None = None

    def connect(self) -> None:
        # TODO: sdk.init()
        raise NotImplementedError(
            "SdkCameraService 尚未接入流媒体 SDK。开发阶段请设置 USE_MOCK_CAMERA=true"
        )

    def disconnect(self) -> None:
        self._connected = False
        self._sdk = None

    def is_connected(self) -> bool:
        return self._connected

    def capture(
        self,
        camera_id: str,
        ip: str,
        *,
        exposure_us: int | None = None,
        timeout_sec: float | None = None,
        save_dir: Path | str | None = None,
        saggar_id: str | None = None,
    ) -> CaptureResult:
        del saggar_id
        raise NotImplementedError(
            "SdkCameraService.capture() 待实现：请对接厂商流媒体 SDK"
        )


_instance: CameraService | None = None
_instance_lock = threading.Lock()


def get_camera_service() -> CameraService:
    """按 USE_MOCK_CAMERA 返回单例 Mock 或 SDK 实现。"""
    global _instance
    if _instance is None:
        with _instance_lock:
            if _instance is None:
                _instance = MockCameraService() if USE_MOCK_CAMERA else SdkCameraService()
    return _instance


def _find_camera_config(camera_id: str) -> CameraConfig | None:
    for item in DEFAULT_CAMERA_CONFIGS:
        if item.id == camera_id:
            return item
    return None


def _now_iso() -> str:
    return app_now_iso()
