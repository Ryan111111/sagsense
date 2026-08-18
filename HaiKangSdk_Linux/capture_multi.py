#!/usr/bin/env python3
"""Grab frames from multiple Hikrobot cameras on the same host/switch."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from hik_camera import (
    DeviceInfo,
    HikCamera,
    connection_diagnostics,
    format_device_debug,
)

DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "output"


@dataclass
class CameraSession:
    camera: HikCamera
    device: DeviceInfo
    output_dir: Path


@dataclass
class RoundTiming:
    grab_wall_s: float
    save_wall_s: float


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Grab images from multiple Hikrobot cameras connected via switch."
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List connected cameras and exit",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Use all enumerated cameras",
    )
    parser.add_argument(
        "--indices",
        type=str,
        default="",
        help="Comma-separated discovery indices (snapshotted at startup; prefer --serials)",
    )
    parser.add_argument(
        "--serials",
        type=str,
        default="",
        help="Comma-separated serial numbers (preferred over indices)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Output directory (default: {DEFAULT_OUTPUT_DIR})",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=100,
        help="Number of synchronized grab rounds (default: 100)",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=0.0,
        help="Seconds between grab rounds (default: 0)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=5000,
        help="GetImageBuffer timeout in milliseconds (default: 5000)",
    )
    parser.add_argument(
        "--exposure",
        type=float,
        default=None,
        help="Exposure time in microseconds for all cameras",
    )
    parser.add_argument(
        "--parallel-grab",
        action="store_true",
        help="Grab frames from ALL cameras in parallel (may cause GigE packet loss)",
    )
    parser.add_argument(
        "--grab-parallel",
        type=int,
        default=0,
        metavar="N",
        help=(
            "Group size for parallel grab while all cameras stay open (e.g. 2 = 2+2+1 for "
            "5 cameras). Implies software trigger and no per-round open/close."
        ),
    )
    parser.add_argument(
        "--software-trigger",
        action=argparse.BooleanOptionalAction,
        default=True,
        help=(
            "Use software trigger (default: enabled). "
            "Cameras wait for trigger without streaming until triggered."
        ),
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=0,
        help=(
            "Max cameras opened in parallel (default: 0 = all at once). "
            "Use 3 when opening more than 3 GigE cameras on one NIC."
        ),
    )
    parser.add_argument(
        "--open-delay",
        type=float,
        default=0.1,
        help="Seconds to wait between opening each camera (default: 0.1)",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Show one preview window per camera (press q to quit)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug logging",
    )
    return parser


def configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level, format="%(levelname)s: %(message)s")


def list_devices() -> int:
    devices = HikCamera.list_devices()
    if not devices:
        print("No camera found.")
        print(connection_diagnostics())
        return 1

    print(f"Found {len(devices)} camera(s):")
    for device in devices:
        print(format_device_debug(device, prefix=""))
    return 0


def _print_line(message: str = "") -> None:
    print(message, flush=True)


def print_discovery_debug(devices: list[DeviceInfo]) -> None:
    _print_line(f"=== Discovered {len(devices)} camera(s) ===")
    for device in devices:
        _print_line(format_device_debug(device, prefix=""))
    _print_line(connection_diagnostics())
    _print_line()


def find_device_by_serial(
    devices: list[DeviceInfo], serial: str
) -> DeviceInfo | None:
    for device in devices:
        if device.serial_number == serial:
            return device
    return None


def resolve_target_devices(
    args: argparse.Namespace, discovered: list[DeviceInfo]
) -> list[DeviceInfo]:
    serials = parse_serials(args.serials)
    if serials:
        targets: list[DeviceInfo] = []
        for serial in serials:
            device = find_device_by_serial(discovered, serial)
            if device is None:
                raise ValueError(f"Camera with serial {serial!r} not found")
            targets.append(device)
        return targets

    indices = parse_indices(args.indices)
    if args.all or (not indices and not serials):
        return list(discovered)

    targets = []
    for index in indices:
        if index < 0 or index >= len(discovered):
            raise IndexError(
                f"Device index {index} out of range "
                f"(found {len(discovered)} camera(s))"
            )
        targets.append(discovered[index])
    return targets


def create_camera_from_device(device: DeviceInfo) -> HikCamera:
    if device.transport == "GigE" and device.ip_address and device.net_export_ip:
        return HikCamera(
            camera_ip=device.ip_address,
            net_export_ip=device.net_export_ip,
        )
    return HikCamera(serial_number=device.serial_number)


def camera_storage_dir(base: Path, device: DeviceInfo) -> Path:
    if device.ip_address:
        return base / device.ip_address
    if device.serial_number:
        return base / device.serial_number
    return base / f"cam{device.index}"


def camera_label(device: DeviceInfo) -> str:
    if device.ip_address:
        return device.ip_address
    if device.serial_number:
        return device.serial_number
    return f"cam{device.index}"


def open_sessions(
    devices: list[DeviceInfo],
    *,
    exposure_us: float | None,
    gain: float | None = None,
    pixel_format: int | None = None,
    output_root: Path | None = None,
    open_delay_s: float,
    stagger_offset: int = 0,
    start_stream: bool = True,
    software_trigger: bool = False,
    exposure_by_ip: dict[str, tuple[float, float]] | None = None,
    warmup_frames: int | None = None,
) -> list[CameraSession]:
    storage_root = output_root if output_root is not None else Path(".")
    sessions: list[CameraSession] = []
    for offset, device in enumerate(devices):
        camera = create_camera_from_device(device)
        cam_exposure = exposure_us
        cam_gain = gain
        if exposure_by_ip is not None:
            ip = device.ip_address
            if not ip or ip not in exposure_by_ip:
                raise RuntimeError(f"Missing exposure config for camera {camera_label(device)}")
            cam_exposure, cam_gain = exposure_by_ip[ip]
        open_camera_with_debug(
            camera,
            device,
            exposure_us=cam_exposure,
            gain=cam_gain,
            pixel_format=pixel_format,
            gige_stagger_index=stagger_offset + offset,
            software_trigger=software_trigger,
        )
        if start_stream:
            if warmup_frames is not None:
                camera.start_grabbing(warmup_frames=warmup_frames)
            else:
                default_warmup = 0 if software_trigger else None
                camera.start_grabbing(warmup_frames=default_warmup)
        sessions.append(
            CameraSession(
                camera=camera,
                device=device,
                output_dir=camera_storage_dir(storage_root, device),
            )
        )
        if open_delay_s > 0:
            time.sleep(open_delay_s)
    return sessions


def close_sessions(sessions: list[CameraSession]) -> None:
    for session in sessions:
        session.camera.close()


def _grab_session_frame(
    session: CameraSession,
    *,
    timeout_ms: int,
    software_trigger: bool,
) -> np.ndarray:
    if software_trigger:
        session.camera.trigger_software()
    return session.camera.grab_bgr(timeout_ms=timeout_ms, auto_start=False)


def _grab_sessions_parallel(
    group: list[CameraSession],
    *,
    timeout_ms: int,
    software_trigger: bool,
) -> list[tuple[CameraSession, np.ndarray]]:
    if len(group) == 1:
        session = group[0]
        return [(session, _grab_session_frame(session, timeout_ms=timeout_ms, software_trigger=software_trigger))]

    pending: list[tuple[CameraSession, np.ndarray]] = []
    with ThreadPoolExecutor(max_workers=len(group)) as executor:
        futures = {
            executor.submit(
                _grab_session_frame,
                session,
                timeout_ms=timeout_ms,
                software_trigger=software_trigger,
            ): session
            for session in group
        }
        for future in as_completed(futures):
            pending.append((futures[future], future.result()))
    return pending


def grab_sessions_grouped_frames(
    sessions: list[CameraSession],
    *,
    grab_parallel: int,
    timeout_ms: int,
    software_trigger: bool = True,
) -> dict[str, np.ndarray]:
    """Grab one frame per session using grouped parallel grab (e.g. 2+2+1).

    Returns:
        Mapping of camera IP (or serial if no IP) to BGR image arrays.
    """
    frames: dict[str, np.ndarray] = {}
    for group in split_groups(sessions, grab_parallel):
        for session, frame in _grab_sessions_parallel(
            group,
            timeout_ms=timeout_ms,
            software_trigger=software_trigger,
        ):
            frames[camera_label(session.device)] = frame
    return frames


def grab_sessions_serial_frames(
    sessions: list[CameraSession],
    *,
    timeout_ms: int,
    software_trigger: bool = True,
) -> dict[str, np.ndarray]:
    """Grab one frame per session sequentially (one camera at a time).

    Returns:
        Mapping of camera IP (or serial if no IP) to BGR image arrays.
    """
    frames: dict[str, np.ndarray] = {}
    for session in sessions:
        frame = _grab_session_frame(
            session,
            timeout_ms=timeout_ms,
            software_trigger=software_trigger,
        )
        frames[camera_label(session.device)] = frame
    return frames


def grab_round_grouped(
    sessions: list[CameraSession],
    *,
    round_index: int,
    timeout_ms: int,
    grab_parallel: int,
    software_trigger: bool,
    verbose_groups: bool = True,
) -> RoundTiming:
    groups = split_groups(sessions, grab_parallel)
    pending: list[tuple[CameraSession, np.ndarray]] = []

    grab_start = time.perf_counter()
    for group_index, group in enumerate(groups):
        if verbose_groups and len(groups) > 1:
            labels = ", ".join(camera_label(session.device) for session in group)
            _print_line(
                f"  round {round_index + 1}, group {group_index + 1}/{len(groups)}: "
                f"{labels}"
            )
        pending.extend(
            _grab_sessions_parallel(
                group,
                timeout_ms=timeout_ms,
                software_trigger=software_trigger,
            )
        )
    grab_wall_s = time.perf_counter() - grab_start

    save_start = time.perf_counter()
    for session, frame in pending:
        label = camera_label(session.device)
        output_path = save_frame(frame, session.output_dir, round_index)
        _print_line(f"[{label}] Saved {output_path}")
    save_wall_s = time.perf_counter() - save_start

    return RoundTiming(grab_wall_s=grab_wall_s, save_wall_s=save_wall_s)


def grab_round(
    sessions: list[CameraSession],
    *,
    round_index: int,
    timeout_ms: int,
    parallel_grab: bool,
    software_trigger: bool = False,
) -> RoundTiming:
    pending: list[tuple[CameraSession, np.ndarray]] = []

    grab_start = time.perf_counter()
    if parallel_grab and len(sessions) > 1:
        futures = {}
        with ThreadPoolExecutor(max_workers=len(sessions)) as executor:
            for session in sessions:
                label = camera_label(session.device)
                future = executor.submit(session.camera.grab_bgr, timeout_ms)
                futures[future] = (session, label)

            for future in as_completed(futures):
                session, label = futures[future]
                pending.append((session, future.result()))
    elif software_trigger:
        for session in sessions:
            session.camera.trigger_software()
            frame = session.camera.grab_bgr(
                timeout_ms=timeout_ms,
                auto_start=False,
            )
            pending.append((session, frame))
    else:
        for session in sessions:
            session.camera.start_grabbing(warmup_frames=0)
            try:
                frame = session.camera.grab_bgr(
                    timeout_ms=timeout_ms,
                    auto_start=False,
                )
            finally:
                session.camera.stop_grabbing()
            pending.append((session, frame))
    grab_wall_s = time.perf_counter() - grab_start

    save_start = time.perf_counter()
    for session, frame in pending:
        label = camera_label(session.device)
        output_path = save_frame(frame, session.output_dir, round_index)
        _print_line(f"[{label}] Saved {output_path}")
    save_wall_s = time.perf_counter() - save_start

    return RoundTiming(grab_wall_s=grab_wall_s, save_wall_s=save_wall_s)


def open_camera_with_debug(
    camera: HikCamera,
    device: DeviceInfo | None,
    *,
    exposure_us: float | None,
    gain: float | None = None,
    pixel_format: int | None = None,
    gige_stagger_index: int = 0,
    software_trigger: bool = False,
) -> None:
    label = camera_label(device) if device else (
        camera.serial_number or f"index {camera.device_index}"
    )
    _print_line(f"--- Opening camera {label} ---")
    _print_line(f"  connect mode: {camera.describe_connect_mode()}")
    if device is not None:
        _print_line(format_device_debug(device, prefix="  "))
    try:
        camera.open(
            exposure_us=exposure_us,
            gain=gain,
            pixel_format=pixel_format,
            gige_stagger_index=gige_stagger_index,
            software_trigger=software_trigger,
        )
    except RuntimeError as exc:
        _print_line(f"  FAILED: {exc}")
        if device is not None and device.host_ip and device.host_ip != "0.0.0.0":
            _print_line(
                f"  hint: host ip {device.host_ip} is already bound; "
                "close MVS client or the other program first."
            )
        raise
    _print_line(f"  OK: opened {label}")


def parse_indices(raw: str) -> list[int]:
    if not raw.strip():
        return []
    return [int(item.strip()) for item in raw.split(",") if item.strip()]


def parse_serials(raw: str) -> list[str]:
    if not raw.strip():
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def save_frame(frame, output_dir: Path, round_index: int) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    output_path = output_dir / f"capture_{timestamp}_{round_index:04d}.jpg"
    if not cv2.imwrite(str(output_path), frame):
        raise RuntimeError(f"Failed to write image: {output_path}")
    return output_path


def print_timing_summary(
    *,
    camera_count: int,
    round_count: int,
    total_frames: int,
    non_save_elapsed_s: float,
    grab_only_elapsed_s: float,
    save_only_elapsed_s: float,
    wall_elapsed_s: float,
    round_non_save_times_s: list[float],
    batch_size: int,
    grab_parallel: int = 0,
    setup_elapsed_s: float = 0.0,
    interval_elapsed_s: float = 0.0,
) -> None:
    overhead_elapsed_s = max(non_save_elapsed_s - grab_only_elapsed_s, 0.0)
    avg_non_save_round_ms = (
        non_save_elapsed_s / round_count * 1000 if round_count else 0.0
    )
    avg_save_round_ms = (
        save_only_elapsed_s / round_count * 1000 if round_count else 0.0
    )
    avg_non_save_frame_ms = (
        non_save_elapsed_s / total_frames * 1000 if total_frames else 0.0
    )
    avg_grab_frame_ms = (
        grab_only_elapsed_s / total_frames * 1000 if total_frames else 0.0
    )
    min_non_save_round_ms = (
        min(round_non_save_times_s) * 1000 if round_non_save_times_s else 0.0
    )
    max_non_save_round_ms = (
        max(round_non_save_times_s) * 1000 if round_non_save_times_s else 0.0
    )

    print()
    print("=== Timing Summary ===")
    print(f"Cameras:              {camera_count}")
    if grab_parallel and grab_parallel < camera_count:
        print(f"Grab parallel:        {grab_parallel}  (grouped, all cameras stay open)")
    elif batch_size and batch_size < camera_count:
        print(f"Batch size:           {batch_size}")
    print(f"Grab rounds:          {round_count}")
    print(f"Total frames saved:   {total_frames}")
    print(
        f"Non-save elapsed:     {non_save_elapsed_s:.3f} s  "
        "(含开流/关流/抓图/延时，不含存图)"
    )
    print(f"  Grab-only:          {grab_only_elapsed_s:.3f} s")
    print(
        f"  Overhead:           {overhead_elapsed_s:.3f} s  "
        "(开流/关流/延时等，不含抓图与存图)"
    )
    if setup_elapsed_s > 0:
        print(f"  Setup (pre-round):  {setup_elapsed_s:.3f} s")
    if interval_elapsed_s > 0:
        print(f"  Interval (between): {interval_elapsed_s:.3f} s")
    print(f"Save-only elapsed:    {save_only_elapsed_s:.3f} s")
    print(f"Wall elapsed:         {wall_elapsed_s:.3f} s  (含存图)")
    print(
        f"Avg non-save/round:   {avg_non_save_round_ms:.2f} ms  "
        "(含开流/关流/抓图/延时，不含存图)"
    )
    print(f"Avg save/round:       {avg_save_round_ms:.2f} ms")
    print(f"Avg non-save/frame:   {avg_non_save_frame_ms:.2f} ms")
    print(f"Avg grab/frame:       {avg_grab_frame_ms:.2f} ms  (仅抓图)")
    print(
        f"Non-save round min/max: "
        f"{min_non_save_round_ms:.2f} / {max_non_save_round_ms:.2f} ms"
    )


def split_groups(items: list, group_size: int) -> list[list]:
    if group_size <= 0 or group_size >= len(items):
        return [items]
    return [
        items[offset : offset + group_size]
        for offset in range(0, len(items), group_size)
    ]


def split_batches(devices: list[DeviceInfo], batch_size: int) -> list[list[DeviceInfo]]:
    return split_groups(devices, batch_size)


def run_preview(sessions: list[CameraSession], timeout_ms: int) -> int:
    labels = [camera_label(session.device) for session in sessions]
    print("Preview started. Press 'q' to quit.")
    while True:
        for session, label in zip(sessions, labels):
            frame = session.camera.grab_bgr(timeout_ms=timeout_ms)
            preview = frame
            height, width = preview.shape[:2]
            if max(height, width) > 960:
                scale = 960 / max(height, width)
                preview = cv2.resize(
                    preview,
                    (int(width * scale), int(height * scale)),
                    interpolation=cv2.INTER_AREA,
                )
            cv2.imshow(f"HikCamera Preview - {label}", preview)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cv2.destroyAllWindows()
    return 0


def run_capture(args: argparse.Namespace) -> int:
    discovered = HikCamera.list_devices()
    if not discovered:
        raise RuntimeError(
            "No camera found. Close MVS client and check connection.\n"
            + connection_diagnostics()
        )

    print_discovery_debug(discovered)
    target_devices = resolve_target_devices(args, discovered)
    use_grouped_grab = args.grab_parallel > 0
    batch_size = args.batch_size if args.batch_size > 0 else len(target_devices)
    batches = split_batches(target_devices, batch_size)
    use_batching = len(batches) > 1 and not use_grouped_grab

    if use_grouped_grab and args.parallel_grab:
        raise ValueError("--grab-parallel and --parallel-grab cannot be used together")
    if use_grouped_grab and args.grab_parallel > len(target_devices):
        raise ValueError(
            f"--grab-parallel ({args.grab_parallel}) exceeds camera count "
            f"({len(target_devices)})"
        )

    if use_grouped_grab:
        groups = split_groups(list(range(len(target_devices))), args.grab_parallel)
        group_sizes = "+".join(str(len(group)) for group in groups)
        _print_line(
            f"Grab mode: grouped parallel (--grab-parallel {args.grab_parallel}), "
            f"{len(target_devices)} camera(s) stay open, "
            f"{len(groups)} group(s)/round ({group_sizes})."
        )
        _print_line(
            "Software trigger is recommended (default) so at most "
            f"{args.grab_parallel} camera(s) transmit per group."
        )
        _print_line()
    elif use_batching:
        _print_line(
            f"Using batch capture: {len(target_devices)} camera(s) in "
            f"{len(batches)} batch(es) of up to {batch_size}."
        )
        _print_line()

    use_software_trigger = args.software_trigger and (
        not args.parallel_grab or use_grouped_grab
    )
    if not use_grouped_grab:
        if use_software_trigger:
            _print_line(
                "Grab mode: software trigger (one triggered frame at a time, "
                "no repeated start/stop stream)."
            )
            _print_line("Use --no-software-trigger to fall back to stream start/stop.")
            _print_line()
        elif not args.parallel_grab:
            _print_line(
                "Grab mode: sequential stream (one camera streaming at a time, "
                "reduces GigE packet loss)."
            )
            _print_line("Use --parallel-grab to grab multiple cameras simultaneously.")
            _print_line()

    round_non_save_times_s: list[float] = []
    non_save_elapsed_s = 0.0
    grab_only_elapsed_s = 0.0
    save_only_elapsed_s = 0.0
    setup_elapsed_s = 0.0
    interval_elapsed_s = 0.0
    total_frames = 0
    wall_start = time.perf_counter()
    sessions: list[CameraSession] = []

    try:
        if args.preview:
            if use_batching or use_grouped_grab:
                raise RuntimeError(
                    "Preview mode does not support --batch-size or --grab-parallel yet."
                )
            sessions = open_sessions(
                target_devices,
                exposure_us=args.exposure,
                output_root=args.output,
                open_delay_s=args.open_delay,
                start_stream=True,
            )
            return run_preview(sessions, timeout_ms=args.timeout)

        start_stream_on_open = args.parallel_grab or use_software_trigger or use_grouped_grab
        if not use_batching:
            setup_start = time.perf_counter()
            sessions = open_sessions(
                target_devices,
                exposure_us=args.exposure,
                output_root=args.output,
                open_delay_s=args.open_delay,
                start_stream=start_stream_on_open,
                software_trigger=use_software_trigger,
            )
            setup_elapsed_s = time.perf_counter() - setup_start

        for round_index in range(args.count):
            round_start = time.perf_counter()
            round_grab_s = 0.0
            round_save_s = 0.0
            if use_grouped_grab:
                timing = grab_round_grouped(
                    sessions,
                    round_index=round_index,
                    timeout_ms=args.timeout,
                    grab_parallel=args.grab_parallel,
                    software_trigger=use_software_trigger,
                    verbose_groups=len(target_devices) > args.grab_parallel,
                )
                round_grab_s = timing.grab_wall_s
                round_save_s = timing.save_wall_s
            elif use_batching:
                batch_stagger = 0
                for batch_index, batch in enumerate(batches):
                    _print_line(
                        f"Round {round_index + 1}/{args.count}, "
                        f"batch {batch_index + 1}/{len(batches)} "
                        f"({len(batch)} camera(s))"
                    )
                    batch_sessions = open_sessions(
                        batch,
                        exposure_us=args.exposure,
                        output_root=args.output,
                        open_delay_s=args.open_delay,
                        stagger_offset=batch_stagger,
                        start_stream=start_stream_on_open,
                        software_trigger=use_software_trigger,
                    )
                    batch_stagger += len(batch)
                    try:
                        timing = grab_round(
                            batch_sessions,
                            round_index=round_index,
                            timeout_ms=args.timeout,
                            parallel_grab=args.parallel_grab,
                            software_trigger=use_software_trigger,
                        )
                    finally:
                        close_sessions(batch_sessions)
                    round_grab_s += timing.grab_wall_s
                    round_save_s += timing.save_wall_s
            else:
                timing = grab_round(
                    sessions,
                    round_index=round_index,
                    timeout_ms=args.timeout,
                    parallel_grab=args.parallel_grab,
                    software_trigger=use_software_trigger,
                )
                round_grab_s = timing.grab_wall_s
                round_save_s = timing.save_wall_s

            round_non_save_s = time.perf_counter() - round_start - round_save_s
            round_non_save_times_s.append(round_non_save_s)
            non_save_elapsed_s += round_non_save_s
            grab_only_elapsed_s += round_grab_s
            save_only_elapsed_s += round_save_s
            total_frames += len(target_devices)

            if round_index + 1 < args.count and args.interval > 0:
                interval_start = time.perf_counter()
                time.sleep(args.interval)
                interval_elapsed_s += time.perf_counter() - interval_start

        non_save_elapsed_s += setup_elapsed_s
        wall_elapsed_s = time.perf_counter() - wall_start
        print_timing_summary(
            camera_count=len(target_devices),
            round_count=args.count,
            total_frames=total_frames,
            non_save_elapsed_s=non_save_elapsed_s,
            grab_only_elapsed_s=grab_only_elapsed_s,
            save_only_elapsed_s=save_only_elapsed_s,
            wall_elapsed_s=wall_elapsed_s,
            round_non_save_times_s=round_non_save_times_s,
            batch_size=batch_size if use_batching else 0,
            grab_parallel=args.grab_parallel if use_grouped_grab else 0,
            setup_elapsed_s=setup_elapsed_s,
            interval_elapsed_s=interval_elapsed_s,
        )
    finally:
        close_sessions(sessions)

    return 0


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    configure_logging(args.verbose)

    if args.list:
        return list_devices()

    try:
        return run_capture(args)
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 2
    except Exception as exc:
        logging.exception("%s", exc)
        print()
        print("=== Troubleshooting ===")
        print(connection_diagnostics())
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
