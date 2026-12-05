#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
流处理器模块

开发顺序: 中间层 3/3
依赖: infer_config, infer_detector, beautify_detection
"""

import time
from typing import Optional, Callable

import cv2
import numpy as np

from utils.infer_config import InferConfig
from utils.infer_detector import SafetyHelmetDetector
from utils.beatutify_detection.video_stream import VideoStream, StreamConfig
from utils.beatutify_detection.tts import TTSManager, TTSConfig


class StreamProcessor:
    """
    流处理器
    
    整合视频流、检测器、TTS
    """
    
    def __init__(self, config: InferConfig):
        """
        初始化流处理器
        
        Args:
            config: 推理配置
        """
        self.config = config
        
        # 初始化检测器
        self.detector = SafetyHelmetDetector(
            model_path=config.model_path,
            conf_threshold=config.conf_threshold,
            iou_threshold=config.iou_threshold,
            font_path=config.font_path
        )
        
        # 初始化 TTS
        self.tts: Optional[TTSManager] = None
        if config.tts_enable:
            tts_config = TTSConfig(
                enable=True,
                duration=config.tts_duration,
                interval=config.tts_interval,
                text=config.tts_text
            )
            self.tts = TTSManager(tts_config)
            if self.tts.is_ready:
                print(f"[INFO] TTS 已启用 (持续{config.tts_duration}s触发, 间隔{config.tts_interval}s)")
            else:
                print("[WARN] TTS 初始化失败，语音功能禁用")
        
        # 视频流（稍后初始化）
        self.stream: Optional[VideoStream] = None
        
        # 统计
        self._frame_times = []
    
    def _create_stream(self) -> VideoStream:
        """创建视频流"""
        cfg = self.config
        is_camera = cfg.source.isdigit()
        
        input_w, input_h = cfg.get_input_size()
        output_size = cfg.get_output_size()
        
        if is_camera:
            stream_config = StreamConfig(
                input_width=input_w,
                input_height=input_h,
                input_fps=cfg.input_fps,
                output_width=output_size[0] if output_size else None,
                output_height=output_size[1] if output_size else None
            )
            source = int(cfg.source)
        else:
            stream_config = StreamConfig(
                output_width=output_size[0] if output_size else None,
                output_height=output_size[1] if output_size else None
            )
            source = cfg.source
        
        return VideoStream(source, stream_config, window_name="Safety Helmet Detection")
    
    def run(
        self,
        on_frame: Optional[Callable[[np.ndarray, float], None]] = None
    ):
        """
        运行检测流程
        
        Args:
            on_frame: 每帧回调函数 (frame, fps) -> None
        """
        cfg = self.config
        
        # 创建视频流
        self.stream = self._create_stream()
        if not self.stream.open():
            return
        
        # 开始录制
        if cfg.save_path:
            self.stream.start_recording(cfg.save_path)
        
        self._print_shortcuts()
        
        try:
            self._process_loop(on_frame)
        finally:
            self._cleanup()
    
    def _print_shortcuts(self):
        """打印快捷键提示"""
        print("\n[INFO] 快捷键:")
        print("  q - 退出")
        print("  s - 截图")
        print("  r - 开始/停止录制")
        print("  t - 手动触发语音测试")
        print("-" * 50)
    
    def _process_loop(self, on_frame: Optional[Callable]):
        """处理循环"""
        cfg = self.config
        
        for frame in self.stream:
            t0 = time.perf_counter()
            
            # 检测并绘制
            result, class_ids = self.detector.detect_and_draw(
                frame, use_chinese=cfg.use_chinese
            )
            
            # TTS 处理
            if self.tts and self.tts.is_ready:
                self.tts.process(class_ids)
            
            elapsed = (time.perf_counter() - t0) * 1000
            self._frame_times.append(elapsed)
            fps = 1000 / elapsed if elapsed > 0 else 0
            
            # 绘制信息
            if cfg.show_fps:
                self._draw_info(result, fps, elapsed)
            
            # 回调
            if on_frame:
                on_frame(result, fps)
            
            # 显示
            key = self.stream.show(result)
            
            # 写入视频
            if cfg.save_path:
                self.stream.write(result)
            
            # 按键处理
            if not self._handle_key(key, result):
                break
    
    def _draw_info(self, frame: np.ndarray, fps: float, elapsed: float):
        """绘制信息"""
        info_text = f"FPS: {fps:.1f} | {elapsed:.1f}ms"
        if self.tts and self.tts.is_ready:
            info_text += " | TTS: ON"
        cv2.putText(
            frame, info_text,
            (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2
        )
    
    def _handle_key(self, key: int, frame: np.ndarray) -> bool:
        """
        处理按键
        
        Returns:
            是否继续运行
        """
        if key == ord('q'):
            return False
        elif key == ord('s'):
            screenshot_path = f"screenshot_{self.stream._frame_count}.jpg"
            cv2.imwrite(screenshot_path, self.stream.prepare_output(frame))
            print(f"[INFO] 截图: {screenshot_path}")
        elif key == ord('r'):
            if self.stream._writer is None:
                self.stream.start_recording(f"recording_{int(time.time())}.mp4")
            else:
                self.stream.stop_recording()
        elif key == ord('t'):
            if self.tts and self.tts.is_ready:
                self.tts.say("语音测试成功")
                print("[INFO] 语音测试")
        
        return True
    
    def _cleanup(self):
        """清理资源"""
        if self.tts:
            self.tts.stop()
        
        if self.stream:
            self.stream.close()
        
        # 打印统计
        if self._frame_times:
            stats = self.stream.get_stats() if self.stream else {}
            print(f"\n[INFO] 统计:")
            print(f"  总帧数: {stats.get('frame_count', len(self._frame_times))}")
            print(f"  平均处理: {np.mean(self._frame_times):.2f}ms")
            if stats.get('avg_fps'):
                print(f"  实际 FPS: {stats['avg_fps']:.1f}")
