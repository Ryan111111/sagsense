# SagSense 闸钵视觉检测系统

SagSense 是一套面向工况机产线的闸钵视觉检测系统。系统通过 **S7 协议** 与 PLC 联动，在闸钵到位后依次调用 **流媒体 SDK** 从 5 路工业相机取图，将图像送入 **算法推理服务** 进行缺陷判定，并将检测记录 **写入数据库**，同时通过 Web 界面展示实时状态、最近监测与历史记录。

> PLC 通信细节见 [S7Protocol.md](./S7Protocol.md)。

---

## 1. 业务流程

```mermaid
sequenceDiagram
    participant PLC as PLC (S7)
    participant Svc as 检测服务 (sageye-backend)
    participant Cam as 流媒体 SDK / 5路相机
    participant AI as 算法推理
    participant DB as 数据库
    participant Web as Web 前端

    PLC->>Svc: DBX0.0=1 闸钵到位
    Svc->>Svc: 生成钵体编码，开始本轮检测
    loop 5 路相机依次取图
        Svc->>Cam: 按相机 IP 抓图
        Cam-->>Svc: 图像帧/文件
        Svc->>AI: 推理请求 (图像 + 阈值参数)
        AI-->>Svc: OK/NG、缺陷类型、检测精度
        Svc->>DB: 写入单路检测记录
        Svc->>Web: 推送最近监测 (轮询/API)
    end
    Svc->>Svc: 汇总本轮 NG 结果
    Svc->>PLC: 写 DBW2 结果码，DBX0.1=1
    PLC->>Svc: 读 DBW2，复位 DBX0.0 / DBX0.1
    Svc->>Svc: 等待下一轮 DBX0.0 上升沿
```

**单轮检测规则**

| 项目 | 说明 |
|---|---|
| 触发条件 | PLC 置位 `DB100.DBX0.0=1`（闸钵到位），且上一轮 `DB100.DBX0.1=0` |
| 取图顺序 | 顶部 → 进线 → 出线 → 内线 → 外线（5 路，每路 1 次） |
| 钵体编码 | `{工况机编号}-{日期YYYYMMDD}-{序号001}`，例：`15#-1-1-20260703-001` |
| 本轮记录数 | 5 条检测记录 + 1 条轮次完成事件 |
| 回写 PLC | 汇总结果写入 `DB100.DBW2`，置位 `DB100.DBX0.1=1` |

---

## 2. 系统架构

```text
┌─────────────────────────────────────────────────────────────┐
│  Web 前端 (sageye-front)          http://host:2730          │
│  React + Vite，Flask 静态托管 + /api 反向代理                │
└───────────────────────────┬─────────────────────────────────┘
                            │ HTTP REST (/api/*)
┌───────────────────────────▼─────────────────────────────────┐
│  业务服务 (sageye-backend)        http://host:2731          │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐       │
│  │ PLC 模块 │ │ 取图模块 │ │ 推理模块 │ │ 数据模块 │       │
│  │ (S7)     │ │ (SDK)    │ │ Inference│ │ (DB)     │       │
│  └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘       │
└───────┼────────────┼────────────┼────────────┼──────────────┘
        │            │            │            │
   西门子 PLC    5×工业相机     本地/远程模型    MySQL/PG 等待定
   S7 :102       RTSP/SDK       ONNX 等         见 §4.4
```

| 组件 | 目录 | 默认端口 | 状态 |
|---|---|---|---|
| Web 前端 | `sageye-front/` | 2730 | 已实现 |
| 业务 API | `sageye-backend/` | 2731 | 已实现（部分 Mock） |
| PLC 通信 | 待建 `services/plc/` | — | **待实现** |
| 相机取图 | `services/camera.py` | — | Mock 已实现，SDK 待接入 |
| 算法推理 | `services/inference.py` | 进程内 | Mock，可扩展 HTTP/gRPC |
| 数据库 | 待建 `services/database/` | — | **待实现** |

---

## 3. 外部接口

系统与产线设备、基础设施之间的接口。

### 3.1 PLC 通信（S7 协议）

| 项目 | 说明 |
|---|---|
| 协议 | Siemens S7 |
| 文档 | [S7Protocol.md](./S7Protocol.md) |
| PLC 型号 | S7-1200 / S7-1500（待定） |
| 连接参数 | IP 待定，Rack=0，Slot=1，Port=102 |
| 数据区 | DB100（编号待定） |

**关键信号**

| S7 地址 | 方向 | 含义 |
|---|---|---|
| `DB100.DBX0.0` | PLC → 视觉 | 闸钵到位（1=到位） |
| `DB100.DBX0.1` | 视觉 → PLC | 结果就绪（1=算法完成） |
| `DB100.DBW2` | 视觉 → PLC | NG 结果码（见下表） |
| `DB100.DBW4` ~ `DB100.DBW18` | PLC → 视觉 | A/B 类提钵、补钵总/周期数量 |

**DBW2 结果码（写回 PLC）**

| 值 | 含义 |
|---|---|
| 0 | 默认，无结果 |
| 1 | A 类合格 |
| 2 | A 类不合格 |
| 3 | B 类合格 |
| 4 | B 类不合格 |

**视觉侧需实现的 PLC 服务接口（建议）**

完整接口定义、Mock 实现与用法见 **[PlcService.md](./PlcService.md)**，源码：`sageye-backend/services/plc.py`。

```python
class PlcService:
    def connect(config: PlcConfig | None = None) -> None: ...
    def disconnect() -> None: ...
    def is_connected() -> bool: ...
    def read_snapshot() -> PlcSnapshot: ...
    def read_vessel_ready() -> bool: ...           # DBX0.0
    def read_result_ready() -> bool: ...          # DBX0.1
    def read_result_code() -> PlcResultCode: ...   # DBW2
    def read_cycle_counters() -> PlcCounters: ... # DBW4~18
    def write_result(code: PlcResultCode | int) -> None: ...
    def set_result_ready(ready: bool) -> None: ... # DBX0.1
    def publish_detection_result(code) -> None: ... # write_result + set_result_ready(True)
    def wait_vessel_ready(timeout_sec, rising_edge=True) -> bool: ...
    def wait_reset(timeout_sec) -> None: ...
```

---

### 3.2 工业相机 / 流媒体 SDK

5 路相机与前端配置一致，IP 在 **设置 → 系统配置** 中维护：

| 相机 ID | 名称 | 配置字段 |
|---|---|---|
| cam-1 | 顶部相机 | `cameras[0].ip` |
| cam-2 | 进线相机 | `cameras[1].ip` |
| cam-3 | 出线相机 | `cameras[2].ip` |
| cam-4 | 内线相机 | `cameras[3].ip` |
| cam-5 | 外线相机 | `cameras[4].ip` |

**取图服务接口**

完整定义、Mock 实现与用法见 **[CameraService.md](./CameraService.md)**，源码：`sageye-backend/services/camera.py`。

```python
class CameraService:
    def connect() -> None: ...
    def disconnect() -> None: ...
    def is_connected() -> bool: ...
    def capture(camera_id, ip, *, exposure_us=None, timeout_sec=None, save_dir=None) -> CaptureResult: ...
    def capture_by_config(config, ...) -> CaptureResult: ...
    def capture_round(cameras=None, ...) -> list[CaptureResult]: ...
```

| 项目 | 说明 |
|---|---|
| 调用时机 | 收到 PLC 闸钵到位信号后，按 5 路顺序依次调用 |
| 超时 | 参考参数 `detectionTimeout`（秒） |
| 曝光 | 参考参数 `cameraExposure`（μs） |
| 当前状态 | 前端使用 `/data` 目录静态图片 Mock；生产需替换为 SDK |

---

### 3.3 算法模型推理服务

当前为进程内 `InferenceService`（`sageye-backend/services/inference.py`），可通过环境变量切换 Mock / 真实模型。

**内部调用接口（已实现）**

```python
InferenceService.get_instance().predict(
    image_path: str | None = None,
    image_bytes: bytes | None = None,
    params: DetectionParams | None = None,
) -> InferenceResult
```

**InferenceResult 字段**

| 字段 | 类型 | 说明 |
|---|---|---|
| `result` | `OK` / `NG` | 判定结果 |
| `defectType` | 裂纹 / 缺角 / 表面瑕疵 / 尺寸偏差 / 无缺陷 | 缺陷类型 |
| `confidence` | float | 置信度（对应前端「检测精度」，保留 2 位小数） |
| `modelScores` | dict | 各子模型分数 |

**模型权重路径（环境变量可覆盖）**

| 模型 | 默认路径 |
|---|---|
| 裂纹 | `models/crack.onnx` |
| 缺角 | `models/chip.onnx` |
| 表面瑕疵 | `models/surface.onnx` |
| 尺寸偏差 | `models/size.onnx` |

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `USE_MOCK_INFERENCE` | `true` | `false` 时加载真实模型 |
| `MODELS_DIR` | `{项目根}/models` | 模型目录 |
| `MODEL_CRACK` 等 | 见 `config.py` | 单模型路径覆盖 |

**若推理拆分为独立微服务（可选扩展）**

```http
POST /infer
Content-Type: application/json

{
  "imageBase64": "...",
  "params": { "crackThreshold": 85, ... }
}
```

```json
{
  "result": "NG",
  "defectType": "裂纹",
  "confidence": 96.37,
  "modelScores": { "crack": 92.1, "chip": 12.3, ... }
}
```

---

### 3.4 数据库

当前历史记录在前端 `localStorage` Mock，生产环境需由后端持久化。

**建议表：`detection_records`**

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | 记录 UUID |
| `industrial_pc_id` | string | 工况机编号，如 `15#-1-1` |
| `saggar_id` | string | 钵体编码（闸钵编号） |
| `camera_position` | string | 上 / 左上 / 中 / 右下 / 下 |
| `camera_name` | string | 顶部相机 / 进线相机 / … |
| `timestamp` | datetime(3) | 检测时间，毫秒精度 |
| `result` | string | OK / NG |
| `defect_type` | string | 缺陷类型 |
| `detection_accuracy` | decimal(5,2) | 检测精度 |
| `image_path` | string | 图片存储路径 |
| `round_id` | string | 本轮检测批次 ID（5 路共用） |
| `plc_result_code` | int | 写回 DBW2 的值 |
| `created_at` | datetime | 入库时间 |

**数据服务接口（建议，待实现）**

```python
class RecordRepository:
    def insert(record: DetectionRecord) -> None: ...
    def query(filters: HistoryFilters, limit: int, offset: int) -> list[DetectionRecord]: ...
    def aggregate(filters: HistoryFilters) -> RecordStats: ...
```

| 环境变量 | 说明 |
|---|---|
| `DATABASE_URL` | 连接串，如 `postgresql://user:pass@host:5432/sagsense` |

---

## 4. 内部接口

系统各模块之间、前后端之间的接口。

### 4.1 前端 → 后端 REST API

前端通过 `http://{host}:2730/api/*` 访问（Flask 代理至 `2731`）。

| 方法 | 路径 | 说明 | 状态 |
|---|---|---|---|
| GET | `/api/health` | 健康检查 | 已实现 |
| GET | `/api/overview` | 首页总览统计 | Mock |
| GET | `/api/detection/status` | 设备运行状态 | 已实现 |
| POST | `/api/detection/start` | 启动检测 | 已实现 |
| POST | `/api/detection/stop` | 停止检测 | 已实现 |
| POST | `/api/detection/realtime` | 单路实时检测 | 已实现 |
| GET | `/api/detection/history?limit=20` | 历史记录 | Mock |
| GET | `/api/params` | 获取算法阈值 | 已实现 |
| PUT | `/api/params` | 更新算法阈值 | 已实现 |
| GET | `/api/images` | 图片列表（调试） | 已实现 |
| GET | `/api/images/{filename}` | 图片文件 | 已实现 |

**待补充 API（对接 PLC / DB 后）**

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/monitor/recent?limit=50` | 最近监测列表 |
| GET | `/api/system/config` | 工况机编号、相机 IP |
| PUT | `/api/system/config` | 保存系统配置 |
| GET | `/api/plc/status` | PLC 连接与 DB 块快照 |
| GET | `/api/records/search` | 记录页筛选 + 统计 |

---

### 4.2 主要 API 数据结构

**DetectionParams（算法阈值）**

```json
{
  "crackThreshold": 85,
  "chipThreshold": 75,
  "surfaceDefectThreshold": 90,
  "sizeDeviationThreshold": 0.5,
  "sensitivity": 8,
  "minDefectArea": 2.5,
  "detectionTimeout": 2,
  "cameraExposure": 1000,
  "captureInterval": 3
}
```

**DetectionRecord（单路检测记录）**

```json
{
  "id": "a1b2c3d4e",
  "industrialPcId": "15#-1-1",
  "objectId": "15#-1-1-20260703-001",
  "cameraPosition": "左上",
  "timestamp": "2026-07-03T14:18:03.274+08:00",
  "result": "NG",
  "defectType": "裂纹",
  "detectionAccuracy": 96.37,
  "imageUrl": "/api/images/xxx.jpg"
}
```

**DeviceStatus**

```json
{
  "running": true,
  "detecting": false,
  "lastDetectionTime": "14:18:03",
  "avgTimeDeviation": 0.12,
  "updateTime": "14:18:05"
}
```

**POST /api/detection/realtime 请求**

```json
{
  "cameraPosition": "上",
  "industrialPcId": "15#-1-1",
  "objectId": "15#-1-1-20260703-001"
}
```

---

### 4.3 后端模块编排（检测主循环，待实现）

建议在 `sageye-backend/services/` 新增 `pipeline.py`，串联：

```text
1. PlcService.wait_vessel_ready()          # 等 DBX0.0 上升沿
2. saggar_id = buildSaggarId(...)        # 生成本轮钵体编码
3. for camera in [顶部, 进线, 出线, 内线, 外线]:
       img  = CameraService.capture(...)
       result = InferenceService.predict(img, params)
       RecordRepository.insert(...)
       notify_recent_monitor(...)
4. plc_code = map_to_plc_code(results)     # 汇总 → DBW2
5. PlcService.write_result(plc_code)
6. PlcService.set_result_ready(True)       # DBX0.1=1
7. PlcService.wait_reset()                 # 等 PLC 复位
```

**NG 汇总 → DBW2 映射（需与工艺确认）**

| 业务场景 | 建议 DBW2 |
|---|---|
| 全部 OK | 1（A 类合格）或 3（B 类合格） |
| 任一路 NG | 2（A 类不合格）或 4（B 类不合格） |

---

### 4.4 前端本地配置（当前）

以下配置暂存浏览器 `localStorage`，后续应迁移至后端 + 数据库：

| Key | 内容 |
|---|---|
| `saggar_system_config` | 工况机编号、5 路相机 IP、检测开关 |
| `saggar_detection_params` | 算法阈值 |
| `saggar_detection_history` | 历史记录 Mock |

---

## 5. 部署与启动

```bash
cd /data/server/SagSense
bash start.sh
```

| 服务 | 地址 |
|---|---|
| Web 界面 | http://127.0.0.1:2730 |
| 后端 API | http://127.0.0.1:2731/api/health |

**常用环境变量**

| 变量 | 默认值 | 说明 |
|---|---|---|
| `PORT` | 2730 | 前端端口 |
| `API_PORT` | 2731 | 后端端口 |
| `API_BASE` | `http://127.0.0.1:2731` | 前端代理目标 |
| `DATA_DIR` | `{项目根}/data` | 调试图片目录 |
| `USE_MOCK_INFERENCE` | `true` | 是否 Mock 推理 |

---

## 6. 接口实现清单

| 接口 | 类型 | 优先级 | 状态 |
|---|---|---|---|
| S7 PLC 读写 | 外部 | P0 | 待实现 |
| 流媒体 SDK 取图 | 外部 | P0 | Mock 已实现 |
| 算法推理 `predict()` | 内部 | P0 | Mock 已实现 |
| 检测记录入库 | 外部/内部 | P0 | 待实现 |
| REST API 总览/历史 | 内部 | P1 | Mock |
| 最近监测 API | 内部 | P1 | 前端 Mock |
| 系统配置 API | 内部 | P1 | 前端 localStorage |
| 推理独立 HTTP 服务 | 内部 | P2 | 可选 |

---

## 7. 相关文档

- [S7Protocol.md](./S7Protocol.md) — PLC DB 块定义、复位逻辑、时序图
- [PlcService.md](./PlcService.md) — PLC 通信模块
- [CameraService.md](./CameraService.md) — 工业相机抓图模块
- `sageye-backend/api/routes.py` — 当前 REST 路由实现
- `sageye-backend/services/inference.py` — 推理服务封装
- `sageye-backend/config.py` — 模型路径与环境变量
