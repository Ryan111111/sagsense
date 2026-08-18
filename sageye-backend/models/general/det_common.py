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
# sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../common')))
from general.utils import letterbox, xywh2xyxy, xyxy2ltwh, clip_boxes, xyxy2xywh, xywh2ltwh, DrawBBox


class CommonInfer(object):
    def __init__(self, model_path, conf_thresh=0.25, iou_thresh=0.7, gpu_device_id=0):
        if not os.path.exists(model_path):
            raise RuntimeError(f'model path: {model_path} is not exists!')
        self.model_path = model_path
        self.conf_thresh = conf_thresh
        self.iou_thresh = iou_thresh
        self.gpu_device_id = gpu_device_id
        
        
    def preprocess(self, img_bgr, new_shape=(640, 640)):
        im, ratio, (dw, dh) = letterbox(img_bgr, new_shape)
        img = cv2.cvtColor(im, cv2.COLOR_BGR2RGB)
        # Normalize the image data by dividing it by 255.0
        image_data = np.transpose(img, (2, 0, 1))  # Channel first
        image_data= np.reshape(image_data, (1, image_data.shape[0], image_data.shape[1], image_data.shape[2]))
        
        image_data = np.array(image_data,np.float32) / 255.0
        # Transpose the image to have the channel dimension as the first dimension
        
        # Expand the dimensions of the image data to match the expected input shape
        # image_data = np.expand_dims(image_data, axis=0).astype(np.float32)
        
        return image_data, ratio, (dw, dh)
        
        
    def postprocess(self, output, max_candidates=30000):
        prediction = np.squeeze(output[0])
        class_num = prediction.shape[0] - 4
        prediction = prediction.transpose(-1, -2)
        conf_select = np.amax(prediction[..., 4 : 4 + class_num], 1) > self.conf_thresh
        
        prediction[..., :4] = xywh2xyxy(prediction[..., :4])
        prediction_select = prediction[conf_select]
        if prediction_select.shape[0] <= 0:
            return np.array([])
        box = prediction_select[:, :4]
        cls = prediction_select[:, 4 : 4 + class_num]

        conf = np.amax(cls, axis=1, keepdims=True)
        j = np.argmax(cls, axis=1, keepdims=True)
        x = np.concatenate((box, conf, j), 1)[conf.reshape(-1) > self.conf_thresh]
        
        n = x.shape[0]
        if not n:
            return np.array([])
        if n > max_candidates:  # excess boxes
            x = x[np.argsort(x[:, 4] * -1)[:max_candidates]]
        
        y = np.empty_like(x)
        c = x[:, 5:6] * 7680
        y[:, :4] = x[:, :4] + c
        y[:, 4] = x[:, 4]
        bboxes_ltwh = xyxy2ltwh(y)
        bboxes = bboxes_ltwh[:, :4].astype(np.int32)
        keep = cv2.dnn.NMSBoxes(bboxes[:, :4].tolist(), bboxes_ltwh[:, 4].tolist(), self.conf_thresh, self.iou_thresh)
        output = x[keep, ...]
        return np.array(output, dtype=np.float32)
        
        
    def scale_boxes(self, img1_shape, boxes, img0_shape):
        """
        @brief 将(xyxy)格式的box从img1的尺寸还原到img0,对应letterbox的逆操作
        @param img1_shape: img1图片尺寸
        @param boxes: 检测框坐标
        @param img0_shape: img0尺寸
        @return:
        """
        gain = min(img1_shape[0] / img0_shape[0], img1_shape[1] / img0_shape[1])  # gain  = old / new
        pad = round((img1_shape[1] - img0_shape[1] * gain) / 2 - 0.1), round((img1_shape[0] - img0_shape[0] * gain) / 2 - 0.1)  # wh padding

        boxes[..., [0, 2]] -= pad[0]  # x padding
        boxes[..., [1, 3]] -= pad[1]  # y padding
        boxes[..., :4] /= gain
        clip_boxes(boxes, img0_shape)
        return boxes
    
    
    def forward(self, img_bgr):
        """
        @brief: mdoel infer
        @param: img_bgr: bgr format of images
        @return: boundingboxes of (x, y, w, h); (x, y) is center of image
        """
        NotImplemented
    
    
    def test_video_consuming(self, video_path):
        NotImplemented
    
    

    
        

