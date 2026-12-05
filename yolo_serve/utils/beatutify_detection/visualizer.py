#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
可视化器模块

开发顺序: 底层 5/7
依赖: data_types, text_cache, draw_utils, renderers
"""

from typing import List, Dict, Tuple, Optional

import numpy as np

from .data_types import Detection, DrawStyle
from .text_cache import TextSizeCache
from .draw_utils import RoundedRect, LayoutCalculator
from .renderers import CVTextRenderer, PillowTextRenderer, contains_chinese


class BeautifyVisualizer:
    """
    YOLO 检测结果美化可视化器
    
    特性：
    - 预计算文本尺寸，运行时 O(1) 查表
    - 批量 Pillow 渲染，减少颜色空间转换
    - 圆角检测框 + 圆角标签
    """

    def __init__(
            self,
            labels: List[str],
            label_mapping: Optional[Dict[str, str]] = None,
            color_mapping: Optional[Dict[str, Tuple[int, int, int]]] = None,
            default_color: Tuple[int, int, int] = (0, 255, 0),
            font_path: str = "LXGWWenKai-Bold.ttf",
            font_sizes: Optional[Tuple[int, ...]] = None,
            use_pillow_for_english: bool = False
    ):
        self.label_mapping = label_mapping or {}
        self.color_mapping = color_mapping or {}
        self.default_color = default_color
        self.use_pillow_for_english = use_pillow_for_english

        self._size_cache = TextSizeCache(
            labels=labels,
            label_mapping=label_mapping,
            font_path=font_path,
            font_sizes=font_sizes
        )

        self._cv_renderer = CVTextRenderer()
        self._pillow_renderer = PillowTextRenderer(size_cache=self._size_cache)

    def _get_display_label(self, label: str, use_chinese: bool) -> str:
        if use_chinese:
            return self.label_mapping.get(label, label)
        return label

    def _select_renderer(self, text: str):
        if contains_chinese(text):
            return self._pillow_renderer
        return self._pillow_renderer if self.use_pillow_for_english else self._cv_renderer

    def _get_text_size(self, display_label: str, font_size: int) -> Tuple[int, int]:
        return self._size_cache.get_size(display_label, font_size)

    def draw(
            self,
            image: np.ndarray,
            detections: List[Detection],
            style: Optional[DrawStyle] = None,
            use_chinese: bool = True
    ) -> np.ndarray:
        """绘制检测结果"""
        if not detections:
            return image.copy()

        h, w = image.shape[:2]
        style = style or DrawStyle.from_image_size(h, w)
        result = image.copy()

        pillow_texts: List[Tuple[str, Tuple[int, int], Tuple[int, int, int]]] = []
        cv_texts: List[Tuple[str, Tuple[int, int], Tuple[int, int, int]]] = []

        for det in detections:
            x1, y1, x2, y2 = det.box
            color = self.color_mapping.get(det.label, det.color or self.default_color)

            display_label = self._get_display_label(det.label, use_chinese)
            label_text = f"{display_label} {det.confidence * 100:.1f}%"

            text_size = self._get_text_size(display_label, style.font_size)
            layout = LayoutCalculator.compute(det.box, text_size, (h, w), style)

            det_corners = LayoutCalculator.get_corners(layout, for_detection=True)
            label_corners = LayoutCalculator.get_corners(layout, for_detection=False)

            RoundedRect.bordered(
                result, (x1, y1), (x2, y2),
                color, style.line_width, style.radius, det_corners
            )

            lx1, ly1, lx2, ly2 = layout.box
            RoundedRect.filled(
                result, (lx1, ly1), (lx2, ly2),
                color, style.radius, label_corners
            )

            renderer = self._select_renderer(label_text)
            if isinstance(renderer, PillowTextRenderer):
                pillow_texts.append((label_text, layout.text_pos, style.text_color))
            else:
                cv_texts.append((label_text, layout.text_pos, style.text_color))

        for text, pos, color in cv_texts:
            result = self._cv_renderer.render(result, text, pos, color, style)

        if pillow_texts:
            result = self._pillow_renderer.render_batch(result, pillow_texts, style)

        return result

    @staticmethod
    def from_yolo_results(
            boxes: np.ndarray,
            confidences: np.ndarray,
            labels: List[str],
            color_mapping: Optional[Dict[str, Tuple[int, int, int]]] = None
    ) -> List[Detection]:
        """从 YOLO 结果创建 Detection 列表"""
        color_mapping = color_mapping or {}
        return [
            Detection(
                box=tuple(map(int, box)),
                confidence=float(conf),
                label=label,
                color=color_mapping.get(label, (0, 255, 0))
            )
            for box, conf, label in zip(boxes, confidences, labels)
        ]
