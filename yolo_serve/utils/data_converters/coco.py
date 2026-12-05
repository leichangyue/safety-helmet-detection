#!/usr/bin/env python
# -*- coding:utf-8 -*-
# @FileName  :coco.py
# @Time      :2025/6/24 14:40:16
# @Author    :雨霓同学
# @Project   :BTD
# @Function  :COCO JSON格式转换为YOLO格式

import json
import logging
import datetime
import shutil
from pathlib import Path
from typing import List

from ultralytics.data.converter import convert_coco
from utils.paths import RAW_DATA_DIR, YOLO_STAGED_LABELS_DIR

logger = logging.getLogger(__name__)


def convert_coco_json_to_yolo(
        json_input_dir: Path,
        output_labels_dir: Path = None,
        task: str = "detection",
        cls91to80: bool = False) -> List[str]:
    """
    将COCO JSON格式转换为YOLO格式

    工作流程:
    1. 扫描输入目录中的所有JSON文件
    2. 从JSON中提取类别信息（category_id和name的映射）
    3. 使用ultralytics的convert_coco函数进行格式转换
    4. 将生成的标注文件从临时目录移动到目标目录
    5. 返回类别名称列表供后续使用

    Args:
        json_input_dir: COCO JSON文件所在目录（必须包含annotations.json等COCO格式文件）
        output_labels_dir: YOLO标注输出目录，默认使用YOLO_STAGED_LABELS_DIR
        task: 任务类型 - "detection"（目标检测）或 "segmentation"（实例分割）
        cls91to80: 是否将COCO 91类映射到80类（标准COCO数据集选项）

    Returns:
        List[str]: 按category_id排序的类别名称列表，顺序对应YOLO的类别索引

    Raises:
        FileNotFoundError: 输入目录不存在或没有JSON文件
        ValueError: JSON中没有提取到任何类别信息
    """
    # 记录转换任务的基本信息
    logger.info("=" * 80)
    logger.info("COCO JSON → YOLO 格式转换")
    logger.info(f"输入目录: {json_input_dir}")
    logger.info(f"任务类型: {task}")
    logger.info(f"91→80类映射: {cls91to80}")
    logger.info("=" * 80)

    # 设置默认输出目录
    if output_labels_dir is None:
        output_labels_dir = YOLO_STAGED_LABELS_DIR

    # 检查输入目录并获取JSON文件列表
    if not json_input_dir.exists():
        raise FileNotFoundError(f"JSON输入目录不存在: {json_input_dir}")

    json_files_found = list(json_input_dir.glob("*.json"))
    if not json_files_found:
        raise FileNotFoundError(f"输入目录中未找到JSON文件: {json_input_dir}")

    logger.info(f"找到 {len(json_files_found)} 个JSON文件")

    # ==================== 第一步：提取类别信息 ====================
    # COCO格式中，类别ID可能不连续（如1,2,3,5,7），需要建立ID到名称的映射
    logger.info("提取类别信息...")
    all_used_category_ids = set()  # 收集所有标注中实际使用的类别ID
    original_coco_id_to_name_map = {}  # COCO类别ID → 类别名称的映射

    for json_file_path in json_files_found:
        with open(json_file_path, "r", encoding="utf-8") as f:
            coco_data = json.load(f)

        # 从categories字段提取类别映射（所有JSON文件应该有相同的categories）
        if not original_coco_id_to_name_map:
            for cat in coco_data.get('categories', []):
                original_coco_id_to_name_map[cat['id']] = cat['name']

        # 从annotations字段收集实际被使用的类别ID
        for ann in coco_data.get('annotations', []):
            all_used_category_ids.add(ann['category_id'])

    # 构建最终的类别列表（YOLO需要连续的类别索引0,1,2,3...）
    # 按原始COCO ID排序，确保类别顺序稳定
    sorted_used_category_ids = sorted(list(all_used_category_ids))
    classes_name = [original_coco_id_to_name_map[cat_id]
                    for cat_id in sorted_used_category_ids]

    if not classes_name:
        raise ValueError(f"未从JSON文件中提取到任何类别: {json_input_dir}")

    logger.info(f"检测到 {len(classes_name)} 个类别: {classes_name}")

    # ==================== 第二步：调用ultralytics转换 ====================
    logger.info("-" * 80)
    logger.info("调用ultralytics进行转换...")

    # 创建临时目录用于存放ultralytics生成的中间文件
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    temp_dir = RAW_DATA_DIR / f"coco_convert_temp_{timestamp}"
    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)

    # use_segments决定是否转换分割掩码（polygon）
    use_segments = (task == "segmentation")

    # 调用ultralytics的COCO转换函数
    # 生成的文件结构: temp_dir/labels/*.txt
    convert_coco(
        labels_dir=str(json_input_dir),  # COCO JSON所在目录
        save_dir=str(temp_dir),  # 临时输出目录
        use_segments=use_segments,  # 是否包含分割信息
        use_keypoints=False,  # 不转换关键点
        cls91to80=cls91to80,  # COCO 91类→80类映射
        lvis=False  # 不使用LVIS格式
    )
    logger.info("✓ ultralytics转换完成")

    # ==================== 第三步：移动标注文件到目标目录 ====================
    logger.info("-" * 80)
    logger.info("移动标注文件到目标目录...")

    # ultralytics生成的标注文件在labels子目录中
    source_labels_dir = temp_dir / "labels"

    logger.info(f"源目录: {source_labels_dir}")
    logger.info(f"目标目录: {output_labels_dir}")

    # 确保输出目录存在
    output_labels_dir.mkdir(parents=True, exist_ok=True)

    # 递归查找所有txt文件（ultralytics可能会创建子目录）
    all_txt_files = list(source_labels_dir.rglob("*.txt"))
    logger.info(f"找到 {len(all_txt_files)} 个txt文件需要移动")

    # 显示部分文件路径用于调试
    logger.info("源目录结构：")
    for txt_file in all_txt_files[:5]:
        relative_path = txt_file.relative_to(source_labels_dir)
        logger.info(f"  - {relative_path}")
    if len(all_txt_files) > 5:
        logger.info(f"  ... 还有 {len(all_txt_files) - 5} 个文件")

    # 移动文件：平铺到输出目录（不保留子目录结构）
    # 这样做是因为YOLO训练时通常期望标注文件在单一目录中
    moved_count = 0
    for txt_file in all_txt_files:
        target_path = output_labels_dir / txt_file.name

        # 覆盖已存在的文件
        if target_path.exists():
            target_path.unlink()

        shutil.move(str(txt_file), str(target_path))
        moved_count += 1

    logger.info(f"✓ 成功移动 {moved_count} 个文件")

    # 验证输出结果
    output_txt_files = list(output_labels_dir.glob("*.txt"))
    logger.info(f"验证：输出目录中现在有 {len(output_txt_files)} 个txt文件")

    # 清理临时目录
    shutil.rmtree(temp_dir)
    logger.info(f"✓ 已清理临时目录")

    # 输出转换总结
    logger.info("=" * 80)
    logger.info("COCO转换完成")
    logger.info(f"输出目录: {output_labels_dir}")
    logger.info(f"转换文件数: {moved_count}")
    logger.info(f"类别列表: {classes_name}")
    logger.info("=" * 80)

    return classes_name


if __name__ == "__main__":
    # 示例使用：转换本地的COCO数据集
    classes = convert_coco_json_to_yolo(
        json_input_dir=Path(r"data\raw\coco\annotations"),
        output_labels_dir=Path(r"data\raw\testout"),
        task="segmentation", # segmentation
        cls91to80=False
    )
    print(f"检测到的类别: {classes}")