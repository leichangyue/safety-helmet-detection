from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QVBoxLayout,
)

from .tasks import AsyncPage
from .widgets import Preview, STATES

ACTIVE_STATES = {"starting", "running", "paused", "reconnecting"}


class MonitorPage(AsyncPage):
    state_changed = Signal(str)

    def __init__(self, client):
        super().__init__(client)
        self.session = None
        self.item = None
        self.stamp = None
        self.revision = 0
        self.kind = "camera"
        self.displayed_state = None
        self.video = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        header = QHBoxLayout()
        self.title = QLabel("实时检测")
        self.title.setObjectName("sectionTitle")
        self.status = QLabel("就绪")
        self.status.setObjectName("streamStatus")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.start_button = QPushButton("开始检测")
        self.start_button.setObjectName("accent")
        self.pause_button = QPushButton("暂停")
        self.stop_button = QPushButton("停止")
        self.stop_button.setObjectName("stop")
        header.addWidget(self.title)
        header.addStretch()
        for item in (self.status, self.start_button, self.pause_button, self.stop_button):
            header.addWidget(item)
        layout.addLayout(header)
        self.preview = Preview("内置摄像头\n点击「开始检测」开启预览")
        layout.addWidget(self.preview, 1)
        self.progress = QProgressBar()
        self.progress.hide()
        layout.addWidget(self.progress)
        footer = QHBoxLayout()
        self.message = QLabel()
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        footer.addWidget(self.message, 1)
        self.open_video = QPushButton("选择视频")
        self.save_video_button = QPushButton("保存标注视频")
        for item in (self.open_video, self.save_video_button):
            footer.addWidget(item)
        layout.addLayout(footer)
        self.open_video.clicked.connect(self.choose_video)
        self.start_button.clicked.connect(self.start)
        self.pause_button.clicked.connect(self.toggle_pause)
        self.stop_button.clicked.connect(lambda: self.control("stop"))
        self.save_video_button.clicked.connect(self.save_video)
        self.timer = QTimer(self, interval=210)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.update_controls()

    def set_kind(self, kind):
        if kind == self.kind:
            return
        self.kind = kind
        self.session = self.item = self.stamp = None
        self.message.clear()
        self.title.setText("实时检测" if kind == "camera" else "视频检测")
        self.preview.reset(self.placeholder())
        self.update_controls()

    def placeholder(self):
        if self.kind == "camera":
            return "内置摄像头\n点击「开始检测」开启预览"
        return self.video.name if self.video else "选择视频后开始检测"

    def choose_video(self):
        from pathlib import Path
        path, _ = QFileDialog.getOpenFileName(self, "选择检测视频", "", "视频 (*.mp4 *.avi *.mov *.mkv *.webm)")
        if path:
            self.video = Path(path)
            self.session = self.item = self.stamp = None
            self.preview.reset(self.placeholder())
            self.update_controls()

    def start(self):
        if self.kind == "video" and not self.video:
            self.choose_video()
            if not self.video:
                return
        kind, video = self.kind, self.video
        self.message.clear()
        self.preview.reset("正在启动检测…")

        def request(_):
            if kind == "camera":
                return self.client.post("sessions", json={"kind": "camera", "name": "内置摄像头", "camera": 0})
            return self.client.upload("videos?save_result=true", video)

        def done(result):
            self.session, self.item, self.stamp = result["id"], result, None
            self.refresh()

        self.submit("start", request, done, self.show_error, settled=self.update_controls)
        self.update_controls()

    def refresh(self):
        if not self.session or "control" in self.pending:
            return
        identifier, known, revision = self.session, self.stamp, self.revision
        visible = self.isVisible()
        if not visible and not self.is_active() and self.item and self.item["state"] != "stopping":
            return

        def fetch(_):
            item = self.client.get("sessions/" + identifier)
            stamp = item["last_frame"]
            jpeg = None
            if visible and item["state"] not in {"stopped", "failed"} and stamp and stamp != known:
                jpeg = self.client.image(f"sessions/{identifier}/frame")
            return item, jpeg

        def done(snapshot):
            if identifier != self.session or revision != self.revision:
                return
            item, jpeg = snapshot
            if self.item and item["state"] != self.item["state"] and item["state"] not in {"completed", "failed", "stopped"}:
                self.message.clear()
            self.item = item
            if item["state"] in {"stopped", "failed"}:
                self.preview.reset("检测已停止" if item["state"] == "stopped" else self.placeholder())
            elif jpeg:
                self.stamp = item["last_frame"]
                self.preview.show_jpeg(jpeg)
            self.update_controls()

        self.submit("refresh", fetch, done, self.message.setText)

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.setInterval(210)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.timer.setInterval(850)

    def is_active(self):
        return bool(self.item and self.item["state"] in ACTIVE_STATES)

    def toggle_pause(self):
        self.control("resume" if self.item["state"] == "paused" else "pause")

    def control(self, action):
        if not self.session:
            return
        identifier = self.session
        self.revision += 1

        def done(item):
            self.item = item
            if action == "stop":
                self.item = {**item, "state": "stopping"}
                self.preview.reset("正在停止…")
            self.message.clear()

        self.submit("control", lambda _: self.client.post(f"sessions/{identifier}/{action}"),
                    done, self.show_error, settled=self.update_controls)
        self.update_controls()

    def update_controls(self):
        state = self.item["state"] if self.item else "idle"
        busy = bool({"control", "start"} & self.pending)
        self.status.setText("正在提交" if busy else STATES.get(state, "正在停止" if state == "stopping" else "就绪"))
        self.start_button.setEnabled(not busy and state not in ACTIVE_STATES | {"stopping"})
        self.pause_button.setText("继续" if state == "paused" else "暂停")
        self.pause_button.setEnabled(not busy and state in {"running", "paused"})
        self.stop_button.setEnabled(not busy and state in ACTIVE_STATES)
        self.open_video.setVisible(self.kind == "video")
        self.open_video.setEnabled(not busy and not self.is_active() and state != "stopping")
        self.save_video_button.setVisible(bool(self.item and self.item["output_ready"]))
        self.progress.setVisible(bool(self.kind == "video" and self.item and self.item["total_frames"]))
        if self.progress.isVisible():
            self.progress.setRange(0, self.item["total_frames"])
            self.progress.setValue(self.item["frames"])
        if state == "paused":
            self.message.setText("检测已暂停，期间不识别或触发新告警。")
        if self.item and self.item["error"]:
            self.message.setText(self.item["error"])
        if state != self.displayed_state:
            self.displayed_state = state
            self.state_changed.emit(state)

    def show_error(self, message):
        self.message.setText(message)
        if not self.item:
            self.preview.reset(self.placeholder())

    def save_video(self):
        name, _ = QFileDialog.getSaveFileName(self, "保存标注视频", "检测结果.mp4", "MP4 (*.mp4)")
        if name:
            identifier = self.session
            self.submit("save", lambda _: self.client.save_video(identifier, name),
                        lambda _: self.message.setText("标注视频已保存"), self.show_error)
