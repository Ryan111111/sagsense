#!/usr/bin/env python3
"""
独立测试：按《PLC通信协议.md》v3.2 验证与 Smart200 的 S7 通信。

默认目标：192.168.2.1，DB2。

用法：
  cd sageye-backend
  python examples/test_plc_db2.py
  python examples/test_plc_db2.py --host 192.168.2.1 --heartbeat-sec 5
  python examples/test_plc_db2.py --write-heartbeat
  python examples/test_plc_db2.py --test-result-write
"""

from __future__ import annotations

import argparse
import struct
import sys
import time
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

DB_NUMBER = 2
OFFSET_FLAGS = 353
OFFSET_RESULT = 478
OFFSET_RESULT_ECHO = 482
OFFSET_A_OK = 486
OFFSET_A_NG = 490
OFFSET_B_OK = 494
OFFSET_B_NG = 498
OFFSET_NEED_REJECT = 502
OFFSET_REJECTED = 506
OFFSET_REPLENISH_A = 510
OFFSET_REPLENISH_B = 514
OFFSET_HEARTBEAT = 518
OFFSET_HEARTBEAT_ECHO = 522

BIT_VESSEL_READY = 1
BIT_SYSTEM_READY = 2
BIT_REJECT_DONE = 3
BIT_REPLENISH_A_DONE = 4
BIT_REPLENISH_B_DONE = 5


@dataclass
class Db2Snapshot:
    vessel_ready: bool
    system_ready: bool
    reject_done: bool
    replenish_a_done: bool
    replenish_b_done: bool
    result: int
    result_echo: int
    a_ok: int
    a_ng: int
    b_ok: int
    b_ng: int
    need_reject: int
    rejected: int
    replenish_a: int
    replenish_b: int
    heartbeat: int
    heartbeat_echo: int


def _get_bit(byte_val: int, bit: int) -> bool:
    return bool(byte_val & (1 << bit))


def _unpack_dword(data: bytes, offset: int) -> int:
    return struct.unpack_from(">I", data, offset)[0]


def read_db2_snapshot(client, area_db) -> Db2Snapshot:
    flags = client.read_area(area_db, DB_NUMBER, OFFSET_FLAGS, 1)[0]
    block = bytes(client.read_area(area_db, DB_NUMBER, OFFSET_RESULT, 48))
    return Db2Snapshot(
        vessel_ready=_get_bit(flags, BIT_VESSEL_READY),
        system_ready=_get_bit(flags, BIT_SYSTEM_READY),
        reject_done=_get_bit(flags, BIT_REJECT_DONE),
        replenish_a_done=_get_bit(flags, BIT_REPLENISH_A_DONE),
        replenish_b_done=_get_bit(flags, BIT_REPLENISH_B_DONE),
        result=_unpack_dword(block, OFFSET_RESULT - OFFSET_RESULT),
        result_echo=_unpack_dword(block, OFFSET_RESULT_ECHO - OFFSET_RESULT),
        a_ok=_unpack_dword(block, OFFSET_A_OK - OFFSET_RESULT),
        a_ng=_unpack_dword(block, OFFSET_A_NG - OFFSET_RESULT),
        b_ok=_unpack_dword(block, OFFSET_B_OK - OFFSET_RESULT),
        b_ng=_unpack_dword(block, OFFSET_B_NG - OFFSET_RESULT),
        need_reject=_unpack_dword(block, OFFSET_NEED_REJECT - OFFSET_RESULT),
        rejected=_unpack_dword(block, OFFSET_REJECTED - OFFSET_RESULT),
        replenish_a=_unpack_dword(block, OFFSET_REPLENISH_A - OFFSET_RESULT),
        replenish_b=_unpack_dword(block, OFFSET_REPLENISH_B - OFFSET_RESULT),
        heartbeat=_unpack_dword(block, OFFSET_HEARTBEAT - OFFSET_RESULT),
        heartbeat_echo=_unpack_dword(block, OFFSET_HEARTBEAT_ECHO - OFFSET_RESULT),
    )


def print_snapshot(snap: Db2Snapshot, prefix: str = "") -> None:
    print(f"{prefix}Flags DBX353:")
    print(f"{prefix}  vessel_ready (353.1) = {snap.vessel_ready}")
    print(f"{prefix}  system_ready (353.2) = {snap.system_ready}")
    print(f"{prefix}  reject_done  (353.3) = {snap.reject_done}")
    print(f"{prefix}  replenish_a  (353.4) = {snap.replenish_a_done}")
    print(f"{prefix}  replenish_b  (353.5) = {snap.replenish_b_done}")
    print(f"{prefix}Results:")
    print(f"{prefix}  DBDW478 result      = {snap.result}")
    print(f"{prefix}  DBDW482 result_echo = {snap.result_echo}")
    print(f"{prefix}Counters:")
    print(f"{prefix}  A_OK={snap.a_ok} A_NG={snap.a_ng} B_OK={snap.b_ok} B_NG={snap.b_ng}")
    print(
        f"{prefix}  need_reject={snap.need_reject} rejected={snap.rejected} "
        f"replenish_a={snap.replenish_a} replenish_b={snap.replenish_b}"
    )
    print(f"{prefix}Heartbeat:")
    print(f"{prefix}  DBDW518 plc={snap.heartbeat}  DBDW522 echo={snap.heartbeat_echo}")


def try_connect(host: str, rack: int, slot: int, port: int, connection_type: int = 3):
    import snap7

    try:
        area_db = snap7.Area.DB
    except AttributeError:
        from snap7.types import Areas  # type: ignore[import-untyped]

        area_db = Areas.DB

    client = snap7.client.Client()
    # Smart200: PG(1) 常被 reset；OP(2)/Basic(3) 可用
    client.set_connection_type(connection_type)
    print(
        f"Connecting to {host}:{port} rack={rack} slot={slot} "
        f"conn_type={connection_type} ..."
    )
    client.connect(host, rack, slot, port)
    if not client.get_connected():
        raise RuntimeError("snap7 connect returned but get_connected() is False")
    print("OK: connected")
    return client, area_db


def main() -> int:
    parser = argparse.ArgumentParser(description="Test Smart200 DB2 PLC protocol")
    parser.add_argument("--host", default="192.168.2.1")
    parser.add_argument("--rack", type=int, default=0)
    parser.add_argument("--slot", type=int, default=1, help="S7-200 SMART 通常为 1")
    parser.add_argument("--port", type=int, default=102)
    parser.add_argument(
        "--conn-type",
        type=int,
        default=3,
        help="snap7 connection type: 1=PG 2=OP 3=Basic（Smart200 推荐 3）",
    )
    parser.add_argument(
        "--heartbeat-sec",
        type=float,
        default=4.0,
        help="观察心跳变化的秒数（协议：每秒+1，连续3秒不变则异常）",
    )
    parser.add_argument(
        "--write-heartbeat",
        action="store_true",
        help="将 DBDW518 镜像写回 DBDW522（视觉在线心跳）",
    )
    parser.add_argument(
        "--test-result-write",
        action="store_true",
        help="写入结果码 1~4 到 DBDW478 并读回验证（结束后清 0）",
    )
    parser.add_argument(
        "--clear-result",
        action="store_true",
        help="测试结束时将 DBDW478 写 0",
    )
    args = parser.parse_args()

    candidates = [(args.rack, args.slot)]
    for rack, slot in ((0, 1), (0, 0), (0, 2)):
        if (rack, slot) not in candidates:
            candidates.append((rack, slot))

    client = None
    area_db = None
    last_error: Exception | None = None
    for rack, slot in candidates:
        try:
            client, area_db = try_connect(
                args.host, rack, slot, args.port, connection_type=args.conn_type
            )
            print(f"Using rack={rack} slot={slot}")
            break
        except Exception as exc:
            last_error = exc
            print(f"  failed rack={rack} slot={slot}: {exc}")

    if client is None or area_db is None:
        print(f"FATAL: cannot connect to PLC: {last_error}")
        return 1

    exit_code = 0
    try:
        print("\n=== Read DB2 snapshot ===")
        snap = read_db2_snapshot(client, area_db)
        print_snapshot(snap)

        print(f"\n=== Heartbeat watch ({args.heartbeat_sec:.1f}s) ===")
        start = time.monotonic()
        first_hb = snap.heartbeat
        last_hb = first_hb
        changed = False
        samples = [first_hb]
        while time.monotonic() - start < args.heartbeat_sec:
            time.sleep(0.5)
            snap = read_db2_snapshot(client, area_db)
            samples.append(snap.heartbeat)
            if snap.heartbeat != last_hb:
                print(f"  heartbeat changed: {last_hb} -> {snap.heartbeat}")
                last_hb = snap.heartbeat
                changed = True

        if changed:
            print(f"OK: heartbeat alive (first={first_hb}, last={last_hb})")
        else:
            print(
                f"WARN: heartbeat unchanged for {args.heartbeat_sec:.1f}s "
                f"(value={first_hb}). PLC 心跳逻辑可能未运行，但不影响基本读写。"
            )

        if args.write_heartbeat:
            print("\n=== Write heartbeat echo DBDW522 ===")
            snap = read_db2_snapshot(client, area_db)
            payload = struct.pack(">I", int(snap.heartbeat) & 0xFFFFFFFF)
            client.write_area(area_db, DB_NUMBER, OFFSET_HEARTBEAT_ECHO, payload)
            time.sleep(0.2)
            snap2 = read_db2_snapshot(client, area_db)
            if snap2.heartbeat_echo == snap.heartbeat:
                print(f"OK: wrote DBDW522={snap.heartbeat}, readback={snap2.heartbeat_echo}")
            else:
                print(
                    f"WARN: write DBDW522={snap.heartbeat}, "
                    f"readback={snap2.heartbeat_echo}"
                )

        if args.test_result_write:
            print("\n=== Test result write DBDW478 (codes 0-4) ===")
            ok = True
            for code in (0, 1, 2, 3, 4, 0):
                client.write_area(
                    area_db, DB_NUMBER, OFFSET_RESULT, struct.pack(">I", code)
                )
                time.sleep(0.15)
                snap = read_db2_snapshot(client, area_db)
                status = "OK" if snap.result == code else "FAIL"
                print(f"  write {code} -> read {snap.result} [{status}]")
                if snap.result != code:
                    ok = False
                    exit_code = 1
            if ok:
                print("OK: result code R/W verified")

        if args.clear_result:
            print("\n=== Clear result DBDW478=0 ===")
            client.write_area(area_db, DB_NUMBER, OFFSET_RESULT, struct.pack(">I", 0))
            snap = read_db2_snapshot(client, area_db)
            print(f"DBDW478 now={snap.result}")

        print("\n=== Final snapshot ===")
        print_snapshot(read_db2_snapshot(client, area_db))

        if exit_code == 0:
            print("\nPASS: PLC S7 connection and DB2 access OK.")
        else:
            print(f"\nFAIL: see errors above (exit={exit_code}).")
        return exit_code
    except Exception as exc:
        print(f"FATAL during I/O: {exc}")
        return 1
    finally:
        try:
            client.disconnect()
        except Exception:
            pass
        print("Disconnected.")


if __name__ == "__main__":
    raise SystemExit(main())
