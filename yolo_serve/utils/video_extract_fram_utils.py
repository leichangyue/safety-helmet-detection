#!/usr/bin/env python
# -*- coding:utf-8 -*-
# @FileName  :video_extract_fram_utils.py
# @Time      :2025/12/19 10:14:33
# @Author    :雨霓同学
# @Project   :yolo_server
# @Function  :从视频提取帧图像，用于训练数据集
import cv2
import os
import argparse

def extract_frames(video_path, output_dir, frame_interval=1):
    """
    从视频当中按帧提取图像
    :param video_path: 视频的路径
    :param output_dir: 输出图像的目录
    :param frame_interval: 帧提取间隔
    :return:
    """
    # 创建一个输出的目录
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    # 打开视频
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"无法打开视频：{video_path}")
        return
    # 获取视频属性
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    print(f"视频总帧数: {total_frames}, 帧率：{fps:.2f}FPS")

    # 初始化计数器
    frame_count = 0
    save_count = 0

    # 逐帧处理视频
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if frame_count % frame_interval == 0:
            # 构建输出图像的文件名
            output_path = os.path.join(output_dir, f"frame_{save_count:06d}.png")
            # 保存帧图像
            cv2.imwrite(output_path, frame)
            save_count += 1
            print(f"已保存第{save_count}帧图像到：{output_path}")
        frame_count += 1
    cap.release()
    print(f"已保存{save_count}帧图像")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="从视频中提取帧图像")
    parser.add_argument("--video", help="视频文件的路径")
    parser.add_argument("--output", help="输出图像的目录")
    parser.add_argument("--interval", type=int, default=1, help="帧提取间隔")
    args = parser.parse_args()
    extract_frames(args.video, args.output, args.interval)
