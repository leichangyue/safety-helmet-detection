#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
推理配置模块

开发顺序: 中间层 1/3
依赖: 无
"""

from dataclasses import dataclass, field
from typing import Dict, Tuple, List, Optional

from utils.paths import DETECTION_FONT_PATH


# ==================== 模型类别配置 ====================

CLASS_NAMES: List[str] = [
    "head",              # 0 - 裸头
    "ordinary_clothes",  # 1 - 普通衣物
    "person",            # 2 - 行人
    "reflective_vest",   # 3 - 反光背心
    "safety_helmet"      # 4 - 安全帽
]

LABEL_MAPPING: Dict[str, str] = {
    "head": "未佩戴安全帽",
    "ordinary_clothes": "常服",
    "person": "人",
    "reflective_vest": "穿反光衣",
    "safety_helmet": "带安全帽"
}

COLOR_MAPPING: Dict[str, Tuple[int, int, int]] = {
    "head": (52, 74, 207),           # 橙黄 - 警告（未戴帽）BGR  RGB
    "ordinary_clothes": (180, 180, 180),  # 灰色
    "person": (119, 119, 119),        # 蓝色
    "reflective_vest": (0, 255, 0),  # 绿色 - 安全
    "safety_helmet": (0, 255, 0)     # 绿色 - 安全
}


# ==================== 分辨率配置 ====================

RESOLUTION_OPTIONS: Dict[str, Tuple[int, int]] = {
    "480p": (640, 480),
    "720p": (1280, 720),
    "1080p": (1920, 1080),
    "1440p": (2560, 1440),
    "4k": (3840, 2160),
}


# ==================== 推理配置 ====================

@dataclass
class InferConfig:
    """推理配置"""
    # 模型参数
    model_path: str = ""
    conf_threshold: float = 0.5
    iou_threshold: float = 0.45
    
    # 视频参数
    source: str = "0"
    input_resolution: str = "720p"
    input_fps: int = 30
    output_resolution: Optional[str] = None
    
    # 显示参数
    use_chinese: bool = True
    show_fps: bool = True
    font_path: str = DETECTION_FONT_PATH
    
    # 输出参数
    save_path: Optional[str] = None
    
    # TTS 参数
    tts_enable: bool = True
    tts_duration: float = 3.0
    tts_interval: float = 10.0
    tts_text: str = "您已进入施工场所,请规范佩戴安全帽!!!"
    
    def get_input_size(self) -> Tuple[int, int]:
        """获取输入分辨率 (width, height)"""
        return RESOLUTION_OPTIONS.get(self.input_resolution, (1280, 720))
    
    def get_output_size(self) -> Optional[Tuple[int, int]]:
        """获取输出分辨率 (width, height)"""
        if self.output_resolution:
            return RESOLUTION_OPTIONS.get(self.output_resolution)
        return None
    
    @classmethod
    def from_args(cls, args) -> "InferConfig":
        """从命令行参数创建配置"""
        return cls(
            model_path=args.model,
            conf_threshold=args.conf,
            iou_threshold=args.iou,
            source=args.source,
            input_resolution=args.resolution,
            input_fps=args.fps,
            output_resolution=args.output_resolution,
            use_chinese=not args.english,
            show_fps=not args.no_fps,
            save_path=args.save,
            tts_enable=not args.no_tts,
            tts_duration=args.tts_duration,
            tts_interval=args.tts_interval,
            tts_text=args.tts_text
        )
