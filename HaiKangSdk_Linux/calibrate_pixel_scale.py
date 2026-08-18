#!/usr/bin/env python3
"""交互式标定某路相机的像素→厘米比例尺，并写回 camera_pixel_scale.json。

用法（最简单：直接启动后把图片拖进终端）：
    python calibrate_pixel_scale.py
    # 启动后按提示：把图片文件拖入终端窗口回车 → 输入相机 IP 回车 → 弹窗点两个点

用法（GUI 交互，鼠标点两个点）：
    python calibrate_pixel_scale.py --ip 192.168.2.103 --image /path/to/capture.jpg

    相机视角（俯视/侧视）不写死在代码里，确定顺序：
      --view top|side 参数 > 配置文件中该 IP 的 top_view 字段 > 交互询问，
    并会随标定结果一起写回配置文件（"top_view": true/false）。

    未指定 --real-cm 时，脚本会按视角给出测量预设菜单：
      俯视相机：顶面内边缘正方形 32cm x 32cm
        [1] 内边缘对角线 ≈ 45.25cm   [2] 内边缘单边 32cm
      侧视相机：钵体侧面矩形 33cm(宽) x 16cm(高)
        [1] 侧面对角线 ≈ 36.67cm     [2] 宽 33cm     [3] 高 16cm
    也可以直接指定两点的实际距离：--real-cm 32

    窗口按键：s = 保存写入配置    r = 重新点选    q = 退出不保存

用法（无 GUI 环境，直接给两个点的像素坐标）：
    python calibrate_pixel_scale.py --ip 192.168.2.103 --image xxx.jpg \
        --points 263,350,844,350 --real-cm 32

注意：
    1. 必须用相机原始分辨率的抓拍图（captures/ 目录下的原图），
       不要用缩放过的截图，否则比例尺会差一个缩放倍数。
    2. 俯视相机按顶面【内边缘】口径（32x32cm）点选；
       侧视相机按钵体侧面外形（33x16cm）点选。
    3. 写入后调用热加载接口生效（无需重启）：
       curl -X POST http://127.0.0.1:8000/api/system/pixel-scale/reload
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = SCRIPT_DIR / "camera_pixel_scale.json"

# 俯视相机（正上方俯拍，看到钵体顶面）：按顶面内边缘正方形 32cm x 32cm 标定
# 某路相机是否俯视不写死在代码里：优先 --view 参数，其次读配置文件里
# 该 IP 已有的 top_view 字段，都没有则交互询问，并随标定结果写回配置。
TOP_INNER_SIDE_CM = 32.0
# 侧视相机（其余 IP，看到钵体侧面）：矩形 宽 33cm x 高 16cm
SIDE_VESSEL_LENGTH_CM = 33.0
SIDE_VESSEL_HEIGHT_CM = 16.0

WINDOW_NAME = "calibrate_pixel_scale (s=save r=reset q=quit)"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ip", default=None, help="相机 IP，作为配置文件的 key（缺省时启动后提示输入）")
    parser.add_argument("--image", default=None, help="该相机拍摄的原始分辨率图片路径（缺省时启动后可直接拖入终端）")
    parser.add_argument(
        "--view",
        choices=("top", "side"),
        default=None,
        help="相机视角：top=俯视（顶面正方形），side=侧视（侧面矩形）。缺省时读配置文件的 top_view 字段，没有则交互询问",
    )
    parser.add_argument(
        "--real-cm",
        type=float,
        default=None,
        help="两个点之间的实际距离 cm（缺省时按相机视角给出测量预设菜单）",
    )
    parser.add_argument(
        "--points",
        default=None,
        help="无 GUI 模式：直接给两个点坐标 x1,y1,x2,y2（原图像素坐标）",
    )
    parser.add_argument(
        "--config",
        default=str(DEFAULT_CONFIG_PATH),
        help=f"配置文件路径（默认 {DEFAULT_CONFIG_PATH}）",
    )
    parser.add_argument(
        "--display-width",
        type=int,
        default=1400,
        help="GUI 预览窗口最大宽度（仅影响显示，点选坐标会映射回原图）",
    )
    parser.add_argument("--dry-run", action="store_true", help="只计算并打印，不写配置文件")
    return parser.parse_args()


def clean_dropped_path(raw: str) -> str:
    """清理拖入终端时附带的引号与转义空格。"""
    text = raw.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        text = text[1:-1]
    # Linux 终端拖入含空格路径时会转义为 "\ "
    return text.replace("\\ ", " ").strip()


def prompt_image_path() -> Path | None:
    """提示用户把图片拖入终端（或手动输入路径）后回车。"""
    while True:
        try:
            raw = input("请将图片文件拖入本终端窗口（或输入路径）后回车，直接回车退出:\n> ")
        except (EOFError, KeyboardInterrupt):
            return None
        text = clean_dropped_path(raw)
        if not text:
            return None
        path = Path(text)
        if path.is_file():
            return path
        print(f"文件不存在: {path}，请重试。")


def prompt_camera_ip() -> str | None:
    try:
        raw = input("请输入相机 IP（作为配置项 key，如 192.168.2.103），直接回车退出:\n> ").strip()
    except (EOFError, KeyboardInterrupt):
        return None
    return raw or None


def read_top_view_from_config(config_path: Path, ip: str) -> bool | None:
    """读取配置文件中该 IP 已有的 top_view 字段；无配置返回 None。"""
    if not config_path.is_file():
        return None
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    entry = raw.get(ip) if isinstance(raw, dict) else None
    if isinstance(entry, dict) and "top_view" in entry:
        return bool(entry["top_view"])
    return None


def resolve_top_view(view_arg: str | None, config_path: Path, ip: str) -> bool | None:
    """确定相机视角：--view 参数 > 配置文件 top_view 字段 > 交互询问。"""
    if view_arg is not None:
        return view_arg == "top"

    from_config = read_top_view_from_config(config_path, ip)
    if from_config is not None:
        print(f"[{ip}] 视角取自配置文件: {'俯视' if from_config else '侧视'} (top_view={str(from_config).lower()})")
        return from_config

    try:
        raw = input(f"[{ip}] 该相机是否为俯视相机（正上方俯拍钵体顶面）？ [y/N]:\n> ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return None
    return raw in ("y", "yes", "1", "是")


def choose_real_cm(ip: str, top_view: bool) -> float | None:
    """按相机视角给出测量预设菜单，返回两点之间的实际距离 cm。"""
    if top_view:
        side = TOP_INNER_SIDE_CM
        diagonal = math.hypot(side, side)
        presets = [
            (f"顶面内边缘对角线 ({side:.0f}x{side:.0f}cm) = {diagonal:.4f}cm", diagonal),
            (f"顶面内边缘单边 = {side:.4f}cm", side),
        ]
        print(f"[{ip}] 俯视相机，按钵体顶面内边缘正方形 {side:.0f}x{side:.0f}cm 标定：")
    else:
        length = SIDE_VESSEL_LENGTH_CM
        height = SIDE_VESSEL_HEIGHT_CM
        diagonal = math.hypot(length, height)
        presets = [
            (f"侧面对角线 ({length:.0f}x{height:.0f}cm) = {diagonal:.4f}cm", diagonal),
            (f"宽 = {length:.4f}cm", length),
            (f"高 = {height:.4f}cm", height),
        ]
        print(f"[{ip}] 侧视相机，按钵体侧面矩形 宽{length:.0f}cm x 高{height:.0f}cm 标定：")

    for index, (label, _) in enumerate(presets, start=1):
        print(f"  [{index}] {label}")
    custom_index = len(presets) + 1
    print(f"  [{custom_index}] 自定义距离 (cm)")

    while True:
        try:
            raw = input(f"请选择你要点选的两点对应哪种距离 [1-{custom_index}]，直接回车默认 1:\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if not raw:
            return presets[0][1]
        if raw.isdigit() and 1 <= int(raw) <= len(presets):
            return presets[int(raw) - 1][1]
        if raw == str(custom_index):
            try:
                custom = input("请输入两点之间的实际距离 cm:\n> ").strip()
                value = float(custom)
            except (EOFError, KeyboardInterrupt, ValueError):
                print("输入无效，请重试。")
                continue
            if value > 0:
                return value
            print("距离必须 > 0，请重试。")
            continue
        print("输入无效，请重试。")


def compute_cm_per_px(p1: tuple[float, float], p2: tuple[float, float], real_cm: float) -> float:
    dist_px = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    if dist_px < 2:
        raise ValueError(f"两点像素距离过小: {dist_px:.2f}px，请重新点选")
    return real_cm / dist_px


def pick_points_gui(image: np.ndarray, display_width: int) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """弹窗点选两个点，返回原图坐标；用户按 q 退出返回 None。"""
    orig_h, orig_w = image.shape[:2]
    scale = min(1.0, display_width / orig_w)
    disp_size = (int(orig_w * scale), int(orig_h * scale))
    base = cv2.resize(image, disp_size, interpolation=cv2.INTER_AREA) if scale < 1.0 else image.copy()

    clicks: list[tuple[float, float]] = []  # 原图坐标

    def on_mouse(event: int, x: int, y: int, flags: int, userdata) -> None:
        if event == cv2.EVENT_LBUTTONDOWN and len(clicks) < 2:
            clicks.append((x / scale, y / scale))

    cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(WINDOW_NAME, on_mouse)

    while True:
        canvas = base.copy()
        for px, py in clicks:
            cv2.drawMarker(
                canvas,
                (int(px * scale), int(py * scale)),
                (0, 0, 255),
                markerType=cv2.MARKER_CROSS,
                markerSize=18,
                thickness=2,
            )
        if len(clicks) == 2:
            a = (int(clicks[0][0] * scale), int(clicks[0][1] * scale))
            b = (int(clicks[1][0] * scale), int(clicks[1][1] * scale))
            cv2.line(canvas, a, b, (0, 255, 0), 2)
            dist_px = math.hypot(clicks[1][0] - clicks[0][0], clicks[1][1] - clicks[0][1])
            cv2.putText(
                canvas,
                f"{dist_px:.1f}px  press 's' to save, 'r' to reset",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 0),
                2,
            )
        else:
            cv2.putText(
                canvas,
                f"click {2 - len(clicks)} more point(s)",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 255),
                2,
            )

        cv2.imshow(WINDOW_NAME, canvas)
        key = cv2.waitKey(30) & 0xFF
        if key == ord("q"):
            cv2.destroyAllWindows()
            return None
        if key == ord("r"):
            clicks.clear()
        if key == ord("s") and len(clicks) == 2:
            cv2.destroyAllWindows()
            return clicks[0], clicks[1]


def update_config(config_path: Path, ip: str, cm_per_px: float, top_view: bool) -> None:
    payload: dict = {}
    if config_path.is_file():
        try:
            raw = json.loads(config_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                payload = raw
        except (OSError, json.JSONDecodeError) as exc:
            print(f"警告: 读取现有配置失败（将新建）: {exc}", file=sys.stderr)

    payload[ip] = {"cm_per_px": round(cm_per_px, 6), "top_view": top_view}
    config_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    args = parse_args()

    if args.image:
        image_path = Path(clean_dropped_path(args.image))
    else:
        prompted = prompt_image_path()
        if prompted is None:
            print("已退出。")
            return 0
        image_path = prompted

    if not args.ip:
        args.ip = prompt_camera_ip()
        if not args.ip:
            print("已退出。")
            return 0

    config_path = Path(args.config)
    top_view = resolve_top_view(args.view, config_path, args.ip)
    if top_view is None:
        print("已退出。")
        return 0

    if args.real_cm is None:
        args.real_cm = choose_real_cm(args.ip, top_view)
        if args.real_cm is None:
            print("已退出。")
            return 0

    image = cv2.imread(str(image_path))
    if image is None:
        print(f"错误: 无法读取图片 {image_path}", file=sys.stderr)
        return 1

    orig_h, orig_w = image.shape[:2]
    print(f"图片: {image_path}  分辨率: {orig_w}x{orig_h}")
    print("提醒: 请确认这是相机原始分辨率的抓拍图，而非缩放过的截图。")

    if args.points:
        try:
            values = [float(v) for v in args.points.split(",")]
            if len(values) != 4:
                raise ValueError
        except ValueError:
            print("错误: --points 格式应为 x1,y1,x2,y2", file=sys.stderr)
            return 1
        p1, p2 = (values[0], values[1]), (values[2], values[3])
    else:
        try:
            picked = pick_points_gui(image, args.display_width)
        except cv2.error as exc:
            print(f"错误: 无法打开 GUI 窗口（{exc}）。请在有显示器的环境运行，或改用 --points x1,y1,x2,y2", file=sys.stderr)
            return 1
        if picked is None:
            print("已退出，未保存。")
            return 0
        p1, p2 = picked

    dist_px = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    cm_per_px = compute_cm_per_px(p1, p2, args.real_cm)

    print(f"点1: ({p1[0]:.1f}, {p1[1]:.1f})  点2: ({p2[0]:.1f}, {p2[1]:.1f})")
    print(f"像素距离: {dist_px:.2f}px  实际距离: {args.real_cm:.4f}cm")
    print(f"=> cm_per_px = {cm_per_px:.6f}  (即 1px ≈ {cm_per_px * 10:.4f}mm)")

    if args.dry_run:
        print("--dry-run: 未写入配置文件。")
        return 0

    update_config(config_path, args.ip, cm_per_px, top_view)
    print(f"已写入 {config_path} 的 \"{args.ip}\" 项（top_view={str(top_view).lower()}）。")
    print("调用热加载接口生效: curl -X POST http://127.0.0.1:8000/api/system/pixel-scale/reload")
    return 0


if __name__ == "__main__":
    sys.exit(main())
