#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
视频流管理模块

开发顺序: 底层 6/7
依赖: cv2, numpy (独立模块)
"""

from dataclasses import dataclass
from enum import Enum
from typing import Tuple, Optional
import time

import cv2
import numpy as np


class Resolution(Enum):
    """常用分辨率预设"""
    R_480P = (640, 480)
    R_720P = (1280, 720)
    R_1080P = (1920, 1080)
    R_1440P = (2560, 1440)
    R_4K = (3840, 2160)
    
    @property
    def width(self) -> int:
        return self.value[0]
    
    @property
    def height(self) -> int:
        return self.value[1]
    
    @property
    def size(self) -> Tuple[int, int]:
        return self.value


@dataclass
class StreamConfig:
    """视频流配置"""
    input_width: int = 1280
    input_height: int = 720
    input_fps: int = 30
    
    output_width: Optional[int] = None
    output_height: Optional[int] = None
    output_fps: Optional[int] = None
    
    def __post_init__(self):
        if self.output_width is None:
            self.output_width = self.input_width
        if self.output_height is None:
            self.output_height = self.input_height
        if self.output_fps is None:
            self.output_fps = self.input_fps
    
    @property
    def input_size(self) -> Tuple[int, int]:
        return (self.input_width, self.input_height)
    
    @property
    def output_size(self) -> Tuple[int, int]:
        return (self.output_width, self.output_height)
    
    @classmethod
    def create(
        cls,
        input_resolution: Resolution = Resolution.R_720P,
        input_fps: int = 30,
        output_resolution: Optional[Resolution] = None,
        output_fps: Optional[int] = None
    ) -> "StreamConfig":
        return cls(
            input_width=input_resolution.width,
            input_height=input_resolution.height,
            input_fps=input_fps,
            output_width=output_resolution.width if output_resolution else None,
            output_height=output_resolution.height if output_resolution else None,
            output_fps=output_fps
        )


class VideoStream:
    """
    视频流管理器
    
    支持摄像头和视频文件，可独立控制输入/输出分辨率
    """
    
    def __init__(
        self,
        source,
        config: Optional[StreamConfig] = None,
        window_name: str = "Video Stream"
    ):
        self.source = source
        self.config = config or StreamConfig()
        self.window_name = window_name
        
        self._cap: Optional[cv2.VideoCapture] = None
        self._writer: Optional[cv2.VideoWriter] = None
        self._is_camera = isinstance(source, int) or (isinstance(source, str) and source.isdigit())
        
        self._frame_count = 0
        self._start_time = None
    
    def open(self) -> bool:
        """打开视频流"""
        source = int(self.source) if self._is_camera else self.source
        self._cap = cv2.VideoCapture(source)
        
        if not self._cap.isOpened():
            print(f"[ERROR] 无法打开视频源: {self.source}")
            return False
        
        if self._is_camera:
            self._setup_camera()
        else:
            self._read_video_params()
        
        self._start_time = time.perf_counter()
        self._print_info()
        return True
    
    def _setup_camera(self):
        """设置摄像头参数"""
        cfg = self.config
        
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg.input_width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.input_height)
        self._cap.set(cv2.CAP_PROP_FPS, cfg.input_fps)
        
        actual_width = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        actual_fps = int(self._cap.get(cv2.CAP_PROP_FPS))
        
        if actual_width != cfg.input_width or actual_height != cfg.input_height:
            print(f"[WARN] 摄像头实际分辨率: {actual_width}x{actual_height}")
            cfg.input_width = actual_width
            cfg.input_height = actual_height
        
        if actual_fps != cfg.input_fps:
            print(f"[WARN] 摄像头实际帧率: {actual_fps}fps")
            cfg.input_fps = actual_fps
    
    def _read_video_params(self):
        """读取视频文件参数"""
        cfg = self.config
        
        cfg.input_width = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        cfg.input_height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        cfg.input_fps = int(self._cap.get(cv2.CAP_PROP_FPS)) or 30
        
        if self.config.output_width is None:
            cfg.output_width = cfg.input_width
        if self.config.output_height is None:
            cfg.output_height = cfg.input_height
        if self.config.output_fps is None:
            cfg.output_fps = cfg.input_fps
    
    def _print_info(self):
        cfg = self.config
        source_type = "摄像头" if self._is_camera else "视频文件"
        print(f"[INFO] {source_type}: {self.source}")
        print(f"  输入: {cfg.input_width}x{cfg.input_height} @ {cfg.input_fps}fps")
        print(f"  输出: {cfg.output_width}x{cfg.output_height}")
    
    def read(self) -> Optional[np.ndarray]:
        """读取一帧"""
        if self._cap is None:
            return None
        
        ret, frame = self._cap.read()
        if not ret:
            return None
        
        self._frame_count += 1
        return frame
    
    def prepare_output(self, frame: np.ndarray) -> np.ndarray:
        """准备输出帧（缩放到输出分辨率）"""
        cfg = self.config
        h, w = frame.shape[:2]
        
        if w == cfg.output_width and h == cfg.output_height:
            return frame
        
        return cv2.resize(frame, (cfg.output_width, cfg.output_height))
    
    def show(self, frame: np.ndarray, wait_key: int = 1) -> int:
        """显示帧"""
        output_frame = self.prepare_output(frame)
        cv2.imshow(self.window_name, output_frame)
        return cv2.waitKey(wait_key) & 0xFF
    
    def start_recording(self, output_path: str, codec: str = "mp4v"):
        """开始录制"""
        cfg = self.config
        fourcc = cv2.VideoWriter_fourcc(*codec)
        self._writer = cv2.VideoWriter(
            output_path, fourcc,
            cfg.output_fps,
            (cfg.output_width, cfg.output_height)
        )
        print(f"[INFO] 开始录制: {output_path}")
    
    def write(self, frame: np.ndarray):
        """写入一帧到视频"""
        if self._writer is not None:
            output_frame = self.prepare_output(frame)
            self._writer.write(output_frame)
    
    def stop_recording(self):
        """停止录制"""
        if self._writer is not None:
            self._writer.release()
            self._writer = None
            print("[INFO] 录制已停止")
    
    def close(self):
        """关闭视频流"""
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        
        self.stop_recording()
        cv2.destroyAllWindows()
    
    def get_stats(self) -> dict:
        """获取统计信息"""
        elapsed = time.perf_counter() - self._start_time if self._start_time else 0
        avg_fps = self._frame_count / elapsed if elapsed > 0 else 0
        
        return {
            "frame_count": self._frame_count,
            "elapsed_time": elapsed,
            "avg_fps": avg_fps
        }
    
    def __enter__(self):
        self.open()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False
    
    def __iter__(self):
        return self
    
    def __next__(self) -> np.ndarray:
        frame = self.read()
        if frame is None:
            raise StopIteration
        return frame


def create_camera_stream(
    camera_id: int = 0,
    resolution: Resolution = Resolution.R_720P,
    fps: int = 30,
    output_resolution: Optional[Resolution] = None
) -> VideoStream:
    """创建摄像头流"""
    config = StreamConfig.create(
        input_resolution=resolution,
        input_fps=fps,
        output_resolution=output_resolution
    )
    return VideoStream(camera_id, config)
