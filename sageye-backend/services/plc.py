from __future__ import annotations

import logging
import struct
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
from typing import Any, Callable, Optional

from config import (
    PLC_CONNECTION_TYPE,
    PLC_DB_NUMBER,
    PLC_HEARTBEAT_INTERVAL_SEC,
    PLC_HEARTBEAT_TIMEOUT_SEC,
    PLC_HEARTBEAT_ENABLED,
    PLC_HOST,
    PLC_MODE,
    PLC_POLL_INTERVAL_MS,
    PLC_PORT,
    PLC_RACK,
    PLC_RESULT_CLEAR_DELAY_SEC,
    PLC_RESULT_ECHO_TIMEOUT_SEC,
    PLC_SHARED_DB_PATH,
    PLC_SLOT,
    PLC_STATUS_LOG_INTERVAL_SEC,
    PLC_TEST_MODE,
    PLC_TEST_VESSEL_BIT,
    PLC_TEST_VESSEL_BYTE,
    USE_MOCK_PLC,
)

logger = logging.getLogger(__name__)

# ---- 旧版 DB100 Mock 偏移（shared/mock 模式仍使用）----
DB_OFFSET_VESSEL_READY = 0  # DBX0.0
DB_OFFSET_RESULT_READY = 1  # DBX0.1
DB_OFFSET_RESULT_ACK = 2  # DBX0.2
DB_OFFSET_RESULT_CODE = 2  # DBW2
DB_OFFSET_COUNTERS = 4  # DBW4 ~ DBW18
DB_READ_SIZE = 20

# ---- 新版 DB2 协议偏移（PLC通信协议.md v3.2）----
DB2_OFFSET_FLAGS = 353  # DBX353.1 ~ .5
DB2_OFFSET_RESULT = 478  # DBDW478 视觉→PLC
DB2_OFFSET_RESULT_ECHO = 482  # DBDW482 PLC→视觉
DB2_OFFSET_A_OK = 486
DB2_OFFSET_A_NG = 490
DB2_OFFSET_B_OK = 494
DB2_OFFSET_B_NG = 498
DB2_OFFSET_NEED_REJECT = 502
DB2_OFFSET_REJECTED = 506
DB2_OFFSET_REPLENISH_A = 510
DB2_OFFSET_REPLENISH_B = 514
DB2_OFFSET_HEARTBEAT = 518
DB2_OFFSET_HEARTBEAT_ECHO = 522
DB2_BIT_VESSEL_READY = 1
DB2_BIT_SYSTEM_READY = 2
DB2_BIT_REJECT_DONE = 3
DB2_BIT_REPLENISH_A_DONE = 4
DB2_BIT_REPLENISH_B_DONE = 5


class PlcResultCode(IntEnum):
    """视觉检测分类结果码（DB2.DBDW478 / 旧 DB100.DBW2）。"""

    NONE = 0
    A_OK = 1
    A_NG = 2
    B_OK = 3
    B_NG = 4


@dataclass(frozen=True)
class PlcConfig:
    host: str = PLC_HOST
    rack: int = PLC_RACK
    slot: int = PLC_SLOT
    port: int = PLC_PORT
    db_number: int = PLC_DB_NUMBER
    poll_interval_ms: int = PLC_POLL_INTERVAL_MS
    connection_type: int = PLC_CONNECTION_TYPE
    result_echo_timeout_sec: float = PLC_RESULT_ECHO_TIMEOUT_SEC
    result_clear_delay_sec: float = PLC_RESULT_CLEAR_DELAY_SEC
    heartbeat_interval_sec: float = PLC_HEARTBEAT_INTERVAL_SEC
    heartbeat_timeout_sec: float = PLC_HEARTBEAT_TIMEOUT_SEC
    heartbeat_enabled: bool = PLC_HEARTBEAT_ENABLED
    status_log_interval_sec: float = PLC_STATUS_LOG_INTERVAL_SEC
    test_mode: bool = PLC_TEST_MODE
    test_vessel_byte: int = PLC_TEST_VESSEL_BYTE
    test_vessel_bit: int = PLC_TEST_VESSEL_BIT


@dataclass(frozen=True)
class PlcCounters:
    """计数寄存器（新协议 DB2.DBDW486~514；旧协议映射到同名字段）。"""

    a_ok: int = 0
    a_ng: int = 0
    b_ok: int = 0
    b_ng: int = 0
    need_reject: int = 0
    rejected: int = 0
    replenish_a: int = 0
    replenish_b: int = 0
    # 兼容旧字段名（detection_worker / mock）
    a_lift_total: int = 0
    a_replenish_total: int = 0
    a_lift_cycle: int = 0
    a_replenish_cycle: int = 0
    b_lift_total: int = 0
    b_replenish_total: int = 0
    b_lift_cycle: int = 0
    b_replenish_cycle: int = 0


@dataclass(frozen=True)
class PlcSnapshot:
    """PLC 快照（s7=DB2；mock/shared=DB100 兼容字段）。"""

    connected: bool
    vessel_ready: bool  # DBX353.1 / DBX0.0
    system_ready: bool  # DBX353.2（旧协议恒 True）
    result_ready: bool  # 旧协议 DBX0.1；新协议: result!=0
    result_ack: bool  # 旧协议 DBX0.2；新协议不使用
    result_code: PlcResultCode  # DBDW478 / DBW2
    result_echo: int  # DBDW482（旧协议=result_code）
    counters: PlcCounters
    heartbeat: int = 0
    reject_done: bool = False
    replenish_a_done: bool = False
    replenish_b_done: bool = False
    heartbeat_alarm: bool = False
    comm_alarm: bool = False
    heartbeat_echo: int = 0
    test_mode: bool = False
    test_trigger_label: str = ""


def _snapshot_brief(snap: "PlcSnapshot") -> str:
    """Compact one-line snapshot for PLC interaction logs."""
    if snap.test_mode:
        label = snap.test_trigger_label or f"DB2.DBX{PLC_TEST_VESSEL_BYTE}.{PLC_TEST_VESSEL_BIT}"
        return f"{label}={int(snap.vessel_ready)} (test_mode, trigger_only)"
    c = snap.counters
    return (
        f"DBX353.1={int(snap.vessel_ready)} "
        f"DBX353.2={int(snap.system_ready)} "
        f"DBX353.3={int(snap.reject_done)} "
        f"DBX353.4={int(snap.replenish_a_done)} "
        f"DBX353.5={int(snap.replenish_b_done)} "
        f"DBDW478={int(snap.result_code)} "
        f"DBDW482={snap.result_echo} "
        f"DBDW486={c.a_ok} "
        f"DBDW490={c.a_ng} "
        f"DBDW494={c.b_ok} "
        f"DBDW498={c.b_ng} "
        f"DBDW502={c.need_reject} "
        f"DBDW506={c.rejected} "
        f"DBDW510={c.replenish_a} "
        f"DBDW514={c.replenish_b} "
        f"DBDW518={snap.heartbeat} "
        f"DBDW522={snap.heartbeat_echo}"
    )


def log_plc_status(snap: "PlcSnapshot") -> None:
    """Periodic status line with all key DB2 addresses."""
    log_plc_interaction("STATUS", snap)


def log_plc_interaction(phase: str, snap: "PlcSnapshot | None" = None, level: int = logging.INFO, **extra: Any) -> None:
    """Write a structured PLC interaction line to logs/sageye-plc.log."""
    parts = [f"[{phase}]"]
    if snap is not None:
        parts.append(_snapshot_brief(snap))
    for key, value in extra.items():
        parts.append(f"{key}={value}")
    logger.log(level, " | ".join(parts))


# Backward-compatible alias for internal use
_log_plc = log_plc_interaction


class PlcError(Exception):
    """PLC 模块基础异常。"""


class PlcNotConnectedError(PlcError):
    """未连接 PLC 时调用读写接口。"""


class PlcTimeoutError(PlcError):
    """等待信号超时。"""


class PlcCycleError(PlcError):
    """违反协议时序约束。"""


class PlcEmergencyPass(PlcError):
    """急停/未就绪时已强制写合格放行。"""


def snapshot_to_dict(snapshot: PlcSnapshot) -> dict[str, Any]:
    """快照转 dict，便于框架 buffer 透传。"""
    return {
        "connected": snapshot.connected,
        "vessel_ready": snapshot.vessel_ready,
        "system_ready": snapshot.system_ready,
        "result_ready": snapshot.result_ready,
        "result_ack": snapshot.result_ack,
        "result_code": int(snapshot.result_code),
        "result_code_name": snapshot.result_code.name,
        "result_echo": int(snapshot.result_echo),
        "heartbeat": snapshot.heartbeat,
        "reject_done": snapshot.reject_done,
        "replenish_a_done": snapshot.replenish_a_done,
        "replenish_b_done": snapshot.replenish_b_done,
        "heartbeat_alarm": snapshot.heartbeat_alarm,
        "comm_alarm": snapshot.comm_alarm,
        "counters": {
            "a_ok": snapshot.counters.a_ok,
            "a_ng": snapshot.counters.a_ng,
            "b_ok": snapshot.counters.b_ok,
            "b_ng": snapshot.counters.b_ng,
            "need_reject": snapshot.counters.need_reject,
            "rejected": snapshot.counters.rejected,
            "replenish_a": snapshot.counters.replenish_a,
            "replenish_b": snapshot.counters.replenish_b,
            "a_lift_total": snapshot.counters.a_lift_total,
            "a_replenish_total": snapshot.counters.a_replenish_total,
            "a_lift_cycle": snapshot.counters.a_lift_cycle,
            "a_replenish_cycle": snapshot.counters.a_replenish_cycle,
            "b_lift_total": snapshot.counters.b_lift_total,
            "b_replenish_total": snapshot.counters.b_replenish_total,
            "b_lift_cycle": snapshot.counters.b_lift_cycle,
            "b_replenish_cycle": snapshot.counters.b_replenish_cycle,
        },
    }


def parse_db100(data: bytes, *, connected: bool = True) -> PlcSnapshot:
    """从旧版 DB100 原始字节解析快照（mock/shared）。"""
    if len(data) < DB_READ_SIZE:
        raise ValueError(f"DB100 数据长度不足: {len(data)}")

    flags = data[0]
    result_code = PlcResultCode(struct.unpack_from(">h", data, DB_OFFSET_RESULT_CODE)[0])
    counters = PlcCounters(
        a_lift_total=struct.unpack_from(">h", data, 4)[0],
        a_replenish_total=struct.unpack_from(">h", data, 6)[0],
        a_lift_cycle=struct.unpack_from(">h", data, 8)[0],
        a_replenish_cycle=struct.unpack_from(">h", data, 10)[0],
        b_lift_total=struct.unpack_from(">h", data, 12)[0],
        b_replenish_total=struct.unpack_from(">h", data, 14)[0],
        b_lift_cycle=struct.unpack_from(">h", data, 16)[0],
        b_replenish_cycle=struct.unpack_from(">h", data, 18)[0],
        a_ok=0,
        a_ng=0,
        b_ok=0,
        b_ng=0,
    )
    return PlcSnapshot(
        connected=connected,
        vessel_ready=bool(flags & 0x01),
        system_ready=True,
        result_ready=bool(flags & 0x02),
        result_ack=bool(flags & 0x04),
        result_code=result_code,
        result_echo=int(result_code),
        counters=counters,
    )


def can_start_detection(snapshot: PlcSnapshot) -> bool:
    """触发条件：锅到位且系统就绪，且当前无未确认结果。"""
    if not snapshot.vessel_ready:
        return False
    if not snapshot.system_ready:
        return False
    if snapshot.result_ready:
        return False
    if snapshot.result_ack:
        return False
    return True


class PlcService(ABC):
    """S7 PLC 通信抽象层，对应 S7Protocol.md DB100 定义。"""

    @abstractmethod
    def connect(self, config: PlcConfig | None = None) -> None:
        """建立与 PLC 的连接。"""

    @abstractmethod
    def disconnect(self) -> None:
        """断开连接并释放资源。"""

    @abstractmethod
    def is_connected(self) -> bool:
        """返回当前连接状态。"""

    @abstractmethod
    def read_snapshot(self) -> PlcSnapshot:
        """读取 DB100 完整快照。"""

    @abstractmethod
    def read_vessel_ready(self) -> bool:
        """读 DB100.DBX0.0。"""

    @abstractmethod
    def read_result_ready(self) -> bool:
        """读 DB100.DBX0.1。"""

    @abstractmethod
    def read_result_ack(self) -> bool:
        """读 DB100.DBX0.2，PLC 已读取结果确认。"""

    @abstractmethod
    def read_result_code(self) -> PlcResultCode:
        """读 DB100.DBW2。"""

    @abstractmethod
    def read_cycle_counters(self) -> PlcCounters:
        """读 DB100.DBW4~DBW18。"""

    @abstractmethod
    def write_result(self, code: PlcResultCode | int) -> None:
        """写 DB100.DBW2。DBX0.1=1 期间禁止覆盖。"""

    @abstractmethod
    def set_result_ready(self, ready: bool) -> None:
        """写 DB100.DBX0.1。"""

    @abstractmethod
    def set_result_ack(self, ack: bool) -> None:
        """写 DB100.DBX0.2（算法侧在阶段四清 0）。"""

    @abstractmethod
    def publish_detection_result(self, code: PlcResultCode | int) -> None:
        """阶段二：写 DBW2 并置位 DBX0.1=1。"""

    @abstractmethod
    def wait_detection_trigger(
        self,
        timeout_sec: float | None = None,
        *,
        rising_edge: bool = True,
    ) -> bool:
        """
        阶段一：等待检测触发。

        rising_edge=True：DBX0.0 上升沿且 DBX0.2=0、DBX0.1=0。
        rising_edge=False：电平触发 DBX0.0=1 且 DBX0.2=0、DBX0.1=0。
        """

    @abstractmethod
    def wait_plc_take_result(self, timeout_sec: float | None = None) -> PlcResultCode:
        """
        阶段三：等待 PLC 取走结果（DBX0.1 由 1 变 0）。
        返回 PLC 侧已写入 DBW2 的结果码（Mock 从内存读取）。
        """

    @abstractmethod
    def release_handshake(self) -> None:
        """阶段四：DBX0.1=0 后，算法写 DBX0.2=0 释放握手通道。"""

    def complete_detection_handshake(
        self,
        code: PlcResultCode | int,
        timeout_sec: float | None = None,
    ) -> PlcResultCode:
        """阶段二~四：发布结果 → 等 PLC 读取 → 释放握手。"""
        self.publish_detection_result(code)
        read_code = self.wait_plc_take_result(timeout_sec=timeout_sec)
        self.release_handshake()
        return read_code


class _PlcMemoryMixin:
    """Mock / 内存 DB100 读写公共逻辑。"""

    _lock: threading.RLock
    _config: PlcConfig
    _connected: bool
    _db: bytearray
    _prev_vessel_ready: bool

    def _ensure_connected_unlocked(self) -> None:
        if not self._connected:
            raise PlcNotConnectedError("PLC 未连接，请先调用 connect()")

    def _read_flags_unlocked(self) -> int:
        return self._db[0]

    def _set_bit_unlocked(self, bit: int, value: bool) -> None:
        if value:
            self._db[0] |= 1 << bit
        else:
            self._db[0] &= ~(1 << bit)

    def _read_snapshot_unlocked(self) -> PlcSnapshot:
        return parse_db100(bytes(self._db), connected=self._connected)

    def _write_result_unlocked(self, code: PlcResultCode | int) -> None:
        if self._read_flags_unlocked() & (1 << DB_OFFSET_RESULT_READY):
            raise PlcCycleError("DB100.DBX0.1=1 期间禁止覆盖 DBW2")
        struct.pack_into(">h", self._db, DB_OFFSET_RESULT_CODE, int(code))

    def _set_result_ready_unlocked(self, ready: bool) -> None:
        code = struct.unpack_from(">h", self._db, DB_OFFSET_RESULT_CODE)[0]
        if ready and code == PlcResultCode.NONE:
            raise PlcCycleError("DBW2 仍为 0，不能置位 DBX0.1")
        self._set_bit_unlocked(DB_OFFSET_RESULT_READY, ready)

    def _set_result_ack_unlocked(self, ack: bool) -> None:
        self._set_bit_unlocked(DB_OFFSET_RESULT_ACK, ack)

    def _reset_db_unlocked(self) -> None:
        self._db = bytearray(DB_READ_SIZE)
        self._prev_vessel_ready = False


class MockPlcService(PlcService, _PlcMemoryMixin):
    """内存 Mock，模拟 DB100 四阶段握手。"""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._config = PlcConfig()
        self._connected = False
        self._db = bytearray(DB_READ_SIZE)
        self._prev_vessel_ready = False

    def connect(self, config: PlcConfig | None = None) -> None:
        with self._lock:
            self._config = config or PlcConfig()
            self._connected = True
            self._reset_db_unlocked()
            logger.info("MockPlcService connected (host=%s slot=%s)", self._config.host, self._config.slot)

    def disconnect(self) -> None:
        with self._lock:
            self._connected = False
            logger.info("MockPlcService disconnected")

    def is_connected(self) -> bool:
        with self._lock:
            return self._connected

    def read_snapshot(self) -> PlcSnapshot:
        with self._lock:
            self._ensure_connected_unlocked()
            return self._read_snapshot_unlocked()

    def read_vessel_ready(self) -> bool:
        return self.read_snapshot().vessel_ready

    def read_result_ready(self) -> bool:
        return self.read_snapshot().result_ready

    def read_result_ack(self) -> bool:
        return self.read_snapshot().result_ack

    def read_result_code(self) -> PlcResultCode:
        return self.read_snapshot().result_code

    def read_cycle_counters(self) -> PlcCounters:
        return self.read_snapshot().counters

    def write_result(self, code: PlcResultCode | int) -> None:
        with self._lock:
            self._ensure_connected_unlocked()
            self._write_result_unlocked(code)
            logger.debug("MockPlc write DBW2=%s", PlcResultCode(int(code)))

    def set_result_ready(self, ready: bool) -> None:
        with self._lock:
            self._ensure_connected_unlocked()
            self._set_result_ready_unlocked(ready)
            logger.debug("MockPlc write DBX0.1=%s", ready)

    def set_result_ack(self, ack: bool) -> None:
        with self._lock:
            self._ensure_connected_unlocked()
            self._set_result_ack_unlocked(ack)
            logger.debug("MockPlc write DBX0.2=%s", ack)

    def publish_detection_result(self, code: PlcResultCode | int) -> None:
        with self._lock:
            self._ensure_connected_unlocked()
            self._write_result_unlocked(code)
            self._set_result_ready_unlocked(True)
        logger.info("MockPlc published result code=%s, DBX0.1=1", PlcResultCode(int(code)).name)

    def wait_detection_trigger(
        self,
        timeout_sec: float | None = None,
        *,
        rising_edge: bool = True,
    ) -> bool:
        deadline = None if timeout_sec is None else time.monotonic() + timeout_sec
        while True:
            with self._lock:
                self._ensure_connected_unlocked()
                snap = self._read_snapshot_unlocked()
                prev = self._prev_vessel_ready
                self._prev_vessel_ready = snap.vessel_ready
                if rising_edge:
                    triggered = (
                        (not prev)
                        and snap.vessel_ready
                        and not snap.result_ack
                        and not snap.result_ready
                    )
                else:
                    triggered = can_start_detection(snap)
            if triggered:
                return True
            if deadline is not None and time.monotonic() >= deadline:
                raise PlcTimeoutError("等待检测触发 (DBX0.0=1 且 DBX0.2=0) 超时")
            time.sleep(self._config.poll_interval_ms / 1000)

    def wait_plc_take_result(self, timeout_sec: float | None = None) -> PlcResultCode:
        with self._lock:
            self._ensure_connected_unlocked()
            if not (self._read_flags_unlocked() & (1 << DB_OFFSET_RESULT_READY)):
                raise PlcCycleError("wait_plc_take_result 调用时 DBX0.1 应为 1")

        deadline = None if timeout_sec is None else time.monotonic() + timeout_sec
        while True:
            with self._lock:
                self._ensure_connected_unlocked()
                ready = bool(self._read_flags_unlocked() & (1 << DB_OFFSET_RESULT_READY))
                if not ready:
                    code = PlcResultCode(struct.unpack_from(">h", self._db, DB_OFFSET_RESULT_CODE)[0])
                    logger.info("MockPlc detected DBX0.1 reset, PLC took DBW2=%s", code.name)
                    return code
            if deadline is not None and time.monotonic() >= deadline:
                raise PlcTimeoutError("等待 PLC 读取 DBW2 并复位 DBX0.1 超时")
            time.sleep(self._config.poll_interval_ms / 1000)

    def release_handshake(self) -> None:
        with self._lock:
            self._ensure_connected_unlocked()
            if self._read_flags_unlocked() & (1 << DB_OFFSET_RESULT_READY):
                raise PlcCycleError("DBX0.1 仍为 1，不能释放 DBX0.2")
            self._set_result_ack_unlocked(False)
        logger.info("MockPlc release handshake DBX0.2=0")

    # --- Mock 专用：模拟 PLC 侧行为 ---

    def simulate_vessel_arrival(self, counters: PlcCounters | None = None) -> None:
        """模拟闸钵到位：PLC 写 DBX0.0=1（物理传感器）。"""
        with self._lock:
            self._ensure_connected_unlocked()
            snap = self._read_snapshot_unlocked()
            if snap.result_ready:
                raise PlcCycleError("上一轮 DBX0.1 尚未被 PLC 清 0")
            if snap.result_ack:
                raise PlcCycleError("握手通道未释放 (DBX0.2=1)，不应送新闸钵")
            self._set_bit_unlocked(DB_OFFSET_VESSEL_READY, True)
            if counters is not None:
                struct.pack_into(">h", self._db, 4, counters.a_lift_total)
                struct.pack_into(">h", self._db, 6, counters.a_replenish_total)
                struct.pack_into(">h", self._db, 8, counters.a_lift_cycle)
                struct.pack_into(">h", self._db, 10, counters.a_replenish_cycle)
                struct.pack_into(">h", self._db, 12, counters.b_lift_total)
                struct.pack_into(">h", self._db, 14, counters.b_replenish_total)
                struct.pack_into(">h", self._db, 16, counters.b_lift_cycle)
                struct.pack_into(">h", self._db, 18, counters.b_replenish_cycle)
            logger.info("MockPlc simulate vessel arrival DBX0.0=1")

    def simulate_plc_ack(self) -> PlcResultCode:
        """
        模拟 PLC 阶段三：读 DBW2 → 写 DBX0.2=1 → 清 DBX0.1=0。
        DBX0.0 保持 1，直到 simulate_vessel_departure()。
        """
        with self._lock:
            self._ensure_connected_unlocked()
            if not (self._read_flags_unlocked() & (1 << DB_OFFSET_RESULT_READY)):
                raise PlcCycleError("DBX0.1=0，PLC 无可读结果")
            code = PlcResultCode(struct.unpack_from(">h", self._db, DB_OFFSET_RESULT_CODE)[0])
            self._set_result_ack_unlocked(True)
            self._set_result_ready_unlocked(False)
            logger.info("MockPlc simulate PLC ack: read DBW2=%s, DBX0.2=1, DBX0.1=0", code.name)
            return code

    def simulate_vessel_departure(self) -> None:
        """模拟闸钵离开：PLC 写 DBX0.0=0（物理传感器 OFF）。"""
        with self._lock:
            self._ensure_connected_unlocked()
            self._set_bit_unlocked(DB_OFFSET_VESSEL_READY, False)
            self._prev_vessel_ready = False
            logger.info("MockPlc simulate vessel departure DBX0.0=0")


class SharedFilePlcService(MockPlcService):
    """
    跨进程共享 DB100 的 Mock 实现。

    检测 worker 与 examples/mock_plc_simulator.py 通过同一文件交换 DB100 状态。
    """

    def __init__(self, db_path: Path | str) -> None:
        super().__init__()
        self._db_path = Path(db_path)

    def connect(self, config: PlcConfig | None = None) -> None:
        with self._lock:
            self._config = config or PlcConfig()
            self._connected = True
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            if not self._db_path.exists():
                self._reset_db_unlocked()
                self._persist_unlocked()
            else:
                self._reload_unlocked()
            self._prev_vessel_ready = bool(self._db[0] & 0x01)
            logger.info("SharedFilePlcService connected path=%s", self._db_path)

    def read_snapshot(self) -> PlcSnapshot:
        with self._lock:
            self._ensure_connected_unlocked()
            self._reload_unlocked()
            return self._read_snapshot_unlocked()

    def write_result(self, code: PlcResultCode | int) -> None:
        with self._lock:
            self._ensure_connected_unlocked()
            self._reload_unlocked()
            self._write_result_unlocked(code)
            self._persist_unlocked()

    def set_result_ready(self, ready: bool) -> None:
        with self._lock:
            self._ensure_connected_unlocked()
            self._reload_unlocked()
            self._set_result_ready_unlocked(ready)
            self._persist_unlocked()

    def set_result_ack(self, ack: bool) -> None:
        with self._lock:
            self._ensure_connected_unlocked()
            self._reload_unlocked()
            self._set_result_ack_unlocked(ack)
            self._persist_unlocked()

    def publish_detection_result(self, code: PlcResultCode | int) -> None:
        with self._lock:
            self._ensure_connected_unlocked()
            self._reload_unlocked()
            self._write_result_unlocked(code)
            self._set_result_ready_unlocked(True)
            self._persist_unlocked()
        logger.info(
            "SharedFilePlc published result code=%s, DBX0.1=1",
            PlcResultCode(int(code)).name,
        )

    def release_handshake(self) -> None:
        with self._lock:
            self._ensure_connected_unlocked()
            self._reload_unlocked()
            if self._read_flags_unlocked() & (1 << DB_OFFSET_RESULT_READY):
                raise PlcCycleError("DBX0.1 仍为 1，不能释放 DBX0.2")
            self._set_result_ack_unlocked(False)
            self._persist_unlocked()
        logger.info("SharedFilePlc release handshake DBX0.2=0")

    def wait_detection_trigger(
        self,
        timeout_sec: float | None = None,
        *,
        rising_edge: bool = True,
    ) -> bool:
        deadline = None if timeout_sec is None else time.monotonic() + timeout_sec
        while True:
            with self._lock:
                self._ensure_connected_unlocked()
                self._reload_unlocked()
                snap = self._read_snapshot_unlocked()
                prev = self._prev_vessel_ready
                self._prev_vessel_ready = snap.vessel_ready
                if rising_edge:
                    triggered = (
                        (not prev)
                        and snap.vessel_ready
                        and not snap.result_ack
                        and not snap.result_ready
                    )
                else:
                    triggered = can_start_detection(snap)
            if triggered:
                return True
            if deadline is not None and time.monotonic() >= deadline:
                raise PlcTimeoutError("等待检测触发 (DBX0.0=1 且 DBX0.2=0) 超时")
            time.sleep(self._config.poll_interval_ms / 1000)

    def wait_plc_take_result(self, timeout_sec: float | None = None) -> PlcResultCode:
        with self._lock:
            self._ensure_connected_unlocked()
            self._reload_unlocked()
            if not (self._read_flags_unlocked() & (1 << DB_OFFSET_RESULT_READY)):
                raise PlcCycleError("wait_plc_take_result 调用时 DBX0.1 应为 1")

        deadline = None if timeout_sec is None else time.monotonic() + timeout_sec
        while True:
            with self._lock:
                self._ensure_connected_unlocked()
                self._reload_unlocked()
                ready = bool(self._read_flags_unlocked() & (1 << DB_OFFSET_RESULT_READY))
                if not ready:
                    code = PlcResultCode(struct.unpack_from(">h", self._db, DB_OFFSET_RESULT_CODE)[0])
                    return code
            if deadline is not None and time.monotonic() >= deadline:
                raise PlcTimeoutError("等待 PLC 读取 DBW2 并复位 DBX0.1 超时")
            time.sleep(self._config.poll_interval_ms / 1000)

    def simulate_vessel_arrival(self, counters: PlcCounters | None = None) -> None:
        with self._lock:
            self._ensure_connected_unlocked()
            self._reload_unlocked()
            snap = self._read_snapshot_unlocked()
            if snap.result_ready:
                raise PlcCycleError("上一轮 DBX0.1 尚未被 PLC 清 0")
            if snap.result_ack:
                raise PlcCycleError("握手通道未释放 (DBX0.2=1)，不应送新闸钵")
            self._set_bit_unlocked(DB_OFFSET_VESSEL_READY, True)
            if counters is not None:
                struct.pack_into(">h", self._db, 4, counters.a_lift_total)
                struct.pack_into(">h", self._db, 6, counters.a_replenish_total)
                struct.pack_into(">h", self._db, 8, counters.a_lift_cycle)
                struct.pack_into(">h", self._db, 10, counters.a_replenish_cycle)
                struct.pack_into(">h", self._db, 12, counters.b_lift_total)
                struct.pack_into(">h", self._db, 14, counters.b_replenish_total)
                struct.pack_into(">h", self._db, 16, counters.b_lift_cycle)
                struct.pack_into(">h", self._db, 18, counters.b_replenish_cycle)
            self._persist_unlocked()
            logger.info("SharedFilePlc simulate vessel arrival DBX0.0=1")

    def simulate_plc_ack(self) -> PlcResultCode:
        with self._lock:
            self._ensure_connected_unlocked()
            self._reload_unlocked()
            if not (self._read_flags_unlocked() & (1 << DB_OFFSET_RESULT_READY)):
                raise PlcCycleError("DBX0.1=0，PLC 无可读结果")
            code = PlcResultCode(struct.unpack_from(">h", self._db, DB_OFFSET_RESULT_CODE)[0])
            self._set_result_ack_unlocked(True)
            self._set_result_ready_unlocked(False)
            self._persist_unlocked()
            logger.info("SharedFilePlc simulate PLC ack: read DBW2=%s", code.name)
            return code

    def simulate_vessel_departure(self) -> None:
        with self._lock:
            self._ensure_connected_unlocked()
            self._reload_unlocked()
            self._set_bit_unlocked(DB_OFFSET_VESSEL_READY, False)
            self._prev_vessel_ready = False
            self._persist_unlocked()
            logger.info("SharedFilePlc simulate vessel departure DBX0.0=0")

    def _reload_unlocked(self) -> None:
        import fcntl

        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        if not self._db_path.exists():
            self._reset_db_unlocked()
            self._persist_unlocked()
            return

        with open(self._db_path, "r+b") as handle:
            fcntl.flock(handle, fcntl.LOCK_SH)
            handle.seek(0)
            data = handle.read(DB_READ_SIZE)
            fcntl.flock(handle, fcntl.LOCK_UN)
        if len(data) >= DB_READ_SIZE:
            self._db[:] = data[:DB_READ_SIZE]
        elif len(data) > 0:
            self._db[: len(data)] = data

    def _persist_unlocked(self) -> None:
        import fcntl

        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._db_path, "w+b") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            handle.seek(0)
            handle.write(bytes(self._db))
            handle.truncate(DB_READ_SIZE)
            handle.flush()
            fcntl.flock(handle, fcntl.LOCK_UN)


class S7PlcService(PlcService):
    """
    真实 Smart200 S7 通信（PLC通信协议.md v3.2 / DB2）。

    流程：
      等待 DBX353.1 上升沿 + DBX353.2=1
      → 检测后写 DBDW478
      → 等待 DBDW482 == DBDW478（超时 5s）
      → 延时 500ms 清 DBDW478=0
    状态监控线程：无论是否有心跳，周期性读取并打印关键 DB2 地址。
    心跳线程（可选）：读 DBDW518 镜像写 DBDW522，并检测心跳超时。
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._config = PlcConfig()
        self._connected = False
        self._prev_vessel_ready = False
        self._client: Any | None = None
        self._area_db: Any | None = None
        self._pending_result: int = 0
        self._comm_alarm = False
        self._heartbeat_alarm = False
        self._last_heartbeat = 0
        self._last_heartbeat_change = 0.0
        self._monitor_stop = threading.Event()
        self._status_thread: threading.Thread | None = None
        self._heartbeat_thread: threading.Thread | None = None

    def connect(self, config: PlcConfig | None = None) -> None:
        self._config = config or PlcConfig()
        try:
            import snap7
        except ImportError as exc:
            raise PlcNotConnectedError(
                "未安装 python-snap7，请 pip install python-snap7"
            ) from exc

        try:
            area_db = snap7.Area.DB
        except AttributeError:
            from snap7.types import Areas  # type: ignore[import-untyped]

            area_db = Areas.DB

        client = snap7.client.Client()
        client.set_connection_type(self._config.connection_type)
        client.connect(
            self._config.host,
            self._config.rack,
            self._config.slot,
            self._config.port,
        )
        if not client.get_connected():
            raise PlcNotConnectedError(f"无法连接 PLC {self._config.host}")

        self._client = client
        self._area_db = area_db
        self._connected = True
        self._prev_vessel_ready = False
        self._pending_result = 0
        self._comm_alarm = False
        self._heartbeat_alarm = False
        snap = self.read_snapshot()
        self._last_heartbeat = snap.heartbeat
        self._last_heartbeat_change = time.monotonic()
        self._start_monitor_threads()
        _log_plc(
            "CONNECT",
            snap,
            host=self._config.host,
            rack=self._config.rack,
            slot=self._config.slot,
            db=self._config.db_number,
            conn_type=self._config.connection_type,
            status_log_interval_sec=self._config.status_log_interval_sec,
            heartbeat_enabled=self._config.heartbeat_enabled,
            test_mode=self._config.test_mode,
            test_trigger=snap.test_trigger_label if snap.test_mode else "",
        )
        logger.info(
            "S7PlcService connected host=%s rack=%s slot=%s db=%s conn_type=%s test_mode=%s",
            self._config.host,
            self._config.rack,
            self._config.slot,
            self._config.db_number,
            self._config.connection_type,
            self._config.test_mode,
        )

    def disconnect(self) -> None:
        _log_plc("DISCONNECT", host=self._config.host)
        self._stop_monitor_threads()
        with self._lock:
            if self._client is not None:
                try:
                    self._client.disconnect()
                except Exception:
                    logger.exception("S7 disconnect error")
            self._client = None
            self._area_db = None
            self._connected = False

    def is_connected(self) -> bool:
        with self._lock:
            return self._connected and self._client is not None

    def _ensure_connected_unlocked(self) -> None:
        if not self._connected or self._client is None or self._area_db is None:
            raise PlcNotConnectedError("PLC 未连接，请先调用 connect()")

    def _read_area_unlocked(self, start: int, size: int) -> bytes:
        assert self._client is not None and self._area_db is not None
        return bytes(
            self._client.read_area(
                self._area_db, self._config.db_number, start, size
            )
        )

    def _write_area_unlocked(self, start: int, data: bytes) -> None:
        assert self._client is not None and self._area_db is not None
        self._client.write_area(self._area_db, self._config.db_number, start, data)

    def _write_dword_unlocked(self, offset: int, value: int) -> None:
        self._write_area_unlocked(offset, struct.pack(">I", int(value) & 0xFFFFFFFF))

    def _read_dword_unlocked(self, offset: int) -> int:
        return struct.unpack(">I", self._read_area_unlocked(offset, 4))[0]

    def _parse_snapshot_unlocked(self) -> PlcSnapshot:
        if self._config.test_mode:
            byte_off = self._config.test_vessel_byte
            bit = self._config.test_vessel_bit
            flags_byte = self._read_area_unlocked(byte_off, 1)[0]
            vessel_ready = bool(flags_byte & (1 << bit))
            label = f"DB2.DBX{byte_off}.{bit}"
            return PlcSnapshot(
                connected=True,
                vessel_ready=vessel_ready,
                system_ready=True,
                result_ready=False,
                result_ack=False,
                result_code=PlcResultCode.NONE,
                result_echo=0,
                counters=PlcCounters(),
                test_mode=True,
                test_trigger_label=label,
            )

        flags = self._read_area_unlocked(DB2_OFFSET_FLAGS, 1)[0]
        block = self._read_area_unlocked(DB2_OFFSET_RESULT, 48)

        def dword_at(abs_off: int) -> int:
            return struct.unpack_from(">I", block, abs_off - DB2_OFFSET_RESULT)[0]

        raw_result = dword_at(DB2_OFFSET_RESULT)
        try:
            result_code = PlcResultCode(raw_result)
        except ValueError:
            result_code = PlcResultCode.NONE

        a_ok = dword_at(DB2_OFFSET_A_OK)
        a_ng = dword_at(DB2_OFFSET_A_NG)
        b_ok = dword_at(DB2_OFFSET_B_OK)
        b_ng = dword_at(DB2_OFFSET_B_NG)
        need_reject = dword_at(DB2_OFFSET_NEED_REJECT)
        rejected = dword_at(DB2_OFFSET_REJECTED)
        replenish_a = dword_at(DB2_OFFSET_REPLENISH_A)
        replenish_b = dword_at(DB2_OFFSET_REPLENISH_B)
        reject_done = bool(flags & (1 << DB2_BIT_REJECT_DONE))
        replenish_a_done = bool(flags & (1 << DB2_BIT_REPLENISH_A_DONE))
        replenish_b_done = bool(flags & (1 << DB2_BIT_REPLENISH_B_DONE))

        counters = PlcCounters(
            a_ok=a_ok,
            a_ng=a_ng,
            b_ok=b_ok,
            b_ng=b_ng,
            need_reject=need_reject,
            rejected=rejected,
            replenish_a=replenish_a,
            replenish_b=replenish_b,
            a_lift_total=need_reject,
            a_replenish_total=a_ng,
            a_lift_cycle=1 if reject_done else 0,
            a_replenish_cycle=1 if replenish_a_done else 0,
            b_lift_total=rejected,
            b_replenish_total=b_ng,
            b_lift_cycle=1 if reject_done else 0,
            b_replenish_cycle=1 if replenish_b_done else 0,
        )
        return PlcSnapshot(
            connected=True,
            vessel_ready=bool(flags & (1 << DB2_BIT_VESSEL_READY)),
            system_ready=bool(flags & (1 << DB2_BIT_SYSTEM_READY)),
            result_ready=raw_result != 0,
            result_ack=False,
            result_code=result_code,
            result_echo=dword_at(DB2_OFFSET_RESULT_ECHO),
            counters=counters,
            heartbeat=dword_at(DB2_OFFSET_HEARTBEAT),
            heartbeat_echo=dword_at(DB2_OFFSET_HEARTBEAT_ECHO),
            reject_done=reject_done,
            replenish_a_done=replenish_a_done,
            replenish_b_done=replenish_b_done,
            heartbeat_alarm=self._heartbeat_alarm,
            comm_alarm=self._comm_alarm,
        )

    def read_snapshot(self) -> PlcSnapshot:
        with self._lock:
            self._ensure_connected_unlocked()
            return self._parse_snapshot_unlocked()

    def read_vessel_ready(self) -> bool:
        return self.read_snapshot().vessel_ready

    def read_result_ready(self) -> bool:
        return self.read_snapshot().result_ready

    def read_result_ack(self) -> bool:
        return False

    def read_result_code(self) -> PlcResultCode:
        return self.read_snapshot().result_code

    def read_cycle_counters(self) -> PlcCounters:
        return self.read_snapshot().counters

    def write_result(self, code: PlcResultCode | int) -> None:
        value = int(code)
        if self._config.test_mode:
            with self._lock:
                self._ensure_connected_unlocked()
                self._pending_result = value
                snap = self._parse_snapshot_unlocked()
            code_name = (
                PlcResultCode(value).name
                if value in PlcResultCode._value2member_map_
                else str(value)
            )
            _log_plc(
                "WRITE_RESULT_SKIP",
                snap,
                code=value,
                code_name=code_name,
                reason="test_mode",
            )
            logger.info("S7 test_mode: skip write DBDW478, result=%s (%s)", value, code_name)
            return

        with self._lock:
            self._ensure_connected_unlocked()
            before = self._parse_snapshot_unlocked()
            self._write_dword_unlocked(DB2_OFFSET_RESULT, value)
            self._pending_result = value
            after = self._parse_snapshot_unlocked()
            _log_plc(
                "WRITE_RESULT",
                after,
                code=value,
                code_name=PlcResultCode(value).name if value in PlcResultCode._value2member_map_ else value,
                before_result=int(before.result_code),
            )
            logger.info("S7 wrote DBDW478=%s", value)

    def set_result_ready(self, ready: bool) -> None:
        # 新协议无独立 result_ready 位；写入非 0 结果即表示就绪
        del ready

    def set_result_ack(self, ack: bool) -> None:
        del ack

    def publish_detection_result(self, code: PlcResultCode | int) -> None:
        self.write_result(code)

    def wait_detection_trigger(
        self,
        timeout_sec: float | None = None,
        *,
        rising_edge: bool = True,
    ) -> bool:
        deadline = None if timeout_sec is None else time.monotonic() + timeout_sec
        while True:
            snap = self.read_snapshot()
            prev = self._prev_vessel_ready
            self._prev_vessel_ready = snap.vessel_ready

            if self._config.test_mode:
                edge = (not prev) and snap.vessel_ready if rising_edge else snap.vessel_ready
                if edge:
                    _log_plc(
                        "TRIGGER_ACCEPT",
                        snap,
                        prev_vessel=int(prev),
                        rising_edge=int(rising_edge),
                        reason="test_mode",
                    )
                    return True
                if deadline is not None and time.monotonic() >= deadline:
                    raise PlcTimeoutError(
                        f"等待检测触发 ({snap.test_trigger_label}) 超时"
                    )
                time.sleep(self._config.poll_interval_ms / 1000)
                continue

            edge = (not prev) and snap.vessel_ready if rising_edge else snap.vessel_ready
            if edge:
                _log_plc(
                    "TRIGGER_EDGE",
                    snap,
                    prev_vessel=int(prev),
                    rising_edge=int(rising_edge),
                )
                if not snap.system_ready:
                    # 急停/未就绪：若尚未写出结果则强制合格放行
                    if not snap.result_ready:
                        _log_plc(
                            "EMERGENCY_PASS",
                            snap,
                            action="write A_OK then clear",
                            level=logging.WARNING,
                        )
                        logger.warning(
                            "DBX353.2=0（系统未就绪），强制写 A_OK 放行"
                        )
                        self.write_result(PlcResultCode.A_OK)
                        time.sleep(self._config.result_clear_delay_sec)
                        self.write_result(PlcResultCode.NONE)
                        self._prev_vessel_ready = False
                        raise PlcEmergencyPass("system not ready, forced A_OK pass")
                    # 已有结果则继续走正常回读流程
                    _log_plc("TRIGGER_ACCEPT", snap, reason="system_not_ready_but_result_pending")
                    return True
                if not snap.result_ready:
                    _log_plc("TRIGGER_ACCEPT", snap, reason="ready_for_detection")
                    return True

            if deadline is not None and time.monotonic() >= deadline:
                raise PlcTimeoutError("等待检测触发 (DBX353.1) 超时")
            time.sleep(self._config.poll_interval_ms / 1000)

    def wait_plc_take_result(self, timeout_sec: float | None = None) -> PlcResultCode:
        """等待 PLC 将结果回传到 DBDW482（与 DBDW478 相等）。"""
        if self._config.test_mode:
            expected = self._pending_result
            snap = self.read_snapshot()
            try:
                code = (
                    PlcResultCode(expected)
                    if expected in PlcResultCode._value2member_map_
                    else PlcResultCode.NONE
                )
            except ValueError:
                code = PlcResultCode.NONE
            _log_plc(
                "WAIT_ECHO_SKIP",
                snap,
                expected=expected,
                reason="test_mode",
            )
            logger.info("S7 test_mode: skip wait DBDW482 echo, result=%s", code.name)
            return code

        expected = self._pending_result
        if expected == 0:
            snap = self.read_snapshot()
            expected = int(snap.result_code)
        if expected == 0:
            raise PlcCycleError("wait_plc_take_result 时 DBDW478 仍为 0")

        timeout = (
            self._config.result_echo_timeout_sec
            if timeout_sec is None
            else timeout_sec
        )
        deadline = time.monotonic() + timeout
        _log_plc(
            "WAIT_ECHO_START",
            self.read_snapshot(),
            expected=expected,
            timeout_sec=timeout,
        )
        while True:
            snap = self.read_snapshot()
            if snap.result_echo == expected:
                self._comm_alarm = False
                _log_plc("WAIT_ECHO_OK", snap, expected=expected)
                logger.info(
                    "PLC echo OK DBDW482=%s matches DBDW478", snap.result_echo
                )
                try:
                    return PlcResultCode(expected)
                except ValueError:
                    return PlcResultCode.NONE
            if time.monotonic() >= deadline:
                self._comm_alarm = True
                _log_plc(
                    "WAIT_ECHO_TIMEOUT",
                    snap,
                    expected=expected,
                    level=logging.ERROR,
                )
                logger.error(
                    "PLC 通信异常：%ss 内 DBDW482(%s) != DBDW478(%s)",
                    timeout,
                    snap.result_echo,
                    expected,
                )
                raise PlcTimeoutError(
                    f"等待 PLC 回传结果超时：echo={snap.result_echo} expected={expected}"
                )
            time.sleep(self._config.poll_interval_ms / 1000)

    def release_handshake(self) -> None:
        """延时后清除 DBDW478=0，结束本轮。"""
        if self._config.test_mode:
            self._pending_result = 0
            snap = self.read_snapshot()
            _log_plc("TEST_CYCLE_DONE", snap, reason="test_mode")
            logger.info("S7 test_mode: cycle done (no DBDW478 clear)")
            return

        _log_plc(
            "CLEAR_RESULT_START",
            delay_sec=self._config.result_clear_delay_sec,
        )
        time.sleep(self._config.result_clear_delay_sec)
        with self._lock:
            self._ensure_connected_unlocked()
            self._write_dword_unlocked(DB2_OFFSET_RESULT, 0)
            self._pending_result = 0
            snap = self._parse_snapshot_unlocked()
        self._prev_vessel_ready = False
        _log_plc("CLEAR_RESULT_DONE", snap)
        logger.info("S7 cleared DBDW478=0 (cycle done)")

    def complete_detection_handshake(
        self,
        code: PlcResultCode | int,
        timeout_sec: float | None = None,
    ) -> PlcResultCode:
        _log_plc(
            "HANDSHAKE_START",
            self.read_snapshot(),
            result_code=int(code),
            result_name=PlcResultCode(int(code)).name
            if int(code) in PlcResultCode._value2member_map_
            else int(code),
        )
        self.publish_detection_result(code)
        try:
            read_code = self.wait_plc_take_result(timeout_sec=timeout_sec)
        except PlcTimeoutError:
            # 协议：超时也要清结果，报警保持
            _log_plc("HANDSHAKE_TIMEOUT", level=logging.ERROR, result_code=int(code))
            self.release_handshake()
            raise
        self.release_handshake()
        _log_plc("HANDSHAKE_DONE", result_code=int(read_code), result_name=read_code.name)
        return read_code

    def _start_monitor_threads(self) -> None:
        self._monitor_stop.clear()
        if self._config.status_log_interval_sec > 0:
            self._status_thread = threading.Thread(
                target=self._status_monitor_loop,
                name="plc-status-monitor",
                daemon=True,
            )
            self._status_thread.start()
        if self._config.heartbeat_enabled:
            self._heartbeat_thread = threading.Thread(
                target=self._heartbeat_loop,
                name="plc-heartbeat",
                daemon=True,
            )
            self._heartbeat_thread.start()

    def _stop_monitor_threads(self) -> None:
        self._monitor_stop.set()
        for thread in (self._status_thread, self._heartbeat_thread):
            if thread is not None:
                thread.join(timeout=2.0)
        self._status_thread = None
        self._heartbeat_thread = None

    def _status_monitor_loop(self) -> None:
        """独立于心跳，持续轮询并打印关键 DB2 地址。"""
        interval = self._config.status_log_interval_sec
        while not self._monitor_stop.wait(interval):
            try:
                with self._lock:
                    if not self._connected or self._client is None:
                        continue
                    snap = self._parse_snapshot_unlocked()
                log_plc_status(snap)
            except Exception:
                logger.exception("PLC status monitor error")

    def _heartbeat_loop(self) -> None:
        while not self._monitor_stop.wait(self._config.heartbeat_interval_sec):
            try:
                with self._lock:
                    if not self._connected or self._client is None:
                        continue
                    snap = self._parse_snapshot_unlocked()
                    hb = snap.heartbeat
                    self._write_dword_unlocked(DB2_OFFSET_HEARTBEAT_ECHO, hb)
                now = time.monotonic()
                if hb != self._last_heartbeat:
                    self._last_heartbeat = hb
                    self._last_heartbeat_change = now
                    if self._heartbeat_alarm:
                        _log_plc("HEARTBEAT_RECOVER", snap)
                        logger.info("PLC 心跳恢复 DBDW518=%s", hb)
                    self._heartbeat_alarm = False
                elif now - self._last_heartbeat_change >= self._config.heartbeat_timeout_sec:
                    if not self._heartbeat_alarm:
                        _log_plc(
                            "HEARTBEAT_TIMEOUT",
                            snap,
                            stale_sec=self._config.heartbeat_timeout_sec,
                            level=logging.WARNING,
                        )
                        logger.warning(
                            "PLC 心跳未变化 DBDW518=%s 已连续 %.1fs（状态监控仍继续）",
                            hb,
                            self._config.heartbeat_timeout_sec,
                        )
                    self._heartbeat_alarm = True
            except Exception:
                logger.exception("PLC heartbeat loop error")


class S7PlcMonitor:
    """
    框架友好的 PLC 模块封装，对齐 PLC通信协议.md 检测周期。

    initialize() 建立连接；run() 按 action 轮询或完成握手。
    """

    STATUS_OK = 0
    STATUS_NOT_INIT = -1
    STATUS_ERROR = -2
    STATUS_TIMEOUT = -3
    STATUS_CYCLE_ERROR = -4

    def __init__(self) -> None:
        self.is_initialized = False
        self._plc: PlcService | None = None
        self._config = PlcConfig()

    @property
    def plc(self) -> PlcService:
        if self._plc is None:
            raise PlcNotConnectedError("S7PlcMonitor 未 initialize")
        return self._plc

    def initialize(self, params: dict[str, Any] | None = None) -> int:
        params = params or {}
        try:
            self._config = PlcConfig(
                host=params.get("host", PLC_HOST),
                rack=int(params.get("rack", PLC_RACK)),
                slot=int(params.get("slot", PLC_SLOT)),
                port=int(params.get("port", PLC_PORT)),
                db_number=int(params.get("db_number", PLC_DB_NUMBER)),
                poll_interval_ms=int(params.get("poll_interval_ms", PLC_POLL_INTERVAL_MS)),
                connection_type=int(params.get("connection_type", PLC_CONNECTION_TYPE)),
            )
            use_mock = params.get("use_mock", USE_MOCK_PLC)
            self._plc = MockPlcService() if use_mock else S7PlcService()
            self._plc.connect(self._config)
            self.is_initialized = True
            logger.info("S7PlcMonitor initialized (mock=%s)", use_mock)
            return self.STATUS_OK
        except Exception as exc:
            logger.exception("S7PlcMonitor initialize failed: %s", exc)
            self.is_initialized = False
            self._plc = None
            return self.STATUS_ERROR

    def finalize(self) -> None:
        if self._plc is not None:
            self._plc.disconnect()
        self._plc = None
        self.is_initialized = False

    def read_state(self) -> dict[str, Any]:
        snap = self.plc.read_snapshot()
        return snapshot_to_dict(snap)

    def can_detect(self) -> bool:
        return can_start_detection(self.plc.read_snapshot())

    def run_detection_cycle(
        self,
        result_code: PlcResultCode | int,
        detect_fn: Callable[[], None] | None = None,
        *,
        timeout_sec: float = 30.0,
    ) -> tuple[int, dict[str, Any]]:
        try:
            self.plc.wait_detection_trigger(timeout_sec=timeout_sec, rising_edge=True)
            snap = self.plc.read_snapshot()
            extra: dict[str, Any] = {
                "counters": snapshot_to_dict(snap)["counters"],
            }
            if detect_fn is not None:
                detect_fn()
            read_code = self.plc.complete_detection_handshake(
                result_code, timeout_sec=timeout_sec
            )
            extra["result_code"] = int(read_code)
            extra["result_code_name"] = read_code.name
            return self.STATUS_OK, extra
        except PlcTimeoutError as exc:
            logger.warning("S7PlcMonitor cycle timeout: %s", exc)
            return self.STATUS_TIMEOUT, {"error": str(exc)}
        except PlcCycleError as exc:
            logger.warning("S7PlcMonitor cycle error: %s", exc)
            return self.STATUS_CYCLE_ERROR, {"error": str(exc)}
        except PlcEmergencyPass as exc:
            logger.warning("S7PlcMonitor emergency pass: %s", exc)
            return self.STATUS_OK, {"emergency_pass": True, "error": str(exc)}

    def run(self, run_input: dict[str, Any] | None = None) -> tuple[int, int, bool, dict[str, Any], dict[str, Any]]:
        run_input = run_input or {}
        buffer = dict(run_input.get("buffer_data") or {})
        output_time = int(time.time() * 1000)
        extra: dict[str, Any] = {}

        if not self.is_initialized or self._plc is None:
            return self.STATUS_NOT_INIT, output_time, False, buffer, extra

        action = run_input.get("action", "poll")
        timeout_sec = float(run_input.get("timeout_sec", 30))

        try:
            if action == "poll":
                snap = self.plc.read_snapshot()
                buffer["plc_snapshot"] = snapshot_to_dict(snap)
                triggered = can_start_detection(snap)
                return self.STATUS_OK, output_time, triggered, buffer, extra

            if action == "detect_cycle":
                code = run_input.get("result_code", PlcResultCode.A_OK)
                status, cycle_extra = self.run_detection_cycle(code, timeout_sec=timeout_sec)
                extra.update(cycle_extra)
                buffer["plc_snapshot"] = self.read_state()
                return status, output_time, False, buffer, extra

            if action == "publish_handshake":
                code = run_input.get("result_code", PlcResultCode.A_OK)
                read_code = self.plc.complete_detection_handshake(code, timeout_sec=timeout_sec)
                extra["result_code"] = int(read_code)
                extra["result_code_name"] = read_code.name
                buffer["plc_snapshot"] = self.read_state()
                return self.STATUS_OK, output_time, False, buffer, extra

            return self.STATUS_ERROR, output_time, False, buffer, {"error": f"unknown action: {action}"}
        except PlcError as exc:
            logger.warning("S7PlcMonitor run error: %s", exc)
            return self.STATUS_ERROR, output_time, False, buffer, {"error": str(exc)}


_instance: PlcService | None = None
_instance_lock = threading.Lock()


def create_plc_service() -> PlcService:
    """按 PLC_MODE 创建 PLC 实现。"""
    mode = PLC_MODE
    if mode == "s7":
        return S7PlcService()
    if mode == "shared":
        return SharedFilePlcService(PLC_SHARED_DB_PATH)
    if mode == "mock":
        return MockPlcService()
    raise PlcError(f"未知 PLC_MODE: {mode}")


def get_plc_service() -> PlcService:
    """返回 PLC 单例。"""
    global _instance
    if _instance is None:
        with _instance_lock:
            if _instance is None:
                _instance = create_plc_service()
    return _instance
