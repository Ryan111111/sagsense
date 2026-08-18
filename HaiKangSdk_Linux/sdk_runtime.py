"""Shared MVS SDK initialize/finalize lifecycle for multi-camera use."""

from __future__ import annotations

import threading

from sdk_loader import import_mv_sdk

mv = import_mv_sdk()

_lock = threading.Lock()
_ref_count = 0


def acquire_sdk() -> None:
    global _ref_count
    with _lock:
        if _ref_count == 0:
            ret = mv.MvCamera.MV_CC_Initialize()
            if ret != 0:
                raise RuntimeError(f"MV_CC_Initialize failed: 0x{ret:x}")
        _ref_count += 1


def release_sdk() -> None:
    global _ref_count
    with _lock:
        if _ref_count <= 0:
            return
        _ref_count -= 1
        if _ref_count == 0:
            mv.MvCamera.MV_CC_Finalize()
