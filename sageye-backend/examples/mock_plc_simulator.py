#!/usr/bin/env python3
"""
独立 PLC 模拟器（与检测 worker 跨进程联调）。

时序（S7Protocol.md）：
  阶段一 闸钵到位 DBX0.0=1
  阶段二 等待算法 5 路检测完成并置位 DBX0.1=1
  阶段三 PLC 读取 DBW2，DBX0.2=1，清 DBX0.1=0
  阶段四 等待算法释放握手 DBX0.2=0
  阶段五 闸钵离开 DBX0.0=0
  钵体运走，延时后进入下一轮

用法（两个终端）：
  终端 1 - 启动后端 API（检测 worker 不会自动启动）：
    cd /data/server/SagSense/sageye-backend
    python app.py

  终端 2 - 启动 PLC 模拟器（会启动检测 worker 并开始送钵）：
    cd /data/server/SagSense/sageye-backend
    python examples/mock_plc_simulator.py

可选环境变量：
  API_BASE                 后端地址（默认 http://127.0.0.1:2731）
  PLC_SHARED_DB_PATH       共享 DB100 文件路径
  MOCK_PLC_INTERVAL_SEC    钵体运走后再送下一闸钵的间隔（秒，默认 5）
  MOCK_PLC_POLL_SEC        等待信号时的轮询间隔（秒，默认 0.2）
  MOCK_PLC_WAIT_TIMEOUT_SEC  等待算法/握手超时（秒，默认 120）
  MOCK_PLC_CYCLES          模拟轮数，0=无限（默认 0）
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import PLC_SHARED_DB_PATH, PORT  # noqa: E402
from services.plc import (  # noqa: E402
    PlcConfig,
    PlcCounters,
    PlcCycleError,
    PlcSnapshot,
    SharedFilePlcService,
)

API_BASE = os.environ.get("API_BASE", f"http://127.0.0.1:{PORT}")


def ts() -> str:
    return time.strftime("%H:%M:%S")


def log(msg: str) -> None:
    print(f"[{ts()}] [PLC] {msg}", flush=True)


def format_snapshot(snap: PlcSnapshot) -> str:
    return (
        f"DBX0.0={int(snap.vessel_ready)} "
        f"DBX0.1={int(snap.result_ready)} "
        f"DBX0.2={int(snap.result_ack)} "
        f"DBW2={snap.result_code.name}"
    )


def call_detection_api(action: str) -> dict:
    url = f"{API_BASE}/api/detection/{action}"
    req = urllib.request.Request(url, method="POST", data=b"")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.URLError as exc:
        print(
            f"[{ts()}] [API] 无法连接后端 {API_BASE}，请先在终端 1 启动 app.py：{exc}",
            file=sys.stderr,
        )
        sys.exit(1)


def try_stop_detection_worker() -> None:
    url = f"{API_BASE}/api/detection/stop"
    req = urllib.request.Request(url, method="POST", data=b"")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            status = json.loads(resp.read().decode())
            log(f"检测 worker 已停止 running={status.get('running')}")
    except urllib.error.URLError as exc:
        print(f"[{ts()}] [API] 停止检测 worker 失败（后端可能已关闭）: {exc}", file=sys.stderr)


def reset_shared_plc_file() -> None:
    if PLC_SHARED_DB_PATH.exists():
        PLC_SHARED_DB_PATH.unlink()
        log(f"已清除残留 PLC 状态: {PLC_SHARED_DB_PATH}")


def wait_for(
    plc: SharedFilePlcService,
    *,
    phase: str,
    predicate,
    timeout_sec: float,
    poll_sec: float,
) -> PlcSnapshot:
    """轮询 DB100 直到满足条件或超时。"""
    deadline = time.monotonic() + timeout_sec
    last_log = 0.0
    while time.monotonic() < deadline:
        snap = plc.read_snapshot()
        if predicate(snap):
            log(f"{phase} 条件满足 | {format_snapshot(snap)}")
            return snap
        now = time.monotonic()
        if now - last_log >= 2.0:
            log(f"{phase} 等待中… | {format_snapshot(snap)}")
            last_log = now
        time.sleep(poll_sec)
    snap = plc.read_snapshot()
    raise TimeoutError(f"{phase} 超时 ({timeout_sec}s) | 当前 {format_snapshot(snap)}")


def run_one_cycle(
    plc: SharedFilePlcService,
    cycle: int,
    *,
    poll_sec: float,
    wait_timeout_sec: float,
) -> None:
    counters = PlcCounters(
        a_lift_total=cycle,
        a_replenish_total=0,
        a_lift_cycle=1,
        a_replenish_cycle=0,
    )
    plc.simulate_vessel_arrival(counters=counters)
    snap = plc.read_snapshot()
    log(f"阶段一 闸钵到位（第 {cycle} 轮）| {format_snapshot(snap)}")
    log("阶段二 等待算法 5 路相机检测完成并发布 DBX0.1=1…")

    wait_for(
        plc,
        phase="阶段二",
        predicate=lambda s: s.result_ready,
        timeout_sec=wait_timeout_sec,
        poll_sec=poll_sec,
    )

    code = plc.simulate_plc_ack()
    snap = plc.read_snapshot()
    log(f"阶段三 已读取 DBW2={code.name}，DBX0.2=1，清 DBX0.1=0 | {format_snapshot(snap)}")
    log("阶段四 等待算法释放握手 DBX0.2=0…")

    wait_for(
        plc,
        phase="阶段四",
        predicate=lambda s: not s.result_ack,
        timeout_sec=wait_timeout_sec,
        poll_sec=poll_sec,
    )

    plc.simulate_vessel_departure()
    snap = plc.read_snapshot()
    log(f"阶段五 闸钵离开 DBX0.0=0 | {format_snapshot(snap)}")
    log(f"第 {cycle} 轮 PLC 侧流程完成")


def wait_next_vessel(interval_sec: float) -> None:
    log(f"钵体运走中，{interval_sec}s 后送下一闸钵…")
    time.sleep(interval_sec)


def main() -> None:
    interval_sec = float(os.environ.get("MOCK_PLC_INTERVAL_SEC", "5"))
    poll_sec = float(os.environ.get("MOCK_PLC_POLL_SEC", "0.2"))
    wait_timeout_sec = float(os.environ.get("MOCK_PLC_WAIT_TIMEOUT_SEC", "120"))
    max_cycles = int(os.environ.get("MOCK_PLC_CYCLES", "0"))

    reset_shared_plc_file()

    status = call_detection_api("start")
    log(f"检测 worker 已启动 running={status.get('running')}")

    plc = SharedFilePlcService(PLC_SHARED_DB_PATH)
    plc.connect(PlcConfig(host="127.0.0.1"))

    log(f"模拟器就绪，共享文件: {PLC_SHARED_DB_PATH}")
    log(
        f"参数: 钵体运走间隔={interval_sec}s 轮询={poll_sec}s "
        f"等待超时={wait_timeout_sec}s 轮数={'无限' if max_cycles == 0 else max_cycles}"
    )
    log("开始送钵…\n")

    cycle = 0
    try:
        while True:
            cycle += 1
            run_one_cycle(
                plc,
                cycle,
                poll_sec=poll_sec,
                wait_timeout_sec=wait_timeout_sec,
            )
            if max_cycles > 0 and cycle >= max_cycles:
                log(f"已完成 {max_cycles} 轮，退出。")
                break
            wait_next_vessel(interval_sec)
    except KeyboardInterrupt:
        print(f"\n[{ts()}] 用户中断，退出。")
    except (PlcCycleError, TimeoutError) as exc:
        print(f"[{ts()}] 时序/等待错误: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        plc.disconnect()
        try_stop_detection_worker()


if __name__ == "__main__":
    main()
