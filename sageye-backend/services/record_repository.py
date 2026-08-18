from __future__ import annotations

import logging
import sqlite3
import threading
import uuid
from datetime import datetime

from utils.saggar_id import parse_saggar_id
from utils.time_utils import app_now, app_now_date_str, app_now_iso
from pathlib import Path

from config import DATABASE_PATH
from models.schemas import DetectionRecord, DetectionRecordInsert
from services.camera_config import get_industrial_pc_id
from services.images import image_path_to_url

logger = logging.getLogger(__name__)

CAMERA_POSITION_LABELS: dict[str, str] = {
    "上": "顶部相机",
    "左上": "进线相机",
    "右下": "出线相机",
    "中": "内线相机",
    "下": "外线相机",
}

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS detection_records (
    id TEXT PRIMARY KEY,
    industrial_pc_id TEXT NOT NULL,
    saggar_id TEXT NOT NULL,
    camera_position TEXT NOT NULL,
    camera_name TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    result TEXT NOT NULL,
    defect_type TEXT,
    vessel_type TEXT,
    detection_accuracy REAL,
    image_path TEXT NOT NULL,
    round_id TEXT,
    plc_result_code INTEGER,
    created_at TEXT NOT NULL
);
"""

CREATE_INDEX_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_detection_records_saggar_id ON detection_records(saggar_id);",
    "CREATE INDEX IF NOT EXISTS idx_detection_records_timestamp ON detection_records(timestamp);",
    "CREATE INDEX IF NOT EXISTS idx_detection_records_round_id ON detection_records(round_id);",
]


class RecordRepositoryError(Exception):
    """数据仓储基础异常。"""


class RecordRepository:
    """检测记录持久化，默认 SQLite。"""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self._db_path = Path(db_path or DATABASE_PATH)
        self._lock = threading.RLock()
        self._initialized = False

    def init_db(self) -> None:
        """创建表结构（幂等）。"""
        with self._lock:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            with self._connect() as conn:
                conn.execute(CREATE_TABLE_SQL)
                for sql in CREATE_INDEX_SQL:
                    conn.execute(sql)
                self._ensure_columns(conn)
                conn.commit()
            self._initialized = True
            logger.info("RecordRepository initialized: %s", self._db_path)

    def insert(self, record: DetectionRecordInsert) -> DetectionRecord:
        """
        写入一条检测记录到 detection_records 表。

        Returns:
            与前端/API 兼容的 DetectionRecord（objectId=钵体编码）。
        """
        with self._lock:
            if not self._initialized:
                self.init_db()

            record_id = record.id or uuid.uuid4().hex[:12]
            camera_name = record.cameraName or CAMERA_POSITION_LABELS.get(
                record.cameraPosition,
                record.cameraPosition,
            )
            created_at = _now_iso()
            accuracy = (
                round(record.detectionAccuracy, 2)
                if record.detectionAccuracy is not None
                else None
            )

            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO detection_records (
                        id, industrial_pc_id, saggar_id, camera_position, camera_name,
                        timestamp, result, defect_type, vessel_type, detection_accuracy,
                        image_path, round_id, plc_result_code, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record_id,
                        record.industrialPcId,
                        record.saggarId,
                        record.cameraPosition,
                        camera_name,
                        record.timestamp,
                        record.result,
                        record.defectType,
                        record.vesselType,
                        accuracy,
                        record.imagePath,
                        record.roundId,
                        record.plcResultCode,
                        created_at,
                    ),
                )
                conn.commit()

            logger.info(
                "Inserted detection record id=%s saggar=%s camera=%s result=%s",
                record_id,
                record.saggarId,
                camera_name,
                record.result,
            )
            return _to_detection_record(
                record_id=record_id,
                industrial_pc_id=record.industrialPcId,
                saggar_id=record.saggarId,
                camera_position=record.cameraPosition,
                timestamp=record.timestamp,
                result=record.result,
                defect_type=record.defectType,
                vessel_type=record.vesselType,
                detection_accuracy=accuracy,
                image_path=record.imagePath,
            )

    def list_recent(self, limit: int = 50) -> list[DetectionRecord]:
        """按时间倒序返回最近记录。"""
        with self._lock:
            if not self._initialized:
                self.init_db()
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT id, industrial_pc_id, saggar_id, camera_position, timestamp,
                           result, defect_type, vessel_type, detection_accuracy, image_path
                    FROM detection_records
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            return [_row_to_detection_record(row) for row in rows]

    def list_all(self, limit: int = 500) -> list[DetectionRecord]:
        """历史查询：按时间倒序，默认最多 500 条。"""
        return self.list_recent(limit=limit)

    def get_today_stats(self) -> dict[str, int | float]:
        """今日闸钵总数 / NG 闸钵数 / NG 率（总数=当日最大闸钵序号，与钵体编码一致）。"""
        industrial_pc_id = get_industrial_pc_id()
        moment = app_now()
        today_compact = moment.strftime("%Y%m%d")
        prefix = f"{industrial_pc_id}-{today_compact}-"

        with self._lock:
            if not self._initialized:
                self.init_db()
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT
                        saggar_id,
                        MAX(CASE WHEN result = 'NG' THEN 1 ELSE 0 END) AS has_ng
                    FROM detection_records
                    WHERE saggar_id LIKE ?
                    GROUP BY saggar_id
                    """,
                    (f"{prefix}%",),
                ).fetchall()

        total = self.get_latest_saggar_sequence(industrial_pc_id, date=moment)

        ng_count = 0
        for saggar_id, has_ng in rows:
            try:
                _, date_str, seq = parse_saggar_id(saggar_id)
            except ValueError:
                logger.warning("跳过无法解析的 saggar_id=%s", saggar_id)
                continue
            if date_str != today_compact or seq > total:
                continue
            if int(has_ng or 0):
                ng_count += 1

        ng_rate = round(ng_count / total * 100, 1) if total else 0.0
        return {"total": total, "ngCount": ng_count, "ngRate": ng_rate}

    def get_latest_saggar_sequence(self, industrial_pc_id: str, *, date: datetime | None = None) -> int:
        """返回指定日期最近一次落库的闸钵序号（与首页统计、续号保持一致）。"""
        moment = date or app_now()
        date_compact = moment.strftime("%Y%m%d")
        prefix = f"{industrial_pc_id}-{date_compact}-"
        with self._lock:
            if not self._initialized:
                self.init_db()
            with self._connect() as conn:
                row = conn.execute(
                    """
                    SELECT saggar_id
                    FROM detection_records
                    WHERE saggar_id LIKE ?
                    ORDER BY created_at DESC
                    LIMIT 1
                    """,
                    (f"{prefix}%",),
                ).fetchone()
        if row is None:
            return 0
        try:
            _, parsed_date, seq = parse_saggar_id(row[0])
        except ValueError:
            logger.warning("无法解析最新 saggar_id=%s", row[0])
            return 0
        if parsed_date != date_compact:
            return 0
        return seq

    def get_max_saggar_sequence(self, industrial_pc_id: str, *, date: datetime | None = None) -> int:
        """返回指定日期历史最大闸钵序号（仅用于诊断）。"""
        moment = date or app_now()
        date_compact = moment.strftime("%Y%m%d")
        prefix = f"{industrial_pc_id}-{date_compact}-"
        with self._lock:
            if not self._initialized:
                self.init_db()
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT DISTINCT saggar_id
                    FROM detection_records
                    WHERE saggar_id LIKE ?
                    """,
                    (f"{prefix}%",),
                ).fetchall()

        max_seq = 0
        for (saggar_id,) in rows:
            try:
                _, parsed_date, seq = parse_saggar_id(saggar_id)
            except ValueError:
                continue
            if parsed_date == date_compact:
                max_seq = max(max_seq, seq)
        return max_seq

    def get_latest_round_records(self) -> list[DetectionRecord]:
        """返回当前或最近一轮的全部记录，按相机顺序。"""
        from services.detection import get_device_status

        device = get_device_status()
        if device.detecting and device.lastSaggarId:
            # 检测进行中：只返回当前轮次（可为部分记录），避免混入上一轮
            return self._fetch_round_records(device.lastSaggarId)

        with self._lock:
            if not self._initialized:
                self.init_db()
            with self._connect() as conn:
                latest = conn.execute(
                    """
                    SELECT saggar_id FROM detection_records
                    ORDER BY created_at DESC
                    LIMIT 1
                    """
                ).fetchone()
                if latest is None:
                    return []
                saggar_id = latest[0]
        return self._fetch_round_records(saggar_id)

    def _fetch_round_records(self, saggar_id: str) -> list[DetectionRecord]:
        order = {"上": 0, "左上": 1, "右下": 2, "中": 3, "下": 4}
        with self._lock:
            if not self._initialized:
                self.init_db()
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT id, industrial_pc_id, saggar_id, camera_position, timestamp,
                           result, defect_type, vessel_type, detection_accuracy, image_path
                    FROM detection_records
                    WHERE saggar_id = ?
                    ORDER BY created_at ASC
                    """,
                    (saggar_id,),
                ).fetchall()
        records = [_row_to_detection_record(row) for row in rows]
        records.sort(key=lambda item: order.get(item.cameraPosition, 99))
        return records

    def get_camera_stats_today(self) -> list[dict[str, object]]:
        """按相机统计今日检测次数与 NG 数。"""
        with self._lock:
            if not self._initialized:
                self.init_db()
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT camera_position, camera_name,
                           COUNT(*) AS total,
                           SUM(CASE WHEN result = 'NG' THEN 1 ELSE 0 END) AS ng_count,
                           MAX(created_at) AS last_time
                    FROM detection_records
                    WHERE date(created_at) = date('now', 'localtime')
                    GROUP BY camera_position, camera_name
                    """
                ).fetchall()
            return [
                {
                    "position": row[0],
                    "name": row[1],
                    "todayDetections": int(row[2]),
                    "todayNgCount": int(row[3]),
                    "lastDetectionTime": row[4],
                }
                for row in rows
            ]

    def _ensure_columns(self, conn: sqlite3.Connection) -> None:
        columns = {
            row[1] for row in conn.execute("PRAGMA table_info(detection_records)").fetchall()
        }
        if "vessel_type" not in columns:
            conn.execute("ALTER TABLE detection_records ADD COLUMN vessel_type TEXT")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn


_instance: RecordRepository | None = None
_instance_lock = threading.Lock()


def get_record_repository() -> RecordRepository:
    """返回 RecordRepository 单例。"""
    global _instance
    if _instance is None:
        with _instance_lock:
            if _instance is None:
                _instance = RecordRepository()
    return _instance


def _now_iso() -> str:
    return app_now_iso()


def _row_to_detection_record(row: sqlite3.Row | tuple) -> DetectionRecord:
    return _to_detection_record(
        record_id=row[0],
        industrial_pc_id=row[1],
        saggar_id=row[2],
        camera_position=row[3],
        timestamp=row[4],
        result=row[5],
        defect_type=row[6],
        vessel_type=row[7],
        detection_accuracy=row[8],
        image_path=row[9],
    )


def _to_detection_record(
    *,
    record_id: str,
    industrial_pc_id: str,
    saggar_id: str,
    camera_position: str,
    timestamp: str,
    result: str,
    defect_type: str | None,
    vessel_type: str | None,
    detection_accuracy: float | None,
    image_path: str,
) -> DetectionRecord:
    return DetectionRecord(
        id=record_id,
        industrialPcId=industrial_pc_id,
        objectId=saggar_id,
        cameraPosition=camera_position,  # type: ignore[arg-type]
        timestamp=timestamp,
        result=result,  # type: ignore[arg-type]
        defectType=defect_type,  # type: ignore[arg-type]
        vesselType=vessel_type,  # type: ignore[arg-type]
        detectionAccuracy=detection_accuracy,
        imageUrl=_image_path_to_url(image_path),
    )


def _image_path_to_url(image_path: str) -> str:
    """本地路径转 API 访问路径（支持日期子目录）。"""
    return image_path_to_url(image_path)
