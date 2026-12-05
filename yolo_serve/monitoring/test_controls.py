from pathlib import Path
from threading import Event
import time
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from monitoring.runtime import Detector, Monitor


class MonitorControlsTest(unittest.TestCase):
    def test_pause_keeps_preview_and_switch_requires_paused_source(self):
        frame = np.zeros((24, 32, 3), dtype=np.uint8)
        capture_delay = Event()
        _, image = cv2.imencode(".jpg", frame)

        class Capture:
            def isOpened(self):
                return True

            def read(self):
                capture_delay.wait(.012)
                return True, frame

            def release(self):
                pass

        class TestDetector:
            weights = Path("first.pt")
            calls = 0

            def inspect(self, _):
                self.calls += 1
                return image.tobytes(), False, 0

            def switch(self, path):
                self.weights = path

        with patch("monitoring.runtime.cv2.VideoCapture", return_value=Capture()):
            detector = TestDetector()
            monitor = Monitor(detector, None)
            try:
                session = monitor.start("Camera", "camera", 0)
                self.wait_until(lambda: session.frames >= 2)
                with self.assertRaises(ValueError):
                    monitor.switch_model(Path("second.pt"))
                monitor.pause(session, True)
                stamp = session.last_frame
                frames = session.frames
                self.wait_until(lambda: session.last_frame > stamp)
                self.assertEqual(session.frames, frames)
                monitor.switch_model(Path("second.pt"))
                self.assertEqual(detector.weights.name, "second.pt")
                monitor.pause(session, False)
                self.wait_until(lambda: session.frames > frames)
            finally:
                monitor.shutdown()

    def test_invalid_model_leaves_loaded_model_unchanged(self):
        detector = Detector(Path("existing.pt"))
        detector.model = object()
        model = detector.model
        with patch.object(detector, "load", side_effect=ValueError("incompatible")):
            with self.assertRaises(ValueError):
                detector.switch(Path("bad.pt"))
        self.assertIs(detector.model, model)
        self.assertEqual(detector.weights.name, "existing.pt")

    def wait_until(self, predicate):
        deadline = time.monotonic() + 2
        while not predicate():
            if time.monotonic() >= deadline:
                self.fail("等待工作线程状态超时")
            time.sleep(.01)
