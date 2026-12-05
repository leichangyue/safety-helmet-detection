#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
安全帽检测 - 命令行入口

开发顺序: 顶层
依赖: utils (中间层)

使用示例：
    # 基础用法
    python run_detect.py --model best.pt --source 0
    
    # 指定分辨率
    python run_detect.py --model best.pt --source 0 --resolution 1080p --fps 60
    
    # 输出不同分辨率
    python run_detect.py --model best.pt --source 0 --resolution 1080p --output-resolution 720p
    
    # 自定义 TTS
    python run_detect.py --model best.pt --source 0 --tts-duration 5 --tts-interval 15
    
    # 禁用 TTS
    python run_detect.py --model best.pt --source 0 --no-tts
    
    # 保存视频
    python run_detect.py --model best.pt --source 0 --save output.mp4
    
    # 处理视频文件
    python run_detect.py --model best.pt --source video.mp4 --output-resolution 720p
"""

import argparse
import os
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from utils.infer_config import InferConfig, RESOLUTION_OPTIONS
from utils.stream_processor import StreamProcessor


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="安全帽检测系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
    示例: 
    # 摄像头检测
    python run_detect.py --model best.pt --source 0
    
    # 1080p 采集，720p 输出
    python run_detect.py --model best.pt --source 0 --resolution 1080p --output-resolution 720p
    
    # 自定义 TTS
    python run_detect.py --model best.pt --source 0 --tts-duration 5 --tts-interval 15
    
    # 处理视频文件
    python run_detect.py --model best.pt --source video.mp4 --save result.mp4
        """
    )
    
    # 基础参数
    parser.add_argument("--model", type=str,
            default=os.getenv("YOLO_MONITOR_MODEL") or str(
                PROJECT_ROOT / "models" / "checkpoints" / "train-2-20261204-015740-yolo12n-best.pt"
            ),
                        help="YOLO 模型路径 (.pt)")
    parser.add_argument("--source", type=str, default="0",
                        help="视频源 (摄像头ID 或 视频文件路径)")
    parser.add_argument("--conf", type=float, default=0.5,
                        help="置信度阈值 (默认 0.5)")
    parser.add_argument("--iou", type=float, default=0.45,
                        help="NMS IoU 阈值 (默认 0.45)")
    
    # 分辨率参数
    parser.add_argument("--resolution", type=str, default="720p",
                        choices=list(RESOLUTION_OPTIONS.keys()),
                        help="输入分辨率 (仅摄像头有效)")
    parser.add_argument("--fps", type=int, default=60,
                        help="输入帧率 (仅摄像头有效)")
    parser.add_argument("--output-resolution", type=str, default=None,
                        choices=list(RESOLUTION_OPTIONS.keys()),
                        help="输出分辨率 (默认与输入相同)")
    
    # 显示参数
    parser.add_argument("--english",
                        default=False,
                        # action="store_true",
                        help="使用英文标签")
    parser.add_argument("--no-fps", action="store_true",
                        help="不显示 FPS 信息")
    
    # 输出参数
    parser.add_argument("--save", type=str, default=None,
                        help="保存视频路径")
    
    # TTS 参数
    parser.add_argument("--no-tts", action="store_true",
                        help="禁用 TTS 语音提醒")
    parser.add_argument("--tts-duration", type=float, default=3.0,
                        help="违规持续多少秒触发提醒 (默认 3)")
    parser.add_argument("--tts-interval", type=float, default=10.0,
                        help="两次提醒最小间隔秒数 (默认 10)")
    parser.add_argument("--tts-text", type=str,
                        default="您已进入施工场所,请规范佩戴安全帽!!!",
                        help="TTS 提醒文本")
    
    return parser.parse_args()


def main():
    """主入口"""
    args = parse_args()
    
    # 验证模型文件
    model_path = Path(args.model)
    if not model_path.exists():
        print(f"[ERROR] 模型文件不存在: {args.model}")
        sys.exit(1)
    
    # 创建配置
    config = InferConfig.from_args(args)
    
    # 打印配置
    print("=" * 50)
    print("安全帽检测系统")
    print("=" * 50)
    print(f"模型: {config.model_path}")
    print(f"视频源: {config.source}")
    print(f"输入分辨率: {config.input_resolution} @ {config.input_fps}fps")
    if config.output_resolution:
        print(f"输出分辨率: {config.output_resolution}")
    print(f"置信度阈值: {config.conf_threshold}")
    print(f"TTS: {'启用' if config.tts_enable else '禁用'}")
    print("=" * 50)
    
    # 创建处理器并运行
    processor = StreamProcessor(config)
    processor.run()


if __name__ == "__main__":
    main()
