from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from .files_page import FilesPage
from .monitor_page import MonitorPage


class FileWorkspace(QWidget):
    def __init__(self, client):
        super().__init__()
        self.files = FilesPage(client)
        self.video = MonitorPage(client)
        self.video.set_kind("video")
        self.mode = "images"
        self.buttons = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(19, 17, 19, 17)
        controls = QHBoxLayout()
        choices = QButtonGroup(self)
        for mode, label in (("images", "图片"), ("video", "视频"), ("folder", "文件夹")):
            button = QPushButton(label, checkable=True)
            button.setObjectName("mode")
            choices.addButton(button)
            controls.addWidget(button)
            self.buttons[mode] = button
            button.clicked.connect(lambda _, value=mode: self.select(value))
        self.buttons[self.mode].setChecked(True)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.hide()
        layout.addLayout(controls)
        layout.addWidget(self.hint)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.files)
        self.stack.addWidget(self.video)
        layout.addWidget(self.stack, 1)

    def busy(self):
        return ("batch" in self.files.pending or self.video.is_active()
                or bool(self.video.pending & {"start", "control"})
                or bool(self.video.item and self.video.item["state"] == "stopping"))

    def select(self, mode):
        if mode == self.mode:
            return
        if self.busy():
            self.buttons[self.mode].setChecked(True)
            self.hint.setText("请等待文件检测结束，或停止当前任务后再切换。")
            self.hint.show()
            return
        self.mode = mode
        self.hint.hide()
        if mode == "video":
            self.stack.setCurrentWidget(self.video)
        else:
            self.files.set_kind(mode)
            self.stack.setCurrentWidget(self.files)
