#!/usr/bin/env python
# -*- encoding: utf-8 -*-
"""
@FileName    :   det_yolo.py
@Description :   yolov8目标检测推理
@Author      :   TomasKui 
@Time        :   2024/06/12 09:52:20
"""
import os
import cv2
import sys
import numpy as np
import time
sys.path.append(os.path.dirname(__file__))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from general.utils import DrawBBox
from general.det_common import CommonInfer
from general.trt_engine import TensorRTModel

class YoloTrtInfer(CommonInfer):
    def __init__(self, model_path, conf_thresh=0.25, iou_thresh=0.5, gpu_device_id=0):
        super().__init__(model_path=model_path, conf_thresh=conf_thresh, iou_thresh=iou_thresh, gpu_device_id=gpu_device_id)
        self.predictor = TensorRTModel(self.model_path, gpu_id=self.gpu_device_id)
        self.input_shape = self.predictor.get_input_shape()
    
    
    def forward(self, img_bgr):
        """
        @brief: mdoel infer
        @param: img_bgr: bgr format of images
        @return: boundingboxes of (x, y, w, h); (x, y) is center of image
        """
        
        img_data, _, _ = self.preprocess(img_bgr, new_shape=tuple(self.input_shape[2:]))
        outputs = self.predictor.infer(img_data)
        out_box = self.postprocess(outputs)
        if out_box.shape[0] > 0:
            out_box[:, :4] = self.scale_boxes(self.input_shape[2:], out_box[:, :4], img_bgr.shape[:2])
        else:
            out_box = np.array([[]])
        return out_box
    


if __name__ == '__main__':
    drawBBox = DrawBBox(["classA", "classB", "crack", "gap", "wear"])
    model_path = 'models/model.engine'
    yolo_infer = YoloTrtInfer(model_path=model_path, gpu_device_id=0)
    img_path = '操作_20250714134042818.bmp'
    img_bgr = cv2.imread(img_path)
    out_box = yolo_infer.forward(img_bgr)
    img_draw = drawBBox(img_bgr, out_box)
    # np.set_printoptions(suppress=True, precision=8)
    # print(out_box)
    cv2.imwrite('img_draw.jpg', img_draw)

