from __future__ import annotations

import logging
import random
import threading
import time
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from config import MOCK_INFERENCE_DELAY_SEC, MOCK_NG_RATE, USE_MOCK_INFERENCE
from models.config import load_config
from models.pipeline import (
    ImageInspectionResult,
    InspectionPipeline,
    PipelineResult,
)
from models.schemas import CameraPosition, DefectType, DetectionParams, InferenceResult, VesselType

logger = logging.getLogger(__name__)

DEFECT_TYPES: list[DefectType] = ["裂纹", "缺角", "表面瑕疵", "尺寸偏差"]

MODEL_SCORE_KEYS = ("crack", "chip", "surface", "size")

DEFECT_CLASS_TO_TYPE: dict[str, DefectType] = {
    "crack": "裂纹",
    "wear": "表面瑕疵",
    "gap": "尺寸偏差",
}

UPPER_VESSEL_POSITIONS = {"上", "左上", "中"}
LOWER_VESSEL_POSITIONS = {"右下", "下"}


class InferenceError(Exception):
    """推理模块基础异常。"""


class InferenceService:
    """统一封装所有模型推理逻辑，对外提供 predict / run_round 接口。"""

    _instance: Optional["InferenceService"] = None
    _lock = threading.Lock()

    def __init__(self) -> None:
        self._pipeline: InspectionPipeline | None = None
        self._loaded = False

    @classmethod
    def get_instance(cls) -> "InferenceService":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    @property
    def uses_real_pipeline(self) -> bool:
        return not USE_MOCK_INFERENCE

    def load_models(self) -> None:
        if self._loaded:
            return

        if USE_MOCK_INFERENCE:
            logger.info("InferenceService running in mock mode.")
            self._loaded = True
            return

        pipeline_config = load_config()
        self._pipeline = InspectionPipeline.from_config(pipeline_config)
        logger.info("Initializing real inspection pipeline (model=%s)", pipeline_config.model_path)
        self._pipeline.initialize()
        self._loaded = True
        logger.info("InferenceService real pipeline ready.")

    def reload_cameras(self) -> None:
        """Reload camera group after system config changes."""
        if not self.uses_real_pipeline or self._pipeline is None:
            return
        try:
            self._pipeline.reopen_cameras()
            logger.info("Inspection pipeline cameras reloaded")
        except Exception:
            logger.exception("Failed to reload inspection pipeline cameras")

    def reload_pixel_scale_config(self) -> None:
        """Reload ``camera_pixel_scale.json`` without touching cameras/model."""
        if not self.uses_real_pipeline or self._pipeline is None:
            logger.info("Pixel scale reload skipped (mock mode or pipeline not loaded yet)")
            return
        try:
            self._pipeline.reload_pixel_scale_config()
            logger.info("Pixel scale config reloaded")
        except Exception:
            logger.exception("Failed to reload pixel scale config")
            raise

    def release(self) -> None:
        if self._pipeline is not None:
            self._pipeline.release()
            self._pipeline = None
        self._loaded = False

    def run_round(self, flag: int = 1) -> PipelineResult:
        """触发一轮真实抓图 + YOLO TRT 推理（对应 run_demo.py 的 pipeline.run_on_flag）。"""
        self.load_models()
        if self._pipeline is None or not self._pipeline.is_ready:
            raise InferenceError("Real inspection pipeline is not initialized.")
        return self._pipeline.run_on_flag(flag)

    def predict(
        self,
        image_path: str | None = None,
        image_bytes: bytes | None = None,
        params: DetectionParams | None = None,
        camera_position: CameraPosition | None = None,
        object_id: str | None = None,
        camera_ip: str | None = None,
    ) -> InferenceResult:
        self.load_models()
        params = params or DetectionParams()

        if USE_MOCK_INFERENCE or self._pipeline is None:
            return self._mock_predict(params, camera_position, object_id)

        frame = self._load_image_frame(image_path=image_path, image_bytes=image_bytes)
        if frame is None:
            logger.warning("No image provided for real inference, falling back to mock.")
            return self._mock_predict(params, camera_position, object_id)

        image_result = self._pipeline.infer_frame(frame, camera_ip=camera_ip or "unknown")
        return self.to_inference_result(
            image_result,
            camera_position=camera_position,
            object_id=object_id,
        )

    def to_inference_result(
        self,
        image_result: ImageInspectionResult,
        *,
        camera_position: CameraPosition | None = None,
        object_id: str | None = None,
    ) -> InferenceResult:
        vessel_type = self._resolve_vessel_type(image_result, camera_position, object_id)
        model_scores = self._build_model_scores(image_result)

        if image_result.qualified:
            confidence = self._ok_confidence(image_result)
            return InferenceResult(
                result="OK",
                defectType="无缺陷",
                vesselType=vessel_type,
                confidence=confidence,
                modelScores=model_scores,
            )

        defect_type = self._primary_defect_type(image_result)
        confidence = self._ng_confidence(image_result, defect_type)
        return InferenceResult(
            result="NG",
            defectType=defect_type,
            vesselType=vessel_type,
            confidence=confidence,
            modelScores=model_scores,
        )

    def _load_image_frame(
        self,
        *,
        image_path: str | None,
        image_bytes: bytes | None,
    ) -> np.ndarray | None:
        if image_bytes:
            array = np.frombuffer(image_bytes, dtype=np.uint8)
            frame = cv2.imdecode(array, cv2.IMREAD_COLOR)
            return frame if frame is not None and frame.size > 0 else None

        if image_path:
            path = Path(image_path)
            if not path.is_file():
                logger.warning("Image file not found: %s", path)
                return None
            frame = cv2.imread(str(path))
            return frame if frame is not None and frame.size > 0 else None

        return None

    def _resolve_vessel_type(
        self,
        image_result: ImageInspectionResult,
        camera_position: CameraPosition | None,
        object_id: str | None,
    ) -> VesselType:
        product_type = image_result.product_type
        if product_type == "classA":
            return "上钵"
        if product_type == "classB":
            return "下钵"

        if object_id:
            return "上钵" if hash(object_id) % 2 == 0 else "下钵"
        if camera_position in UPPER_VESSEL_POSITIONS:
            return "上钵"
        if camera_position in LOWER_VESSEL_POSITIONS:
            return "下钵"
        return "上钵"

    def _primary_defect_type(self, image_result: ImageInspectionResult) -> DefectType:
        for reason in image_result.reject_reasons:
            lowered = reason.lower()
            if lowered.startswith("crack"):
                return "裂纹"
            if lowered.startswith("wear"):
                return "表面瑕疵"
            if lowered.startswith("gap"):
                return "尺寸偏差"

        for detection in image_result.detections:
            if detection.class_name in DEFECT_CLASS_TO_TYPE:
                return DEFECT_CLASS_TO_TYPE[detection.class_name]

        return "表面瑕疵"

    def _build_model_scores(self, image_result: ImageInspectionResult) -> dict[str, float]:
        scores = {
            "crack": 0.0,
            "chip": 0.0,
            "surface": 0.0,
            "size": 0.0,
        }
        for detection in image_result.detections:
            if detection.class_name == "crack":
                scores["crack"] = max(scores["crack"], detection.area)
            elif detection.class_name == "wear":
                scores["surface"] = max(scores["surface"], detection.area)
            elif detection.class_name == "gap":
                scores["size"] = max(scores["size"], detection.diagonal)
        return scores

    def _ok_confidence(self, image_result: ImageInspectionResult) -> float:
        type_hits = [
            item.confidence
            for item in image_result.detections
            if item.class_name in {"classA", "classB"}
        ]
        if type_hits:
            return round(max(type_hits), 4)
        return 0.95

    def _ng_confidence(self, image_result: ImageInspectionResult, defect_type: DefectType) -> float:
        class_name = {
            "裂纹": "crack",
            "表面瑕疵": "wear",
            "尺寸偏差": "gap",
            "缺角": "wear",
        }.get(defect_type, "crack")

        confidences = [
            item.confidence
            for item in image_result.detections
            if item.class_name == class_name
        ]
        if confidences:
            return round(max(confidences), 4)
        return 0.9

    def _mock_vessel_type(
        self,
        camera_position: CameraPosition | None,
        object_id: str | None,
    ) -> VesselType:
        if object_id:
            base: VesselType = "上钵" if hash(object_id) % 2 == 0 else "下钵"
            if random.random() < 0.92:
                return base
            return "下钵" if base == "上钵" else "上钵"

        if camera_position in UPPER_VESSEL_POSITIONS:
            return "上钵" if random.random() < 0.75 else "下钵"
        if camera_position in LOWER_VESSEL_POSITIONS:
            return "下钵" if random.random() < 0.75 else "上钵"
        return random.choice(["上钵", "下钵"])

    def _mock_predict(
        self,
        params: DetectionParams,
        camera_position: CameraPosition | None = None,
        object_id: str | None = None,
    ) -> InferenceResult:
        if MOCK_INFERENCE_DELAY_SEC > 0:
            time.sleep(MOCK_INFERENCE_DELAY_SEC)

        vessel_type = self._mock_vessel_type(camera_position, object_id)

        thresholds = {
            "crack": params.crackThreshold,
            "chip": params.chipThreshold,
            "surface": params.surfaceDefectThreshold,
            "size": params.sizeDeviationThreshold,
        }

        defect_map = {
            "crack": "裂纹",
            "chip": "缺角",
            "surface": "表面瑕疵",
            "size": "尺寸偏差",
        }

        if random.random() < MOCK_NG_RATE:
            primary = random.choice(MODEL_SCORE_KEYS)
            scores = {
                "crack": random.uniform(0, thresholds["crack"] * 0.7),
                "chip": random.uniform(0, thresholds["chip"] * 0.7),
                "surface": random.uniform(0, thresholds["surface"] * 0.7),
                "size": random.uniform(0, thresholds["size"] * 0.7),
            }
            if primary == "size":
                scores["size"] = thresholds["size"] + random.uniform(0.05, thresholds["size"] * 0.8)
            else:
                scores[primary] = thresholds[primary] + random.uniform(1, 100 - thresholds[primary])

            return InferenceResult(
                result="NG",
                defectType=defect_map[primary],
                vesselType=vessel_type,
                confidence=min(scores[primary] / 100, 0.99),
                modelScores=scores,
            )

        scores = {
            "crack": random.uniform(0, thresholds["crack"] * 0.85),
            "chip": random.uniform(0, thresholds["chip"] * 0.85),
            "surface": random.uniform(0, thresholds["surface"] * 0.85),
            "size": random.uniform(0, thresholds["size"] * 0.85),
        }

        return InferenceResult(
            result="OK",
            defectType="无缺陷",
            vesselType=vessel_type,
            confidence=random.uniform(0.85, 0.99),
            modelScores=scores,
        )


def get_inference_service() -> InferenceService:
    """返回 InferenceService 单例（与 get_camera_service / get_plc_service 命名一致）。"""
    return InferenceService.get_instance()
