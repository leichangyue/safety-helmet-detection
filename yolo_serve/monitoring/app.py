"""Run via uvicorn from the yolo_serve directory, with one worker."""

import base64
import binascii
import hmac
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from uuid import uuid4

import cv2
import numpy as np
from fastapi import FastAPI, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from monitoring.alerts import Alerts
from monitoring.audio import HostAudio
from monitoring.runtime import DetectionPolicy, Detector, Monitor
from utils.paths import CHECKPOINTS_DIR, ROOT_DIR

WEB = ROOT_DIR.parent / "yolo_web" / "dist"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
MEDIA_LIMIT = 256 * 1024 * 1024


class Source(BaseModel):
    kind: Literal["camera", "network"]
    name: str = Field(min_length=1, max_length=80)
    camera: int = Field(default=0, ge=0, le=9)
    key: str = ""


class Review(BaseModel):
    status: Literal["confirmed", "dismissed"]
    note: str | None = Field(None, max_length=500)


class RecordChange(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=100)
    action: Literal["trash", "restore", "delete", "confirm", "dismiss"]
    note: str | None = Field(None, max_length=500)


class AudioSettings(BaseModel):
    enabled: bool


class ModelChoice(BaseModel):
    name: str | None = Field(None, max_length=260)
    local_path: str | None = Field(None, max_length=4096)


class DetectionSettings(BaseModel):
    confidence: float = Field(.5, ge=.05, le=.99)
    alert_seconds: float = Field(3, ge=.5, le=60)
    speech_interval: float = Field(10, ge=0, le=120)


def create_app(data_dir=None, detector=None):
    data_dir = Path(data_dir or os.getenv("YOLO_MONITOR_DATA") or ROOT_DIR / "monitor_data")
    model_path = Path(os.getenv("YOLO_MONITOR_MODEL") or CHECKPOINTS_DIR /
                      "train-2-20261204-015740-yolo12n-best.pt").resolve()
    detector = detector or Detector(model_path)
    allow_local_models = os.getenv("YOLO_DESKTOP_LOCAL_MODELS") == "1"
    password = os.getenv("YOLO_MONITOR_PASSWORD", "")
    networks = json.loads(os.getenv("YOLO_MONITOR_RTSP", "{}"))
    if not isinstance(networks, dict) or not all(
        isinstance(value, str) and value.startswith(("rtsp://", "rtsps://"))
        for value in networks.values()
    ):
        raise ValueError("YOLO_MONITOR_RTSP 必须是点位名称到 RTSP 地址的 JSON 对象")

    @asynccontextmanager
    async def lifespan(app):
        alerts = Alerts(data_dir)
        tts = HostAudio(os.getenv("YOLO_MONITOR_TTS") == "1")
        app.state.tts = tts
        app.state.monitor = Monitor(detector, alerts, lambda message: tts.say(message) if tts.enabled else None)
        if policy := os.getenv("YOLO_MONITOR_POLICY"):
            settings = DetectionSettings.model_validate_json(policy)
            app.state.monitor.configure(DetectionPolicy(**settings.model_dump()))
        app.state.alerts = alerts
        try:
            yield
        finally:
            await run_in_threadpool(app.state.monitor.shutdown)
            await run_in_threadpool(tts.close)

    app = FastAPI(title="安全帽监控", lifespan=lifespan)

    @app.middleware("http")
    async def access(request: Request, call_next):
        if password:
            scheme, _, value = request.headers.get("authorization", "").partition(" ")
            try:
                user_info = base64.b64decode(value, validate=True) if scheme.lower() == "basic" else b""
            except (ValueError, binascii.Error):
                user_info = b""
            if not hmac.compare_digest(user_info, ("operator:" + password).encode()):
                return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Helmet Monitor"'})
        elif (request.client is None or request.client.host not in {"127.0.0.1", "::1"}
              or request.url.hostname not in {"127.0.0.1", "::1", "localhost"}):
            return Response("Remote access requires YOLO_MONITOR_PASSWORD", status_code=403)
        origin = request.headers.get("origin")
        if origin and request.method in {"POST", "PATCH"}:
            if origin != f"{request.url.scheme}://{request.url.netloc}":
                return Response("Cross-origin write rejected", status_code=403)
        return await call_next(request)

    def session(identifier):
        monitor = app.state.monitor
        with monitor.lock:
            item = monitor.sessions.get(identifier)
        if item is None:
            raise HTTPException(404, "检测会话不存在")
        return item

    def begin(name, kind, source, output=None):
        try:
            return app.state.monitor.start(name, kind, source, output).summary()
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @app.get("/api/info")
    def info():
        return {"model": detector.weights.name, "weights_present": detector.weights.is_file(),
                "network_sources": sorted(networks), "alert_history_version": 2,
                "tts_ready": app.state.tts.state == "ready", "audio": app.state.tts.status()}

    def model_catalog():
        return {path.name: path for path in sorted(CHECKPOINTS_DIR.glob("*.pt")) if path.is_file()}

    @app.get("/api/models")
    def models():
        return {"available": list(model_catalog()), "active": detector.weights.name,
                "local_import": allow_local_models}

    @app.post("/api/models")
    def use_model(choice: ModelChoice, request: Request):
        if bool(choice.name) == bool(choice.local_path):
            raise HTTPException(422, "请选择一个模型")
        if choice.local_path:
            if (not allow_local_models or request.client is None
                    or request.client.host not in {"127.0.0.1", "::1"}
                    or request.url.hostname not in {"127.0.0.1", "localhost", "::1"}):
                raise HTTPException(403, "仅本机桌面服务支持选择本地模型")
            path = Path(choice.local_path)
            if not path.is_absolute() or path.suffix.lower() != ".pt":
                raise HTTPException(422, "请选择本地 .pt 权重")
        else:
            path = model_catalog().get(choice.name)
        if path is None or not path.is_file():
            raise HTTPException(404, "找不到模型权重")
        try:
            app.state.monitor.switch_model(path.resolve())
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        except Exception as error:
            raise HTTPException(422, "无法加载此权重，当前模型仍然有效") from error
        return {"active": detector.weights.name}

    @app.get("/api/sessions")
    def sessions():
        monitor = app.state.monitor
        with monitor.lock:
            return [item.summary() for item in reversed(monitor.sessions.values())]

    @app.get("/api/sessions/{identifier}")
    def get_session(identifier: str):
        return session(identifier).summary()

    @app.post("/api/sessions", status_code=201)
    def start_source(source: Source):
        name = source.name.strip()
        if not name:
            raise HTTPException(422, "请填写点位名称")
        value = networks.get(source.key) if source.kind == "network" else source.camera
        if value is None:
            raise HTTPException(404, "未找到配置的网络点位")
        return begin(name, source.kind, value)

    @app.post("/api/videos", status_code=201)
    def start_video(file: UploadFile, name: str = Query(default="", max_length=80),
                    save_result: bool = False):
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in VIDEO_EXTENSIONS:
            raise HTTPException(415, "不支持的视频格式")
        directory = data_dir / "videos"
        directory.mkdir(exist_ok=True)
        path = directory / (uuid4().hex + suffix)
        try:
            with path.open("xb") as output:
                size = 0
                while chunk := file.file.read(1024 * 1024):
                    size += len(chunk)
                    if size > MEDIA_LIMIT:
                        raise HTTPException(413, "视频不能超过 256 MiB")
                    output.write(chunk)
            output = path.with_name(path.stem + "-result.mp4") if save_result else None
            return begin(name.strip() or Path(file.filename).stem[:80], "video", str(path), output)
        except Exception:
            path.unlink(missing_ok=True)
            raise

    @app.post("/api/sessions/{identifier}/stop", status_code=202)
    def stop(identifier: str):
        return app.state.monitor.request_stop(session(identifier))

    @app.post("/api/sessions/{identifier}/{action}", status_code=200)
    def session_control(identifier: str, action: Literal["pause", "resume"]):
        item = session(identifier)
        try:
            return app.state.monitor.pause(item, action == "pause")
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @app.get("/api/sessions/{identifier}/frame")
    def frame(identifier: str):
        frame_bytes = session(identifier).frame
        if frame_bytes is None:
            raise HTTPException(404, "尚无检测画面")
        return Response(frame_bytes, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/api/sessions/{identifier}/video")
    def output_video(identifier: str):
        item = session(identifier)
        if not item.output_ready or not item.output or not item.output.is_file():
            raise HTTPException(404, "标注视频尚未生成或已清理")
        return FileResponse(item.output, media_type="video/mp4", filename="detection-result.mp4")

    @app.post("/api/images")
    def image(file: UploadFile):
        if Path(file.filename or "").suffix.lower() not in IMAGE_EXTENSIONS:
            raise HTTPException(415, "不支持的图片格式")
        raw = file.file.read(16 * 1024 * 1024 + 1)
        if len(raw) > 16 * 1024 * 1024:
            raise HTTPException(413, "图片不能超过 16 MiB")
        if not raw or (decoded := cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)) is None:
            raise HTTPException(422, "图片无法解码")
        try:
            jpeg, violation, count = app.state.monitor.inspect_image(decoded)
        except Exception as error:
            raise HTTPException(503, "模型推理失败，请检查权重及运行环境") from error
        return {"jpeg": base64.b64encode(jpeg).decode(), "violation": violation, "count": count}

    @app.get("/api/alerts")
    def alerts(offset: int = Query(0, ge=0),
               status: Literal["pending", "confirmed", "dismissed"] | None = None,
               point: str | None = Query(None, max_length=80),
               start: float | None = None, end: float | None = None,
               source: Literal["camera", "video", "network", "unknown"] | None = None,
               trash: bool = False, identifier: str | None = Query(None, max_length=64)):
        if start is not None and end is not None and start >= end:
            raise HTTPException(422, "结束时间必须晚于开始时间")
        return app.state.alerts.list(offset, status, point=point, start=start, end=end,
                                     source=source, trash=trash, identifier=identifier)

    @app.post("/api/alerts/change")
    def change_records(payload: RecordChange):
        return {"changed": app.state.alerts.change_records(payload.ids, payload.action, payload.note)}

    @app.get("/api/alerts/statistics")
    def alert_statistics():
        return app.state.alerts.statistics()

    @app.post("/api/audio/test")
    def test_audio():
        if not app.state.tts.say("安全帽监控语音测试"):
            raise HTTPException(503, "服务端语音播报未启用或暂不可用")
        return {"queued": True}

    @app.patch("/api/audio")
    def configure_audio(payload: AudioSettings):
        return app.state.tts.configure(payload.enabled)

    @app.get("/api/settings")
    def detection_settings():
        return app.state.monitor.policy

    @app.patch("/api/settings")
    def configure_detection(payload: DetectionSettings):
        policy = DetectionPolicy(**payload.model_dump())
        app.state.monitor.configure(policy)
        return policy

    @app.patch("/api/alerts/{identifier}")
    def review(identifier: str, payload: Review):
        status = app.state.alerts.review(identifier, payload.status, payload.note)
        if status is None:
            raise HTTPException(404, "告警不存在")
        if status != payload.status:
            raise HTTPException(409, "告警已由其他操作员处理，请刷新")
        return {"status": status}

    @app.get("/api/alerts/{identifier}/image")
    def evidence(identifier: str):
        jpeg = app.state.alerts.image(identifier)
        if jpeg is None:
            raise HTTPException(404, "截图不存在")
        return Response(jpeg, media_type="image/jpeg")

    if (WEB / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="web")

    @app.get("/", include_in_schema=False)
    def index():
        if not (WEB / "index.html").is_file():
            raise HTTPException(503, "请先在 yolo_web 构建前端")
        return FileResponse(WEB / "index.html")

    return app


app = create_app()
