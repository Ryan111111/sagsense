from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path

from config import USE_PSEUDO_STREAM
from services.camera import (
    CAMERA_ORDER,
    DEFAULT_CAMERA_CONFIGS,
    CameraConfig,
    CaptureResult,
    CameraService,
    MockCameraService,
    SdkCameraService,
    get_camera_service,
)

logger = logging.getLogger(__name__)


class StreamPullError(Exception):
    """拉流模块基础异常。"""


class StreamPuller(ABC):
    """流媒体拉流 / 抓图抽象层。"""

    @abstractmethod
    def connect(self) -> None:
        """初始化拉流资源。"""

    @abstractmethod
    def disconnect(self) -> None:
        """释放拉流资源。"""

    @abstractmethod
    def is_connected(self) -> bool:
        """是否已连接。"""

    @abstractmethod
    def pull_frame(
        self,
        camera_id: str,
        ip: str,
        *,
        exposure_us: int | None = None,
        timeout_sec: float | None = None,
        save_dir: Path | str | None = None,
        saggar_id: str | None = None,
    ) -> CaptureResult:
        """从单路相机拉取一帧。"""

    def pull_round(
        self,
        cameras: list[CameraConfig] | None = None,
        *,
        exposure_us: int | None = None,
        timeout_sec: float | None = None,
        save_dir: Path | str | None = None,
        saggar_id: str | None = None,
    ) -> list[CaptureResult]:
        """按 cam-1 → cam-5 顺序拉取一轮。"""
        configs = cameras or DEFAULT_CAMERA_CONFIGS
        ordered = sorted(
            configs,
            key=lambda item: CAMERA_ORDER.index(item.id) if item.id in CAMERA_ORDER else 999,
        )
        return [
            self.pull_frame(
                cam.id,
                cam.ip,
                exposure_us=exposure_us,
                timeout_sec=timeout_sec,
                save_dir=save_dir,
                saggar_id=saggar_id,
            )
            for cam in ordered
        ]


class PseudoStreamPuller(StreamPuller):
    """
    伪拉流实现：从本地 data/ 目录取图并写入 captures/，模拟 RTSP/SDK 抓图。

    生产环境替换为 SdkStreamPuller 对接真实流媒体 SDK。
    """

    def __init__(self, camera_service: CameraService | None = None) -> None:
        self._camera = camera_service or MockCameraService()

    def connect(self) -> None:
        self._camera.connect()
        logger.info("PseudoStreamPuller connected")

    def disconnect(self) -> None:
        self._camera.disconnect()
        logger.info("PseudoStreamPuller disconnected")

    def is_connected(self) -> bool:
        return self._camera.is_connected()

    def pull_frame(
        self,
        camera_id: str,
        ip: str,
        *,
        exposure_us: int | None = None,
        timeout_sec: float | None = None,
        save_dir: Path | str | None = None,
        saggar_id: str | None = None,
    ) -> CaptureResult:
        return self._camera.capture(
            camera_id,
            ip,
            exposure_us=exposure_us,
            timeout_sec=timeout_sec,
            save_dir=save_dir,
            saggar_id=saggar_id,
        )


class SdkStreamPuller(StreamPuller):
    """真实流媒体 SDK 拉流占位。"""

    def __init__(self) -> None:
        self._camera = SdkCameraService()

    def connect(self) -> None:
        self._camera.connect()

    def disconnect(self) -> None:
        self._camera.disconnect()

    def is_connected(self) -> bool:
        return self._camera.is_connected()

    def pull_frame(
        self,
        camera_id: str,
        ip: str,
        *,
        exposure_us: int | None = None,
        timeout_sec: float | None = None,
        save_dir: Path | str | None = None,
        saggar_id: str | None = None,
    ) -> CaptureResult:
        return self._camera.capture(
            camera_id,
            ip,
            exposure_us=exposure_us,
            timeout_sec=timeout_sec,
            save_dir=save_dir,
            saggar_id=saggar_id,
        )


_instance: StreamPuller | None = None


def get_stream_puller() -> StreamPuller:
    """返回拉流单例。"""
    global _instance
    if _instance is None:
        if USE_PSEUDO_STREAM:
            _instance = PseudoStreamPuller(get_camera_service())
        else:
            _instance = SdkStreamPuller()
    return _instance
