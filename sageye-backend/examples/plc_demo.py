#!/usr/bin/env python3
"""
S7 PLC 四阶段握手演示（对齐 S7Protocol.md）。

演示内容：
  - PlcService 底层读写与握手
  - S7PlcMonitor 框架调用方式

运行：
    cd /data/server/SagSense/sageye-backend
    python examples/plc_demo.py
"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.plc import (  # noqa: E402
    MockPlcService,
    PlcConfig,
    PlcCounters,
    PlcResultCode,
    PlcTimeoutError,
    S7PlcMonitor,
)


def simulate_plc_side(plc: MockPlcService) -> None:
    """后台线程：模拟 PLC 送闸钵、读结果、确认握手、闸钵离开。"""
    cycle = 0
    while plc.is_connected():
        time.sleep(1.5)
        if not plc.is_connected():
            break

        snap = plc.read_snapshot()

        # 阶段三：算法已置位 DBX0.1=1 → PLC 读 DBW2 并握手
        if snap.result_ready:
            code = plc.simulate_plc_ack()
            print(f"[PLC] 阶段三：读取 DBW2={code.name}，置 DBX0.2=1，清 DBX0.1=0")
            continue

        # 闸钵仍在位且算法已释放握手 → 模拟物理离开
        if snap.vessel_ready and not snap.result_ack and not snap.result_ready:
            time.sleep(0.5)
            plc.simulate_vessel_departure()
            print("[PLC] 闸钵离开 DBX0.0=0")
            continue

        # 阶段一：送闸钵到位
        if not snap.vessel_ready and not snap.result_ready and not snap.result_ack:
            cycle += 1
            counters = PlcCounters(
                a_lift_total=cycle,
                a_replenish_total=0,
                a_lift_cycle=1,
                a_replenish_cycle=0,
            )
            plc.simulate_vessel_arrival(counters=counters)
            print(f"[PLC] 阶段一：闸钵到位 DBX0.0=1（第 {cycle} 轮）")


def demo_plc_service(round_no: int, plc: MockPlcService) -> None:
    """底层 PlcService 用法：四阶段时序。"""
    print(f"\n--- PlcService 第 {round_no} 轮 ---")
    print("[视觉] 阶段一：等待 DBX0.0 上升沿且 DBX0.2=0 ...")
    plc.wait_detection_trigger(timeout_sec=15, rising_edge=True)

    snap = plc.read_snapshot()
    print(
        f"[视觉] 触发成功 | A类周期提钵={snap.counters.a_lift_cycle} "
        f"DBW2={snap.result_code.name}"
    )

    print("[视觉] 阶段二：5 路取图 + 推理 ...")
    time.sleep(0.4)
    result = PlcResultCode.A_OK if round_no % 2 == 1 else PlcResultCode.A_NG
    plc.publish_detection_result(result)
    print(f"[视觉] 写 DBW2={result.name}，置 DBX0.1=1")

    print("[视觉] 阶段三：等待 PLC 读 DBW2 并清 DBX0.1 ...")
    plc.wait_plc_take_result(timeout_sec=15)

    print("[视觉] 阶段四：释放握手 DBX0.2=0")
    plc.release_handshake()
    print("[视觉] 本轮结束")


def demo_s7_plc_monitor() -> None:
    """框架 S7PlcMonitor 用法：initialize + run(action=...)."""
    print("\n========== S7PlcMonitor 框架调用示例 ==========")

    monitor = S7PlcMonitor()
    status = monitor.initialize({
        "host": "127.0.0.1",
        "rack": 0,
        "slot": 2,
        "use_mock": True,
    })
    if status != S7PlcMonitor.STATUS_OK:
        print(f"initialize 失败: {status}")
        return

    plc = monitor.plc
    assert isinstance(plc, MockPlcService)

    def plc_feeder() -> None:
        time.sleep(0.5)
        plc.simulate_vessel_arrival(counters=PlcCounters(a_lift_cycle=1))
        time.sleep(0.3)

        def ack_loop() -> None:
            while monitor.is_initialized:
                snap = plc.read_snapshot()
                if snap.result_ready:
                    plc.simulate_plc_ack()
                time.sleep(0.05)

        threading.Thread(target=ack_loop, daemon=True).start()

    feeder = threading.Thread(target=plc_feeder, daemon=True)
    feeder.start()

    # 1) 轮询 poll
    for _ in range(20):
        run_status, output_time, triggered, buffer, extra = monitor.run({
            "action": "poll",
            "buffer_data": {},
        })
        snap = buffer.get("plc_snapshot", {})
        if triggered or snap.get("vessel_ready"):
            print(f"[Monitor poll] t={output_time} triggered={triggered} snap={snap}")
        if triggered:
            break
        time.sleep(0.1)
    else:
        print("poll 未检测到触发")
        monitor.finalize()
        return

    # 2) 发布结果并完成握手（算法已在外部完成检测时）
    run_status, output_time, _, buffer, extra = monitor.run({
        "action": "publish_handshake",
        "result_code": PlcResultCode.A_OK,
        "timeout_sec": 10,
    })
    print(f"[Monitor publish_handshake] status={run_status} extra={extra}")

    plc.simulate_vessel_departure()
    monitor.finalize()
    print("S7PlcMonitor 示例结束")


def main() -> None:
    print("========== PlcService 四阶段握手演示 ==========")
    plc = MockPlcService()
    plc.connect(PlcConfig(host="127.0.0.1", slot=2))

    plc_thread = threading.Thread(target=simulate_plc_side, args=(plc,), daemon=True)
    plc_thread.start()

    try:
        for i in range(1, 3):
            demo_plc_service(i, plc)
            time.sleep(0.5)
    except PlcTimeoutError as exc:
        print(f"超时: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        plc.disconnect()

    demo_s7_plc_monitor()
    print("\n全部演示结束。")


if __name__ == "__main__":
    main()
