"""Flag-triggered capture → YOLO TRT inference → per-image & batch qualification."""

from __future__ import annotations

import json
import logging
import math
import shutil
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from utils.time_utils import app_now

import numpy as np

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from models.config import HIK_SDK_DIR, ROOT_DIR, PipelineConfig, load_config
from models.pixel_scale_config import PixelScaleEntry, load_pixel_scale_config

if str(HIK_SDK_DIR) not in sys.path:
    sys.path.insert(0, str(HIK_SDK_DIR))

from capture_on_flag import FlagTriggeredCameraGroup

CLASS_NAMES: tuple[str, ...] = ("classA", "classB", "crack", "gap", "wear")
TYPE_CLASSES: frozenset[str] = frozenset({"classA", "classB"})
DEFECT_CLASSES: frozenset[str] = frozenset({"crack", "gap", "wear"})

LOGS_DIR = ROOT_DIR / "logs"
CAPTURE_RUN_LOG_NAME = "capture_run.log"
LOG_RETENTION_DAYS = 7


def _cleanup_old_capture_run_logs(*, today: datetime, keep_days: int = LOG_RETENTION_DAYS) -> None:
    """删除超过 keep_days 的 logs/YYYY-MM-DD/capture_run.log。"""
    if not LOGS_DIR.is_dir():
        return
    cutoff = today.date() - timedelta(days=keep_days)
    for day_dir in LOGS_DIR.iterdir():
        if not day_dir.is_dir():
            continue
        try:
            dir_date = datetime.strptime(day_dir.name, "%Y-%m-%d").date()
        except ValueError:
            continue
        if dir_date >= cutoff:
            continue
        log_file = day_dir / CAPTURE_RUN_LOG_NAME
        try:
            if log_file.is_file():
                log_file.unlink()
            remaining = list(day_dir.iterdir())
            if not remaining:
                shutil.rmtree(day_dir)
            logger.info("cleaned expired capture_run log dir=%s", day_dir)
        except OSError as exc:
            logger.warning("failed to clean expired capture_run log %s: %s", day_dir, exc)


def append_capture_run_log(result: PipelineResult) -> Path:
    """写入当日 logs/YYYY-MM-DD/capture_run.log；跨日后自动切新文件。"""
    now = app_now()
    day_dir = LOGS_DIR / now.strftime("%Y-%m-%d")
    day_dir.mkdir(parents=True, exist_ok=True)
    log_path = day_dir / CAPTURE_RUN_LOG_NAME
    total_s = result.capture_elapsed_s + result.infer_elapsed_s
    qualified_count = sum(1 for item in result.images if item.qualified)
    overall = "OK" if result.overall_qualified else "NG"

    camera_parts: list[str] = []
    ng_parts: list[str] = []
    for item in result.images:
        status = "OK" if item.qualified else "NG"
        camera_parts.append(f"{item.camera_ip}:{status}/{item.product_type}")
        if not item.qualified:
            reasons = ";".join(item.reject_reasons) if item.reject_reasons else "no_reject_reason"
            ng_parts.append(f"{item.camera_ip}[{reasons}]")

    ng_text = " ng=" + ",".join(ng_parts) if ng_parts else ""
    line = (
        f"{now.strftime('%Y-%m-%d %H:%M:%S')} "
        f"round_id={result.round_id} "
        f"overall={overall} "
        f"capture={result.capture_elapsed_s:.3f}s "
        f"infer={result.infer_elapsed_s:.3f}s "
        f"total={total_s:.3f}s "
        f"images={len(result.images)} "
        f"qualified={qualified_count} "
        f"cameras={'|'.join(camera_parts) or '-'}{ng_text}\n"
    )
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(line)
    _cleanup_old_capture_run_logs(today=now)
    return log_path


@dataclass
class QualificationThresholds:
    """Defect thresholds in real-world units (cm / cm²)."""

    vessel_length_cm: float = 33.0
    vessel_height_cm: float = 16.0
    # 俯视相机（正上方俯拍）看到的是钵体顶面正方形，与侧视矩形尺寸不同；
    # 某路相机是否俯视由 camera_pixel_scale.json 中该 IP 的 top_view 字段配置
    top_view_vessel_side_cm: float = 33.0
    fallback_cm_per_px: float = 0.0
    gap_min_side_cm: float = 0.5
    crack_diagonal_cm: float = 1.0
    wear_area_cm2: float = 8.0


@dataclass
class PixelScale:
    """Pixel-to-cm scale along image x/y axes."""

    cm_per_px_x: float
    cm_per_px_y: float
    source: str

    @property
    def is_valid(self) -> bool:
        return self.cm_per_px_x > 0 and self.cm_per_px_y > 0


@dataclass
class DetectionRecord:
    class_name: str
    class_id: int
    confidence: float
    bbox_xyxy: list[float]
    width: float
    height: float
    area: float
    diagonal: float
    min_side: float

    @classmethod
    def from_box(cls, class_id: int, confidence: float, bbox_xyxy: np.ndarray) -> DetectionRecord:
        x1, y1, x2, y2 = (float(v) for v in bbox_xyxy[:4])
        width = max(x2 - x1, 0.0)
        height = max(y2 - y1, 0.0)
        area = width * height
        diagonal = math.hypot(width, height)
        min_side = min(width, height)
        class_name = CLASS_NAMES[class_id] if 0 <= class_id < len(CLASS_NAMES) else f"class_{class_id}"
        return cls(
            class_name=class_name,
            class_id=class_id,
            confidence=float(confidence),
            bbox_xyxy=[x1, y1, x2, y2],
            width=width,
            height=height,
            area=area,
            diagonal=diagonal,
            min_side=min_side,
        )


@dataclass
class ImageInspectionResult:
    camera_ip: str
    product_type: str
    qualified: bool
    image: np.ndarray | None = None
    reject_reasons: list[str] = field(default_factory=list)
    detections: list[DetectionRecord] = field(default_factory=list)
    pixel_scale_source: str = ""
    result_json_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "camera_ip": self.camera_ip,
            "product_type": self.product_type,
            "qualified": self.qualified,
            "reject_reasons": self.reject_reasons,
            "detections": self.detections,
        }


@dataclass
class PipelineResult:
    round_id: str
    timestamp: str
    capture_elapsed_s: float
    infer_elapsed_s: float
    overall_qualified: bool
    images: list[ImageInspectionResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "round_id": self.round_id,
            "timestamp": self.timestamp,
            "capture_elapsed_s": self.capture_elapsed_s,
            "infer_elapsed_s": self.infer_elapsed_s,
            "overall_qualified": self.overall_qualified,
            "qualified_count": sum(1 for item in self.images if item.qualified),
            "image_count": len(self.images),
            "images": self.images,
        }


def _resolve_product_type(detections: list[DetectionRecord]) -> str:
    type_hits = [item for item in detections if item.class_name in TYPE_CLASSES]
    if not type_hits:
        return "unknown"
    best = max(type_hits, key=lambda item: item.confidence)
    return best.class_name


def _resolve_pixel_scale(
    camera_ip: str,
    detections: list[DetectionRecord],
    thresholds: QualificationThresholds,
    configured_scales: dict[str, PixelScaleEntry] | None = None,
) -> PixelScale | None:
    """按优先级解析 cm/px 比例尺：

    1. 按相机 IP 查配置表（``camera_pixel_scale.json``，离线标定，最优先）
    2. 若该 IP 未配置比例尺，用当轮 classA/classB 检测框的对角线动态估算
       （假设像素各向同性 cm_per_px_x == cm_per_px_y，不依赖钵体在画面中
       的摆放/旋转角度，无需判断长边/短边对应关系）。
       是否俯视由配置条目的 ``top_view`` 字段决定：俯视按钵体顶面正方形
       （``top_view_vessel_side_cm`` x 自身），侧视按侧面矩形
       （``vessel_length_cm`` x ``vessel_height_cm``）计算对角线实际长度。
    3. 仍无法确定时，回退到 ``fallback_cm_per_px``（若配置）
    4. 否则返回 None（跳过物理尺寸判定）
    """
    entry = (configured_scales or {}).get(camera_ip)
    if entry is not None and entry.has_scale:
        return PixelScale(
            cm_per_px_x=entry.cm_per_px_x,
            cm_per_px_y=entry.cm_per_px_y,
            source=f"config:{camera_ip}",
        )

    is_top_view = entry.top_view if entry is not None else False
    type_hits = [item for item in detections if item.class_name in TYPE_CLASSES]
    if type_hits:
        vessel = max(type_hits, key=lambda item: item.confidence)
        diagonal_px = math.hypot(vessel.width, vessel.height)
        if diagonal_px > 1:
            if is_top_view:
                side = thresholds.top_view_vessel_side_cm
                vessel_diagonal_cm = math.hypot(side, side)
                view = "top"
            else:
                vessel_diagonal_cm = math.hypot(thresholds.vessel_length_cm, thresholds.vessel_height_cm)
                view = "side"
            cm_per_px = vessel_diagonal_cm / diagonal_px
            return PixelScale(
                cm_per_px_x=cm_per_px,
                cm_per_px_y=cm_per_px,
                source=f"vessel-diagonal:{view}:{vessel.class_name}",
            )

    fallback = float(thresholds.fallback_cm_per_px)
    if fallback > 0:
        return PixelScale(cm_per_px_x=fallback, cm_per_px_y=fallback, source="fallback")
    return None


def _bbox_min_side_cm(item: DetectionRecord, scale: PixelScale) -> float:
    if item.width <= item.height:
        return item.width * scale.cm_per_px_x
    return item.height * scale.cm_per_px_y


def _bbox_diagonal_cm(item: DetectionRecord, scale: PixelScale) -> float:
    return math.hypot(item.width * scale.cm_per_px_x, item.height * scale.cm_per_px_y)


def _bbox_area_cm2(item: DetectionRecord, scale: PixelScale) -> float:
    return item.width * scale.cm_per_px_x * item.height * scale.cm_per_px_y


def _evaluate_image(
    camera_ip: str,
    frame: np.ndarray,
    raw_boxes: np.ndarray,
    thresholds: QualificationThresholds,
    configured_scales: dict[str, PixelScaleEntry] | None = None,
) -> ImageInspectionResult:
    detections = [
        DetectionRecord.from_box(int(box[5]), float(box[4]), box[:4])
        for box in raw_boxes
        if box.shape[0] >= 6
    ]
    product_type = _resolve_product_type(detections)
    reject_reasons: list[str] = []
    scale = _resolve_pixel_scale(camera_ip, detections, thresholds, configured_scales)

    if scale is None:
        if any(item.class_name in DEFECT_CLASSES for item in detections):
            logger.warning(
                "camera=%s missing pixel scale (no classA/classB, no fallback); "
                "defect boxes present but physical judgment skipped",
                camera_ip,
            )
    else:
        for item in detections:
            if item.class_name == "gap":
                min_side_cm = _bbox_min_side_cm(item, scale)
                if min_side_cm > thresholds.gap_min_side_cm:
                    reject_reasons.append(
                        f"gap min_side {min_side_cm:.3f}cm > {thresholds.gap_min_side_cm:.3f}cm"
                    )
            elif item.class_name == "crack":
                diagonal_cm = _bbox_diagonal_cm(item, scale)
                if diagonal_cm > thresholds.crack_diagonal_cm:
                    reject_reasons.append(
                        f"crack diagonal {diagonal_cm:.3f}cm > {thresholds.crack_diagonal_cm:.3f}cm"
                    )
            elif item.class_name == "wear":
                area_cm2 = _bbox_area_cm2(item, scale)
                if area_cm2 > thresholds.wear_area_cm2:
                    reject_reasons.append(
                        f"wear area {area_cm2:.3f}cm2 > {thresholds.wear_area_cm2:.3f}cm2"
                    )

    return ImageInspectionResult(
        camera_ip=camera_ip,
        product_type=product_type,
        qualified=len(reject_reasons) == 0,
        image=frame,
        reject_reasons=reject_reasons,
        detections=detections,
        pixel_scale_source=scale.source if scale is not None else "none",
    )


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)


class InspectionPipeline:
    """Keep cameras open; on flag=1 capture all views, infer, and judge in memory."""

    def __init__(
        self,
        *,
        model_path: Path | str | None = None,
        output_dir: Path | str | None = None,
        save_results: bool | None = None,
        thresholds: QualificationThresholds | None = None,
        conf_thresh: float | None = None,
        iou_thresh: float | None = None,
        gpu_device_id: int | None = None,
        open_delay_s: float | None = None,
        timeout_ms: int | None = None,
        exposure_config_path: Path | str | None = None,
        pixel_scale_config_path: Path | str | None = None,
        config: PipelineConfig | None = None,
    ) -> None:
        cfg = config or load_config()
        self.model_path = Path(model_path if model_path is not None else cfg.model_path)
        self.output_dir = Path(output_dir if output_dir is not None else cfg.output_dir)
        self.save_results = cfg.save_results if save_results is None else save_results
        self.thresholds = thresholds or QualificationThresholds(
            vessel_length_cm=cfg.vessel_length_cm,
            vessel_height_cm=cfg.vessel_height_cm,
            top_view_vessel_side_cm=cfg.top_view_vessel_side_cm,
            fallback_cm_per_px=cfg.fallback_cm_per_px,
            gap_min_side_cm=cfg.gap_min_side_cm,
            crack_diagonal_cm=cfg.crack_diagonal_cm,
            wear_area_cm2=cfg.wear_area_cm2,
        )
        self.conf_thresh = cfg.conf_thresh if conf_thresh is None else conf_thresh
        self.iou_thresh = cfg.iou_thresh if iou_thresh is None else iou_thresh
        self.gpu_device_id = cfg.gpu_device_id if gpu_device_id is None else gpu_device_id
        self.open_delay_s = cfg.open_delay_s if open_delay_s is None else open_delay_s
        self.timeout_ms = cfg.timeout_ms if timeout_ms is None else timeout_ms
        self.exposure_config_path = Path(
            exposure_config_path
            if exposure_config_path is not None
            else cfg.exposure_config_path
        )
        self.pixel_scale_config_path = Path(
            pixel_scale_config_path
            if pixel_scale_config_path is not None
            else cfg.pixel_scale_config_path
        )
        self._pixel_scale_by_ip: dict[str, PixelScaleEntry] = load_pixel_scale_config(
            self.pixel_scale_config_path
        )

        self._infer: Any | None = None
        self._camera_group: Any | None = None

    @classmethod
    def from_config(cls, config: PipelineConfig | None = None) -> InspectionPipeline:
        """Build pipeline from ``models.config``."""
        return cls(config=config or load_config())

    @property
    def is_ready(self) -> bool:
        return (
            self._infer is not None
            and self._camera_group is not None
            and self._camera_group.is_open
        )

    def initialize(self) -> None:
        """Load YOLO model and open the camera group."""
        self.load_model()
        self.open_cameras()

    def release(self) -> None:
        """Release camera group and YOLO model resources."""
        if self._camera_group is not None:
            self._camera_group.close()
            self._camera_group = None

        if self._infer is not None:
            predictor = getattr(self._infer, "predictor", None)
            if predictor is not None and hasattr(predictor, "close"):
                predictor.close()
            self._infer = None

        logger.info("Pipeline resources released")

    def load_model(self) -> None:
        if self._infer is not None:
            return
        if not self.model_path.is_file():
            raise FileNotFoundError(f"YOLO engine not found: {self.model_path}")
        from models.det_yolo_trt import YoloTrtInfer

        logger.info("Loading YOLO TRT model: %s", self.model_path)
        self._infer = YoloTrtInfer(
            model_path=str(self.model_path),
            conf_thresh=self.conf_thresh,
            iou_thresh=self.iou_thresh,
            gpu_device_id=self.gpu_device_id,
        )

    def open_cameras(self) -> None:
        if self._camera_group is not None and self._camera_group.is_open:
            return
        from hik_camera import HikCamera

        from services.camera_config import filter_discovered_devices, sync_exposure_for_devices

        devices = filter_discovered_devices(
            [
                device
                for device in HikCamera.list_devices()
                if device.ip_address and not device.ip_address.startswith("169.254.")
            ]
        )
        sync_exposure_for_devices(devices)

        logger.info(
            "Opening camera group (serial grab), devices=%d, exposure_config=%s",
            len(devices),
            self.exposure_config_path.resolve(),
        )
        self._camera_group = FlagTriggeredCameraGroup(
            open_delay_s=self.open_delay_s,
            timeout_ms=self.timeout_ms,
            output_root=self.output_dir / "captures" if self.save_results else None,
            exposure_config_path=self.exposure_config_path,
            devices=devices,
        )

    def reopen_cameras(self) -> None:
        """Close and reopen cameras (e.g. after IP config change)."""
        if self._camera_group is not None:
            self._camera_group.close()
            self._camera_group = None
        self.open_cameras()
        self.reload_pixel_scale_config()

    def reload_pixel_scale_config(self) -> None:
        """Reload ``camera_pixel_scale.json`` (e.g. after editing calibration on disk)."""
        self._pixel_scale_by_ip = load_pixel_scale_config(self.pixel_scale_config_path)

    def close(self) -> None:
        self.release()

    def infer_frame(self, frame: np.ndarray, camera_ip: str = "unknown") -> ImageInspectionResult:
        """Run YOLO inference on a single BGR frame and return qualification result."""
        if self._infer is None:
            raise RuntimeError("Model not loaded. Call load_model() or initialize() first.")
        if frame is None or frame.size == 0:
            raise ValueError("Empty frame")

        raw_boxes = self._infer.forward(frame)
        if raw_boxes.size == 0:
            raw_boxes = np.empty((0, 6), dtype=np.float32)

        return _evaluate_image(
            camera_ip=camera_ip,
            frame=frame,
            raw_boxes=raw_boxes,
            thresholds=self.thresholds,
            configured_scales=self._pixel_scale_by_ip,
        )

    def run_on_flag(self, flag: int = 1) -> PipelineResult:
        """Capture on flag=1, infer each image, and return qualification results.

        Results are kept in memory by default. Set ``save_results=True`` to write JSON.
        Call :meth:`initialize` before this method.
        """
        if flag != 1:
            return PipelineResult(
                round_id="",
                timestamp=app_now().isoformat(timespec="seconds"),
                capture_elapsed_s=0.0,
                infer_elapsed_s=0.0,
                overall_qualified=True,
                images=[],
            )

        if not self.is_ready:
            raise RuntimeError("Pipeline is not initialized. Call initialize() first.")
        assert self._infer is not None
        assert self._camera_group is not None

        round_id = uuid.uuid4().hex
        round_dir = self.output_dir / app_now().strftime("%Y%m%d_%H%M%S") if self.save_results else None
        if round_dir is not None:
            round_dir.mkdir(parents=True, exist_ok=True)

        capture_result = self._camera_group.grab_on_flag(1)

        infer_started = time.perf_counter()
        image_results: list[ImageInspectionResult] = []

        for camera_ip in sorted(capture_result.frames):
            frame = capture_result.frames[camera_ip]
            if frame is None or frame.size == 0:
                raise RuntimeError(f"Empty frame for camera {camera_ip}")

            raw_boxes = self._infer.forward(frame)
            if raw_boxes.size == 0:
                raw_boxes = np.empty((0, 6), dtype=np.float32)

            result = _evaluate_image(
                camera_ip=camera_ip,
                frame=frame,
                raw_boxes=raw_boxes,
                thresholds=self.thresholds,
                configured_scales=self._pixel_scale_by_ip,
            )
            # if self.save_results and round_dir is not None:
            #     result_path = round_dir / camera_ip / "result.json"
            #     result.result_json_path = str(result_path)
            #     _write_json(result_path, result.to_dict())
            image_results.append(result)

            logger.info(
                "camera=%s type=%s qualified=%s scale=%s reasons=%s",
                camera_ip,
                result.product_type,
                result.qualified,
                result.pixel_scale_source,
                result.reject_reasons or "-",
            )

        infer_elapsed_s = time.perf_counter() - infer_started
        overall_qualified = all(item.qualified for item in image_results) if image_results else True

        pipeline_result = PipelineResult(
            round_id=round_id,
            timestamp=app_now().isoformat(timespec="seconds"),
            capture_elapsed_s=capture_result.elapsed_s,
            infer_elapsed_s=infer_elapsed_s,
            overall_qualified=overall_qualified,
            images=image_results,
        )
        # if self.save_results and round_dir is not None:
        #     summary_path = round_dir / "summary.json"
        #     pipeline_result.summary_json_path = str(summary_path)
        #     _write_json(summary_path, pipeline_result.to_dict())

        logger.info(
            "Round %s finished: overall_qualified=%s images=%d saved=%s",
            round_id,
            overall_qualified,
            len(image_results),
            self.save_results,
        )
        try:
            log_path = append_capture_run_log(pipeline_result)
            logger.info("capture_run log written: %s", log_path)
        except OSError as exc:
            logger.warning("failed to write capture_run log: %s", exc)
        return pipeline_result

    def __enter__(self) -> InspectionPipeline:
        self.initialize()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()
