"""SQLite alert history. Evidence and its record share one transaction."""

import sqlite3
import time
from contextlib import closing
from datetime import date, datetime, timedelta
from uuid import uuid4


class Alerts:
    def __init__(self, directory):
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / "alerts.sqlite3"
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("""CREATE TABLE IF NOT EXISTS alert (
                id TEXT PRIMARY KEY, point TEXT, session_id TEXT, created REAL,
                model TEXT, status TEXT, reviewed REAL, evidence BLOB
            )""")
            columns = {row[1] for row in conn.execute("PRAGMA table_info(alert)")}
            for name, kind in (("trashed", "REAL"), ("source_kind", "TEXT"), ("note", "TEXT")):
                if name not in columns:
                    conn.execute(f"ALTER TABLE alert ADD COLUMN {name} {kind}")
            conn.execute("CREATE INDEX IF NOT EXISTS alert_created ON alert (created DESC, id DESC)")

    def record(self, session, model, jpeg):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("""INSERT INTO alert
                (id, point, session_id, created, model, status, evidence, source_kind)
                VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)""",
                         (uuid4().hex, session.name, session.id, time.time(), model, jpeg, session.kind))

    def list(self, offset=0, status=None, *, point=None, start=None, end=None,
             source=None, trash=False, identifier=None):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""SELECT id, point, session_id, created, model,
                    status, reviewed, source_kind, note, trashed
                FROM alert
                WHERE (trashed IS NOT NULL) = ?
                  AND (? IS NULL OR id = ?)
                  AND (? IS NULL OR status = ?)
                  AND (? IS NULL OR instr(lower(point), lower(?)) > 0)
                  AND (? IS NULL OR created >= ?)
                  AND (? IS NULL OR created < ?)
                  AND (? IS NULL OR coalesce(source_kind, 'unknown') = ?)
                ORDER BY created DESC, id DESC LIMIT 100 OFFSET ?""",
                                (trash, identifier, identifier, status, status, point, point, start, start, end, end,
                                 source, source, offset))
            return [dict(row) for row in rows]

    def statistics(self, today=None):
        today = today or date.today()
        dates = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
        start, midnight, end = [datetime.combine(day, datetime.min.time()).timestamp()
                                for day in (dates[0], today, today + timedelta(days=1))]
        with closing(sqlite3.connect(self.path)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("BEGIN")
            rollup = dict(conn.execute("""SELECT
                    count(CASE WHEN created >= ? AND created < ? THEN 1 END) AS today,
                    count(CASE WHEN status = 'pending' THEN 1 END) AS pending,
                    count(CASE WHEN reviewed >= ? AND reviewed < ? THEN 1 END) AS reviewed_today
                FROM alert WHERE trashed IS NULL""", (midnight, end, midnight, end)).fetchone())
            statuses = dict(conn.execute("""SELECT status, count(*) FROM alert
                WHERE trashed IS NULL GROUP BY status""").fetchall())
            week = conn.execute("""SELECT date(created, 'unixepoch', 'localtime') AS day,
                    coalesce(source_kind, 'unknown') AS source, count(*) AS total
                FROM alert WHERE trashed IS NULL AND created >= ? AND created < ?
                GROUP BY day, source""", (start, end)).fetchall()
            oldest = conn.execute("""SELECT id, point, created FROM alert
                WHERE trashed IS NULL AND status = 'pending' ORDER BY created, id LIMIT 5""").fetchall()
        by_day = {day.isoformat(): 0 for day in dates}
        by_source = {}
        for row in week:
            by_day[row["day"]] += row["total"]
            by_source[row["source"]] = by_source.get(row["source"], 0) + row["total"]
        return {**rollup, "days": [{"date": day, "total": count} for day, count in by_day.items()],
                "statuses": statuses, "sources": by_source, "oldest_pending": [dict(row) for row in oldest]}

    def review(self, identifier, status, note=None):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            updated = conn.execute("""UPDATE alert SET status = ?, reviewed = ?, note = ?
                WHERE id = ? AND status = 'pending' AND trashed IS NULL""",
                                   (status, time.time(), note, identifier))
            if updated.rowcount:
                return status
            row = conn.execute("SELECT status FROM alert WHERE id = ? AND trashed IS NULL",
                               (identifier,)).fetchone()
            return row[0] if row else None

    def change_records(self, identifiers, action, note=None):
        statements = {
            "trash": ("UPDATE alert SET trashed = ? WHERE id = ? AND trashed IS NULL", (time.time(),)),
            "restore": ("UPDATE alert SET trashed = NULL WHERE id = ? AND trashed IS NOT NULL", ()),
            "delete": ("DELETE FROM alert WHERE id = ? AND trashed IS NOT NULL", ()),
            "confirm": ("""UPDATE alert SET status = 'confirmed', reviewed = ?, note = ?
                           WHERE id = ? AND trashed IS NULL AND status = 'pending'""", (time.time(), note)),
            "dismiss": ("""UPDATE alert SET status = 'dismissed', reviewed = ?, note = ?
                           WHERE id = ? AND trashed IS NULL AND status = 'pending'""", (time.time(), note)),
        }
        statement, params = statements[action]
        with closing(sqlite3.connect(self.path)) as conn, conn:
            result = conn.executemany(statement, [(*params, identifier) for identifier in identifiers])
            return result.rowcount

    def image(self, identifier):
        with closing(sqlite3.connect(self.path)) as conn:
            row = conn.execute("SELECT evidence FROM alert WHERE id = ?", (identifier,)).fetchone()
            return row[0] if row else None
