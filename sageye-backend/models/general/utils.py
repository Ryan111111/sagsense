#!/usr/bin/env python
# -*- encoding: utf-8 -*-
"""
@FileName    :   utils.py
@Description :   
@Author      :   ThomasKui 
@Time        :   2024/06/12 10:58:00
"""
import numpy as np
import cv2
import logging.config
import sys
import platform
import os
import re
import math
from pathlib import Path
from types import SimpleNamespace
from typing import Tuple

MACOS, LINUX, WINDOWS = (platform.system() == x for x in ["Darwin", "Linux", "Windows"])  # environment booleans
RANK = int(os.getenv("RANK", -1))
FILE = Path(__file__).resolve()
ROOT = FILE.parents[1]  # YOLO
ASSETS = ROOT / "assets"  # default images



def emojis(string=""):
    """Return platform-dependent emoji-safe version of string."""
    return string.encode().decode("ascii", "ignore") if WINDOWS else string


def set_logging(name="LOGGING_NAME", verbose=True):
    """Sets up logging for the given name with UTF-8 encoding support, ensuring compatibility across different
    environments.
    """
    level = logging.INFO if verbose and RANK in {-1, 0} else logging.ERROR  # rank in world for Multi-GPU trainings

    # Configure the console (stdout) encoding to UTF-8, with checks for compatibility
    formatter = logging.Formatter("%(message)s")  # Default formatter
    if WINDOWS and hasattr(sys.stdout, "encoding") and sys.stdout.encoding != "utf-8":

        class CustomFormatter(logging.Formatter):
            def format(self, record):
                """Sets up logging with UTF-8 encoding and configurable verbosity."""
                return emojis(super().format(record))

        try:
            # Attempt to reconfigure stdout to use UTF-8 encoding if possible
            if hasattr(sys.stdout, "reconfigure"):
                sys.stdout.reconfigure(encoding="utf-8")
            # For environments where reconfigure is not available, wrap stdout in a TextIOWrapper
            elif hasattr(sys.stdout, "buffer"):
                import io

                sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
            else:
                formatter = CustomFormatter("%(message)s")
        except Exception as e:
            print(f"Creating custom formatter for non UTF-8 environments due to {e}")
            formatter = CustomFormatter("%(message)s")

    # Create and configure the StreamHandler with the appropriate formatter and level
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    stream_handler.setLevel(level)

    # Set up the logger
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.addHandler(stream_handler)
    logger.propagate = False
    return logger

LOGGING_NAME = "ThomasKui"
VERBOSE = str(os.getenv("YOLO_VERBOSE", True)).lower() == "true"  # global verbose mode
# Set logger
LOGGER = set_logging(LOGGING_NAME, verbose=VERBOSE)  # define globally (used in train.py, val.py, predict.py, etc.)


class DrawBBox():
    """
    绘制检测框
    """

    def __init__(self, class_str: list()):
        self.class_str = class_str
        hexs = ('FF3838', 'FF9D97', 'FF701F', 'FFB21D', 'CFD231', '48F90A', '92CC17', '3DDB86', '1A9334', '00D4BB',
                '2C99A8', '00C2FF', '344593', '6473FF', '0018EC', '8438FF', '520085', 'CB38FF', 'FF95C8', 'FF37C7')
        self.palette = [self.hex2rgb(f'#{c}') for c in hexs]
        self.n = len(self.palette)

    def __call__(self, img_bgr: np.ndarray, bboxes: list()):
        """
        @brief: 绘制检测框和类别
        @param: img_bgr: 输入的bgr格式图像
        @param: bboxes: 检测框, 置信度和类别结果
        @return: 绘制检测框和类别的图片
        """
        lw = 3 or max(round(sum(img_bgr.shape) / 2 * 0.003), 2)
        tf = max(lw - 1, 1)  # font thickness

        bboxes = np.array(bboxes).reshape(-1, 6)
        boxes = bboxes[..., :4].astype(np.int32)
        scores = bboxes[..., 4]
        classes = bboxes[..., 5].astype(np.int32)

        for bbox, conf, class_id in zip(boxes, scores, classes):
            x1, y1, x2, y2 = bbox
            c = self.palette[int(class_id) % self.n]
            p1, p2 = (int(x1), int(y1)), (int(x2), int(y2))
            cv2.rectangle(img_bgr, p1, p2, (c[2], c[1], c[0]), thickness=lw, lineType=cv2.LINE_AA)
            label = f'{self.class_str[int(class_id)]} {conf:.2f}'
            w, h = cv2.getTextSize(label, 0, fontScale=lw / 3, thickness=tf)[0]  # text width, height
            outside = y1 - h >= 3
            p2 = p1[0] + w, p1[1] - h - 3 if outside else p1[1] + h + 3
            cv2.rectangle(img_bgr, p1, p2, (c[2], c[1], c[0]), -1, cv2.LINE_AA)  # filled
            cv2.putText(img_bgr, label, (p1[0], p1[1] - 2 if outside else p1[1] + h + 2), 0, lw / 3, (255, 255, 255),
                        thickness=tf, lineType=cv2.LINE_AA)

        return img_bgr

    @staticmethod
    def hex2rgb(h):
        """
        @brief: 16进制转十进制, rgb颜色
        @param: 16进制字符
        @return: rgb元组
        """
        return tuple(int(h[1 + i:1 + i + 2], 16) for i in (0, 2, 4))


def letterbox(im, new_shape=(640, 640), color=(114, 114, 114)):
    """
    @brief 图片预处理letter box操作,resize+padding,填充成new_shape的维度
    @param im: 待处理的图片
    @param new_shape: 目标尺寸
    @param color: 图片边框颜色，可以不设置
    :return: 处理之后的检测框
    """
    shape = im.shape[:2]  # current shape [height, width]
    if isinstance(new_shape, int):
        new_shape = (new_shape, new_shape)

    # Scale ratio (new / old)
    r = min(new_shape[0] / shape[0], new_shape[1] / shape[1])

    # Compute padding
    ratio = r, r  # width, height ratios
    new_unpad = int(round(shape[1] * r)), int(round(shape[0] * r))
    dw, dh = new_shape[1] - new_unpad[0], new_shape[0] - new_unpad[1]  # wh padding

    top = dh // 2
    bottom = dh - top
    left = dw // 2
    right = dw - left

    if shape[::-1] != new_unpad:  # resize
        im = cv2.resize(im, new_unpad, interpolation=cv2.INTER_LINEAR)

    im = cv2.copyMakeBorder(im, top, bottom, left, right, cv2.BORDER_CONSTANT, value=color)  # add border
    return im, ratio, (dw, dh)


def xywh2xyxy(boxes):
    """
    @brief 坐标格式转换 [x, y, w, h] to [x1, y1, x2, y2]
    @param x: 检测框
    @return: 转换后的检测框
    """ 
    y = np.empty_like(boxes)  # faster than clone/copy
    dw = boxes[..., 2] / 2  # half-width
    dh = boxes[..., 3] / 2  # half-height
    y[..., 0] = boxes[..., 0] - dw  # top left x
    y[..., 1] = boxes[..., 1] - dh  # top left y
    y[..., 2] = boxes[..., 0] + dw  # bottom right x
    y[..., 3] = boxes[..., 1] + dh  # bottom right y
    return y
    
    
def xyxy2ltwh(x):
    """
    @brief: Convert nx4 bounding boxes from [x1, y1, x2, y2] to [x1, y1, w, h], where xy1=top-left, xy2=bottom-right.
    @param: x (np.ndarray | torch.Tensor): The input tensor with the bounding boxes coordinates in the xyxy format
    @return: y (np.ndarray | torch.Tensor): The bounding box coordinates in the xyltwh format.
    """
    y = np.copy(x)
    y[..., 2] = x[..., 2] - x[..., 0]  # width
    y[..., 3] = x[..., 3] - x[..., 1]  # height
    return y


def clip_boxes(boxes, shape):
    """
    @brief 限制检测框做图片分辨率范围内
    @param boxes: 检测框
    @param shape: 图片分辨率
    @return: None
    """
    boxes[..., [0, 2]] = boxes[..., [0, 2]].clip(0, shape[1] - 1)  # x1, x2
    boxes[..., [1, 3]] = boxes[..., [1, 3]].clip(0, shape[0] - 1)  # y1, y2
    
    
def xywh2ltwh(x):
    """
    Convert the bounding box format from [x, y, w, h] to [x1, y1, w, h], where x1, y1 are the top-left coordinates.

    Args:
        x (np.ndarray | torch.Tensor): The input tensor with the bounding box coordinates in the xywh format

    Returns:
        y (np.ndarray | torch.Tensor): The bounding box coordinates in the xyltwh format
    """
    y = np.copy(x)
    y[..., 0] = x[..., 0] - x[..., 2] / 2  # top left x
    y[..., 1] = x[..., 1] - x[..., 3] / 2  # top left y
    return y


def xyxy2xywh(x):
    """
    Convert bounding box coordinates from (x1, y1, x2, y2) format to (x, y, width, height) format where (x1, y1) is the
    top-left corner and (x2, y2) is the bottom-right corner.

    Args:
        x (np.ndarray | torch.Tensor): The input bounding box coordinates in (x1, y1, x2, y2) format.

    Returns:
        y (np.ndarray | torch.Tensor): The bounding box coordinates in (x, y, width, height) format.
    """
    assert x.shape[-1] == 4, f"input shape last dimension expected 4 but input shape is {x.shape}"
    y = np.empty_like(x)  # faster than clone/copy
    y[..., 0] = (x[..., 0] + x[..., 2]) / 2  # x center
    y[..., 1] = (x[..., 1] + x[..., 3]) / 2  # y center
    y[..., 2] = x[..., 2] - x[..., 0]  # width
    y[..., 3] = x[..., 3] - x[..., 1]  # height
    return y
    
    
def xywh2ltwh(x):
    """
    Convert the bounding box format from [x, y, w, h] to [x1, y1, w, h], where x1, y1 are the top-left coordinates.

    Args:
        x (np.ndarray | torch.Tensor): The input tensor with the bounding box coordinates in the xywh format

    Returns:
        y (np.ndarray | torch.Tensor): The bounding box coordinates in the xyltwh format
    """
    y = np.copy(x)
    y[..., 0] = x[..., 0] - x[..., 2] / 2  # top left x
    y[..., 1] = x[..., 1] - x[..., 3] / 2  # top left y
    return y


def euclidean_distance(point1, point2):
    """
    计算两个像素坐标之间的欧式距离

    参数:
    point1: tuple，格式为 (x1, y1)
    point2: tuple，格式为 (x2, y2)

    返回值:
    float，两个点之间的欧式距离
    """
    x1, y1 = point1
    x2, y2 = point2

    # 计算欧式距离
    distance = math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)
    return distance


class IterableSimpleNamespace(SimpleNamespace):
    """Ultralytics IterableSimpleNamespace is an extension class of SimpleNamespace that adds iterable functionality and
    enables usage with dict() and for loops.
    """

    def __iter__(self):
        """Return an iterator of key-value pairs from the namespace's attributes."""
        return iter(vars(self).items())

    def __str__(self):
        """Return a human-readable string representation of the object."""
        return "\n".join(f"{k}={v}" for k, v in vars(self).items())

    def __getattr__(self, attr):
        """Custom attribute access error message with helpful information."""
        name = self.__class__.__name__
        raise AttributeError(
            f"""
            '{name}' object has no attribute '{attr}'. This may be caused by a modified or out of date ultralytics
            'default.yaml' file.\nPlease update your code with 'pip install -U ultralytics' and if necessary replace
            'sageye-backend/models/general/utils.py' with the latest version from
            https://github.com/ultralytics/ultralytics/blob/main/ultralytics/cfg/default.yaml
            """
        )

    def get(self, key, default=None):
        """Return the value of the specified key if it exists; otherwise, return the default value."""
        return getattr(self, key, default)



def in_roi(xyxy, roi_img, img_size):
    x1, y1, x2, y2 = xyxy
    img_h, img_w = img_size
    if x1 < 0 or y1 < 0 or x1 > img_w - 1 or y1 > img_h - 1 or x2 < 0 or y2 < 0 or x2 > img_w - 1 or y2 > img_h - 1:
        return False
    x = (x1 + x2) // 2
    y = (y1 + y2) // 2
     
    if roi_img[int(y2), int(x)] > 0 or roi_img[int(y), int(x)] > 0 or roi_img[int(y2), int(x2)] > 0:
        return True
    else:
        return False
    
    
def intersection(start1: Tuple[int, int], end1: Tuple[int, int], start2: Tuple[int, int], end2: Tuple[int, int]):
    """
    @brief: 计算两个线段的交点, 具体参考:https://leetcode.cn/problems/intersection-lcci/solutions/197813/jiao-dian-by-leetcode-solution/
    @param: start1: 线段1起始点
    @param: end1: 线段1结束点
    @param: start2: 线段2起始点
    @param: end2: 线段2结束点 
    @return: 如果有交点, 返回交点, 若没有, 则返回None (返回的交点是在线段1线段区间内)
    """
    x1, y1 = start1
    x2, y2 = end1
    x3, y3 = start2
    x4, y4 = end2

    ans = list()
    # 判断 (x1, y1)~(x2, y2) 和 (x3, y3)~(x4, y3) 是否平行
    if (y4 - y3) * (x2 - x1) == (y2 - y1) * (x4 - x3):
        return None, None, ans
    else:
        # 联立方程得到 t1 和 t2 的值
        t1 = (x3 * (y4 - y3) + y1 * (x4 - x3) - y3 * (x4 - x3) - x1 * (y4 - y3)) / ((x2 - x1) * (y4 - y3) - (x4 - x3) * (y2 - y1))
        t2 = (x1 * (y2 - y1) + y3 * (x2 - x1) - y1 * (x2 - x1) - x3 * (y2 - y1)) / ((x4 - x3) * (y2 - y1) - (x2 - x1) * (y4 - y3))
        # 判断 t1 和 t2 是否均在 [0, 1] 之间
        return t1, t2, [x1 + t1 * (x2 - x1), y1 + t1 * (y2 - y1)]
    

def perspectiveTransform(points, matrix):
    matrix = np.array(matrix, dtype=np.float32)
    points = np.array(points, dtype=np.float32).reshape(-1, 1, 2)
    transformed_point = cv2.perspectiveTransform(points, matrix)
    return transformed_point


def perspectiveTransform_inverse(points, matrix):
    matrix = np.array(matrix, dtype=np.float32)
    points = np.array(points, dtype=np.float32).reshape(-1, 1, 2)
    transformed_point = cv2.perspectiveTransform(points, np.linalg.inv(matrix))
    return transformed_point


def calculate_line_distance(points, scale):
    trans_points = points.reshape(-1, 2)
    dis = round(euclidean_distance(trans_points[0].tolist(), trans_points[1].tolist()) * scale / 100, 2)
    return dis


def line_equation(point1, point2):
    x1, y1 = point1
    x2, y2 = point2
    A = y2 - y1
    B = x1 - x2
    C = x2 * y1 - x1 * y2
    return (A, B, C)


def points_to_line_distance(points, line):
    """
    计算多个点到直线的距离

    参数:
    points: numpy 数组，形状为 (n, 2)，其中 n 是点的数量
    line: 包含直线方程参数 (A, B, C) 的元组

    返回:
    distances: numpy 数组，形状为 (n,)，每个元素是相应点到直线的距离
    """
    x0, y0 = points[:, 0], points[:, 1]
    A, B, C = line
    distances = np.abs(A * x0 + B * y0 + C) / np.sqrt(A**2 + B**2)
    return distances


def perpendicular_intersection(point, line):
    x0, y0 = point
    A, B, C = line
    denom = A**2 + B**2
    x_p = (B * (B * x0 - A * y0) - A * C) / denom
    y_p = (A * (A * y0 - B * x0) - B * C) / denom
    return x_p, y_p


def points_side(points, line):
    """
    判断多个点相对于直线的位置

    参数:
    points: numpy 数组，形状为 (n, 2)，其中 n 是点的数量
    line: 包含直线方程参数 (A, B, C) 的元组

    返回:
    sides: numpy 数组，形状为 (n,), 每个元素是相应点是否在直线的一侧(True 为一侧, False 为另一侧或在直线上）
    """
    x0, y0 = points[:, 0], points[:, 1]
    A, B, C = line
    results = A * x0 + B * y0 + C
    sides = results > 0
    return sides


def point_side(point, line):
    """
    判断多个点相对于直线的位置

    参数:
    points: numpy 数组，形状为 (n, 2)，其中 n 是点的数量
    line: 包含直线方程参数 (A, B, C) 的元组

    返回:
    sides: numpy 数组，形状为 (n,), 每个元素是相应点是否在直线的一侧(True 为一侧, False 为另一侧或在直线上）
    """
    x0, y0 = point
    A, B, C = line
    results = A * x0 + B * y0 + C
    sides = results > 0
    return sides
    

class CustomFilter:
    def __init__(self, up_thresh=0.25, down_thresh=0.4, large_thesh=5):
        self.previous_value = None
        self.consecutive_large_diff_count = 0
        self.up_thresh = up_thresh
        self.down_thresh = down_thresh
        self.large_thresh = large_thesh


    def __call__(self, new_value):
        if self.previous_value is None:
            self.previous_value = new_value
            return new_value

        diff = new_value - self.previous_value
        # abs_diff = abs(diff)
        
        if diff > self.up_thresh:
            self.previous_value = new_value
        elif diff < (self.down_thresh * (-1)):
            self.previous_value = new_value
        # elif abs_diff > self.large_thresh:
        #     self.consecutive_large_diff_count += 1
        #     if self.consecutive_large_diff_count >= 2:
        #         # self.previous_value = new_value
        #         self.consecutive_large_diff_count = 0
        else:
            self.consecutive_large_diff_count = 0

        return self.previous_value
