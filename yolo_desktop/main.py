"""Launch with python -m yolo_desktop.main from the project directory."""

import ctypes
from pathlib import Path
import sys

from PySide6.QtCore import QSettings, QThreadPool, QTimer, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton,
    QStackedWidget, QVBoxLayout, QWidget,
)

from .alerts_page import AlertsPage
from .client import Client
from .dashboard_page import DashboardPage
from .file_workspace import FileWorkspace
from .service import LocalService
from .settings_page import SettingsPage
from .tasks import AsyncPage
from .workbench import Workbench

ICON = Path(__file__).with_name("assets") / "helmet-monitor.ico"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("工地安全帽监控")
        self.setWindowIcon(QIcon(str(ICON)))
        self.resize(1220, 790)
        self.setMinimumSize(900, 560)
        self.settings = QSettings("SafeYolo", "HelmetMonitor")
        geometry = self.settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
        self.service = LocalService(self.settings, self)
        self.client = Client(self.service.url)
        self.stack = QStackedWidget()
        self.workbench = Workbench(self.client, self.settings, not self.service.external)
        self.files = FileWorkspace(self.client)
        self.alerts = AlertsPage(self.client)
        self.dashboard = DashboardPage(self.client)
        self.diagnostics = SettingsPage(self.client, self.service, self.settings, self.model_switch_blocked)
        self.pages = {"实时值守": self.workbench, "文件检测": self.files,
                      "告警记录": self.alerts, "数据看板": self.dashboard, "设置": self.diagnostics}
        self.buttons = {}
        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.make_sidebar())
        workspace = QVBoxLayout()
        workspace.setContentsMargins(0, 0, 0, 0)
        workspace.setSpacing(0)
        workspace.addWidget(self.stack, 1)
        self.connection = QLabel("正在连接检测服务")
        self.connection.setObjectName("statusBar")
        self.connected = None
        workspace.addWidget(self.connection)
        layout.addLayout(workspace, 1)
        self.workbench.open_records.connect(self.open_records)
        self.workbench.settings_requested.connect(lambda: self.navigate("设置"))
        self.workbench.statistics_changed.connect(self.update_summary)
        self.workbench.connection_changed.connect(self.update_connection)
        self.workbench.monitor.state_changed.connect(lambda _: self.update_status())
        self.files.video.state_changed.connect(lambda _: self.update_status())
        self.dashboard.day_requested.connect(self.open_day)
        self.dashboard.record_requested.connect(self.open_records)
        self.setCentralWidget(root)
        self.navigate("实时值守", refresh=False)
        self.service.start()

    def make_sidebar(self):
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(176)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 18, 12, 16)
        layout.setSpacing(7)
        brand = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(self.windowIcon().pixmap(32, 32))
        masthead = QLabel("安全帽监控")
        masthead.setObjectName("masthead")
        brand.addWidget(mark)
        brand.addWidget(masthead, 1)
        layout.addLayout(brand)
        layout.addSpacing(18)
        group = QButtonGroup(sidebar)
        for name, page in self.pages.items():
            if name == "设置":
                layout.addStretch(1)
            button = QPushButton(name, checkable=True)
            button.setObjectName("nav")
            group.addButton(button)
            button.clicked.connect(lambda _, selected=name: self.navigate(selected))
            if name == "告警记录":
                row = QHBoxLayout()
                row.addWidget(button, 1)
                self.badge = QLabel()
                self.badge.setObjectName("badge")
                self.badge.hide()
                row.addWidget(self.badge)
                layout.addLayout(row)
            else:
                layout.addWidget(button)
            self.stack.addWidget(page)
            self.buttons[name] = button
        return sidebar

    def navigate(self, name, *, refresh=True):
        page = self.pages[name]
        self.buttons[name].setChecked(True)
        self.stack.setCurrentWidget(page)
        if not refresh:
            return
        if page in (self.workbench, self.diagnostics, self.dashboard):
            page.refresh()
        elif page is self.alerts:
            page.apply_filters()

    def open_records(self, identifier):
        if identifier:
            self.navigate("告警记录", refresh=False)
            self.alerts.prepare_record(identifier)
        else:
            self.navigate("告警记录")

    def open_day(self, day):
        self.navigate("告警记录", refresh=False)
        self.alerts.prepare_day(day)

    def model_switch_blocked(self):
        live = self.workbench.monitor
        return self.files.busy() or bool(live.pending & {"start", "control"}) or (
            live.is_active() and live.item["state"] != "paused"
        )

    def update_summary(self, stats):
        count = stats["pending"]
        self.badge.setText(str(count) if count <= 999 else "999+")
        self.badge.setToolTip(f"{count} 条待处理告警")
        self.badge.setVisible(bool(count))
        if self.stack.currentWidget() is self.dashboard:
            self.dashboard.show_statistics(stats)
        self.update_status()

    def update_status(self):
        if not self.connected:
            self.connection.setText("正在连接检测服务" if self.connected is None else "检测服务断开")
            return
        monitor = self.workbench.monitor
        video = self.files.video
        state = monitor.status.text() if monitor.is_active() else "就绪"
        details = ["摄像头 " + state]
        if video.is_active():
            details.append("视频 " + video.status.text())
        self.connection.setText("  ·  ".join(details))

    def update_connection(self, connected):
        self.connected = connected
        self.update_status()

    def closeEvent(self, event):
        self.files.files.cancel.set()
        for timer in self.findChildren(QTimer):
            timer.stop()
        for page in self.findChildren(AsyncPage):
            page.closed.set()
        pool = QThreadPool.globalInstance()
        pool.clear()
        self.settings.setValue("geometry", self.saveGeometry())
        self.service.stop()
        if pool.waitForDone(1800):
            self.client.http.close()
        super().closeEvent(event)


def main():
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SafeYolo.HelmetMonitor.Desktop")
    application = QApplication(sys.argv)
    application.setWindowIcon(QIcon(str(ICON)))
    application.setStyle("Fusion")
    application.setStyleSheet(Path(__file__).with_name("desktop.qss").read_text(encoding="utf-8"))
    window = MainWindow()
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
