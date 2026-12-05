#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
文本渲染器模块

开发顺序: 底层 4/7
依赖: data_types, text_cache, cv2, PIL
"""

import re
from abc import ABC, abstractmethod
from typing import Tuple, List

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .data_types import DrawStyle
from .text_cache import TextSizeCache


def contains_chinese(text: str) -> bool:
    """检测文本是否包含中文字符"""
    return bool(re.search(r'[\u4e00-\u9fff]', text))


class TextRenderer(ABC):
    """文本渲染器基类"""

    @abstractmethod
    def render(
            self,
            img: np.ndarray,
            text: str,
            position: Tuple[int, int],
            color: Tuple[int, int, int],
            style: DrawStyle
    ) -> np.ndarray:
        pass

    @abstractmethod
    def get_text_size(self, text: str, style: DrawStyle) -> Tuple[int, int]:
        pass


class CVTextRenderer(TextRenderer):
    """OpenCV 文本渲染器（仅英文）"""

    def __init__(self, font_face: int = cv2.FONT_HERSHEY_SIMPLEX, font_scale: float = 0.6):
        self.font_face = font_face
        self.font_scale = font_scale

    def render(
            self,
            img: np.ndarray,
            text: str,
            position: Tuple[int, int],
            color: Tuple[int, int, int],
            style: DrawStyle
    ) -> np.ndarray:
        scale = style.font_size / 26.0 * self.font_scale
        thickness = max(1, int(style.font_size / 13))

        (_, h), baseline = cv2.getTextSize(text, self.font_face, scale, thickness)
        adjusted_pos = (position[0], position[1] + h)

        cv2.putText(img, text, adjusted_pos, self.font_face, scale, color, thickness, cv2.LINE_AA)
        return img

    def get_text_size(self, text: str, style: DrawStyle) -> Tuple[int, int]:
        scale = style.font_size / 26.0 * self.font_scale
        thickness = max(1, int(style.font_size / 13))
        (w, h), baseline = cv2.getTextSize(text, self.font_face, scale, thickness)
        return w, h + baseline


class PillowTextRenderer(TextRenderer):
    """Pillow 文本渲染器（支持中文）"""

    def __init__(self, size_cache: TextSizeCache = None):
        self._size_cache = size_cache

    def set_cache(self, cache: TextSizeCache) -> None:
        self._size_cache = cache

    def render(
            self,
            img: np.ndarray,
            text: str,
            position: Tuple[int, int],
            color: Tuple[int, int, int],
            style: DrawStyle
    ) -> np.ndarray:
        pil_img = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(pil_img)
        
        font = self._get_font(style)
        rgb_color = (color[2], color[1], color[0])
        draw.text(position, text, font=font, fill=rgb_color)

        return cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)

    def render_batch(
            self,
            img: np.ndarray,
            texts: List[Tuple[str, Tuple[int, int], Tuple[int, int, int]]],
            style: DrawStyle
    ) -> np.ndarray:
        """批量渲染文本（只做一次颜色空间转换）"""
        if not texts:
            return img

        pil_img = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(pil_img)
        font = self._get_font(style)

        for text, pos, bgr_color in texts:
            rgb_color = (bgr_color[2], bgr_color[1], bgr_color[0])
            draw.text(pos, text, font=font, fill=rgb_color)

        return cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)

    def get_text_size(self, text: str, style: DrawStyle) -> Tuple[int, int]:
        if self._size_cache is not None:
            parts = text.rsplit(' ', 1)
            if len(parts) == 2:
                label = parts[0]
                return self._size_cache.get_size(label, style.font_size)
        
        font = self._get_font(style)
        bbox = ImageDraw.Draw(Image.new('RGB', (1, 1))).textbbox((0, 0), text, font=font)
        return bbox[2] - bbox[0], bbox[3] - bbox[1]

    def _get_font(self, style: DrawStyle) -> ImageFont.FreeTypeFont:
        if self._size_cache is not None:
            return self._size_cache.get_font(style.font_size)
        
        try:
            return ImageFont.truetype(style.font_path, style.font_size)
        except OSError:
            return ImageFont.load_default()
