from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QSizePolicy, QVBoxLayout


STATES = {"starting": "启动中", "running": "检测中", "paused": "检测已暂停", "reconnecting": "正在重连",
          "completed": "已完成", "stopped": "已停止", "failed": "失败"}
SOURCES = {"camera": "本机摄像头", "network": "网络摄像头", "video": "视频", None: "旧记录"}
REVIEWS = {"pending": "待处理", "confirmed": "已确认", "dismissed": "误报"}


def time_text(value):
    return datetime.fromtimestamp(value).strftime("%Y-%m-%d %H:%M:%S") if value else "—"


def page_layout(page, title, subtitle):
    layout = QVBoxLayout(page)
    layout.setContentsMargins(24, 20, 24, 18)
    heading = QLabel(title)
    heading.setObjectName("pageTitle")
    layout.addWidget(heading)
    description = QLabel(subtitle)
    description.setWordWrap(True)
    description.setObjectName("muted")
    layout.addWidget(description)
    return layout


def section_panel(title):
    frame = QFrame()
    frame.setObjectName("panel")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(16, 13, 16, 13)
    heading = QLabel(title)
    heading.setObjectName("sectionTitle")
    layout.addWidget(heading)
    return frame, layout


class Preview(QLabel):
    def __init__(self, placeholder="等待检测画面"):
        super().__init__(placeholder)
        self.placeholder = placeholder
        self.original = QPixmap()
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setObjectName("preview")
        self.setMinimumSize(150, 100)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)

    def show_jpeg(self, jpeg):
        pixmap = QPixmap()
        if pixmap.loadFromData(jpeg, "JPEG"):
            self.original = pixmap
            self._scale()

    def reset(self, text=None):
        self.original = QPixmap()
        self.clear()
        self.setText(text or self.placeholder)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._scale()

    def _scale(self):
        if not self.original.isNull():
            self.setPixmap(self.original.scaled(
                self.contentsRect().size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))
