#!/usr/bin/env python
# -*- coding:utf-8 -*-
# @FileName  :init_project.py
# @Time      :2025/12/18 16:30:52
# @Author    :雨霓同学
# @Project   :yolo_server
# @Function  :项目初始化脚本，运行脚本时，会自动创建项目核心目录信息，并检查项目核心目录信息


from utils.logging_utils import get_logger
from  utils.paths import (ROOT_DIR,
                        LOGGING_DIR,
                        RAW_DATA_DIR,
                        get_dirs_to_initialize,
                        # get_raw_data_dirs_to_check
                        )
from typing import List
from utils.performance_utils import time_it
LINE_WIDTH: int = 60

# 初始化项目专属Logger
logger = get_logger(base_path=LOGGING_DIR, log_type="init_project",temp_log=False)

@time_it(iterations=1, name="项目初始化",logger_instance=logger)
def initialize_project() -> None:
    """
    初始化项目核心目录信息
    :return:
    """
    logger.info("开始初始化项目核心目录信息".center(LINE_WIDTH, '='))
    logger.info(f"项目核心目录为：{ROOT_DIR}")
    created_dirs: List = []  # 用于记录本次创建的目录
    exists_dirs: List = []  # 用于记录本次存在的目录

    # 1. 检查并创建项目核心目录
    logger.info("检查并创建项目核心目录".center(LINE_WIDTH, '='))
    dirs_to_create = get_dirs_to_initialize() # 直接获取核心目录列表
    for d in dirs_to_create:
        rel_path = d.relative_to(ROOT_DIR)
        if not d.exists():
            try:
                d.mkdir(parents=True, exist_ok=True)
                logger.info(f"已经成功创建目录：{rel_path}")
                created_dirs.append(d)
            except Exception as e:
                logger.error(f"创建目录{rel_path} 失败: {e}")
                created_dirs.append(f"{rel_path} (创建失败: {e})")
        else:
            logger.info(f"目录已存在：{rel_path}")
            exists_dirs.append(d)
    logger.info(f"项目核心目录检查创建完毕".center(LINE_WIDTH, '='))

    # 2. 检查原始数据目录（这里是唯一修改的地方）
    logger.info("开始检查原始数据目录".center(LINE_WIDTH, '='))
    raw_data_status = []
    rel_raw = RAW_DATA_DIR.relative_to(ROOT_DIR)

    if not RAW_DATA_DIR.exists():
        msg = f"原始数据集根目录不存在: {RAW_DATA_DIR.resolve()}\n" \
            f"请在该目录下创建一个以“数据集名称”命名的文件夹，里面放入 images 和 annotations 子目录。"
        logger.warning(msg)
        raw_data_status.append(f"{rel_raw} 不存在 → 请创建并放入数据集文件夹")
    elif not any(RAW_DATA_DIR.iterdir()):
        msg = f"原始数据集根目录为空: {RAW_DATA_DIR.resolve()}\n" \
            f"请创建一个文件夹（名称即为你的数据集名），结构如下：\n" \
            f"{rel_raw}/你的数据集名称/\n" \
            f"├── images/\n" \
            f"└── annotations/"
        logger.warning(msg)
        raw_data_status.append(f"{rel_raw} 为空 → 请放入至少一个数据集文件夹")
    else:
        # 有内容，列出子文件夹（即用户的数据集）
        sub_dirs = [p for p in RAW_DATA_DIR.iterdir() if p.is_dir()]
        logger.info(f"原始数据集根目录就绪，检测到 {len(sub_dirs)} 个数据集文件夹")
        raw_data_status.append(f"{rel_raw} 就绪（包含 {len(sub_dirs)} 个数据集文件夹）")
        for sub in sorted(sub_dirs):
            raw_data_status.append(f"  • {sub.name}")
    # 3. 输出初始化汇总信息
    logger.info("项目初始化汇总信息".center(LINE_WIDTH, '='))
    logger.info(f"项目核心目录: {len(created_dirs)}个")
    for d in created_dirs:
        logger.info(f"创建目录: {d}")
    if not created_dirs:
        logger.info("本次项目初始化过程中,没有创建任何目录")
    logger.info(f"原始数据目录状态如下:")
    for status in raw_data_status:
        logger.info(f"- {status}")
    logger.info(f"项目初始化完毕".center(LINE_WIDTH, '='))
    logger.info(f"如果需要进行数据转换，请务必准好数据转换脚本，并运行该脚本进行数据转换")
    logger.info("=" * LINE_WIDTH)


if __name__ == "__main__":
    initialize_project()
