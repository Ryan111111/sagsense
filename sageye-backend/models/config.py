"""Pipeline runtime configuration — edit values here or import this module."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
HIK_SDK_DIR = ROOT_DIR / "HaiKangSdk_Linux"

# YOLO / TensorRT — 默认: /data/server/push/sagsense/models/model.engine
MODEL_PATH = Path(os.environ.get("PIPELINE_MODEL_PATH", str(ROOT_DIR / "models" / "model.engine")))
GPU_DEVICE_ID = 0
CONF_THRESH = 0.4
IOU_THRESH = 0.5

# Output
OUTPUT_DIR = BACKEND_DIR / "data" / "pipeline_results"
SAVE_RESULTS = False

# 钵体实物尺寸（用于由 classA/classB 检测框估算 cm/px）
# 侧视相机看到的是钵体侧面矩形：宽 33cm x 高 16cm
VESSEL_LENGTH_CM = 33.0
VESSEL_HEIGHT_CM = 16.0
# 俯视相机（正上方俯拍）看到的是钵体顶面正方形，与侧视矩形不同。
# 某路相机是否俯视不在代码里写死，由 camera_pixel_scale.json 中
# 该 IP 条目的 "top_view": true 字段手动配置。
# 仅在该 IP 未配置比例尺、需按检测框动态估算 cm/px 时使用本尺寸。
# 注意口径：检测框包住的是钵体外沿轮廓（33x33cm）；
# 人工点选标定（calibrate_pixel_scale.py）用的是顶面内边缘（32x32cm），两者不要混用。
TOP_VIEW_VESSEL_SIDE_CM = 33.0
# 未检测到钵体框时的兜底比例尺（cm/px）；0 表示无兜底、跳过物理判定
FALLBACK_CM_PER_PX = 0.0

# 缺陷不合格阈值（真实物理单位）
# gap: 检测框最短边 > 0.5 cm
# crack: 检测框对角线 > 1.0 cm
# wear: 检测框面积 > 8.0 cm²
GAP_MIN_SIDE_CM = 0.5
CRACK_DIAGONAL_CM = 1.0
WEAR_AREA_CM2 = 8.0

# Camera / capture
FLAG = 1
TIMEOUT_MS = 5000
OPEN_DELAY_S = 0.005
EXPOSURE_CONFIG_PATH = HIK_SDK_DIR / "camera_exposure.json"
# 每路相机的像素→厘米标定表（按 IP 查表），未配置的 IP 回退到按钵体检测框动态估算
PIXEL_SCALE_CONFIG_PATH = HIK_SDK_DIR / "camera_pixel_scale.json"

# Logging
VERBOSE = False


@dataclass
class PipelineConfig:
    model_path: Path = MODEL_PATH
    output_dir: Path = OUTPUT_DIR
    save_results: bool = SAVE_RESULTS
    gpu_device_id: int = GPU_DEVICE_ID
    conf_thresh: float = CONF_THRESH
    iou_thresh: float = IOU_THRESH
    vessel_length_cm: float = VESSEL_LENGTH_CM
    vessel_height_cm: float = VESSEL_HEIGHT_CM
    top_view_vessel_side_cm: float = TOP_VIEW_VESSEL_SIDE_CM
    fallback_cm_per_px: float = FALLBACK_CM_PER_PX
    gap_min_side_cm: float = GAP_MIN_SIDE_CM
    crack_diagonal_cm: float = CRACK_DIAGONAL_CM
    wear_area_cm2: float = WEAR_AREA_CM2
    flag: int = FLAG
    timeout_ms: int = TIMEOUT_MS
    open_delay_s: float = OPEN_DELAY_S
    exposure_config_path: Path = EXPOSURE_CONFIG_PATH
    pixel_scale_config_path: Path = PIXEL_SCALE_CONFIG_PATH
    verbose: bool = VERBOSE


def load_config() -> PipelineConfig:
    """Return the current pipeline configuration."""
    return PipelineConfig()
