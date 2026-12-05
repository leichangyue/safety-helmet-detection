"""Start the local monitoring service when no external endpoint was provided."""

import os
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal


class LocalService(QObject):
    log_changed = Signal(str)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.external = os.getenv("YOLO_DESKTOP_URL", "").rstrip("/")
        self.process = None
        self.log = ""
        if self.external:
            self.url = self.external
        else:
            self.control = TemporaryDirectory(prefix="helmet-desktop-")
            self.stop_file = Path(self.control.name) / "shutdown"
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                self.port = sock.getsockname()[1]
            self.url = f"http://127.0.0.1:{self.port}"
            self.process = QProcess(self)
            self.process.setWorkingDirectory(str(Path(__file__).resolve().parents[1] / "yolo_serve"))
            self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
            self.process.readyReadStandardOutput.connect(self._read_output)
            self.process.errorOccurred.connect(lambda _: self._append(self.process.errorString()))
            self.process.finished.connect(lambda code, _: self._append(f"本地服务已退出 ({code})"))

    def start(self):
        if self.process is None or self.process.state() != QProcess.ProcessState.NotRunning:
            return
        self.stop_file.unlink(missing_ok=True)
        environment = QProcessEnvironment.systemEnvironment()
        environment.insert("PYTHONIOENCODING", "utf-8")
        environment.insert("YOLO_DESKTOP_LOCAL_MODELS", "1")
        if self.settings.contains("audio"):
            environment.insert("YOLO_MONITOR_TTS",
                               "1" if self.settings.value("audio", False, type=bool) else "0")
        if self.settings.contains("detection"):
            environment.insert("YOLO_MONITOR_POLICY", self.settings.value("detection", type=str))
        self.process.setProcessEnvironment(environment)
        self.process.start(sys.executable, [
            "-B", "-m", "monitoring.local_runner", str(self.port), self.stop_file.as_posix(),
        ])

    def _read_output(self):
        self._append(bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace"))

    def _append(self, text):
        self.log = (self.log + text + "\n")[-10000:]
        self.log_changed.emit(self.log)

    def stop(self):
        if self.process and self.process.state() != QProcess.ProcessState.NotRunning:
            self.stop_file.touch()
            if not self.process.waitForFinished(3500):
                self.process.kill()
                self.process.waitForFinished(1000)
        if self.process:
            self.control.cleanup()
