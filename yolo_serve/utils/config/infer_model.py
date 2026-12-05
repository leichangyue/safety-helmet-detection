# utils/config/infer_model.py
"""
YOLO 推理配置模型
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from pydantic import Field, field_validator

from utils.config.base import BaseConfig


class YOLOInferConfig(BaseConfig):
    """
    YOLO 推理配置：继承 BaseConfig + 添加推理、美化、语音等专属参数。

    字段分组：
    - 核心参数：model, source, task
    - 推理控制：conf, iou, imgsz, half, agnostic_nms, max_det, stream
    - 输出控制：save, save_txt, save_crop, save_frames, show, exist_ok
    - 显示配置：display_size
    - 美化配置：beautify, use_chinese_mapping, font_size, line_width, label_padding, radius
    - 语音报警：tts_enable, tts_duration, tts_interval, tts_text
    - 高级设置：device, classes, vid_stride, augment
    """

    # ========================================================================
    # 核心参数（最常调整）
    # ========================================================================

    model: str = Field(
        default="yolo11n.pt",
        description="模型权重文件路径或文件名",
        json_schema_extra={
            "group": "核心参数",
            "examples": ["yolo11n.pt", "best.pt", "train2-20250704-best.pt"],
            "tips": [
                "支持 .pt 文件",
                "只写文件名时会自动在 checkpoints/ 目录查找",
                "支持 Ultralytics 官方模型名（如 yolo11s.pt）会自动下载"
            ],
            "yaml_comment": "模型权重文件（支持文件名自动查找）"
        }
    )

    source: str = Field(
        default="0",
        description="推理数据源",
        json_schema_extra={
            "group": "核心参数",
            "examples": ["0", "1", "input.mp4", "images/", "rtsp://...", "http://..."],
            "tips": [
                "0/1/...: 摄像头编号",
                "视频文件路径、图片路径、文件夹",
                "支持 RTSP/RTMP/HTTP 流",
                "文件夹时会批量推理所有图片"
            ],
            "yaml_comment": "推理源（摄像头/视频/图片/文件夹/流）"
        }
    )

    task: str = Field(
        default="detect",
        description="任务类型（自动检测时可不填）",
        json_schema_extra={
            "group": "核心参数",
            "examples": ["detect", "segment", "classify", "pose", "obb"],
            "tips": ["通常无需修改，模型文件自带任务信息"],
            "yaml_comment": "任务类型（通常自动识别）"
        }
    )

    # ========================================================================
    # 推理控制
    # ========================================================================

    conf: float = Field(
        default=0.25,
        ge=0.0,
        le=1.0,
        description="置信度阈值",
        json_schema_extra={
            "group": "推理控制",
            "examples": [0.1, 0.25, 0.5],
            "tips": ["越低召回越高但误检增多", "安全场景建议 0.3~0.5"],
            "yaml_comment": "置信度阈值（0.0-1.0）"
        }
    )

    iou: float = Field(
        default=0.45,
        ge=0.0,
        le=1.0,
        description="NMS IOU 阈值",
        json_schema_extra={
            "group": "推理控制",
            "examples": [0.45, 0.7],
            "tips": ["越高去重越严格", "密集目标建议 0.45~0.6"],
            "yaml_comment": "NMS IOU 阈值（0.0-1.0）"
        }
    )

    imgsz: Union[int, List[int]] = Field(
        default=640,
        description="输入图像尺寸",
        json_schema_extra={
            "group": "推理控制",
            "examples": [640, 1280, [640, 640], [1280, 736]],
            "tips": [
                "int: 正方形输入",
                "list: [width, height] 支持矩形",
                "与训练时一致可获得最佳精度"
            ],
            "yaml_comment": "输入尺寸（int 或 [w, h]）"
        }
    )

    half: bool = Field(
        default=False,
        description="是否启用 FP16 半精度推理",
        json_schema_extra={
            "group": "推理控制",
            "examples": [False, True],
            "tips": ["显著加速，但需 GPU 支持 AMP", "RTX 系列推荐开启"],
            "yaml_comment": "半精度推理（加速）"
        }
    )

    agnostic_nms: bool = Field(
        default=False,
        description="类别无关 NMS",
        json_schema_extra={
            "group": "推理控制",
            "examples": [False, True],
            "tips": ["多类别重叠时有用", "一般保持 False"],
            "yaml_comment": "类别无关 NMS"
        }
    )

    max_det: int = Field(
        default=300,
        ge=1,
        description="每张图最大检测数",
        json_schema_extra={
            "group": "推理控制",
            "examples": [100, 300, 1000],
            "tips": ["密集场景可适当增大"],
            "yaml_comment": "最大检测框数"
        }
    )

    stream: bool = Field(
        default=True,
        description="是否启用流式推理（视频/摄像头推荐）",
        json_schema_extra={
            "group": "推理控制",
            "examples": [False, True],
            "tips": ["True: 节省内存，适合实时", "False: 批量推理更快"],
            "yaml_comment": "流式推理（视频推荐开启）"
        }
    )

    vid_stride: int = Field(
        default=1,
        ge=1,
        description="视频帧采样步长",
        json_schema_extra={
            "group": "推理控制",
            "examples": [1, 5, 10],
            "tips": ["越大越快但可能漏检", "实时建议 1"],
            "yaml_comment": "视频帧间隔（1=每帧都推理）"
        }
    )

    augment: bool = Field(
        default=False,
        description="是否启用 TTA（测试时增强）",
        json_schema_extra={
            "group": "推理控制",
            "examples": [False, True],
            "tips": ["略微提升精度，但速度减半"],
            "yaml_comment": "测试时增强（提升精度，降速度）"
        }
    )

    # ========================================================================
    # 输出控制
    # ========================================================================

    save: bool = Field(
        default=True,
        description="是否保存美化后图片/视频",
        json_schema_extra={
            "group": "输出控制",
            "examples": [False, True],
            "tips": ["False 时仅显示或返回结果"],
            "yaml_comment": "保存美化结果"
        }
    )

    save_txt: bool = Field(
        default=False,
        description="是否保存检测框 txt 文件",
        json_schema_extra={
            "group": "输出控制",
            "examples": [False, True],
            "tips": ["标准 YOLO 格式标签"],
            "yaml_comment": "保存 txt 标签"
        }
    )

    save_crop: bool = Field(
        default=False,
        description="是否保存裁剪目标",
        json_schema_extra={
            "group": "输出控制",
            "examples": [False, True],
            "tips": ["每个检测框裁剪一张小图"],
            "yaml_comment": "保存裁剪图像"
        }
    )

    save_frames: bool = Field(
        default=True,
        description="是否保存每一帧美化图像（视频时）",
        json_schema_extra={
            "group": "输出控制",
            "examples": [False, True],
            "tips": ["与 save 视频互补使用"],
            "yaml_comment": "保存单帧图像"
        }
    )

    show: bool = Field(
        default=True,
        description="是否弹出窗口显示",
        json_schema_extra={
            "group": "输出控制",
            "examples": [False, True],
            "tips": ["部署到服务器时建议 False"],
            "yaml_comment": "实时显示窗口"
        }
    )

    exist_ok: bool = Field(
        default=True,
        description="保存目录已存在时是否覆盖",
        json_schema_extra={
            "group": "输出控制",
            "examples": [False, True],
            "yaml_comment": "输出目录已存在是否继续"
        }
    )

    # ========================================================================
    # 显示配置
    # ========================================================================

    display_size: str = Field(
        default="720",
        description="显示/输出分辨率",
        json_schema_extra={
            "group": "显示配置",
            "examples": ["360", "480", "720", "1080", "1440"],
            "tips": [
                "对应高度：360p, 480p, 720p, 1080p, 1440p",
                "美化参数会自动按比例缩放"
            ],
            "yaml_comment": "显示分辨率（自动适配美化参数）"
        }
    )

    # ========================================================================
    # 美化配置
    # ========================================================================

    beautify: bool = Field(
        default=True,
        description="是否启用结果美化",
        json_schema_extra={
            "group": "美化配置",
            "examples": [False, True],
            "tips": ["False 时使用 Ultralytics 原生画框"],
            "yaml_comment": "启用自定义美化"
        }
    )

    use_chinese_mapping: bool = Field(
        default=True,
        description="标签是否显示中文",
        json_schema_extra={
            "group": "美化配置",
            "examples": [False, True],
            "tips": ["需配合 beautify_settings.label_mapping 使用"],
            "yaml_comment": "标签显示中文"
        }
    )

    font_size: int = Field(
        default=26,
        ge=10,
        description="基准字体大小（720p 下）",
        json_schema_extra={
            "group": "美化配置",
            "tips": ["会随 display_size 自动缩放"],
            "yaml_comment": "基准字体大小"
        }
    )

    line_width: int = Field(
        default=4,
        ge=1,
        description="边框基准宽度",
        json_schema_extra={
            "group": "美化配置",
            "tips": ["会随分辨率自动缩放"],
            "yaml_comment": "边框宽度"
        }
    )

    label_padding_x: int = Field(
        default=5,
        ge=0,
        description="标签水平内边距",
        json_schema_extra={"group": "美化配置"}
    )

    label_padding_y: int = Field(
        default=5,
        ge=0,
        description="标签垂直内边距",
        json_schema_extra={"group": "美化配置"}
    )

    radius: int = Field(
        default=4,
        ge=0,
        description="边框圆角半径",
        json_schema_extra={
            "group": "美化配置",
            "tips": ["0 为直角"],
            "yaml_comment": "圆角半径"
        }
    )

    # ========================================================================
    # 语音报警
    # ========================================================================

    tts_enable: bool = Field(
        default=True,
        description="是否启用语音报警",
        json_schema_extra={
            "group": "语音报警",
            "examples": [False, True],
            "tips": ["需安装 TTS 引擎支持"],
            "yaml_comment": "启用语音播报"
        }
    )

    tts_duration: int = Field(
        default=10,
        ge=1,
        description="持续检测到违规后多久开始报警（秒）",
        json_schema_extra={
            "group": "语音报警",
            "tips": ["防止一帧误检就报警"],
            "yaml_comment": "违规持续秒数阈值"
        }
    )

    tts_interval: int = Field(
        default=30,
        ge=1,
        description="两次报警最小间隔（秒）",
        json_schema_extra={
            "group": "语音报警",
            "tips": ["防止重复刷屏报警"],
            "yaml_comment": "报警冷却时间"
        }
    )

    tts_text: str = Field(
        default="您已进入施工场所,请规范佩戴安全帽!!!",
        description="报警播报内容",
        json_schema_extra={
            "group": "语音报警",
            "examples": ["请佩戴安全帽", "检测到未戴安全帽"],
            "yaml_comment": "语音播报文本"
        }
    )

    # ========================================================================
    # 高级设置（继承自 BaseConfig）
    # ========================================================================

    # device, classes 等已在 BaseConfig 中定义，这里可按需覆盖默认值


# ============================================================================
# 演示代码（可选，调试时用）
# ============================================================================

if __name__ == "__main__":
    print("=" * 80)
    print("YOLOInferConfig 演示")
    print("=" * 80)

    config = YOLOInferConfig()
    print("默认配置预览：")
    print(config.model_dump_json(indent=2, exclude_none=True)[:1000] + "...")

    print("\n字段分组：")
    for group, fields in config.get_field_groups().items():
        print(f"  {group}: {len(fields)} 个字段")

    print("\n✅ 配置模型就绪！运行 generate_infer_yaml() 即可生成模板")


