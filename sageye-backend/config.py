from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
MODELS_DIR = Path(os.environ.get("MODELS_DIR", ROOT_DIR / "models"))
DATA_DIR = Path(os.environ.get("DATA_DIR", ROOT_DIR / "data"))

HOST = os.environ.get("API_HOST", "0.0.0.0")
PORT = int(os.environ.get("API_PORT", "2731"))

# 业务时间与日志时区（与前端系统页右上角本地时间一致，默认中国标准时间）
APP_TIMEZONE = os.environ.get("APP_TIMEZONE", "Asia/Shanghai")

# YOLO TensorRT 模型（真实推理，对应 run_demo.py / InspectionPipeline）
PIPELINE_MODEL_PATH = Path(
    os.environ.get("PIPELINE_MODEL_PATH", str(ROOT_DIR / "models" / "model.engine"))
)

# 算法推理：false 时使用 models/pipeline.py 的真实 YOLO TRT + 海康抓图流水线
USE_MOCK_INFERENCE = os.environ.get("USE_MOCK_INFERENCE", "true").lower() == "true"

# PLC / S7（见 PLC通信协议.md v3.2）
# PLC_MODE: s7=真实 Smart200 | shared=跨进程文件 Mock | mock=进程内 Mock
PLC_MODE = os.environ.get("PLC_MODE", "s7").lower()
USE_MOCK_PLC = os.environ.get("USE_MOCK_PLC", "false").lower() == "true"
PLC_HOST = os.environ.get("PLC_HOST", "192.168.2.1")
PLC_RACK = int(os.environ.get("PLC_RACK", "0"))
PLC_SLOT = int(os.environ.get("PLC_SLOT", "1"))
PLC_PORT = int(os.environ.get("PLC_PORT", "102"))
PLC_DB_NUMBER = int(os.environ.get("PLC_DB_NUMBER", "2"))
# Smart200: 1=PG(常失败) 2=OP 3=Basic（推荐）
PLC_CONNECTION_TYPE = int(os.environ.get("PLC_CONNECTION_TYPE", "3"))
PLC_POLL_INTERVAL_MS = int(os.environ.get("PLC_POLL_INTERVAL_MS", "50"))
PLC_RESULT_ECHO_TIMEOUT_SEC = float(os.environ.get("PLC_RESULT_ECHO_TIMEOUT_SEC", "5"))
PLC_RESULT_CLEAR_DELAY_SEC = float(os.environ.get("PLC_RESULT_CLEAR_DELAY_SEC", "0.5"))
PLC_HEARTBEAT_INTERVAL_SEC = float(os.environ.get("PLC_HEARTBEAT_INTERVAL_SEC", "0.5"))
PLC_HEARTBEAT_TIMEOUT_SEC = float(os.environ.get("PLC_HEARTBEAT_TIMEOUT_SEC", "3.0"))
# 是否启用心跳镜像/超时检测（关闭后仍会持续轮询并打印关键地址）
PLC_HEARTBEAT_ENABLED = os.environ.get("PLC_HEARTBEAT_ENABLED", "false").lower() == "true"
# 周期性打印 PLC 关键地址到 sageye-plc.log（秒，0=关闭）
PLC_STATUS_LOG_INTERVAL_SEC = float(os.environ.get("PLC_STATUS_LOG_INTERVAL_SEC", "1.0"))
# 测试模式：仅使用 DB2.DBX5.6 作为闸钵到位信号，跳过结果回写/握手
PLC_TEST_MODE = os.environ.get("PLC_TEST_MODE", "false").lower() == "true"
PLC_TEST_VESSEL_BYTE = int(os.environ.get("PLC_TEST_VESSEL_BYTE", "5"))
PLC_TEST_VESSEL_BIT = int(os.environ.get("PLC_TEST_VESSEL_BIT", "6"))
PLC_SHARED_DB_PATH = Path(
    os.environ.get("PLC_SHARED_DB_PATH", str(ROOT_DIR / "data" / "plc_db100.bin"))
)

# 检测主循环
INDUSTRIAL_PC_ID = os.environ.get("INDUSTRIAL_PC_ID", "15#-1-1")
# 默认 false：检测 worker 由 mock_plc_simulator.py 或 POST /api/detection/start 手动启动
DETECTION_WORKER_ENABLED = os.environ.get("DETECTION_WORKER_ENABLED", "false").lower() == "true"
HANDSHAKE_TIMEOUT_SEC = float(os.environ.get("HANDSHAKE_TIMEOUT_SEC", "30"))
WORKER_POLL_TIMEOUT_SEC = float(os.environ.get("WORKER_POLL_TIMEOUT_SEC", "1.0"))

# 工业相机 / 流媒体 SDK（见 CameraService.md）
USE_MOCK_CAMERA = os.environ.get("USE_MOCK_CAMERA", "true").lower() == "true"
USE_PSEUDO_STREAM = os.environ.get("USE_PSEUDO_STREAM", "true").lower() == "true"
CAMERA_CAPTURE_DIR = Path(os.environ.get("CAMERA_CAPTURE_DIR", ROOT_DIR / "captures"))
CAMERA_CAPTURE_TIMEOUT_SEC = float(os.environ.get("CAMERA_CAPTURE_TIMEOUT_SEC", "2"))
# Mock 模式下每路抓图、每张图推理的模拟耗时（秒）
MOCK_CAPTURE_DELAY_SEC = float(os.environ.get("MOCK_CAPTURE_DELAY_SEC", "1.0"))
MOCK_INFERENCE_DELAY_SEC = float(os.environ.get("MOCK_INFERENCE_DELAY_SEC", "1.0"))
# Mock 推理 NG 概率（约 5% 不合格）
MOCK_NG_RATE = float(os.environ.get("MOCK_NG_RATE", "0.05"))

DEFAULT_CAMERA_CONFIGS: list[dict[str, str]] = [
    {"id": "cam-1", "name": "顶部相机", "ip": "192.168.2.101", "position": "上"},
    {"id": "cam-2", "name": "进线相机", "ip": "192.168.2.102", "position": "左上"},
    {"id": "cam-3", "name": "出线相机", "ip": "", "position": "右下"},
    {"id": "cam-4", "name": "内线相机", "ip": "192.168.2.104", "position": "中"},
    {"id": "cam-5", "name": "外线相机", "ip": "192.168.2.105", "position": "下"},
]

# 数据库（见 RecordRepository.md）
DATABASE_PATH = Path(
    os.environ.get("DATABASE_PATH", str(ROOT_DIR / "data" / "sagsense.db"))
)

# PLC 交互专用日志（见 utils/plc_logging.py）
PLC_LOG_PATH = Path(
    os.environ.get("PLC_LOG_PATH", str(ROOT_DIR / "logs" / "sageye-plc.log"))
)
