#!/usr/bin/env python3
"""Interactive exposure/gain tuning for multiple GigE cameras."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from camera_exposure_config import (
    DEFAULT_CAMERA_EXPOSURE_CONFIG,
    CameraExposureParams,
    load_camera_exposure_config,
    save_camera_exposure_config,
)
from capture_multi import create_camera_from_device
from hik_camera import DeviceInfo, HikCamera, connection_diagnostics

DEFAULT_EXPOSURE_US = 60000.0
DEFAULT_GAIN = 0.0
DEFAULT_OPEN_DELAY_S = 0.005
PREVIEW_MAX_EDGE = 1280
CANVAS_WIDTH = 1280
PANEL_HEIGHT = 118
SLIDER_TRACK_X = 220
SLIDER_TRACK_W = 900
SLIDER_TRACK_H = 14
SLIDER_HANDLE_R = 8
APPLY_DEBOUNCE_S = 0.06
EXPOSURE_STEP_US = 500
EXPOSURE_MAX_US = 1_000_000
GAIN_STEP = 0.1
SAVE_TOAST_DURATION_S = 2.5
logger = logging.getLogger(__name__)

PANEL_BG = (28, 28, 32)
PANEL_BORDER = (55, 55, 62)
TRACK_BG = (58, 58, 66)
TRACK_FILL = (72, 140, 255)
HANDLE_COLOR = (255, 255, 255)
HANDLE_BORDER = (180, 180, 190)
TEXT_COLOR = (220, 222, 228)
TEXT_MUTED = (130, 134, 145)
ACCENT_COLOR = (88, 210, 140)
TITLE_COLOR = (245, 247, 250)
TOAST_OK_BG = (32, 110, 62)
TOAST_OK_BORDER = (110, 220, 150)
FONT = cv2.FONT_HERSHEY_DUPLEX

_KEY_LEFT = frozenset({65361, 2, 2424832, 81})
_KEY_RIGHT = frozenset({65363, 3, 2555904, 83})
_KEY_UP = frozenset({65362, 0, 2490368, 82})
_KEY_DOWN = frozenset({65364, 1, 2621440, 84})


@dataclass
class TuneSession:
    device: DeviceInfo
    camera: HikCamera
    params: CameraExposureParams
    last_frame: np.ndarray | None = None

    @property
    def ip(self) -> str:
        if not self.device.ip_address:
            raise RuntimeError(f"Camera {self.device.serial_number} has no IP")
        return self.device.ip_address


@dataclass
class SliderState:
    key: str
    label: str
    y_center: int
    min_val: float
    max_val: float
    value: float
    decimals: int = 0


class CameraExposureTuner:
    """Tune exposure/gain per camera with live preview on one camera at a time."""

    def __init__(
        self,
        devices: list[DeviceInfo],
        *,
        config_path: Path = DEFAULT_CAMERA_EXPOSURE_CONFIG,
        initial_config: dict[str, CameraExposureParams] | None = None,
        open_delay_s: float = DEFAULT_OPEN_DELAY_S,
    ) -> None:
        if not devices:
            raise RuntimeError("No camera found.")

        self._config_path = config_path
        self._sessions: list[TuneSession] = []
        self._selected_index = 0
        self._window_name = "Camera Exposure Tune"
        self._params_dirty = False
        self._last_apply_time = 0.0
        self._save_toast_message = ""
        self._save_toast_until = 0.0
        self._focused_slider_key = "exposure"

        for offset, device in enumerate(devices):
            if not device.ip_address:
                raise RuntimeError(
                    f"Camera {device.serial_number} has no IP; tuning requires GigE IPs."
                )
            params = (initial_config or {}).get(
                device.ip_address,
                CameraExposureParams(
                    exposure_us=DEFAULT_EXPOSURE_US,
                    gain=DEFAULT_GAIN,
                ),
            )
            params = CameraExposureParams(
                exposure_us=min(
                    round(params.exposure_us / EXPOSURE_STEP_US) * EXPOSURE_STEP_US,
                    EXPOSURE_MAX_US,
                ),
                gain=params.gain,
            )
            camera = create_camera_from_device(device)
            camera.open(
                exposure_us=params.exposure_us,
                gain=params.gain,
                gige_stagger_index=offset,
                software_trigger=False,
            )
            self._sessions.append(TuneSession(device=device, camera=camera, params=params))
            if open_delay_s > 0:
                time.sleep(open_delay_s)

        self._activate_camera(0, initial=True)

    @property
    def sessions(self) -> list[TuneSession]:
        return list(self._sessions)

    @property
    def selected(self) -> TuneSession:
        return self._sessions[self._selected_index]

    def config_dict(self) -> dict[str, CameraExposureParams]:
        return {session.ip: session.params for session in self._sessions}

    def save_config(self) -> Path:
        config = self.config_dict()
        if not config:
            raise RuntimeError("No camera parameters to save.")
        path = save_camera_exposure_config(config, self._config_path)
        self._save_toast_message = f"保存成功  ->  {path.name}"
        self._save_toast_until = time.monotonic() + SAVE_TOAST_DURATION_S
        return path

    @staticmethod
    def _draw_text(
        canvas: np.ndarray,
        text: str,
        org: tuple[int, int],
        *,
        scale: float = 0.55,
        color: tuple[int, int, int] = TEXT_COLOR,
        thickness: int = 1,
        bold: bool = False,
    ) -> None:
        x, y = org
        if bold:
            cv2.putText(
                canvas,
                text,
                (x, y),
                FONT,
                scale,
                color,
                thickness + 1,
                cv2.LINE_AA,
            )
            return
        cv2.putText(canvas, text, (x + 1, y + 1), FONT, scale, (0, 0, 0), thickness + 1, cv2.LINE_AA)
        cv2.putText(canvas, text, org, FONT, scale, color, thickness, cv2.LINE_AA)

    def _quantize_exposure(self, value: float, min_val: float, max_val: float) -> float:
        capped_max = min(max_val, EXPOSURE_MAX_US)
        stepped = round(value / EXPOSURE_STEP_US) * EXPOSURE_STEP_US
        return float(max(min_val, min(capped_max, stepped)))

    def _quantize_gain(self, value: float, min_val: float, max_val: float) -> float:
        stepped = round(value / GAIN_STEP) * GAIN_STEP
        return round(max(min_val, min(max_val, stepped)), 1)

    @staticmethod
    def _decode_key(raw_key: int) -> str | int:
        if raw_key == -1:
            return -1
        if raw_key in _KEY_LEFT:
            return "left"
        if raw_key in _KEY_RIGHT:
            return "right"
        if raw_key in _KEY_UP:
            return "up"
        if raw_key in _KEY_DOWN:
            return "down"
        byte_key = raw_key & 0xFF
        if byte_key in (9,):
            return "tab"
        return byte_key

    def _step_slider(self, slider_key: str, direction: int) -> None:
        sliders = {slider.key: slider for slider in self._slider_states()}
        slider = sliders.get(slider_key)
        if slider is None:
            return

        if slider_key == "exposure":
            new_val = self._quantize_exposure(
                slider.value + direction * EXPOSURE_STEP_US,
                slider.min_val,
                slider.max_val,
            )
        else:
            new_val = self._quantize_gain(
                slider.value + direction * GAIN_STEP,
                slider.min_val,
                slider.max_val,
            )
        self._set_slider_value(slider_key, new_val)
        self._apply_params(force=True)

    def _toggle_focused_slider(self) -> None:
        self._focused_slider_key = (
            "gain" if self._focused_slider_key == "exposure" else "exposure"
        )

    def _activate_camera(self, index: int, *, initial: bool = False) -> None:
        if index < 0 or index >= len(self._sessions):
            return
        if not initial and index == self._selected_index:
            return

        prev = self._sessions[self._selected_index]
        prev.camera.stop_grabbing()

        self._selected_index = index
        session = self.selected
        session.camera.start_grabbing(warmup_frames=0)

    def _slider_states(self) -> list[SliderState]:
        session = self.selected
        exp_min, exp_max = session.camera.get_exposure_limits()
        exp_max = min(exp_max, EXPOSURE_MAX_US)
        gain_min, gain_max = session.camera.get_gain_limits()
        return [
            SliderState(
                key="exposure",
                label="Exposure (us)",
                y_center=58,
                min_val=exp_min,
                max_val=exp_max,
                value=min(session.params.exposure_us, exp_max),
                decimals=0,
            ),
            SliderState(
                key="gain",
                label="Gain (dB)",
                y_center=98,
                min_val=gain_min,
                max_val=gain_max,
                value=session.params.gain,
                decimals=1,
            ),
        ]

    def _value_to_x(self, slider: SliderState) -> int:
        span = slider.max_val - slider.min_val
        if span <= 0:
            return SLIDER_TRACK_X
        ratio = (slider.value - slider.min_val) / span
        ratio = max(0.0, min(1.0, ratio))
        return SLIDER_TRACK_X + int(round(ratio * SLIDER_TRACK_W))

    def _x_to_value(self, slider: SliderState, x: int) -> float:
        ratio = (x - SLIDER_TRACK_X) / SLIDER_TRACK_W
        ratio = max(0.0, min(1.0, ratio))
        value = slider.min_val + ratio * (slider.max_val - slider.min_val)
        if slider.key == "exposure":
            return self._quantize_exposure(value, slider.min_val, slider.max_val)
        if slider.key == "gain":
            return self._quantize_gain(value, slider.min_val, slider.max_val)
        if slider.decimals == 0:
            return float(int(round(value)))
        return round(value, slider.decimals)

    def _slider_hit(self, slider: SliderState, x: int, y: int) -> bool:
        top = slider.y_center - 18
        bottom = slider.y_center + 18
        left = SLIDER_TRACK_X - 12
        right = SLIDER_TRACK_X + SLIDER_TRACK_W + 12
        return left <= x <= right and top <= y <= bottom

    def _on_mouse(self, event: int, x: int, y: int, _flags: int, _param: object) -> None:
        if y >= PANEL_HEIGHT:
            return

        if event != cv2.EVENT_LBUTTONDOWN:
            return

        for slider in self._slider_states():
            if self._slider_hit(slider, x, y):
                self._focused_slider_key = slider.key
                self._set_slider_value(slider.key, self._x_to_value(slider, x))
                self._apply_params(force=True)
                break

    def _set_slider_value(self, key: str, value: float) -> None:
        session = self.selected
        if key == "exposure":
            session.params = CameraExposureParams(
                exposure_us=value,
                gain=session.params.gain,
            )
        else:
            session.params = CameraExposureParams(
                exposure_us=session.params.exposure_us,
                gain=value,
            )
        self._params_dirty = True

    def _apply_params(self, *, force: bool = False) -> None:
        if not self._params_dirty and not force:
            return
        now = time.monotonic()
        if not force and now - self._last_apply_time < APPLY_DEBOUNCE_S:
            return

        session = self.selected
        try:
            session.camera.set_exposure_us(session.params.exposure_us)
            session.camera.set_gain(session.params.gain)
            self._params_dirty = False
            self._last_apply_time = now
        except RuntimeError as exc:
            logger.warning("%s", exc)

    def _draw_panel(self, canvas: np.ndarray) -> None:
        session = self.selected
        cv2.rectangle(canvas, (0, 0), (canvas.shape[1] - 1, PANEL_HEIGHT - 1), PANEL_BG, -1)
        cv2.line(canvas, (0, 34), (canvas.shape[1], 34), PANEL_BORDER, 1)

        title = f"Camera {self._selected_index + 1}/{len(self._sessions)}"
        self._draw_text(canvas, title, (18, 24), scale=0.62, color=TITLE_COLOR, bold=True)
        self._draw_text(
            canvas,
            session.ip,
            (150, 24),
            scale=0.58,
            color=ACCENT_COLOR,
        )
        self._draw_text(
            canvas,
            "<- -> step   Tab/up/down switch   s save   q quit   1-5 switch",
            (canvas.shape[1] - 520, 24),
            scale=0.42,
            color=TEXT_MUTED,
        )

        for slider in self._slider_states():
            focused = slider.key == self._focused_slider_key
            label = slider.label
            if focused:
                label = f"> {label}"
            value_text = (
                f"{int(slider.value):,} us"
                if slider.key == "exposure"
                else f"{slider.value:.{slider.decimals}f} dB"
            )

            self._draw_text(canvas, label, (18, slider.y_center + 6), scale=0.52, color=TEXT_COLOR)
            self._draw_text(
                canvas,
                value_text,
                (SLIDER_TRACK_X + SLIDER_TRACK_W + 18, slider.y_center + 6),
                scale=0.54,
                color=ACCENT_COLOR if focused else TEXT_COLOR,
                bold=focused,
            )

            track_y1 = slider.y_center - SLIDER_TRACK_H // 2
            track_y2 = slider.y_center + SLIDER_TRACK_H // 2
            track_border = ACCENT_COLOR if focused else PANEL_BORDER
            cv2.rectangle(
                canvas,
                (SLIDER_TRACK_X, track_y1),
                (SLIDER_TRACK_X + SLIDER_TRACK_W, track_y2),
                TRACK_BG,
                -1,
            )
            cv2.rectangle(
                canvas,
                (SLIDER_TRACK_X, track_y1),
                (SLIDER_TRACK_X + SLIDER_TRACK_W, track_y2),
                track_border,
                2 if focused else 1,
            )

            handle_x = self._value_to_x(slider)
            fill_x2 = max(SLIDER_TRACK_X + 2, handle_x)
            cv2.rectangle(
                canvas,
                (SLIDER_TRACK_X + 1, track_y1 + 1),
                (fill_x2, track_y2 - 1),
                TRACK_FILL,
                -1,
            )
            cv2.circle(
                canvas,
                (handle_x, slider.y_center),
                SLIDER_HANDLE_R,
                HANDLE_BORDER,
                2,
                cv2.LINE_AA,
            )
            cv2.circle(
                canvas,
                (handle_x, slider.y_center),
                SLIDER_HANDLE_R - 2,
                HANDLE_COLOR,
                -1,
                cv2.LINE_AA,
            )

        self._draw_save_toast(canvas)

    def _draw_save_toast(self, canvas: np.ndarray) -> None:
        if time.monotonic() > self._save_toast_until or not self._save_toast_message:
            return

        text = self._save_toast_message
        scale = 0.62
        thickness = 1
        (text_w, text_h), baseline = cv2.getTextSize(text, FONT, scale, thickness)
        pad_x, pad_y = 18, 12
        box_w = text_w + pad_x * 2
        box_h = text_h + baseline + pad_y * 2
        x1 = (canvas.shape[1] - box_w) // 2
        y1 = 44
        x2 = x1 + box_w
        y2 = y1 + box_h

        overlay = canvas.copy()
        cv2.rectangle(overlay, (x1, y1), (x2, y2), TOAST_OK_BG, -1)
        cv2.rectangle(overlay, (x1, y1), (x2, y2), TOAST_OK_BORDER, 2)
        cv2.addWeighted(overlay, 0.92, canvas, 0.08, 0, canvas)
        self._draw_text(
            canvas,
            text,
            (x1 + pad_x, y1 + pad_y + text_h),
            scale=scale,
            color=(240, 255, 245),
            bold=True,
        )

    def _render_preview(self) -> np.ndarray:
        session = self.selected
        frame = session.camera.grab_bgr(timeout_ms=5000)
        session.last_frame = frame

        preview = frame.copy()
        height, width = preview.shape[:2]
        if max(height, width) > PREVIEW_MAX_EDGE:
            scale = PREVIEW_MAX_EDGE / max(height, width)
            preview = cv2.resize(
                preview,
                (int(width * scale), int(height * scale)),
                interpolation=cv2.INTER_AREA,
            )

        canvas_h = PANEL_HEIGHT + preview.shape[0]
        canvas = np.zeros((canvas_h, CANVAS_WIDTH, 3), dtype=np.uint8)
        self._draw_panel(canvas)

        x0 = max(0, (CANVAS_WIDTH - preview.shape[1]) // 2)
        canvas[PANEL_HEIGHT:, x0 : x0 + preview.shape[1]] = preview
        return canvas

    def run(self) -> dict[str, CameraExposureParams]:
        cv2.namedWindow(self._window_name, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(self._window_name, CANVAS_WIDTH, PANEL_HEIGHT + 720)
        cv2.setMouseCallback(self._window_name, self._on_mouse)

        print("Controls:")
        print("  Click slider       jump exposure / gain to clicked position")
        print("  Left / Right       step selected slider (exposure +/-500us, gain +/-0.1dB)")
        print("  Tab / Up / Down    switch exposure <-> gain slider")
        print("  1-5                switch preview camera")
        print("  s                  save to", self._config_path.name)
        print("  q / Esc            quit and save")
        print()

        final_config: dict[str, CameraExposureParams] = {}
        try:
            while True:
                self._apply_params()
                canvas = self._render_preview()
                cv2.imshow(self._window_name, canvas)
                raw_key = cv2.waitKey(16)
                if raw_key == -1:
                    continue

                action = self._decode_key(raw_key)
                if action == "left":
                    self._step_slider(self._focused_slider_key, -1)
                elif action == "right":
                    self._step_slider(self._focused_slider_key, 1)
                elif action in ("tab", "up", "down"):
                    self._toggle_focused_slider()
                elif action in (ord("q"), 27):
                    break
                elif action == ord("s"):
                    try:
                        path = self.save_config()
                        print(f"保存成功: {path}")
                    except RuntimeError as exc:
                        self._save_toast_message = f"保存失败: {exc}"
                        self._save_toast_until = time.monotonic() + SAVE_TOAST_DURATION_S
                        print(f"保存失败: {exc}", file=sys.stderr)
                elif isinstance(action, int) and ord("1") <= action <= ord("9"):
                    index = action - ord("1")
                    if index < len(self._sessions):
                        self._activate_camera(index)
        finally:
            final_config = self.config_dict()
            cv2.destroyAllWindows()
            self.close()

        return final_config

    def close(self) -> None:
        for session in self._sessions:
            session.camera.close()
        self._sessions = []


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Tune per-camera exposure/gain with live preview and save JSON."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CAMERA_EXPOSURE_CONFIG,
        help=f"Output/input JSON path (default: {DEFAULT_CAMERA_EXPOSURE_CONFIG.name})",
    )
    parser.add_argument(
        "--open-delay",
        type=float,
        default=DEFAULT_OPEN_DELAY_S,
        help=f"Delay between opening cameras (default: {DEFAULT_OPEN_DELAY_S})",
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

    devices = HikCamera.list_devices()
    if not devices:
        print("No camera found.", file=sys.stderr)
        print(connection_diagnostics(), file=sys.stderr)
        return 1

    initial_config: dict[str, CameraExposureParams] | None = None
    if args.config.is_file():
        try:
            initial_config = load_camera_exposure_config(args.config)
            print(f"Loaded existing config from {args.config}")
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"Warning: failed to load {args.config}: {exc}", file=sys.stderr)

    print(f"Found {len(devices)} camera(s).")
    for device in devices:
        print(f"  - {device.ip_address or device.serial_number} ({device.model_name})")

    try:
        tuner = CameraExposureTuner(
            devices,
            config_path=args.config,
            initial_config=initial_config,
            open_delay_s=args.open_delay,
        )
        final_config = tuner.run()
    except Exception as exc:
        logging.exception("%s", exc)
        print(connection_diagnostics(), file=sys.stderr)
        return 1

    if not final_config:
        print("Error: no camera parameters captured; config was not overwritten.", file=sys.stderr)
        return 1

    path = save_camera_exposure_config(final_config, args.config)
    print(f"Final config saved to {path}")
    for ip, params in sorted(final_config.items()):
        print(f"  [{ip}] exposure_us={params.exposure_us:.0f}, gain={params.gain:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
