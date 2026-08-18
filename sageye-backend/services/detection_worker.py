from __future__ import annotations

import logging
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

import cv2

from config import (
    CAMERA_CAPTURE_DIR,
    HANDSHAKE_TIMEOUT_SEC,
    PLC_HOST,
    PLC_POLL_INTERVAL_MS,
    PLC_RACK,
    PLC_RESULT_ECHO_TIMEOUT_SEC,
    PLC_SLOT,
    PLC_TEST_MODE,
    USE_MOCK_INFERENCE,
    WORKER_POLL_TIMEOUT_SEC,
)
from models.schemas import DetectionRecordInsert, DetectionParams
from services.camera import CAMERA_ORDER, CameraConfig, reload_default_camera_configs
from services.camera_config import get_industrial_pc_id
from services.detection import get_params, update_worker_runtime, append_round_summary, record_detection_elapsed
from services.inference import InferenceService, get_inference_service
from services.plc import (
    PlcConfig,
    PlcCycleError,
    PlcEmergencyPass,
    PlcResultCode,
    PlcService,
    PlcTimeoutError,
    create_plc_service,
    log_plc_interaction,
)
from services.record_repository import CAMERA_POSITION_LABELS, get_record_repository
from services.stream_pull import StreamPuller, get_stream_puller
from utils.capture_paths import build_capture_path
from utils.detection_results import normalize_inference_result
from utils.saggar_id import build_saggar_id, format_saggar_date
from utils.time_utils import app_now, app_now_iso, app_now_time_str

logger = logging.getLogger(__name__)


def confidence_to_accuracy(confidence: float) -> float:
    value = confidence * 100 if confidence <= 1 else confidence
    return round(value, 2)


def aggregate_plc_result(records: list) -> PlcResultCode:
    """汇总 5 路结果 → DBW2 码。任一路 NG 则 NG；钵体类型取推理结果多数票。"""
    has_ng = False if PLC_TEST_MODE else any(item.result == "NG" for item in records)
    upper_count = sum(1 for item in records if getattr(item, "vesselType", None) == "上钵")
    lower_count = sum(1 for item in records if getattr(item, "vesselType", None) == "下钵")
    is_upper = upper_count >= lower_count if (upper_count or lower_count) else True

    if is_upper:
        return PlcResultCode.A_NG if has_ng else PlcResultCode.A_OK
    return PlcResultCode.B_NG if has_ng else PlcResultCode.B_OK


def find_camera_by_ip(ip: str, cameras: list[CameraConfig] | None = None) -> CameraConfig | None:
    configs = cameras or reload_default_camera_configs()
    for item in configs:
        if item.ip == ip:
            return item
    return None


def save_pipeline_frame(
    image,
    saggar_id: str,
    position: str,
    *,
    when: datetime | None = None,
) -> str:
    if image is None or getattr(image, "size", 0) == 0:
        return ""
    target_path = build_capture_path(CAMERA_CAPTURE_DIR, saggar_id, position, when=when)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(target_path), image)
    return str(target_path)


class DetectionWorker:
    """
    检测主循环：PLC 触发 → 伪拉流 → 伪推理 → SQLite 落库 → PLC 握手。

    在 FastAPI 启动时以后台线程运行，也可单独 python worker.py 启动。
    """

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._plc: PlcService | None = None
        self._stream: StreamPuller | None = None
        self._inference: InferenceService | None = None
        self._saggar_seq = 0
        self._saggar_seq_date: str | None = None
        self._round_count = 0

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.is_running:
            logger.warning("DetectionWorker 已在运行")
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="detection-worker", daemon=True)
        self._thread.start()
        update_worker_runtime(running=True)
        logger.info("DetectionWorker started")

    def stop(self, *, wait: bool = True, timeout: float = 5.0) -> None:
        self._stop_event.set()
        update_worker_runtime(running=False, detecting=False)
        if wait and self._thread is not None:
            self._thread.join(timeout=timeout)
        self._cleanup()
        logger.info("DetectionWorker stopped")

    def _cleanup(self) -> None:
        if self._stream is not None and self._stream.is_connected():
            self._stream.disconnect()
        if self._plc is not None and self._plc.is_connected():
            self._plc.disconnect()
        if self._inference is not None:
            self._inference.release()
        self._stream = None
        self._plc = None
        self._inference = None

    def _initialize_modules(self) -> None:
        self._plc = create_plc_service()
        self._inference = get_inference_service()
        repo = get_record_repository()

        if USE_MOCK_INFERENCE:
            self._stream = get_stream_puller()
            self._stream.connect()
        else:
            self._stream = None

        self._plc.connect(
            PlcConfig(host=PLC_HOST, rack=PLC_RACK, slot=PLC_SLOT),
        )
        self._inference.load_models()
        repo.init_db()
        industrial_pc_id = get_industrial_pc_id()
        self._sync_saggar_sequence(industrial_pc_id)
        logger.info(
            "DetectionWorker modules ready plc=%s stream=%s inference=%s db=%s saggar_seq=%d date=%s",
            type(self._plc).__name__,
            type(self._stream).__name__ if self._stream is not None else "pipeline",
            "mock" if USE_MOCK_INFERENCE else "real-pipeline",
            repo,
            self._saggar_seq,
            self._saggar_seq_date,
        )

    def _sync_saggar_sequence(self, industrial_pc_id: str) -> None:
        """按自然日同步闸钵序号；跨日（00:00:00）从 001 重新计数。"""
        now = app_now()
        today = format_saggar_date(now)
        if self._saggar_seq_date == today:
            return
        repo = get_record_repository()
        self._saggar_seq = repo.get_latest_saggar_sequence(industrial_pc_id, date=now)
        self._saggar_seq_date = today
        logger.info(
            "闸钵序号按日对齐 date=%s resume_seq=%d next=%03d",
            today,
            self._saggar_seq,
            self._saggar_seq + 1,
        )

    def _allocate_saggar_id(self, industrial_pc_id: str) -> str:
        """分配当日闸钵编号，日期变更时自动归零续号。"""
        self._sync_saggar_sequence(industrial_pc_id)
        self._saggar_seq += 1
        if self._saggar_seq > 999:
            logger.warning("当日闸钵序号已超过 999: seq=%d", self._saggar_seq)
        return build_saggar_id(industrial_pc_id, app_now(), self._saggar_seq)

    def _run_loop(self) -> None:
        try:
            self._initialize_modules()
        except Exception:
            logger.exception("DetectionWorker 初始化失败")
            update_worker_runtime(running=False, detecting=False)
            return

        assert self._plc is not None
        assert self._inference is not None

        while not self._stop_event.is_set():
            try:
                self._plc.wait_detection_trigger(
                    timeout_sec=WORKER_POLL_TIMEOUT_SEC,
                    rising_edge=True,
                )
            except PlcTimeoutError:
                continue
            except PlcEmergencyPass as exc:
                logger.warning("急停/未就绪强制放行: %s", exc)
                continue
            except PlcCycleError as exc:
                logger.warning("等待触发时序异常: %s", exc)
                time.sleep(PLC_POLL_INTERVAL_MS / 1000)
                continue

            if self._stop_event.is_set():
                break

            try:
                round_started = time.perf_counter()
                self._run_one_round(round_started)
            except PlcTimeoutError as exc:
                logger.error("本轮检测握手超时: %s", exc)
                update_worker_runtime(detecting=False)
            except PlcCycleError as exc:
                logger.error("本轮检测时序错误: %s", exc)
                update_worker_runtime(detecting=False)
            except Exception:
                logger.exception("本轮检测异常")
                update_worker_runtime(detecting=False)

        self._cleanup()

    def _run_one_round(self, round_started: float) -> None:
        assert self._plc is not None
        assert self._inference is not None

        if USE_MOCK_INFERENCE:
            self._run_one_round_mock(round_started)
            return
        self._run_one_round_real(round_started)

    def _run_one_round_mock(self, round_started: float) -> None:
        assert self._plc is not None
        assert self._stream is not None
        assert self._inference is not None

        repo = get_record_repository()
        params = get_params()
        self._round_count += 1
        round_id = uuid.uuid4().hex
        industrial_pc_id = get_industrial_pc_id()
        saggar_id = self._allocate_saggar_id(industrial_pc_id)
        camera_configs = [
            item for item in reload_default_camera_configs() if item.ip
        ]

        update_worker_runtime(
            detecting=True,
            last_round_id=round_id,
            last_saggar_id=saggar_id,
            round_count=self._round_count,
            last_record_count=0,
        )
        logger.info("开始第 %d 轮检测 round_id=%s saggar_id=%s", self._round_count, round_id, saggar_id)

        exposure_us = int(params.cameraExposure)
        ordered_cameras = sorted(
            camera_configs,
            key=lambda item: CAMERA_ORDER.index(item.id) if item.id in CAMERA_ORDER else 999,
        )
        saved_records = []

        for cam in ordered_cameras:
            capture = self._stream.pull_frame(
                cam.id,
                cam.ip,
                exposure_us=exposure_us,
                saggar_id=saggar_id,
            )
            if not capture.success:
                logger.warning(
                    "抓图失败 camera=%s error=%s",
                    capture.camera_name,
                    capture.error,
                )
                continue

            raw_infer = self._inference.predict(
                image_path=capture.image_path,
                params=params,
                camera_position=capture.position,  # type: ignore[arg-type]
                object_id=saggar_id,
                camera_ip=capture.ip,
            )
            infer = normalize_inference_result(raw_infer)
            if PLC_TEST_MODE and raw_infer.result != infer.result:
                logger.info(
                    "test_mode: 模型判定 %s，对外展示 OK camera=%s",
                    raw_infer.result,
                    capture.camera_name,
                )
            saved = repo.insert(
                DetectionRecordInsert(
                    industrialPcId=industrial_pc_id,
                    saggarId=saggar_id,
                    cameraPosition=capture.position,  # type: ignore[arg-type]
                    cameraName=capture.camera_name,
                    timestamp=capture.timestamp,
                    result=infer.result,
                    defectType=infer.defectType,
                    vesselType=infer.vesselType,
                    detectionAccuracy=confidence_to_accuracy(infer.confidence),
                    imagePath=capture.image_path or "",
                    roundId=round_id,
                    plcResultCode=None,
                )
            )
            saved_records.append(saved)
            update_worker_runtime(last_record_count=len(saved_records))
            logger.info(
                "落库 %s | %s | %s | %s | 精度=%s",
                saved.objectId,
                capture.camera_name,
                saved.vesselType,
                saved.result,
                saved.detectionAccuracy,
            )

        self._finalize_round(round_id, saggar_id, saved_records, round_started)

    def _run_one_round_real(self, round_started: float) -> None:
        assert self._plc is not None
        assert self._inference is not None

        repo = get_record_repository()
        self._round_count += 1
        round_id = uuid.uuid4().hex
        industrial_pc_id = get_industrial_pc_id()
        saggar_id = self._allocate_saggar_id(industrial_pc_id)
        camera_configs = [
            item for item in reload_default_camera_configs() if item.ip
        ]

        update_worker_runtime(
            detecting=True,
            last_round_id=round_id,
            last_saggar_id=saggar_id,
            round_count=self._round_count,
            last_record_count=0,
        )
        logger.info(
            "开始第 %d 轮真实检测 round_id=%s saggar_id=%s",
            self._round_count,
            round_id,
            saggar_id,
        )
        log_plc_interaction(
            "DETECTION_START",
            self._plc.read_snapshot() if self._plc.is_connected() else None,
            round_id=round_id,
            saggar_id=saggar_id,
            round_count=self._round_count,
        )

        pipeline_result = self._inference.run_round(flag=1)
        ordered_cameras = sorted(
            camera_configs,
            key=lambda item: CAMERA_ORDER.index(item.id) if item.id in CAMERA_ORDER else 999,
        )
        sorted_images = sorted(pipeline_result.images, key=lambda item: item.camera_ip)
        saved_records = []

        for image_result in sorted_images:
            camera = find_camera_by_ip(image_result.camera_ip, camera_configs)
            if camera is None:
                logger.warning(
                    "无法匹配相机 IP=%s（请检查参数设置中的摄像头 IP 配置），跳过落库",
                    image_result.camera_ip,
                )
                continue

            raw_infer = self._inference.to_inference_result(
                image_result,
                camera_position=camera.position,  # type: ignore[arg-type]
                object_id=saggar_id,
            )
            infer = normalize_inference_result(raw_infer)
            if PLC_TEST_MODE and raw_infer.result != infer.result:
                logger.info(
                    "test_mode: 模型判定 %s，对外展示 OK camera=%s",
                    raw_infer.result,
                    camera.name,
                )
            image_path = save_pipeline_frame(
                image_result.image,
                saggar_id,
                camera.position,
                when=app_now(),
            )
            timestamp = pipeline_result.timestamp

            saved = repo.insert(
                DetectionRecordInsert(
                    industrialPcId=industrial_pc_id,
                    saggarId=saggar_id,
                    cameraPosition=camera.position,  # type: ignore[arg-type]
                    cameraName=camera.name,
                    timestamp=timestamp,
                    result=infer.result,
                    defectType=infer.defectType,
                    vesselType=infer.vesselType,
                    detectionAccuracy=confidence_to_accuracy(infer.confidence),
                    imagePath=image_path,
                    roundId=round_id,
                    plcResultCode=None,
                )
            )
            saved_records.append(saved)
            update_worker_runtime(last_record_count=len(saved_records))
            logger.info(
                "真实推理落库 %s | %s | %s | %s | 精度=%s | capture=%.3fs infer=%.3fs",
                saved.objectId,
                camera.name,
                saved.vesselType,
                saved.result,
                saved.detectionAccuracy,
                pipeline_result.capture_elapsed_s,
                pipeline_result.infer_elapsed_s,
            )

        self._finalize_round(round_id, saggar_id, saved_records, round_started)

    def _finalize_round(
        self,
        round_id: str,
        saggar_id: str,
        saved_records: list,
        round_started: float,
    ) -> None:
        assert self._plc is not None

        result_code = aggregate_plc_result(saved_records)
        log_plc_interaction(
            "DETECTION_PUBLISH",
            self._plc.read_snapshot(),
            round_id=round_id,
            saggar_id=saggar_id,
            result_code=int(result_code),
            result_name=result_code.name,
            record_count=len(saved_records),
        )
        self._plc.publish_detection_result(result_code)
        logger.info("写回 PLC DBDW478=%s (%s)", int(result_code), result_code.name)

        elapsed_s = time.perf_counter() - round_started
        record_detection_elapsed(elapsed_s)
        logger.info(
            "本轮检测耗时 %.3fs（触发→拍照→推理→写入结果）round_id=%s saggar_id=%s",
            elapsed_s,
            round_id,
            saggar_id,
        )

        counters = self._plc.read_cycle_counters()
        is_upper = result_code in (PlcResultCode.A_OK, PlcResultCode.A_NG)
        is_ng = result_code in (PlcResultCode.A_NG, PlcResultCode.B_NG)
        upper_votes = sum(1 for record in saved_records if record.vesselType == "上钵")
        lower_votes = sum(1 for record in saved_records if record.vesselType == "下钵")
        vessel_type = "上钵" if upper_votes >= lower_votes else "下钵"
        round_result = "NG" if is_ng else "OK"
        defect_types = list(
            dict.fromkeys(
                record.defectType
                for record in saved_records
                if record.result == "NG" and record.defectType and record.defectType != "无缺陷"
            )
        )

        if is_upper:
            lift_completed = counters.a_lift_cycle > 0 if is_ng else None
            replenish_completed = counters.a_replenish_cycle > 0 if is_ng else None
        else:
            lift_completed = counters.b_lift_cycle > 0 if is_ng else None
            replenish_completed = counters.b_replenish_cycle > 0 if is_ng else None

        append_round_summary(
            {
                "id": f"round-{saggar_id}",
                "kind": "round",
                "saggarId": saggar_id,
                "timestamp": saved_records[-1].timestamp if saved_records else app_now_iso(),
                "vesselType": vessel_type,
                "result": round_result,
                "plcResultCode": result_code.name,
                "defectTypes": defect_types,
                "cameras": [
                    {
                        "cameraPosition": record.cameraPosition,
                        "cameraName": CAMERA_POSITION_LABELS.get(record.cameraPosition, record.cameraPosition),
                        "result": record.result,
                        "defectType": record.defectType,
                        "vesselType": record.vesselType,
                    }
                    for record in saved_records
                ],
                "liftCompleted": lift_completed,
                "replenishCompleted": replenish_completed,
            }
        )

        echo_timeout = PLC_RESULT_ECHO_TIMEOUT_SEC or HANDSHAKE_TIMEOUT_SEC
        try:
            read_code = self._plc.wait_plc_take_result(timeout_sec=echo_timeout)
            self._plc.release_handshake()
            logger.info(
                "本轮完成 PLC 回传确认 %s，已清 DBDW478 round_id=%s 记录数=%d",
                read_code.name,
                round_id,
                len(saved_records),
            )
            log_plc_interaction(
                "DETECTION_DONE",
                self._plc.read_snapshot(),
                round_id=round_id,
                saggar_id=saggar_id,
                read_code=read_code.name,
                record_count=len(saved_records),
            )
        except PlcTimeoutError as exc:
            # 协议：超时也清除结果，报警由 PLC 服务内部置位
            logger.error("PLC 回传确认超时，清除结果: %s", exc)
            log_plc_interaction(
                "DETECTION_ECHO_TIMEOUT",
                self._plc.read_snapshot(),
                round_id=round_id,
                saggar_id=saggar_id,
                error=str(exc),
                level=logging.ERROR,
            )
            self._plc.release_handshake()
            raise

        now_display = app_now_time_str()
        update_worker_runtime(
            detecting=False,
            last_detection_time=now_display,
            last_result_code=result_code.name,
            last_record_count=len(saved_records),
        )


_worker: DetectionWorker | None = None
_worker_lock = threading.Lock()


def get_detection_worker() -> DetectionWorker:
    global _worker
    if _worker is None:
        with _worker_lock:
            if _worker is None:
                _worker = DetectionWorker()
    return _worker
