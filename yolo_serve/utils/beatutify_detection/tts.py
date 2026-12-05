#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
TTS 语音提醒模块

开发顺序: 底层 7/7
依赖: pyttsx3 (独立模块)
"""

import time
import queue
import threading
import logging
from typing import Optional, List
from dataclasses import dataclass

logger = logging.getLogger(__name__)


def init_tts_engine():
    """初始化语音合成引擎"""
    try:
        import pyttsx3
        engine = pyttsx3.init()
        engine.setProperty('rate', 150)
        engine.setProperty('volume', 1.0)
        
        voices = engine.getProperty('voices')
        for voice in voices:
            if 'zh' in voice.id.lower() or 'chinese' in voice.id.lower():
                engine.setProperty('voice', voice.id)
                break
        
        return engine
    except Exception as e:
        logger.warning(f"TTS 引擎初始化失败: {e}")
        return None


class TTSThread(threading.Thread):
    """非阻塞 TTS 播报线程"""
    
    def __init__(self, engine, max_queue_size: int = 5):
        super().__init__(daemon=True)
        self.engine = engine
        self.queue = queue.Queue(maxsize=max_queue_size)
        self.running = True
    
    def say(self, text: str) -> bool:
        """提交播报任务（非阻塞）"""
        try:
            self.queue.put_nowait(text)
            return True
        except queue.Full:
            return False
    
    def run(self):
        while self.running:
            try:
                text = self.queue.get(timeout=0.5)
                if not self.running or text is None:
                    break
                
                if self.engine and text:
                    try:
                        self.engine.say(text)
                        self.engine.runAndWait()
                    except Exception as e:
                        logger.warning(f"TTS 播报失败: {e}")
                
                self.queue.task_done()
            except queue.Empty:
                continue
    
    def stop(self):
        """停止线程"""
        self.running = False
        while not self.queue.empty():
            try:
                self.queue.get_nowait()
            except queue.Empty:
                break
        try:
            self.queue.put_nowait(None)
        except queue.Full:
            pass


@dataclass
class TTSConfig:
    """TTS 配置"""
    enable: bool = True
    duration: float = 3.0
    interval: float = 10.0
    text: str = "您已进入施工场所,请规范佩戴安全帽!!!"
    
    # 类别 ID
    person_class_id: int = 2
    head_class_id: int = 0
    helmet_class_id: int = 4


class TTSManager:
    """TTS 管理器"""
    
    def __init__(self, config: TTSConfig = None):
        self.config = config or TTSConfig()
        self.engine = None
        self.worker: Optional[TTSThread] = None
        
        self._state = {
            "no_helmet_start_time": None,
            "last_tts_time": None
        }
        
        if self.config.enable:
            self._init()
    
    def _init(self):
        self.engine = init_tts_engine()
        if self.engine:
            self.worker = TTSThread(self.engine)
            self.worker.start()
            logger.info("TTS 非阻塞播报线程已启动")
    
    @property
    def is_ready(self) -> bool:
        return self.config.enable and self.engine is not None and self.worker is not None
    
    def process(self, class_ids: List[int]) -> bool:
        """处理一帧的检测结果"""
        if not self.is_ready:
            return False
        
        now = time.time()
        cfg = self.config
        
        has_person = cfg.person_class_id in class_ids
        has_head = cfg.head_class_id in class_ids
        has_helmet = cfg.helmet_class_id in class_ids
        
        last_tts = self._state.get("last_tts_time")
        if last_tts and (now - last_tts < cfg.interval):
            self._state["no_helmet_start_time"] = None
            return False
        
        if has_person and has_head and not has_helmet:
            if self._state["no_helmet_start_time"] is None:
                self._state["no_helmet_start_time"] = now
            elif now - self._state["no_helmet_start_time"] >= cfg.duration:
                self.worker.say(cfg.text)
                self._state["last_tts_time"] = now
                self._state["no_helmet_start_time"] = None
                return True
        else:
            self._state["no_helmet_start_time"] = None
        
        return False
    
    def say(self, text: str) -> bool:
        """手动播报"""
        if self.is_ready:
            return self.worker.say(text)
        return False
    
    def stop(self):
        """停止 TTS"""
        if self.worker:
            self.worker.stop()
            self.worker.join(timeout=2)
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop()
        return False
