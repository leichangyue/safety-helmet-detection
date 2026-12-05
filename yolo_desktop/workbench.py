from PySide6.QtCore import QSize, QSignalBlocker, QTimer, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout,
)

from .monitor_page import MonitorPage
from .tasks import AsyncPage
from .widgets import time_text


class AlertRail(AsyncPage):
    open_records = Signal(str)

    def __init__(self, client):
        super().__init__(client)
        self.setObjectName("alertRail")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setMinimumWidth(235)
        self.setMaximumWidth(310)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 14, 15, 14)
        layout.setSpacing(12)
        self.summary = QLabel("正在读取告警")
        self.summary.setObjectName("muted")
        heading = QLabel("待处理告警")
        heading.setObjectName("sectionTitle")
        self.empty = QLabel("暂无待处理告警")
        self.empty.setObjectName("muted")
        self.list = QListWidget()
        self.list.setIconSize(QSize(65, 44))
        self.list.setSpacing(5)
        self.list.hide()
        self.records = QPushButton("查看告警记录")
        layout.addWidget(heading)
        layout.addWidget(self.summary)
        layout.addWidget(self.empty)
        layout.addWidget(self.list, 1)
        layout.addStretch(1)
        layout.addWidget(self.records)
        self.records.clicked.connect(lambda: self.open_records.emit(""))
        self.list.itemActivated.connect(lambda item: self.open_records.emit(item.data(Qt.ItemDataRole.UserRole)))
        self.images = {}

    def refresh(self, stats):
        self.summary.setText(f'今日新增 {stats["today"]}  ·  待处理 {stats["pending"]}')
        if not self.isVisible():
            return
        cached = self.images.copy()

        def fetch(_):
            rows = self.client.get("alerts", params={"status": "pending"})[:8]
            return [(item, cached.get(item["id"]) or self.client.image("alerts/" + item["id"] + "/image"))
                    for item in rows]

        self.submit("alerts", fetch, self.show_alerts, self.show_error)

    def show_alerts(self, rows):
        keys = [row[0]["id"] for row in rows]
        if keys != list(self.images):
            self.list.clear()
            self.images = {item["id"]: image for item, image in rows}
            for item, image in rows:
                pixmap = QPixmap()
                pixmap.loadFromData(image)
                entry = QListWidgetItem(QIcon(pixmap), f'{item["point"]}\n{time_text(item["created"])[11:]}')
                entry.setToolTip("打开告警查看截图并处理")
                entry.setData(Qt.ItemDataRole.UserRole, item["id"])
                entry.setSizeHint(QSize(0, 56))
                self.list.addItem(entry)
        self.list.setVisible(bool(rows))
        self.empty.setText("暂无待处理告警")
        self.empty.setVisible(not rows)

    def show_error(self, _):
        self.list.hide()
        self.empty.setText("暂时无法读取告警")
        self.empty.show()


class Workbench(AsyncPage):
    open_records = Signal(str)
    settings_requested = Signal()
    statistics_changed = Signal(dict)
    connection_changed = Signal(bool)

    def __init__(self, client, settings, local):
        super().__init__(client)
        self.settings, self.local = settings, local
        self.monitor = MonitorPage(client)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(19, 17, 19, 17)
        layout.setSpacing(14)
        controls = QHBoxLayout()
        source = QLabel("内置摄像头")
        source.setObjectName("source")
        controls.addWidget(source)
        controls.addStretch()
        self.model = QPushButton("模型设置")
        self.model.clicked.connect(self.settings_requested.emit)
        controls.addWidget(self.model)
        self.speech = QPushButton("语音")
        self.speech.setCheckable(True)
        self.speech.setEnabled(False)
        self.compact_alerts = QPushButton("告警记录")
        self.compact_alerts.clicked.connect(lambda: self.open_records.emit(""))
        self.compact_alerts.hide()
        controls.addWidget(self.compact_alerts)
        controls.addWidget(self.speech)
        layout.addLayout(controls)
        body = QHBoxLayout()
        body.setSpacing(14)
        body.addWidget(self.monitor, 1)
        self.rail = AlertRail(client)
        body.addWidget(self.rail)
        layout.addLayout(body, 1)
        self.rail.open_records.connect(self.open_records.emit)
        self.speech.clicked.connect(self.configure_audio)
        self.timer = QTimer(self, interval=2500)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = event.size().width() < 775
        self.rail.setVisible(not compact)
        self.compact_alerts.setVisible(compact)

    def refresh(self):
        def fetch(_):
            return self.client.get("info"), self.client.get("alerts/statistics")

        self.submit("summary", fetch, self.show_snapshot, self.offline)

    def show_snapshot(self, snapshot):
        info, stats = snapshot
        self.connection_changed.emit(True)
        self.statistics_changed.emit(stats)
        self.compact_alerts.setText(f'告警  {stats["pending"]}')
        self.rail.refresh(stats)
        name = info["model"]
        label = self.model.fontMetrics().elidedText(name, Qt.TextElideMode.ElideMiddle, 156)
        self.model.setText("模型  " + label)
        self.model.setToolTip(name)
        if "audio-toggle" not in self.pending:
            enabled = info["audio"]["enabled"]
            with QSignalBlocker(self.speech):
                self.speech.setChecked(enabled)
                self.speech.setText("语音开" if enabled else "语音关")
            self.speech.setEnabled(True)

    def offline(self, message):
        self.connection_changed.emit(False)
        self.speech.setEnabled(False)
        self.rail.show_error(message)

    def configure_audio(self, enabled):
        self.speech.setEnabled(False)

        def done(result):
            if self.local:
                self.settings.setValue("audio", result["enabled"])
            self.refresh()

        self.submit("audio-toggle", lambda _: self.client.patch("audio", json={"enabled": enabled}),
                    done, self.offline)
