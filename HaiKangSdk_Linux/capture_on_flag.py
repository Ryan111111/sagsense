#!/usr/bin/env python3
"""Grab one round from all cameras when an external flag is set."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from camera_exposure_config import (
    DEFAULT_CAMERA_EXPOSURE_CONFIG,
    CameraExposureParams,
    load_camera_exposure_config,
    validate_camera_exposure_config,
)
from capture_multi import (
    CameraSession,
    camera_label,
    close_sessions,
    create_camera_from_device,
    grab_sessions_serial_frames,
    open_sessions,
    split_batches,
)
from hik_camera import DeviceInfo, HikCamera, PIXEL_FORMAT_BAYER_RG8

DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "output"
DEFAULT_OPEN_DELAY_S = 0.005
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FlagCaptureResult:
    """Result of one flag-triggered capture round."""

    frames: dict[str, np.ndarray]
    elapsed_s: float


def _discover_all_devices() -> list[DeviceInfo]:
    devices = HikCamera.list_devices()
    if not devices:
        raise RuntimeError("No camera found.")
    return devices


def _ip_key(device: DeviceInfo) -> str:
    if device.ip_address:
        return device.ip_address
    raise RuntimeError(
        f"Camera {device.serial_number!r} has no IP; "
        "FlagTriggeredCameraGroup requires GigE cameras with IP addresses."
    )


class FlagTriggeredCameraGroup:
    """Keep multiple cameras open and grab on demand in serial mode.

    On construction all cameras are opened and ``start_grabbing(warmup_frames=0)``
    is called once (no warmup discard). Call :meth:`grab_on_flag` with ``flag == 1``
    to capture one frame per camera sequentially (one camera at a time).
    Call :meth:`close` or leave the context manager to stop streams and release devices.
    """

    def __init__(
        self,
        *,
        open_delay_s: float = DEFAULT_OPEN_DELAY_S,
        timeout_ms: int = 5000,
        software_trigger: bool = True,
        devices: Optional[list[DeviceInfo]] = None,
        output_root: Optional[Path] = None,
        exposure_config_path: Path | str | None = None,
    ) -> None:
        self._timeout_ms = timeout_ms
        self._software_trigger = software_trigger
        self._devices = list(devices if devices is not None else _discover_all_devices())
        self._sessions: list[CameraSession] = []
        self._closed = False
        self._exposure_config_path = Path(
            exposure_config_path
            if exposure_config_path is not None
            else DEFAULT_CAMERA_EXPOSURE_CONFIG
        )

        if not self._devices:
            raise RuntimeError("No camera found.")

        try:
            exposure_config = load_camera_exposure_config(self._exposure_config_path)
        except FileNotFoundError as exc:
            raise RuntimeError(str(exc)) from exc
        except (OSError, ValueError, RuntimeError) as exc:
            raise RuntimeError(
                f"Failed to load camera exposure config from {self._exposure_config_path}: {exc}"
            ) from exc

        try:
            validate_camera_exposure_config(exposure_config, self._devices)
        except RuntimeError as exc:
            raise RuntimeError(str(exc)) from exc

        self._exposure_config = exposure_config
        exposure_by_ip = {
            ip: (params.exposure_us, params.gain)
            for ip, params in exposure_config.items()
        }

        logger.info(
            "Opening %d camera(s), serial grab, open_delay=%.3f s, exposure_config=%s, save=%s",
            len(self._devices),
            open_delay_s,
            self._exposure_config_path,
            output_root is not None,
        )
        for ip, params in sorted(exposure_config.items()):
            logger.info(
                "  [%s] exposure_us=%.0f gain=%.1f",
                ip,
                params.exposure_us,
                params.gain,
            )
        self._sessions = open_sessions(
            self._devices,
            exposure_us=None,
            pixel_format=PIXEL_FORMAT_BAYER_RG8,
            output_root=output_root,
            open_delay_s=open_delay_s,
            start_stream=True,
            software_trigger=software_trigger,
            exposure_by_ip=exposure_by_ip,
            warmup_frames=0,
        )

    @property
    def camera_count(self) -> int:
        return len(self._sessions)

    @property
    def is_open(self) -> bool:
        return bool(self._sessions) and not self._closed

    def grab_on_flag(
        self,
        flag: int,
        *,
        save: bool = False,
        output_dir: Path | str | None = None,
    ) -> FlagCaptureResult:
        """Capture one frame per camera when ``flag == 1``.

        By default frames are returned in memory only. Pass ``save=True`` to write JPG files.

        Returns:
            ``FlagCaptureResult`` with IP-keyed BGR frames and wall elapsed seconds.
            Empty frames and zero elapsed when ``flag != 1``.
        """
        if flag != 1:
            return FlagCaptureResult(frames={}, elapsed_s=0.0)
        self._ensure_open()

        started = time.perf_counter()
        raw_frames = grab_sessions_serial_frames(
            self._sessions,
            timeout_ms=self._timeout_ms,
            software_trigger=self._software_trigger,
        )
        elapsed_s = time.perf_counter() - started

        ip_frames: dict[str, np.ndarray] = {}
        for session in self._sessions:
            label = camera_label(session.device)
            if label not in raw_frames:
                raise RuntimeError(f"Missing frame for camera {label}")
            ip_frames[_ip_key(session.device)] = raw_frames[label]

        logger.info(
            "Captured %d frame(s) in %.3f s (serial)",
            len(ip_frames),
            elapsed_s,
        )
        if save and ip_frames:
            save_root = Path(output_dir) if output_dir is not None else DEFAULT_OUTPUT_DIR / "flag_capture"
            save_frames_by_ip(ip_frames, save_root)
        return FlagCaptureResult(frames=ip_frames, elapsed_s=elapsed_s)

    def close(self) -> None:
        if self._closed:
            return
        if self._sessions:
            logger.info("Closing %d camera session(s)", len(self._sessions))
            close_sessions(self._sessions)
            self._sessions = []
        self._closed = True

    def _ensure_open(self) -> None:
        if self._closed or not self._sessions:
            raise RuntimeError("FlagTriggeredCameraGroup is closed")

    def __enter__(self) -> FlagTriggeredCameraGroup:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass


def _open_and_grab_batch(
    batch: list[DeviceInfo],
    *,
    timeout_ms: int,
    stagger_offset: int,
    open_delay_s: float,
) -> dict[str, np.ndarray]:
    frames: dict[str, np.ndarray] = {}
    cameras: list[tuple[DeviceInfo, HikCamera]] = []

    try:
        for offset, device in enumerate(batch):
            camera = create_camera_from_device(device)
            camera.open(gige_stagger_index=stagger_offset + offset)
            camera.start_grabbing(warmup_frames=0)
            cameras.append((device, camera))
            if open_delay_s > 0:
                time.sleep(open_delay_s)

        for device, camera in cameras:
            key = camera_label(device)
            frames[key] = camera.grab_bgr(timeout_ms=timeout_ms)
    finally:
        for _, camera in cameras:
            camera.close()

    return frames


def grab_frames_on_flag(
    flag: int,
    *,
    batch_size: int = 3,
    timeout_ms: int = 5000,
    open_delay_s: float = 0.1,
    devices: Optional[list[DeviceInfo]] = None,
) -> dict[str, np.ndarray]:
    """Grab one frame per camera when ``flag == 1`` (one-shot open/close).

    For persistent streams use :class:`FlagTriggeredCameraGroup` instead.

    Returns:
        Mapping of camera IP (or serial if no IP) to BGR ``numpy`` image.
        Empty dict when ``flag != 1``.
    """
    if flag != 1:
        return {}

    target_devices = devices if devices is not None else _discover_all_devices()
    effective_batch_size = batch_size if batch_size > 0 else len(target_devices)
    batches = split_batches(target_devices, effective_batch_size)

    all_frames: dict[str, np.ndarray] = {}
    stagger_offset = 0
    for batch in batches:
        batch_frames = _open_and_grab_batch(
            batch,
            timeout_ms=timeout_ms,
            stagger_offset=stagger_offset,
            open_delay_s=open_delay_s,
        )
        all_frames.update(batch_frames)
        stagger_offset += len(batch)

    return all_frames


def save_frames_by_ip(
    frames: dict[str, np.ndarray],
    output_dir: Path,
    *,
    prefix: str = "capture",
) -> dict[str, Path]:
    """Save ``frames`` into ``output_dir/<ip>/`` and return saved paths."""
    output_dir = Path(output_dir)
    saved: dict[str, Path] = {}
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

    for ip, frame in frames.items():
        camera_dir = output_dir / ip
        camera_dir.mkdir(parents=True, exist_ok=True)
        output_path = camera_dir / f"{prefix}_{timestamp}.jpg"
        if not cv2.imwrite(str(output_path), frame):
            raise RuntimeError(f"Failed to write image: {output_path}")
        saved[ip] = output_path
        logger.info("Saved %s -> %s", ip, output_path)

    return saved


def run_interactive_test(
    *,
    open_delay_s: float = DEFAULT_OPEN_DELAY_S,
    timeout_ms: int = 5000,
    output_dir: Optional[Path] = None,
    exposure_config_path: Path | str | None = None,
) -> int:
    """Keyboard-driven test: Enter captures, ``q`` quits."""
    print("FlagTriggeredCameraGroup interactive test")
    print("  Enter  — capture one round (serial)")
    print("  q      — quit and close cameras")
    print()

    save_root = output_dir or (DEFAULT_OUTPUT_DIR / "flag_capture")
    round_index = 0

    try:
        with FlagTriggeredCameraGroup(
            open_delay_s=open_delay_s,
            timeout_ms=timeout_ms,
            exposure_config_path=exposure_config_path,
        ) as group:
            print(f"Ready: {group.camera_count} camera(s) streaming (no warmup).")
            while True:
                try:
                    line = input("> ").strip()
                except (EOFError, KeyboardInterrupt):
                    print()
                    break

                if line.lower() in {"q", "quit", "exit"}:
                    break
                if line != "":
                    print("Press Enter to capture, or q to quit.")
                    continue

                round_index += 1
                result = group.grab_on_flag(1, save=True, output_dir=save_root)
                print(
                    f"Round {round_index}: grabbed {len(result.frames)} frame(s) "
                    f"in {result.elapsed_s:.3f} s"
                )
                for ip, frame in sorted(result.frames.items()):
                    print(f"  [{ip}] shape={frame.shape}")
    except Exception as exc:
        logging.exception("%s", exc)
        return 1

    print("Cameras closed.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Grab all cameras when flag=1 and optionally save to disk."
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Keyboard test: Enter to capture with FlagTriggeredCameraGroup, q to quit",
    )
    parser.add_argument(
        "--flag",
        type=int,
        default=1,
        help="Capture when flag=1 (default: 1; ignored in --interactive mode)",
    )
    parser.add_argument(
        "--exposure-config",
        type=Path,
        default=DEFAULT_CAMERA_EXPOSURE_CONFIG,
        help=f"Per-camera exposure/gain JSON (default: {DEFAULT_CAMERA_EXPOSURE_CONFIG.name})",
    )
    parser.add_argument(
        "--open-delay",
        type=float,
        default=DEFAULT_OPEN_DELAY_S,
        help=f"Delay between opening cameras in seconds (default: {DEFAULT_OPEN_DELAY_S})",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=3,
        help="Max cameras opened per batch for one-shot mode (default: 3)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=5000,
        help="GetImageBuffer timeout in milliseconds (default: 5000)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_DIR / "flag_capture",
        help=f"Output root directory (default: {DEFAULT_OUTPUT_DIR / 'flag_capture'})",
    )
    parser.add_argument(
        "--save",
        action="store_true",
        help="Save captured frames to --output (default: memory only)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug logging",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s: %(message)s",
    )

    if args.interactive:
        return run_interactive_test(
            open_delay_s=args.open_delay,
            timeout_ms=args.timeout,
            output_dir=args.output,
            exposure_config_path=args.exposure_config,
        )

    print(f"flag={args.flag}")
    if args.flag != 1:
        print("flag != 1, skip capture.")
        return 0

    try:
        with FlagTriggeredCameraGroup(
            open_delay_s=args.open_delay,
            timeout_ms=args.timeout,
            output_root=args.output if args.save else None,
            exposure_config_path=args.exposure_config,
        ) as group:
            result = group.grab_on_flag(args.flag, save=args.save, output_dir=args.output)
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Grabbed {len(result.frames)} frame(s) in {result.elapsed_s:.3f} s:")
    for ip, frame in result.frames.items():
        print(f"  [{ip}] shape={frame.shape}")

    if args.save:
        print(f"Saved to {args.output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
