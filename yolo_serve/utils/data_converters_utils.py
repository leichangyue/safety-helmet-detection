#!/usr/bin/env python
# -*- coding:utf-8 -*-
# @FileName  :data_converters_utils.py
# @Time      :2025/12/19 15:43:45
# @Author    :雨霓同学
# @Project   :yolo_server
# @Function  :中间层调度器,会接受来自顶层转换脚本的参数,来调度不同的数据转换脚本
import logging
from pathlib import Path
from typing import  List, Union, Optional

from utils.paths import YOLO_STAGED_LABELS_DIR

# 调用底层的数据转换脚本
from utils.data_converters.coco import convert_coco_json_to_yolo
from utils.data_converters.pascal_voc import convert_pascal_voc_to_yolo

# 模块级的logger，用于记录调度过程
logger = logging.getLogger(__name__)

SUPPORTED_FORMATS = ['coco', "pascal_voc"]

def convert_data_to_yolo(
        input_dir: Path,
        output_labels_dir: Optional[Path] = None,
        annotation_format: str = "pascal_voc",
        final_classes_order: Union[List[str], None] = None,
        coco_task: str = "detection",
        coco_cls91to80: bool = False
        ) -> List[str]:
    """
    将数据转换为YOLO格式,统一的标注格式转换入口，中间层调度器

    :param input_dir: 输入目录，包含原始数据集
    :param output_labels_dir: 输出目录，包含转换后的标签文件
    :param annotation_format: 标注格式，目前支持COCO和Pascal VOC
    :param final_classes_order: 最终的类别顺序，用于转换标签文件
    :param coco_task: COCO任务的类型，如：detection, segmentation
    :param coco_cls91to80: 是否将COCO的91类转换为80类
    :return: 转换后的标签文件列表
    """
    classes = []
    # 统一格式化为小写字符串，并去除首尾空格
    annotation_format = annotation_format.lower().strip()

    # 认为概要日志
    logger.info("=" * 80)
    logger.info(f"标注格式转换类型: {annotation_format.upper()} -> YOLO")
    logger.info(f"输入目录: {input_dir}")
    if output_labels_dir:
        logger.info(f"输出目录: {output_labels_dir}")
    else:
        logger.info(f"输出目录为默认目录")
    logger.info("=" * 80)

    # 用户未指定输出目录时，将使用默认目录
    if output_labels_dir is None:
        output_labels_dir = YOLO_STAGED_LABELS_DIR

    # 格式支持性校验
    if annotation_format not in SUPPORTED_FORMATS:
        raise ValueError(f"不支持的标注格式: {annotation_format}"
                        f"当前支持的格式为: {', '.join(SUPPORTED_FORMATS)}")

    # 根据格式调度对应的转换脚本
    if annotation_format == "coco":
        # coco分支
        if final_classes_order is not None:
            raise ValueError("COCO格式暂时不支持手动指定类别顺序,将忽略该参数并自动提取类别")
        logger.info("COCO格式转换的任务类型为: {coco_task}")
        logger.info("COCO 91->80类映射为: {coco_cls91to80}")

        # 调用底层的COCO数据转换脚本
        classes = convert_coco_json_to_yolo(
            json_input_dir=input_dir,
            output_labels_dir=output_labels_dir,
            task=coco_task,
            cls91to80=coco_cls91to80
        )
    elif annotation_format == "pascal_voc":
        # pascal_voc分支
        mode_desc = "手动模式" if final_classes_order else "自动模式"
        logger.info(f"Pascal VOC格式转换模式为: {mode_desc}")
        if final_classes_order:
            logger.info(f"手动指定类别顺序: {final_classes_order}")
        # 调用底层的Pascal VOC数据转换脚本
        classes = convert_pascal_voc_to_yolo(
            xml_input_dir=input_dir,
            output_yolo_txt_dir=output_labels_dir,
            target_classes_for_yolo=final_classes_order
            )
    logger.info("=" * 80)
    logger.info(f"转换完成，共转换了 {len(classes)} 个类别")
    logger.info(f"类别列表: {classes}")
    logger.info("=" * 80)

    return classes
if __name__ == "__main__":
    # classes_ = convert_data_to_yolo(
    #     input_dir=Path("../data/raw/safety_helmet/annotations"),
    #     output_labels_dir=Path("../data/raw/yolo_staged_labels"),
    #     annotation_format="pascal_voc",
    #     final_classes_order=None,
    # )
    # print(f"Pascal Voc转换的类别有：{classes_}")
    # classes1_ = convert_data_to_yolo(
    #     input_dir=Path("../data/raw/safety_helmet/annotations"),
    #     output_labels_dir=Path("../data/raw/pascal_cumtom"),
    #     annotation_format="pascal_voc",
    #     final_classes_order=["safety_helmet", "person"],
    # )
    # print(f"Pascal Voc转换的类别有,自定义类别：{classes1_}")
    #
    # classes2_ = convert_data_to_yolo(
    #     input_dir=Path("../data/raw/coco/annotations"),
    #     output_labels_dir=Path("../data/raw/cocoresult"),
    #     annotation_format="coco",
    #     coco_task="detection",
    #     coco_cls91to80=False
    # )
    # print(f"COCO转换的类别有：{classes2_}")
    classes3_ = convert_data_to_yolo(
        input_dir=Path("data/raw/coco/annotations"),
        output_labels_dir=Path("data/raw/coco_seg"),
        annotation_format="coco",
        final_classes_order=None,
        coco_task="segmentation",
        coco_cls91to80=False
    )

    print(f"COCO转换的类别有:segmentation：{classes3_}")