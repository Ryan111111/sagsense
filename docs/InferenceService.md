# InferenceService 接口说明

钵体缺陷检测算法推理模块，对单张抓图进行多模型融合判定，输出 OK/NG 及缺陷类型。

- **源码**：`sageye-backend/services/inference.py`
- **Mock 演示**：`sageye-backend/examples/inference_demo.py`
- **完整流水线**：`sageye-backend/examples/record_demo.py`（抓图 → 推理 → 落库）
- **配置**：`sageye-backend/config.py` 中 `MODEL_*`、`USE_MOCK_INFERENCE`

---

## 1. 快速开始

```bash
cd /data/server/SagSense/sageye-backend
python examples/inference_demo.py
```

Mock 模式下不依赖真实 ONNX 权重，按 `DetectionParams` 阈值随机生成分项分数并判定 OK/NG。

---

## 2. 数据类型

### 2.1 DetectionParams（检测参数，与前端参数页一致）

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `crackThreshold` | float | 85 | 裂纹阈值（0~100） |
| `chipThreshold` | float | 75 | 缺角阈值 |
| `surfaceDefectThreshold` | float | 90 | 表面瑕疵阈值 |
| `sizeDeviationThreshold` | float | 0.5 | 尺寸偏差阈值 |
| `sensitivity` | float | 8 | 灵敏度（1~10） |
| `minDefectArea` | float | 2.5 | 最小缺陷面积 |
| `detectionTimeout` | float | 2 | 检测超时（秒） |
| `cameraExposure` | float | 1000 | 相机曝光（μs） |
| `captureInterval` | float | 3 | 抓图间隔（秒） |

定义见 `models/schemas.py`。

### 2.2 InferenceResult（推理输出）

| 字段 | 类型 | 说明 |
|---|---|---|
| `result` | `OK` / `NG` | 综合判定 |
| `defectType` | 裂纹 / 缺角 / 表面瑕疵 / 尺寸偏差 / 无缺陷 | 主缺陷类型 |
| `confidence` | float | 置信度；Mock 为 0~1，对应前端「检测精度」需 ×100 并保留 2 位小数 |
| `modelScores` | dict[str, float] | 子模型分数：`crack` / `chip` / `surface` / `size` |

### 2.3 异常

| 异常 | 说明 |
|---|---|
| `InferenceError` | 推理模块基础异常（真实模型加载/推理失败时抛出，Mock 一般不触发） |

---

## 3. InferenceService 完整接口

```python
from services.inference import (
    InferenceService,
    InferenceError,
    get_inference_service,
    DEFECT_TYPES,
    MODEL_SCORE_KEYS,
)
from models.schemas import DetectionParams, InferenceResult
```

### 3.1 工厂与单例

| 符号 | 说明 |
|---|---|
| `get_inference_service()` | 推荐入口，返回进程内单例 |
| `InferenceService.get_instance()` | 同上，类方法形式 |

---

### 3.2 模型加载

#### `load_models() -> None`

启动时或首次 `predict()` 前调用，幂等。

- `USE_MOCK_INFERENCE=true`：仅标记已加载，不读磁盘
- `USE_MOCK_INFERENCE=false`：按 `MODEL_PATHS` 加载 ONNX 等权重（真实加载逻辑待实现）

应用启动时已在 `app.py` 中调用一次。

---

### 3.3 推理

#### `predict(*, image_path=None, image_bytes=None, params=None) -> InferenceResult`

**核心方法**：对单张图像执行缺陷检测。

| 参数 | 类型 | 说明 |
|---|---|---|
| `image_path` | str \| None | 本地图片路径（抓图后传入 `CaptureResult.image_path`） |
| `image_bytes` | bytes \| None | 图像二进制，与 `image_path` 二选一 |
| `params` | DetectionParams \| None | 检测阈值；省略时使用默认或运行时参数 |

**返回** `InferenceResult`。

**Mock 判定逻辑**（当前实现）：

1. 为 crack / chip / surface / size 生成分项分数
2. 分数超过对应阈值则判 NG，取首个超限项为主缺陷
3. 全部未超限则 OK，`defectType=无缺陷`

**真实模型（待实现）**：预处理 → 四路子模型推理 → 分数融合 → 返回 `InferenceResult`。

---

## 4. 标准用法

### 4.1 单次推理

```python
from services.inference import get_inference_service

inference = get_inference_service()
inference.load_models()

result = inference.predict(image_path="/path/to/capture.jpg)

print(result.result, result.defectType, result.confidence)
```

### 4.2 传入检测参数

```python
from models.schemas import DetectionParams
from services.inference import get_inference_service

inference = get_inference_service()
params = DetectionParams(crackThreshold=85, chipThreshold=75)

result = inference.predict(
    image_path=capture.image_path,
    params=params,
)
```

### 4.3 置信度转前端「检测精度」

```python
def confidence_to_accuracy(confidence: float) -> float:
    value = confidence * 100 if confidence <= 1 else confidence
    return round(value, 2)

accuracy = confidence_to_accuracy(result.confidence)  # 如 96.37
```

落库时写入 `DetectionRecordInsert.detectionAccuracy`。

### 4.4 一轮 5 路（配合 CameraService）

```python
from services.camera import get_camera_service
from services.inference import get_inference_service
from services.detection import get_params

camera = get_camera_service()
inference = get_inference_service()
params = get_params()

camera.connect()
inference.load_models()

for capture in camera.capture_round(exposure_us=int(params.cameraExposure)):
    if not capture.success:
        continue
    infer = inference.predict(
        image_path=capture.image_path,
        params=params,
    )
    # TODO: RecordRepository.insert(...)

camera.disconnect()
```

### 4.5 与 PlcService / RecordRepository 串联（规划）

```python
plc.wait_vessel_ready(rising_edge=True)

captures = camera.capture_round(exposure_us=params.cameraExposure)
for cap in captures:
    if cap.success:
        infer = inference.predict(image_path=cap.image_path, params=params)
        repo.insert(DetectionRecordInsert(..., result=infer.result, ...))

plc.publish_detection_result(result_code)
```

---

## 5. 模型与配置

| 模型 | 环境变量 | 默认路径 |
|---|---|---|
| 裂纹 | `MODEL_CRACK` | `{项目根}/models/crack.onnx` |
| 缺角 | `MODEL_CHIP` | `{项目根}/models/chip.onnx` |
| 表面瑕疵 | `MODEL_SURFACE` | `{项目根}/models/surface.onnx` |
| 尺寸偏差 | `MODEL_SIZE` | `{项目根}/models/size.onnx` |

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `USE_MOCK_INFERENCE` | `true` | `false` 时尝试加载真实模型 |
| `MODELS_DIR` | `{项目根}/models` | 模型目录 |

---

## 6. 可选扩展：独立推理微服务

若推理拆分为 HTTP/gRPC 服务，建议保持与 `InferenceResult` 相同的 JSON 结构：

```http
POST /infer
Content-Type: application/json

{
  "imageBase64": "...",
  "params": { "crackThreshold": 85, "chipThreshold": 75, ... }
}
```

```json
{
  "result": "NG",
  "defectType": "裂纹",
  "confidence": 0.9637,
  "modelScores": { "crack": 92.1, "chip": 12.3, "surface": 8.0, "size": 0.1 }
}
```

进程内 `InferenceService` 可替换为 HTTP 客户端，对外 `predict()` 签名不变。

---

## 7. 相关文件

- `sageye-backend/services/inference.py` — 推理服务实现
- `sageye-backend/models/schemas.py` — `DetectionParams` / `InferenceResult`
- `sageye-backend/examples/inference_demo.py` — Mock 推理演示
- `sageye-backend/examples/record_demo.py` — 抓图 + 推理 + 落库
- `CameraService.md` — 上游抓图模块
- `PlcService.md` — 触发与结果回写
