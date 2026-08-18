# PlcService 接口说明

PLC 通信模块封装 Siemens S7 协议 **DB100** 读写，协议细节见 [S7Protocol.md](./S7Protocol.md)。

- **源码**：`sageye-backend/services/plc.py`
- **Mock 演示**：`sageye-backend/examples/plc_demo.py`
- **配置**：`sageye-backend/config.py` 中 `PLC_*`、`USE_MOCK_PLC`

---

## 1. 快速开始

```bash
cd /data/server/SagSense/sageye-backend
python examples/plc_demo.py
```

演示内容：后台线程模拟 PLC 送闸钵 → 视觉侧等待 `DBX0.0` → 写 `DBW2` 并置位 `DBX0.1` → 等待 PLC 复位。

---

## 2. 数据类型

### 2.1 PlcResultCode（DB100.DBW2）

| 枚举 | 值 | 含义 |
|---|---|---|
| `PlcResultCode.NONE` | 0 | 默认，无结果 |
| `PlcResultCode.A_OK` | 1 | A 类合格 |
| `PlcResultCode.A_NG` | 2 | A 类不合格 |
| `PlcResultCode.B_OK` | 3 | B 类合格 |
| `PlcResultCode.B_NG` | 4 | B 类不合格 |

### 2.2 PlcConfig

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `host` | str | `PLC_HOST` | PLC IP |
| `rack` | int | 0 | 机架号 |
| `slot` | int | 1 | 插槽号 |
| `port` | int | 102 | S7 端口 |
| `db_number` | int | 100 | DB 块号 |
| `poll_interval_ms` | int | 50 | 轮询间隔 |

### 2.3 PlcCounters（DB100.DBW4 ~ DBW18）

| 字段 | S7 地址 | 说明 |
|---|---|---|
| `a_lift_total` | DBW4 | A 类提钵总数量 |
| `a_replenish_total` | DBW6 | A 类补钵总数量 |
| `a_lift_cycle` | DBW8 | A 类提钵单周期数量 |
| `a_replenish_cycle` | DBW10 | A 类补钵单周期数量 |
| `b_lift_total` | DBW12 | B 类提钵总数量 |
| `b_replenish_total` | DBW14 | B 类补钵总数量 |
| `b_lift_cycle` | DBW16 | B 类提钵单周期数量 |
| `b_replenish_cycle` | DBW18 | B 类补钵单周期数量 |

### 2.4 PlcSnapshot

| 字段 | 类型 | 对应地址 |
|---|---|---|
| `connected` | bool | 连接状态 |
| `vessel_ready` | bool | DBX0.0 闸钵到位 |
| `result_ready` | bool | DBX0.1 结果就绪 |
| `result_code` | PlcResultCode | DBW2 |
| `counters` | PlcCounters | DBW4~18 |

### 2.5 异常

| 异常 | 说明 |
|---|---|
| `PlcError` | 基础异常 |
| `PlcNotConnectedError` | 未 `connect()` |
| `PlcTimeoutError` | `wait_*` 超时 |
| `PlcCycleError` | 违反 S7 时序（如 DBX0.1=1 时改 DBW2） |

---

## 3. PlcService 完整接口

```python
from services.plc import (
    PlcService,
    MockPlcService,
    S7PlcService,
    get_plc_service,
    PlcConfig,
    PlcCounters,
    PlcResultCode,
    PlcSnapshot,
)
```

### 3.1 工厂与实现类

| 符号 | 说明 |
|---|---|
| `get_plc_service()` | 单例；`USE_MOCK_PLC=true` 返回 `MockPlcService` |
| `MockPlcService` | 内存 Mock，可 `simulate_*` 模拟 PLC |
| `S7PlcService` | 真实 S7 占位，待接 `python-snap7` |

---

### 3.2 连接管理

#### `connect(config: PlcConfig | None = None) -> None`

建立 PLC 连接。`config` 省略时使用环境变量默认值。

#### `disconnect() -> None`

断开连接。

#### `is_connected() -> bool`

是否已连接。

---

### 3.3 读取

#### `read_snapshot() -> PlcSnapshot`

一次性读取 DB100 快照，适合调试或 REST `/api/plc/status`。

#### `read_vessel_ready() -> bool`

读 **DB100.DBX0.0**（闸钵到位）。

#### `read_result_ready() -> bool`

读 **DB100.DBX0.1**（算法结果就绪）。

#### `read_result_code() -> PlcResultCode`

读 **DB100.DBW2**（结果码）。

#### `read_cycle_counters() -> PlcCounters`

读 **DB100.DBW4 ~ DBW18**（提钵/补钵计数）。

---

### 3.4 写入

#### `write_result(code: PlcResultCode | int) -> None`

写 **DB100.DBW2**。

约束：`DBX0.1=0` 时方可写入；`DBX0.1=1` 期间写入会抛 `PlcCycleError`。

#### `set_result_ready(ready: bool) -> None`

写 **DB100.DBX0.1**。

约束：`ready=True` 时 `DBW2` 不能为 0。

#### `publish_detection_result(code: PlcResultCode | int) -> None`

组合操作（检测完成标准回写）：

1. `write_result(code)`
2. `set_result_ready(True)`

---

### 3.5 等待 / 时序

#### `wait_vessel_ready(timeout_sec: float | None = None, *, rising_edge: bool = True) -> bool`

等待闸钵到位，对应 S7Protocol **阶段 2** 入口。

| 参数 | 说明 |
|---|---|
| `timeout_sec` | 超时秒数，`None` 为无限等待 |
| `rising_edge=True` | 等待 DBX0.0 **0→1** 上升沿，且 DBX0.1=0（推荐） |
| `rising_edge=False` | 仅等待 DBX0.0=1 电平 |

超时抛 `PlcTimeoutError`。

#### `wait_reset(timeout_sec: float | None = None) -> None`

等待 PLC 复位，对应 S7Protocol **阶段 4**：检测 DBX0.1 **1→0** 下降沿。

---

### 3.6 MockPlcService 专用（测试 / 联调）

| 方法 | 说明 |
|---|---|
| `simulate_vessel_arrival(counters: PlcCounters \| None = None)` | 模拟 PLC 置位 DBX0.0=1 |
| `simulate_plc_ack() -> PlcResultCode` | 模拟 PLC 读 DBW2 并复位 DBX0.0、DBX0.1 |

---

## 4. 标准检测循环用法

```python
from services.plc import get_plc_service, PlcResultCode, PlcConfig

plc = get_plc_service()
plc.connect(PlcConfig(host="192.168.0.10"))

while True:
    # 阶段 2：等闸钵到位（上升沿）
    plc.wait_vessel_ready(timeout_sec=60, rising_edge=True)

    counters = plc.read_cycle_counters()
    # TODO: 根据 counters 更新首页「提钵/补钵」统计

    # TODO: 5 路相机依次取图 + InferenceService.predict()
    # TODO: 汇总 OK/NG → 映射 PlcResultCode
    result_code = PlcResultCode.A_OK

    # 阶段 2 末：回写 PLC
    plc.publish_detection_result(result_code)

    # 阶段 4：等 PLC 读完并复位
    plc.wait_reset(timeout_sec=30)

plc.disconnect()
```

**时序约束（必须遵守）**

| 阶段 | 视觉侧动作 | 禁止 |
|---|---|---|
| 等待触发 | `wait_vessel_ready(rising_edge=True)` | DBX0.1=1 时不响应新 DBX0.0 |
| 检测中 | 取图 + 推理 | — |
| 回写结果 | `publish_detection_result` | DBX0.1=1 期间不得改 DBW2 |
| 等待复位 | `wait_reset` | DBX0.1 复位前不得开始下一轮 |

---

## 5. 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `USE_MOCK_PLC` | `true` | `false` 时使用 `S7PlcService`（待实现） |
| `PLC_HOST` | `192.168.0.10` | PLC IP |
| `PLC_RACK` | `0` | Rack |
| `PLC_SLOT` | `1` | Slot |
| `PLC_PORT` | `102` | 端口 |
| `PLC_DB_NUMBER` | `100` | DB 块号 |
| `PLC_POLL_INTERVAL_MS` | `50` | 轮询间隔 |

---

## 6. 接入真实 S7（S7PlcService）

1. 安装依赖：`pip install python-snap7`
2. 在 `S7PlcService` 中实现 `_read_db` / `_write_db`（按字节偏移映射 DBX/DBW）
3. 设置 `USE_MOCK_PLC=false`

**DB100 字节偏移参考**

| 信号 | 偏移 | 类型 |
|---|---|---|
| DBX0.0 | byte 0 bit 0 | bool |
| DBX0.1 | byte 0 bit 1 | bool |
| DBW2 | byte 2 | int16 |
| DBW4 | byte 4 | int16 |
| … | +2 | int16 |

---

## 7. 与检测流水线集成（规划）

```text
services/pipeline.py
  ├─ get_plc_service()
  ├─ CameraService.capture()      # 待实现
  ├─ InferenceService.predict()   # 已有
  └─ RecordRepository.insert()    # 待实现
```

检测主循环应只通过 `PlcService` 访问 PLC，不直接操作 snap7。
