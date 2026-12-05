"""Host announcements. Speech engine setup and playback share their thread."""

import logging
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread

from utils.beatutify_detection.tts import init_tts_engine

log = logging.getLogger(__name__)


class HostAudio:
    def __init__(self, enabled=False):
        self.lock = Lock()
        self.queue = Queue(maxsize=4)
        self.stop = Event()
        self.enabled = False
        self.engine_ready = False
        self.state = "disabled"
        self.thread = None
        if enabled:
            self.configure(True)

    def configure(self, enabled):
        with self.lock:
            self.enabled = enabled
            if not enabled:
                self.state = "disabled"
                while True:
                    try:
                        self.queue.get_nowait()
                    except Empty:
                        break
            elif self.thread is None or not self.thread.is_alive():
                self.state = "starting"
                self.thread = Thread(target=self._run, daemon=True)
                self.thread.start()
            else:
                if self.state == "disabled":
                    self.state = "ready" if self.engine_ready else "starting"
            return self.status()

    def status(self):
        return {"enabled": self.enabled, "state": self.state}

    def say(self, message):
        with self.lock:
            if self.state != "ready":
                return False
            try:
                self.queue.put_nowait(message)
                return True
            except Full:
                return False

    def _run(self):
        engine = None
        com_initialized = False
        try:
            import sys
            if sys.platform == "win32":
                import comtypes
                comtypes.CoInitialize()
                com_initialized = True
            engine = init_tts_engine()
            with self.lock:
                self.engine_ready = engine is not None
                self.state = ("ready" if engine else "unavailable") if self.enabled else "disabled"
            if engine is None:
                return
            while not self.stop.is_set():
                try:
                    message = self.queue.get(timeout=.2)
                except Empty:
                    continue
                with self.lock:
                    enabled = self.enabled
                if enabled and not self.stop.is_set():
                    engine.say(message)
                    engine.runAndWait()
        except Exception:
            log.exception("Host speech failed")
            with self.lock:
                self.engine_ready = False
                self.state = "unavailable" if self.enabled else "disabled"
        finally:
            if engine is not None:
                try:
                    engine.stop()
                except Exception:
                    log.exception("Could not stop the speech engine")
            if com_initialized:
                comtypes.CoUninitialize()

    def close(self):
        self.configure(False)
        self.stop.set()
        if self.thread is not None:
            self.thread.join(timeout=2)
