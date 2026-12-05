"""Shared inference, latest-frame sessions and durable alert records."""

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event, Lock, Thread
from uuid import uuid4

import cv2
import numpy as np

from utils.infer_detector import SafetyHelmetDetector

log = logging.getLogger(__name__)


def contains_violation(boxes, labels):
    people = [box for box, label in zip(boxes, labels) if label == "person"]
    for (left, top, right, bottom), label in zip(boxes, labels):
        if label != "head":
            continue
        x, y = (left + right) / 2, (top + bottom) / 2
        if any(x1 <= x <= x2 and y1 <= y <= y1 + (y2 - y1) * .55
               for x1, y1, x2, y2 in people):
            return True
    return False


class Detector:
    def __init__(self, weights):
        self.weights = weights
        self.model = None
        self.lock = Lock()
        self.confidence = .5

    @staticmethod
    def load(weights):
        model = SafetyHelmetDetector(str(weights))
        names = model.model.names
        if not {"person", "head", "safety_helmet"} <= set(names.values()):
            raise ValueError("模型须包含 person、head、safety_helmet 类别")
        model.class_names = names
        return model

    def switch(self, weights):
        candidate = self.load(weights)
        with self.lock:
            self.weights, self.model = weights, candidate

    def inspect(self, frame):
        with self.lock:
            if self.model is None:
                self.model = self.load(self.weights)
            self.model.conf_threshold = self.confidence
            boxes, scores, _, labels = self.model.detect(frame)
            result = self.model.draw_detections(frame, boxes, scores, labels)
        encoded, jpeg = cv2.imencode(".jpg", result, [cv2.IMWRITE_JPEG_QUALITY, 82])
        if not encoded:
            raise RuntimeError("无法编码检测结果")
        return jpeg.tobytes(), contains_violation(boxes, labels), len(labels)


@dataclass
class Session:
    name: str
    kind: str
    source: str | int
    id: str = field(default_factory=lambda: uuid4().hex)
    stop: Event = field(default_factory=Event)
    state: str = "starting"
    frame: bytes | None = None
    frames: int = 0
    last_frame: float | None = None
    error: str | None = None
    thread: Thread | None = None
    output: Path | None = None
    output_ready: bool = False
    paused: bool = False
    generation: int = 0
    total_frames: int = 0

    def summary(self):
        return {key: getattr(self, key) for key in
                ("id", "name", "kind", "state", "frames", "last_frame", "error", "output_ready",
                 "total_frames")}


@dataclass(frozen=True)
class DetectionPolicy:
    confidence: float = .5
    alert_seconds: float = 3
    speech_interval: float = 10


class Monitor:
    def __init__(self, detector, alerts, speak=None):
        self.detector = detector
        self.alerts = alerts
        self.speak = speak
        self.sessions = {}
        self.lock = Lock()
        self.closing = False
        self.policy = DetectionPolicy()
        self.switching = False
        self.image_jobs = 0

    def inspect_image(self, frame):
        with self.lock:
            if self.switching:
                raise ValueError("正在切换模型，请稍后重试")
            self.image_jobs += 1
        try:
            return self.detector.inspect(frame)
        finally:
            with self.lock:
                self.image_jobs -= 1

    def switch_model(self, path):
        with self.lock:
            if self.switching or self.image_jobs or any(
                item.thread.is_alive() and (item.kind == "video" or not item.paused)
                for item in self.sessions.values()
            ):
                raise ValueError("请先暂停实时检测，并结束图片和视频任务")
            self.switching = True
        try:
            self.detector.switch(path)
        finally:
            with self.lock:
                self.switching = False

    def pause(self, item, paused):
        with self.lock:
            if self.switching or item.stop.is_set() or item.state not in {"running", "paused"}:
                raise ValueError("当前状态无法执行该操作")
            if item.paused != paused:
                item.paused = paused
                item.generation += 1
                item.state = "paused" if paused else "running"
            return item.summary()

    def request_stop(self, item):
        with self.lock:
            if item.state not in {"completed", "failed", "stopped"}:
                item.stop.set()
                item.state = "stopping"
            return item.summary()

    def configure(self, policy):
        self.detector.confidence = policy.confidence
        self.policy = policy

    def start(self, name, kind, source, output=None):
        with self.lock:
            active = [s for s in self.sessions.values() if s.thread.is_alive()]
            if self.switching:
                raise ValueError("模型正在切换，请稍后启动检测")
            if self.closing or len(active) >= 4:
                raise ValueError("当前无法新建会话，最多同时运行四路")
            if kind != "video" and any(s.kind == kind and s.source == source for s in active):
                raise ValueError("该视频源已在使用")
            finished = [key for key, s in self.sessions.items() if not s.thread.is_alive()]
            for key in finished[:-19]:
                self._clean_output(self.sessions.pop(key))
            session = Session(name, kind, source, output=output)
            session.thread = Thread(target=self._run, args=(session,), daemon=True)
            self.sessions[session.id] = session
            session.thread.start()
            return session

    def shutdown(self):
        with self.lock:
            self.closing = True
            sessions = list(self.sessions.values())
        for session in sessions:
            session.stop.set()
        for session in sessions:
            session.thread.join(timeout=2)
            if not session.thread.is_alive():
                self._clean_output(session)

    @staticmethod
    def _clean_output(session):
        if session.output:
            try:
                session.output.unlink(missing_ok=True)
            except OSError:
                log.warning("Could not remove temporary video output for session %s", session.id)

    def _capture(self, session):
        if session.kind == "network":
            return cv2.VideoCapture(session.source, cv2.CAP_FFMPEG, [
                cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 3000,
            ])
        return cv2.VideoCapture(session.source)

    def _run(self, session):
        cap = None
        writer = None
        since = None
        reported = False
        last_speech = float("-inf")
        previous_generation = 0
        held_frame = None
        try:
            while not session.stop.is_set():
                with self.lock:
                    generation, paused = session.generation, session.paused
                if generation != previous_generation:
                    since, reported = None, False
                    previous_generation = generation
                if paused and session.kind == "video":
                    session.stop.wait(.04)
                    continue
                if held_frame is not None:
                    ok, frame = True, held_frame
                    held_frame = None
                elif cap is None:
                    cap = self._capture(session)
                    if not cap.isOpened():
                        if session.kind == "video":
                            raise RuntimeError("无法打开视频文件")
                        ok = False
                    else:
                        if session.kind == "video":
                            session.total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                        ok, frame = cap.read()
                else:
                    ok, frame = cap.read()
                if not ok:
                    if session.kind == "video":
                        if not session.frames:
                            raise RuntimeError("视频无法解码")
                        if writer is not None:
                            writer.release()
                            writer = None
                            session.output_ready = session.output.is_file()
                        session.state = "completed"
                        return
                    if not session.paused:
                        session.state = "reconnecting"
                    session.error = "视频源不可用，正在重试"
                    cap.release()
                    cap = None
                    since, reported = None, False
                    session.stop.wait(2)
                    continue
                start = time.monotonic()
                if paused:
                    encoded, raw = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
                    if encoded:
                        with self.lock:
                            if session.paused and generation == session.generation:
                                session.frame, session.last_frame = raw.tobytes(), time.time()
                                session.error = None
                    session.stop.wait(.03)
                    continue
                jpeg, violation, _ = self.detector.inspect(frame)
                with self.lock:
                    if session.stop.is_set():
                        break
                    if generation != session.generation:
                        if session.kind == "video":
                            held_frame = frame
                        continue
                    session.frame, session.last_frame = jpeg, time.time()
                    session.frames += 1
                    session.state, session.error = "running", None
                    stamp = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000 if session.kind == "video" else start
                    if not violation:
                        since, reported = None, False
                    elif since is None:
                        since = stamp
                    elif not reported and stamp - since >= self.policy.alert_seconds:
                        self.alerts.record(session, self.detector.weights.name, jpeg)
                        reported = True
                        if (self.speak and session.kind != "video"
                                and start - last_speech >= self.policy.speech_interval):
                            queued = self.speak("警告，请规范佩戴安全帽")
                            if queued:
                                last_speech = start
                            elif queued is False:
                                log.warning("TTS did not accept alert for session %s", session.id)
                if session.output:
                    if writer is None:
                        writer = cv2.VideoWriter(str(session.output), cv2.VideoWriter_fourcc(*"mp4v"),
                                                 cap.get(cv2.CAP_PROP_FPS) or 25,
                                                 (frame.shape[1], frame.shape[0]))
                        if not writer.isOpened():
                            raise RuntimeError("无法创建标注视频")
                    rendered = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
                    writer.write(rendered)
                if session.kind == "video":
                    period = 1 / (cap.get(cv2.CAP_PROP_FPS) or 25)
                    session.stop.wait(max(0, period - (time.monotonic() - start)))
            session.state, session.error = "stopped", None
        except Exception:
            log.exception("Monitoring session failed: %s", session.id)
            session.state, session.error = "failed", "检测失败，请检查模型、视频源和服务端日志"
        finally:
            if writer is not None:
                writer.release()
            if not session.output_ready:
                self._clean_output(session)
            if cap is not None:
                cap.release()
            if session.kind == "video":
                try:
                    Path(session.source).unlink(missing_ok=True)
                except OSError:
                    log.exception("Could not remove uploaded video for session %s", session.id)
