# CameraService 接口说明

工业相机 / 流媒体 SDK 抓图模块，用于 PLC 触发后按顺序从 5 路相机获取图像，再送入算法推理。

- **源码**：`sageye-backend/services/camera.py`
- **Mock 演示**：`sageye-backend/examples/camera_demo.py`
- **配置**：`sageye-backend/config.py` 中 `CAMERA_*`、`USE_MOCK_CAMERA`

---

## 1. 快速开始

```bash
cd /data/server/SagSense/sageye-backend
python examples/camera_demo.py
```

Mock 模式会从 `{项目根}/data/` 读取本地 JPG，复制到 `{项目根}/captures/` 模拟 SDK 抓图结果。

---

## 2. 5 路相机配置

| 相机 ID | 名称 | 位置 | 默认 IP |
|---|---|---|---|
| cam-1 | 顶部相机 | 上 | 192.168.1.101 |
| cam-2 | 进线相机 | 左上 | 192.168.1.102 |
| cam-3 | 出线相机 | 右下 | 192.168.1.103 |
| cam-4 | 内线相机 | 中 | 192.168.1.104 |
| cam-5 | 外线相机 | 下 | 192.168.1.105 |

生产 IP 由 Web **设置 → 系统配置** 维护，后端读取后传入 `capture()`。

---

## 3. 数据类型

### 3.1 CameraConfig

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | str | 相机 ID，如 `cam-1` |
| `name` | str | 显示名称 |
| `ip` | str | 设备 IP 或 RTSP 地址 |
| `position` | str | 逻辑位置：上 / 左上 / 中 / 右下 / 下 |

### 3.2 CaptureResult

| 字段 | 类型 | 说明 |
|---|---|---|
| `success` | bool | 是否抓图成功 |
| `camera_id` | str | 相机 ID |
| `camera_name` | str | 相机名称 |
| `position` | str | 相机位置 |
| `ip` | str | 请求使用的 IP |
| `timestamp` | str | ISO8601，毫秒精度 |
| `image_path` | str \| None | 本地保存路径 |
| `image_bytes` | bytes \| None | 图像二进制（可选） |
| `exposure_us` | int | 实际使用的曝光（μs） |
| `error` | str \| None | 失败原因 |

### 3.3 异常

| 异常 | 说明 |
|---|---|
| `CameraError` | 基础异常 |
| `CameraNotConnectedError` | 未调用 `connect()` |
| `CameraCaptureError` | 抓图失败 |
| `CameraTimeoutError` | 抓图超时 |

---

## 4. CameraService 完整接口

```python
from services.camera import (
    CameraService,
    MockCameraService,
    SdkCameraService,
    get_camera_service,
    CameraConfig,
    CaptureResult,
    DEFAULT_CAMERA_CONFIGS,
    CAMERA_ORDER,
)
```

### 4.1 工厂与实现

| 符号 | 说明 |
|---|---|
| `get_camera_service()` | 单例；`USE_MOCK_CAMERA=true` 返回 Mock |
| `MockCameraService` | 从 `data/` 目录取图 |
| `SdkCameraService` | 流媒体 SDK 占位，待实现 |

---

### 4.2 连接管理

#### `connect() -> None`

初始化 SDK（Mock 仅置连接标志）。

#### `disconnect() -> None`

释放 SDK 资源。

#### `is_connected() -> bool`

是否已连接 / 初始化。

---

### 4.3 抓图

#### `capture(camera_id, ip, *, exposure_us=None, timeout_sec=None, save_dir=None) -> CaptureResult`

**核心方法**：从指定相机抓取一帧。

| 参数 | 类型 | 说明 |
|---|---|---|
| `camera_id` | str | 相机 ID |
| `ip` | str | 相机 IP / 设备地址 |
| `exposure_us` | int \| None | 曝光时间（μs），对应参数 `cameraExposure` |
| `timeout_sec` | float \| None | 超时（秒），默认 `CAMERA_CAPTURE_TIMEOUT_SEC` |
| `save_dir` | Path \| str \| None | 保存目录，默认 `CAMERA_CAPTURE_DIR` |

**返回** `CaptureResult`；`success=False` 时查看 `error` 字段。

#### `capture_by_config(config, *, exposure_us=None, timeout_sec=None, save_dir=None) -> CaptureResult`

按 `CameraConfig` 抓图，内部调用 `capture(config.id, config.ip, ...)`。

#### `capture_round(cameras=None, *, exposure_us=None, timeout_sec=None, save_dir=None) -> list[CaptureResult]`

按 **cam-1 → cam-5** 顺序抓取一整轮（5 张图）。`cameras` 省略时使用 `DEFAULT_CAMERA_CONFIGS`。

---

## 5. 标准用法

### 5.1 单路抓图

```python
from services.camera import get_camera_service

camera = get_camera_service()
camera.connect()

result = camera.capture(
    camera_id="cam-2",
    ip="192.168.1.102",
    exposure_us=1000,
    timeout_sec=2,
)

if result.success:
    print(result.image_path)
    # TODO: InferenceService.predict(image_path=result.image_path)
else:
    print(result.error)

camera.disconnect()
```

### 5.2 一轮 5 路（配合 PLC 检测循环）

```python
from services.camera import get_camera_service
from services.inference import InferenceService

camera = get_camera_service()
inference = InferenceService.get_instance()

camera.connect()
inference.load_models()

results = camera.capture_round(exposure_us=1000, timeout_sec=2)

for capture in results:
    if not capture.success:
        continue
    infer = inference.predict(image_path=capture.image_path)
    # TODO: 写数据库、推送最近监测

camera.disconnect()
```

### 5.3 与 PlcService 串联（规划）

```python
plc.wait_vessel_ready(rising_edge=True)

captures = camera.capture_round(exposure_us=params.cameraExposure)
for cap in captures:
    if cap.success:
        inference.predict(image_path=cap.image_path)

plc.publish_detection_result(result_code)
plc.wait_reset()
```

---

## 6. 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `USE_MOCK_CAMERA` | `true` | `false` 时使用 `SdkCameraService` |
| `CAMERA_CAPTURE_DIR` | `{项目根}/captures` | 抓图保存目录 |
| `CAMERA_CAPTURE_TIMEOUT_SEC` | `2` | 默认抓图超时 |
| `DATA_DIR` | `{项目根}/data` | Mock 图片来源目录 |

---

## 7. SdkCameraService 接入指南（待实现）

在 `SdkCameraService.capture()` 中建议实现：

```python
def capture(self, camera_id, ip, *, exposure_us=None, timeout_sec=None, save_dir=None):
    # 1. sdk.login(ip)
    # 2. sdk.set_exposure(exposure_us)
    # 3. frame = sdk.grab(timeout=timeout_sec)
    # 4. path = save_dir / f"{camera_id}_{timestamp}.jpg"
    # 5. frame.save(path)
    # 6. return CaptureResult(success=True, image_path=str(path), ...)
```

接入完成后：

```bash
export USE_MOCK_CAMERA=false
```

---

## 8. 相关文档

- [readme.md](./readme.md) — 系统总览
- [S7Protocol.md](./S7Protocol.md) — PLC 触发时序
- [PlcService.md](./PlcService.md) — PLC 通信模块
- `sageye-backend/services/inference.py` — 推理模块
