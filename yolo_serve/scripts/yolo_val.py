#!/usr/bin/env python
# -*- coding:utf-8 -*-
# @FileName  :yolo_val.py
# @Time      :2025/12/24 09:17:36
# @Author    :雨霓同学
# @Project   :yolo_server
# @Function  :YOLO模型验证
import sys
from pathlib import Path
project_path = Path(__file__).parent.parent
utils_path = project_path / "utils"
sys.path.insert(0, str(project_path))
sys.path.insert(1, str(utils_path))
import argparse

from utils.config.base import  ProjectConfig
from utils.val_service import ValService

def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="YOLO 验证脚本",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""示例:python script/yolo_val.py --model best.pt --split test"""
    )
    # 配置文件
    parser.add_argument("--config",default="val.yaml", type=str, help="配置文件路径")
    parser.add_argument("--model",
                default="train4-20251223-182317-yolov8n-best.pt", type=str, help="模型路径")
    parser.add_argument("--data",
                default="data.yaml", type=str, help="数据集路径")

    # 验证控制
    parser.add_argument("--split",type=str, default="test",
                choices=["train","val","test"], help="验证集或测试集")

    parser.add_argument("--batch",type=int, default=16, help="验证批次大小")
    parser.add_argument("--conf",type=float, help="验证置信度")
    parser.add_argument("--iou",type=float, help="验证IOU")
    parser.add_argument("--device",type=str,default=None, help="验证设备")
    parser.add_argument("--half",default=True, help="半精度推理")
    # 评估图表生成
    parser.add_argument("--plots",default=True, help="生成验证结果图表")
    parser.add_argument("--save-json",default=True, help="保存验证结果JSON")
    # 输出配置
    parser.add_argument("--task",type=str, default="detect_val",help="任务类型")
    parser.add_argument("--name",type=str, default="val", help="输出文件名")
    parser.add_argument("--exist-ok",action="store_true", help="存在同名文件时是否覆盖")
    # 其他参数
    parser.add_argument("--verbose", action="store_true", help="详细输出")
    parser.add_argument("--workers", type=int, default=8, help="验证工作线程数")
    return parser.parse_args()

def main():
    try:
        # 解析参数
        args = parse_args()
        # 创建项目配置
        project_config = ProjectConfig(root_dir=project_path)
        # 创建验证服务
        service = ValService(project_config)

        # 转换为参数字典
        args_dict = vars(args)
        cli_args = {}

        for k, v in args_dict.items():
            if v is not None and k != "config":
                key = k.replace("-", "_")
                cli_args[key] = v
        # 执行验证
        result = service.validate(
            yaml_path=args.config,
            cli_args=cli_args
        )
        print(result)
        return 0 if result.success else 1
    except KeyboardInterrupt:
        # Ctrl+C 中断
        print("\n用户中断")
        return 130
    except Exception as e:
        # 未预期的错误
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    sys.exit(main())
