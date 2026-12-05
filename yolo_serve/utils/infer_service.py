#!/usr/bin/env python
# -*- coding:utf-8 -*-
# @FileName  :infer_service.py
# @Time      :2025/12/23 22:41:54
# @Author    :雨霓同学
# @Project   :yolo_server
# @Function  :
# utils/infer_service.py
"""
推理服务：轻量级推理准备服务
职责仅限于：
- 配置加载、合并、验证（自动生成 infer.yaml）
- 模型路径智能解析与加载
- 美化参数计算、TTS 引擎初始化（可选）
- 返回结构化结果供上层自由处理
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from ultralytics import YOLO

from utils.config.base import ProjectConfig
from utils.config.infer_model import YOLOInferConfig
from utils.config.generator import ConfigGenerator
from utils.config.loaders import load_all_sources
from utils.config.merge import ConfigMerger

# 你的工具函数
from utils.beautify import calculate_beautify_params
from utils.tts_utils import init_tts
from utils.paths import CHECKPOINTS_DIR, CONFIGS_DIR, DETECTION_FONT_PATH
from utils.logging_utils import get_logger


@dataclass
class InferResult:
    """推理服务返回结果"""
    config: YOLOInferConfig                  # 最终生效的完整配置
    model: YOLO                               # 已加载的 YOLO 模型
    beautiful_params: Optional[Dict[str, Any]] = None  # 美化参数（若启用）
    tts_engine: Optional[Any] = None          # TTS 引擎实例（若启用）
    save_dir: Optional[Path] = None           # Ultralytics 自动生成的保存目录（预测后可用）
    merger: Optional[ConfigMerger] = None     # 配置合并器（用于溯源报告，可选）


class InferService:
    """
    轻量推理服务
    使用方式：
        service = InferService()
        result = service.prepare(yaml_path="infer.yaml", cli_args={"source": "0", "conf": 0.4})
        for frame_result in result.model.predict(source=result.config.source, stream=True, ...):
            # 你原来的美化 + TTS + 显示/保存逻辑
    """

    def __init__(
        self,
        project_config: Optional[ProjectConfig] = None,
        track_sources: bool = True,  # 是否记录参数来源（推荐开启）
    ):
        self.project_config = project_config or ProjectConfig()
        self.generator = ConfigGenerator()
        self.merger = ConfigMerger(track_sources=track_sources)
        self.logger: Optional[logging.Logger] = None

    def prepare(
        self,
        yaml_path: Optional[str] = None,
        cli_args: Optional[Dict[str, Any]] = None,
    ) -> InferResult:
        """
        准备推理环境，返回结构化结果

        Args:
            yaml_path: infer.yaml 路径（None 时使用 configs/infer.yaml）
            cli_args: 命令行参数字典（如从 argparse 传来的 vars(args)）

        Returns:
            InferResult 实例
        """
        start_time = datetime.now()

        # 1. 确定并检查配置文件
        if yaml_path is None:
            yaml_path = self.project_config.configs_dir / "infer.yaml"
        else:
            yaml_path = Path(yaml_path)
            if not yaml_path.is_absolute():
                yaml_path = self.project_config.configs_dir / yaml_path

        # 自动生成配置文件（仅首次）
        if not yaml_path.exists():
            self._auto_generate_config(yaml_path)

        # 2. 加载所有来源配置
        sources = load_all_sources(
            yaml_path=str(yaml_path),
            yaml_dir=self.project_config.configs_dir,
            cli_args=cli_args,
        )

        # 3. 合并配置
        config = self.merger.merge(
            YOLOInferConfig,
            yaml_config=sources["yaml"],
            cli_config=sources["cli"],
        )

        # 4. 初始化日志（可选，但强烈推荐）
        self.logger = get_logger(
            base_path=self.project_config.logs_dir,
            log_type="infer",
            model_name=config.model,
            temp_log=False,
        )
        self.logger.info("推理服务启动".center(60))
        self.logger.info("=" * 60)
        self._log_config_sources(config)

        # 5. 加载模型（智能路径解析）
        model_path = self._resolve_model_path(config.model)
        self.logger.info(f"加载模型: {model_path}")
        model = YOLO(model_path)

        # 6. 计算美化参数（若启用）
        beautiful_params = None
        if config.beautify:
            resolution_map = {
                "360": (640, 360),
                "480": (640, 480),
                "720": (1280, 720),
                "1080": (1920, 1080),
                "1440": (2560, 1440),
            }
            display_w, display_h = resolution_map.get(config.display_size, (1280, 720))

            # 注意：这里假设你的 beautify_settings 在 yaml 的根下或单独配置
            # 如果你在 yaml 中有 beautify_settings 嵌套，可从 sources["yaml"] 取
            beautiful_params = calculate_beautify_params(
                current_image_height=display_h,
                current_image_width=display_w,
                base_font_size=config.font_size,
                base_line_width=config.line_width,
                base_label_padding_x=config.label_padding_x,
                base_label_padding_y=config.label_padding_y,
                base_radius=config.radius,
                ref_dim_for_scaling=720,
                font_path=DETECTION_FONT_PATH,
                text_color_bgr=(0, 0, 0),
                use_chinese_mapping=config.use_chinese_mapping,
                label_mapping={},  # TODO: 从 yaml 读取
                color_mapping={},  # TODO: 从 yaml 读取
            )

        # 7. 初始化 TTS 引擎（若启用）
        tts_engine = None
        if config.tts_enable:
            tts_engine = init_tts()
            if tts_engine:
                self.logger.info("TTS 引擎初始化成功")
            else:
                self.logger.error("TTS 引擎初始化失败，禁用语音")
                config.tts_enable = False

        # 8. 记录准备耗时
        prepare_time = (datetime.now() - start_time).total_seconds()
        self.logger.info(f"推理环境准备完成，耗时 {prepare_time:.2f} 秒")

        return InferResult(
            config=config,
            model=model,
            beautiful_params=beautiful_params,
            tts_engine=tts_engine,
            merger=self.merger,
        )

    # ========================================================================
    # 内部工具方法
    # ========================================================================

    def _auto_generate_config(self, yaml_path: Path):
        """首次运行时自动生成带详细注释的 infer.yaml"""
        print(f"推理配置文件不存在，自动生成模板: {yaml_path}")
        self.generator.generate(
            YOLOInferConfig,
            yaml_path,
            overwrite=False,
            title="YOLO 推理配置（含美化与语音报警）"
        )
        print(f"✓ 已生成默认配置文件，请编辑后重新运行")
        print(f"  文件路径: {yaml_path}")
        exit(0)  # 友好退出，提醒用户去改配置

    def _resolve_model_path(self, model: str) -> str:
        """智能解析模型路径"""
        model_path = Path(model)

        # 绝对路径或已带 .pt
        if model_path.is_absolute() or model_path.suffix == ".pt":
            return str(model_path)

        # 只写文件名 → 先查 checkpoints
        checkpoint_path = CHECKPOINTS_DIR / model
        if checkpoint_path.exists():
            return str(checkpoint_path)

        # 再查 checkpoints 下带 .pt 的同名文件
        candidates = list(CHECKPOINTS_DIR.glob(f"{model_path.stem}*.pt"))
        if candidates:
            return str(candidates[0])

        # 否则交给 Ultralytics 自动下载（官方模型）
        return model

    def _log_config_sources(self, config: YOLOInferConfig):
        """记录参数来源（简洁版）"""
        self.logger.info("最终配置参数（带来源）".center(60))
        self.logger.info("-" * 60)
        for field_name in config.model_fields.keys():
            value = getattr(config, field_name)
            meta = self.merger.get_metadata(field_name)
            source = meta.source.value if meta else "DEFAULT"
            self.logger.info(f"{field_name:<20}: {value}  ({source})")
        self.logger.info("-" * 60)


# ============================================================================
# 便捷函数（可选）
# ============================================================================

def quick_infer(cli_args: Optional[Dict[str, Any]] = None) -> InferResult:
    """
    一行调用快捷方式
    """
    service = InferService()
    return service.prepare(cli_args=cli_args)
