#!/usr/bin/env python
# -*- coding:utf-8 -*-
# @FileName  :pascal_voc.py
# @Time      :2025/12/19 14:44:56
# @Author    :雨霓同学
# @Project   :yolo_server
# @Function  :把pascal voc格式的xml文件转换成yolo格式的txt文件
import logging
from pathlib import Path
import xml.etree.ElementTree as ET
from typing import List, Union, Set

# 创建模块级别的Logger
logger = logging.getLogger(__name__)

def _parse_xml_annotation(xml_file: Path, classes: List[str]) -> List[dict]:
    """
    解析单个XML文件，并转为YOLO TXT格式.返回一个包含所有标注信息的列表
    :param xml_file: XML文件路径
    :param classes: 类别列表
    :return: 包含所有标注信息的列表,格式为: class_id center_x, center_y, width, height
    """
    try:
        # 解析XML文件
        tree = ET.parse(xml_file)
        root = tree.getroot()

        # 从size标签提取图片的宽和高
        size_elem = root.find("size")
        width = int(size_elem.find("width").text.strip())
        height = int(size_elem.find("height").text.strip())
        # 判断下用户标注的有没有问题，图像尺寸无效宽和高度不能小于0
        if width <= 0 or height <= 0:
            logger.warning(f"图像尺寸无效，宽和长度不能小于0: {xml_file.name},跳过")
            return []

        # 用于存放改图像对应的YOLO格式标注信息
        yolo_labels = []
        # 遍历所有object标签
        for obj in root.iter("object"):
            try:
                name = obj.find("name").text.strip()
                if name not in classes:
                    logger.warning(f"类别{name}不存在于类别列表中，跳过")
                    continue
                class_id = classes.index(name)
                # 提取边界框信息
                xml_box = obj.find("bndbox")
                xmin = int(xml_box.find("xmin").text.strip())
                ymin = int(xml_box.find("ymin").text.strip())
                xmax = int(xml_box.find("xmax").text.strip())
                ymax = int(xml_box.find("ymax").text.strip())

                # 验证下边界框的坐标是否合法
                if not (0 <= xmin < xmax <= width and 0 <= ymin < ymax <= height):
                    continue
                # 将绝对的坐标转换为相对坐标
                x_center = (xmin + xmax) / 2 / width
                y_center = (ymin + ymax) / 2 / height
                box_width = (xmax - xmin) / width
                box_height = (ymax - ymin) / height

                # 格式化YOLO标注的字符串
                yolo_labels.append(f"{class_id} {x_center:.6f} {y_center:.6f} {box_width:.6f} {box_height:.6f}")

            except (AttributeError, ValueError, TypeError):
                continue
        return yolo_labels

    except ET.ParseError as e:
        logger.warning(f"xml文件 : {xml_file.name} 解析错误: {e}")
        return []
    except (AttributeError, ValueError, TypeError) as e:
        logger.warning(f"xml文件 : {xml_file.name} 解析错误: {e}")
        return []
    except Exception as e:
        logger.warning(f"xml文件 : {xml_file.name} 解析错误: {e}")
        return []


def convert_pascal_voc_to_yolo(xml_input_dir: Path,
                            output_yolo_txt_dir: Path,
                            target_classes_for_yolo: Union[List[str], None] =  None,
                            ) -> List[str]:
    """
    批量将Pascal Voc格式的xml标准转为Yolo格式的txt标注
    :param xml_input_dir:
    :param output_yolo_txt_dir:
    :param target_classes_for_yolo:
    :return:
    """
    logger.info(f"开始转换Pascal Voc格式的xml标准为Yolo格式的txt标注")
    logger.info(f"输入目录: {xml_input_dir}")
    logger.info(f"输出目录: {output_yolo_txt_dir}")
    logger.info("=" * 60)

    if not xml_input_dir.exists():
        raise FileNotFoundError(f"输入目录不存在: {xml_input_dir}")
    # 查找所有的xml文件
    xml_files_found = list(xml_input_dir.glob("*.xml"))
    if not xml_files_found:
        raise FileNotFoundError(f"未找到任何xml文件: {xml_input_dir}")
    logger.info(f"找到{len(xml_files_found)}个xml文件")

    # 确定最终的类别列表
    if target_classes_for_yolo is not None:
        classes = target_classes_for_yolo
        logger.info(f"使用手动模式: 指定的类别列表: {classes}")
        logger.info(f"类别列表: {classes}")
    else:
        # 自动模式遍历所有的xml文件，并自动获取类别列表
        logger.info("自动模式: 遍历所有的xml文件，并自动获取类别列表")
        unique_classes: Set[str] = set()
        for xml_file in xml_files_found:
            try:
                tree = ET.parse(xml_file)
                root = tree.getroot()
                for obj in root.iter("object"):
                    name_elem = obj.find("name")
                    if name_elem is not None and name_elem.text:
                        unique_classes.add(name_elem.text.strip())
            except ET.ParseError:
                continue
        classes = sorted(list(unique_classes))

        # 如果自动模式没有找到类别列表，则使用默认的类别列表
        if not classes:
            raise ValueError("自动模式没有找到类别列表，请手动指定类别列表")
        logger.info(f"自动模式: 获取的类别有{len(classes)}个, 类别列表: {classes}")
    output_yolo_txt_dir.mkdir(parents=True, exist_ok=True)
    logger.info("开始转换...")
    converted_counts = 0
    for xml_file in xml_files_found:
        yolo_labels = _parse_xml_annotation(xml_file, classes)
        if yolo_labels:
            txt_file_path = output_yolo_txt_dir / f"{xml_file.stem}.txt"
            try:
                with open(txt_file_path, "w", encoding="utf-8") as f:
                    for label in yolo_labels:
                        f.write(f"{label}\n")
                converted_counts += 1
            except Exception as e:
                logger.error(f"保存文件失败: {txt_file_path}, 错误信息: {e}")
    # 打印转换结果
    logger.info(f"转换完成, 共转换了{converted_counts}个文件")
    logger.info(f"类别数量: {len(classes)}")
    logger.info(f"类别列表: {classes}")
    logger.info("=" * 60)

    return classes

if __name__ == "__main__":
    from utils.logging_utils import get_logger
    from utils.paths import LOGGING_DIR
    logger = get_logger(base_path=LOGGING_DIR, log_type="general")
    classes_ = convert_pascal_voc_to_yolo(
        xml_input_dir=Path(r"data/raw/safety_helmet/annotations"),
        output_yolo_txt_dir=Path(r"data/raw/yolo_staged_labels"),
        target_classes_for_yolo=None,
    )
    print(classes_)