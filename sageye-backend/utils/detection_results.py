"""PLC 测试模式下对外统一展示 OK，真实模式保留模型结果。"""

from __future__ import annotations

from config import PLC_TEST_MODE
from models.schemas import InferenceResult


def normalize_inference_result(infer: InferenceResult) -> InferenceResult:
    """测试模式：首页与记录均显示 OK / 无缺陷。"""
    if not PLC_TEST_MODE:
        return infer
    return infer.model_copy(update={"result": "OK", "defectType": "无缺陷"})
