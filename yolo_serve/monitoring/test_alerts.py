from contextlib import closing
from datetime import date, datetime
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from monitoring.alerts import Alerts


class AlertHistoryTest(unittest.TestCase):
    def test_statistics_span_seven_days_and_exclude_trash(self):
        with TemporaryDirectory() as directory:
            history = Alerts(Path(directory))
            today = date(2026, 12, 5)
            def stamp(day):
                return datetime.strptime(day, "%Y-%m-%d").timestamp()

            with closing(sqlite3.connect(history.path)) as conn, conn:
                conn.executemany("""INSERT INTO alert
                    (id, point, created, reviewed, status, source_kind, trashed)
                    VALUES (?, 'test', ?, ?, ?, ?, ?)""", (
                        ("old", stamp("2026-11-20"), None, "pending", None, None),
                        ("start", stamp("2026-11-29"), stamp("2026-12-05"), "confirmed", "camera", None),
                        ("today", stamp("2026-12-05"), None, "pending", "video", None),
                        ("trash", stamp("2026-12-05"), None, "pending", "video", 1),
                    ))
            stats = history.statistics(today)
            self.assertEqual((stats["today"], stats["pending"], stats["reviewed_today"]), (1, 2, 1))
            self.assertEqual([day["total"] for day in stats["days"]], [1, 0, 0, 0, 0, 0, 1])
            self.assertEqual(stats["sources"], {"camera": 1, "video": 1})
            self.assertEqual([item["id"] for item in stats["oldest_pending"]], ["old", "today"])
            self.assertEqual([item["id"] for item in history.list(identifier="old")], ["old"])
            self.assertEqual(history.list(identifier="trash"), [])

    def test_migrates_old_records_and_handles_trash_lifecycle(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            with closing(sqlite3.connect(path / "alerts.sqlite3")) as conn, conn:
                conn.execute("""CREATE TABLE alert (id TEXT PRIMARY KEY, point TEXT,
                    session_id TEXT, created REAL, model TEXT, status TEXT, reviewed REAL, evidence BLOB)""")
                conn.execute("INSERT INTO alert VALUES ('old','北门','s',1,'model','pending',NULL,?)", (b"old",))
            history = Alerts(path)
            self.assertEqual(history.list(source="unknown")[0]["id"], "old")
            self.assertEqual(history.list(point="北", end=2)[0]["id"], "old")
            self.assertEqual(history.list(start=2), [])
            self.assertEqual(history.change_records(["old"], "delete"), 0)
            self.assertEqual(history.change_records(["old"], "confirm", "复核完成"), 1)
            self.assertEqual(history.list(status="confirmed")[0]["note"], "复核完成")
            self.assertEqual(history.change_records(["old"], "trash"), 1)
            self.assertEqual(history.list(), [])
            self.assertEqual(history.list(trash=True)[0]["id"], "old")
            self.assertEqual(history.image("old"), b"old")
            self.assertEqual(history.change_records(["old"], "restore"), 1)
            self.assertEqual(Alerts(path).list()[0]["status"], "confirmed")
            history.change_records(["old"], "trash")
            self.assertEqual(history.change_records(["old"], "delete"), 1)
            self.assertIsNone(history.image("old"))
            history.record(SimpleNamespace(id="s", name="东门", kind="camera"), "model", b"new")
            self.assertEqual(history.list(source="camera")[0]["point"], "东门")
