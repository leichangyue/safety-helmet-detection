#!/usr/bin/env python
# -*- coding:utf-8 -*-
# @FileName  :tts_utils.py
# @Time      :2025/12/25 08:25:42
# @Author    :雨霓同学
# @Project   :yolo_server
# @Function  :
import time
import pyttsx3

def init_tts() -> pyttsx3.Engine | None:
    """
    初始化 pyttsx3 语音引擎，并尝试设置为中文语音。

    返回值:
        engine: 成功初始化的 pyttsx3 引擎对象
        None:   初始化失败（例如未安装驱动、系统不支持等）
    """
    try:
        engine = pyttsx3.init()  # 初始化语音合成引擎
        engine.setProperty("rate", 150) # 设置语速（单词/分钟），150 是一个比较自然的语速
        engine.setProperty("volume", 1.0) # 设置音量，1.0 是最大音量
        voices = engine.getProperty("voices") #  获取系统支持的所有语音列表

        for voice in voices:
            if "zh" in voice.id.lower() or "chinese" in voice.id.lower(): # 优先选择包含 "zh" 或 "chinese" 的语音（中文语音）
                engine.setProperty("voice", voice.id) # 设置语音
                break
        return engine
    except Exception as e:
        print(f"初始化语音引擎失败：{e}")
        # 初始化失败时返回 None
        return None

def process_tts_detection(result, tts_enable, tts_duration, tts_interval,
                        tts_engine, tts_state, tts_text):
    """
    根据YOLO的检测结果,判定是否需要触发佩戴安全帽的语音提醒
    :param result: YOLO的返回结果
    :param tts_enable:  是否要启用语音引擎
    :param tts_duration: 违规状态持续多少秒之后才触发提醒
    :param tts_interval: 两次提醒之间的最小冷却时长
    :param tts_engine: 初始化好的语音引擎
    :param tts_state:  状态字典,包含上次提醒的时间,和违规开始的时间
    :param tts_text:  语音播报的内容
    :return:
    """
    # 未启用TTS 或引擎初始化失败,直接返回
    if not tts_enable or not tts_engine:
        return

    # 获取当前帧所有检测目标的类别ID, 如果result.boxes有cls,则把它发送到cpu上, 否则返回空列表
    classes = result.boxes.cls.cpu().numpy() if result.boxes is not None and hasattr(result.boxes, 'cls') else []

    # 判断各类别是否存在
    has_person = 2 in classes  # 有人
    has_head = 0 in classes # 有裸头（未戴安全帽的头）
    # has_safe_helmet = 4 in classes # 有已戴安全帽的头
    # 获取当前时间
    now = time.time()

    # 检查是否处于提醒冷却期
    last_tts = tts_state.get("last_tts_time")
    if last_tts is not None and (now - last_tts < tts_interval): # 处于冷却期
        return
    # 核心判断：有人且检测到裸头 → 未佩戴安全帽
    if has_person and has_head:
        # 如果之前没有开始计时,则记录违规开始时间
        if tts_state.get("no_helmet_start_time") is None:
            tts_state["no_helmet_start_time"] = now
            return
        # 违规持续时间达到阈值,才真正触发提醒
        if now - tts_state["no_helmet_start_time"] >= tts_duration:
            try:
                tts_engine.say(tts_text)
                tts_engine.runAndWait()
            except Exception:
                pass

            # 更新冷却时间并清除当前违规计时
            tts_state["last_tts_time"] = now
            tts_state["no_helmet_start_time"] = None
    else:
        # 以下情况均视为“无违规”或“已佩戴”：
        # - 没人
        # - 有人但没检测到裸头（可能只检测到 safe_helmet，或两者都没检测到）
        # - 明确检测到 safe_helmet（最可靠的“已佩戴”证据）
        # 出现任何一情况都应重置违规计时，防止误报
        tts_state["no_helmet_start_time"] = None

if __name__ == "__main__":
    print("正在初始化TTS引擎...")
    engine_ = init_tts()
    if engine_ is None:
        print("TTS引擎初始化失败，请检查pyttsx3是否正确安装及系统语音驱动。")
    else:
        print("TTS引擎初始化成功！")
        test_text = "警告：检测到人员未佩戴安全帽，请立即佩戴！"
        print(f"即将播报测试语音：{test_text}")
        try:
            engine_.say(test_text)
            engine_.runAndWait()
            print("测试播报完成！")
        except Exception as a:
            print(f"播报异常：{a}")
        print("\n提示：实际使用时，请在主程序中调用process_tts_detection进行逻辑判断。")








