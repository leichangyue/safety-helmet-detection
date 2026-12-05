"""Run blocking work outside the Qt event loop."""

from threading import Event

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Qt, Signal
from PySide6.QtWidgets import QWidget


class TaskSignals(QObject):
    done = Signal(object)
    failed = Signal(str)
    progress = Signal(object)


class Task(QRunnable):
    def __init__(self, operation, closed):
        super().__init__()
        self.operation = operation
        self.closed = closed
        self.signals = TaskSignals()

    def run(self):
        if self.closed.is_set():
            return
        try:
            result = self.operation(self.report)
        except Exception as error:
            if not self.closed.is_set():
                self.signals.failed.emit(str(error))
        else:
            if not self.closed.is_set():
                self.signals.done.emit(result)

    def report(self, value):
        if not self.closed.is_set():
            self.signals.progress.emit(value)


class AsyncPage(QWidget):
    def __init__(self, client, parent=None):
        super().__init__(parent)
        self.client = client
        self.pending = set()
        self._signals = {}
        self.closed = Event()

    def submit(self, key, operation, done, failed, *, progress=None, settled=None):
        if self.closed.is_set() or key in self.pending:
            return
        self.pending.add(key)
        task = Task(operation, self.closed)
        self._signals[key] = task.signals

        def finish(callback, value):
            self.pending.discard(key)
            signals = self._signals.pop(key)
            signals.deleteLater()
            if self.closed.is_set():
                return
            callback(value)
            if settled:
                settled()

        task.signals.done.connect(lambda value: finish(done, value), Qt.ConnectionType.QueuedConnection)
        task.signals.failed.connect(lambda value: finish(failed, value), Qt.ConnectionType.QueuedConnection)
        if progress:
            task.signals.progress.connect(progress, Qt.ConnectionType.QueuedConnection)
        QThreadPool.globalInstance().start(task)
