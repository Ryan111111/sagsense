#!/usr/bin/env python3
"""Capture images from Hikrobot industrial cameras (e.g. MV-CS200-10GC)."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2

from hik_camera import HikCamera, PIXEL_FORMAT_RGB8

DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "output"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Grab images from Hikrobot MVS cameras (MV-CS200-10GC and others)."
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List connected cameras and exit",
    )
    parser.add_argument(
        "--device-index",
        type=int,
        default=0,
        help="Camera index from --list (default: 0)",
    )
    parser.add_argument(
        "--camera-ip",
        default=None,
        help="GigE camera IP for direct connect (bypasses auto-discovery)",
    )
    parser.add_argument(
        "--net-export-ip",
        default=None,
        help="PC NIC IP on the same subnet as the camera",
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
        default=1,
        help="Number of frames to save (default: 1)",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=0.0,
        help="Seconds between saved frames (default: 0)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=5000,
        help="GetImageBuffer max wait in ms if a frame is not ready (default: 5000; not inter-frame delay)",
    )
    parser.add_argument(
        "--exposure",
        type=float,
        default=None,
        help="Exposure time in microseconds",
    )
    parser.add_argument(
        "--rgb8",
        action="store_true",
        help="Request RGB8 pixel format from camera before grabbing",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Show live preview window (press q to quit)",
    )
    parser.add_argument(
        "--bench",
        action="store_true",
        help="Benchmark mode: start stream then grab N frames and report timing",
    )
    parser.add_argument(
        "--bench-frames",
        type=int,
        default=50,
        help="Frames to grab in --bench mode (default: 50)",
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


def list_devices(verbose: bool = False) -> int:
    devices = HikCamera.list_devices()
    if not devices:
        print("No camera found.")
        if verbose:
            from hik_camera import _connection_diagnostics

            print(_connection_diagnostics())
        return 1

    for device in devices:
        ip_part = f", ip={device.ip_address}" if device.ip_address else ""
        print(
            f"[{device.index}] {device.model_name} "
            f"({device.transport}, sn={device.serial_number}{ip_part})"
        )
    return 0


def build_camera(args: argparse.Namespace) -> HikCamera:
    return HikCamera(
        device_index=args.device_index,
        camera_ip=args.camera_ip,
        net_export_ip=args.net_export_ip,
    )


def save_frame(frame, output_dir: Path, index: int) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    output_path = output_dir / f"capture_{timestamp}_{index:04d}.jpg"
    if not cv2.imwrite(str(output_path), frame):
        raise RuntimeError(f"Failed to write image: {output_path}")
    return output_path


def run_benchmark(args: argparse.Namespace) -> int:
    frame_count = args.bench_frames
    if frame_count <= 0:
        raise ValueError("--bench-frames must be > 0")

    stream_times_s: list[float] = []
    convert_times_s: list[float] = []
    total_times_s: list[float] = []

    with build_camera(args) as camera:
        camera.open(
            exposure_us=args.exposure,
            pixel_format=PIXEL_FORMAT_RGB8 if args.rgb8 else None,
        )
        camera.start_grabbing(warmup_frames=0)

        label = camera.serial_number or f"device-index-{args.device_index}"
        if args.camera_ip:
            label = args.camera_ip
        print(
            f"Benchmark: {label}, frames={frame_count}, "
            f"GetImageBuffer timeout={args.timeout} ms (max wait per frame, not delay)"
        )
        print("Streaming started (warmup_frames=0). Grabbing back-to-back, no inter-frame sleep...")

        total_start = time.perf_counter()
        last_shape: tuple[int, int] | None = None
        for index in range(frame_count):
            stream_start = time.perf_counter()
            raw = camera.grab_raw(timeout_ms=args.timeout)
            stream_elapsed = time.perf_counter() - stream_start

            convert_start = time.perf_counter()
            frame = camera.raw_to_bgr(raw)
            convert_elapsed = time.perf_counter() - convert_start

            total_elapsed = stream_elapsed + convert_elapsed
            stream_times_s.append(stream_elapsed)
            convert_times_s.append(convert_elapsed)
            total_times_s.append(total_elapsed)
            last_shape = (frame.shape[1], frame.shape[0])

            if args.verbose and (index < 5 or index + 1 == frame_count):
                print(
                    f"  frame {index + 1:3d}: "
                    f"stream {stream_elapsed * 1000:.2f} ms, "
                    f"convert {convert_elapsed * 1000:.2f} ms, "
                    f"total {total_elapsed * 1000:.2f} ms "
                    f"({frame.shape[1]}x{frame.shape[0]})"
                )
        wall_elapsed_s = time.perf_counter() - total_start

    avg_stream_s = sum(stream_times_s) / len(stream_times_s)
    avg_convert_s = sum(convert_times_s) / len(convert_times_s)
    avg_total_s = sum(total_times_s) / len(total_times_s)

    print()
    print("Benchmark results (no save):")
    print(f"  Frames:                 {frame_count}")
    if last_shape is not None:
        print(f"  Resolution:             {last_shape[0]}x{last_shape[1]}")
    print(f"  Wall elapsed:           {wall_elapsed_s * 1000:.2f} ms ({wall_elapsed_s:.3f} s)")
    print(f"  Avg stream (grab_raw):  {avg_stream_s * 1000:.2f} ms  (~{1.0 / avg_stream_s:.2f} fps, compare with MVS)")
    print(f"  Avg convert -> BGR:     {avg_convert_s * 1000:.2f} ms")
    print(f"  Avg total:              {avg_total_s * 1000:.2f} ms  (~{1.0 / avg_total_s:.2f} fps end-to-end)")
    print(
        f"  Min / Max total:        "
        f"{min(total_times_s) * 1000:.2f} / {max(total_times_s) * 1000:.2f} ms"
    )
    return 0


def run_capture(args: argparse.Namespace) -> int:
    with build_camera(args) as camera:
        camera.open(
            exposure_us=args.exposure,
            pixel_format=PIXEL_FORMAT_RGB8 if args.rgb8 else None,
        )
        camera.start_grabbing()

        if args.preview:
            print("Preview started. Press 'q' to quit.")
            while True:
                frame = camera.grab_bgr(timeout_ms=args.timeout)
                preview = frame
                height, width = preview.shape[:2]
                if max(height, width) > 1280:
                    scale = 1280 / max(height, width)
                    preview = cv2.resize(
                        preview,
                        (int(width * scale), int(height * scale)),
                        interpolation=cv2.INTER_AREA,
                    )
                cv2.imshow("HikCamera Preview", preview)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
            cv2.destroyAllWindows()
            return 0

        for index in range(args.count):
            frame = camera.grab_bgr(timeout_ms=args.timeout)
            output_path = save_frame(frame, args.output, index)
            print(
                f"Saved {output_path} "
                f"({frame.shape[1]}x{frame.shape[0]}, channels={frame.shape[2]})"
            )
            if index + 1 < args.count and args.interval > 0:
                time.sleep(args.interval)

    return 0


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    configure_logging(args.verbose)

    if args.list:
        return list_devices(verbose=args.verbose)

    if args.bench:
        try:
            return run_benchmark(args)
        except FileNotFoundError as exc:
            print(exc, file=sys.stderr)
            return 2
        except Exception as exc:
            logging.exception("%s", exc)
            return 1

    try:
        return run_capture(args)
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 2
    except Exception as exc:
        logging.exception("%s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
