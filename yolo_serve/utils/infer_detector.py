#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
检测器封装模块

开发顺序: 中间层 2/3
依赖: infer_config, beautify_detection
"""

from pathlib import Path
from typing import Tuple, List, Dict

import numpy as np
from ultralytics import YOLO

from utils.infer_config import CLASS_NAMES, LABEL_MAPPING, COLOR_MAPPING
from utils.beatutify_detection.data_types import DrawStyle
from utils.beatutify_detection.visualizer import BeautifyVisualizer
from utils.paths import DETECTION_FONT_PATH


class SafetyHelmetDetector:
    """
    安全帽检测器
    
    封装 YOLO 模型 + 美化可视化
    """
    
    def __init__(
        self,
        model_path: str,
        conf_threshold: float = 0.5,
        iou_threshold: float = 0.45,
        font_path: str = DETECTION_FONT_PATH,
        class_names: List[str] = None,
        label_mapping: Dict[str, str] = None,
        color_mapping: Dict[str, Tuple[int, int, int]] = None
    ):
        """
        初始化检测器
        
        Args:
            model_path: YOLO 模型路径
            conf_threshold: 置信度阈值
            iou_threshold: NMS IoU 阈值
            font_path: 字体路径
            class_names: 类别名称列表
            label_mapping: 标签中文映射
            color_mapping: 标签颜色映射
        """
        self.class_names = class_names or CLASS_NAMES
        self.label_mapping = label_mapping or LABEL_MAPPING
        self.color_mapping = color_mapping or COLOR_MAPPING
        self.conf_threshold = conf_threshold
        self.font_path = font_path
        self.iou_threshold = iou_threshold
        
        # 加载模型
        print(f"[INFO] 加载模型: {model_path}")
        self.model = YOLO(model_path)
        
        # 初始化可视化器
        print("[INFO] 初始化可视化器...")
        self.visualizer = BeautifyVisualizer(
            labels=self.class_names,
            label_mapping=self.label_mapping,
            color_mapping=self.color_mapping,
            font_path=font_path
        )
        
        # 样式缓存
        self._style_cache: Dict[Tuple[int, int], DrawStyle] = {}
    
    def _get_style(self, height: int, width: int) -> DrawStyle:
        """获取/缓存绘制样式"""
        key = (height, width)
        if key not in self._style_cache:
            self._style_cache[key] = DrawStyle.from_image_size(height, width, font_path=self.font_path)
        return self._style_cache[key]
    
    def detect(self, frame: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray, List[str]]:
        """
        执行检测
        
        Args:
            frame: BGR 图像
            
        Returns:
            (boxes, confidences, class_ids, labels)
        """
        results = self.model.predict(
            frame,
            conf=self.conf_threshold,
            iou=self.iou_threshold,
            verbose=False
        )[0]
        
        if results.boxes is None or len(results.boxes) == 0:
            return np.array([]), np.array([]), np.array([]), []
        
        boxes = results.boxes.xyxy.cpu().numpy()
        confidences = results.boxes.conf.cpu().numpy()
        class_ids = results.boxes.cls.cpu().numpy().astype(int)
        labels = [self.class_names[cid] for cid in class_ids]
        
        return boxes, confidences, class_ids, labels
    
    def detect_and_draw(
        self,
        frame: np.ndarray,
        use_chinese: bool = True
    ) -> Tuple[np.ndarray, List[int]]:
        """
        检测并绘制
        
        Args:
            frame: BGR 图像
            use_chinese: 是否使用中文标签
            
        Returns:
            (绘制后的图像, class_ids 列表)
        """
        boxes, confidences, class_ids, labels = self.detect(frame)
        return self.draw_detections(frame, boxes, confidences, labels, use_chinese), class_ids.tolist()

    def draw_detections(self, frame, boxes, confidences, labels, use_chinese=True):
        """Render a result already produced by detect()."""
        
        if len(boxes) == 0:
            return frame.copy()
        
        h, w = frame.shape[:2]
        style = self._get_style(h, w)
        
        detections = BeautifyVisualizer.from_yolo_results(
            boxes, confidences, labels, self.color_mapping
        )
        result = self.visualizer.draw(
            frame, detections, style=style, use_chinese=use_chinese and Path(self.font_path).is_file()
        )
        
        return result
