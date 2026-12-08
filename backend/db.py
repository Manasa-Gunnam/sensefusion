"""SQLite persistence for readings, events and recovery records."""
import sqlite3
import threading
from pathlib import Path


class Database:
    def __init__(self, path):
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.executescript((Path(__file__).parent / "schema.sql").read_text())
            try:
                self.conn.execute("ALTER TABLE recoveries ADD COLUMN drift_adjustment REAL DEFAULT 0.0")
            except Exception:
                pass
            try:
                self.conn.execute("ALTER TABLE recoveries ADD COLUMN calibration_offset REAL DEFAULT 0.0")
            except Exception:
                pass
            self.conn.commit()

    def _exec(self, sql, args=()):
        with self.lock:
            self.conn.execute(sql, args)
            self.conn.commit()

    def _all(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def log_reading(self, ts, sensors, state, prob, unc):
        self._exec(
            "INSERT INTO readings(ts,camera,audio,vibration,camera_status,audio_status,"
            "vibration_status,predicted_state,probability,uncertainty) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (ts, sensors["camera"]["value"], sensors["audio"]["value"], sensors["vibration"]["value"],
             sensors["camera"]["status"], sensors["audio"]["status"], sensors["vibration"]["status"],
             state, prob, unc))

    def log_event(self, ts, type_, sensor, detail):
        self._exec("INSERT INTO events(ts,type,sensor,detail) VALUES(?,?,?,?)",
                   (ts, type_, sensor, detail))

    def log_recovery(self, ts, sensor, estimated, actual, error, outage_seconds, drift_adj=0.0, calib_offset=0.0):
        try:
            self._exec("INSERT INTO recoveries(ts,sensor,estimated,actual,error,outage_seconds,drift_adjustment,calibration_offset) "
                       "VALUES(?,?,?,?,?,?,?,?)", (ts, sensor, estimated, actual, error, outage_seconds, drift_adj, calib_offset))
        except Exception:
            self._exec("INSERT INTO recoveries(ts,sensor,estimated,actual,error,outage_seconds) "
                       "VALUES(?,?,?,?,?,?)", (ts, sensor, estimated, actual, error, outage_seconds))

    def history(self, limit=200):
        return self._all("SELECT * FROM readings ORDER BY id DESC LIMIT ?", (limit,))[::-1]

    def events(self, limit=100):
        return self._all("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,))

    def recoveries(self, limit=100):
        return self._all("SELECT * FROM recoveries ORDER BY id DESC LIMIT ?", (limit,))

    def recovery_summary(self):
        """Aggregate recovery count, error sum, and latest calibration offset per sensor."""
        rows = self._all(
            "SELECT sensor, COUNT(*) AS count, COALESCE(SUM(error), 0.0) AS err_sum "
            "FROM recoveries GROUP BY sensor"
        )
        out = {}
        for r in rows:
            latest = self._all(
                "SELECT calibration_offset FROM recoveries WHERE sensor = ? ORDER BY id DESC LIMIT 1",
                (r["sensor"],),
            )
            out[r["sensor"]] = {
                "count": int(r["count"]),
                "err_sum": float(r["err_sum"]),
                "calibration_offset": float(latest[0]["calibration_offset"] or 0.0) if latest else 0.0,
            }
        return out

    def stats(self):
        """Return database row counts and connection health."""
        with self.lock:
            r_cnt = self.conn.execute("SELECT COUNT(*) FROM readings").fetchone()[0]
            e_cnt = self.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
            rec_cnt = self.conn.execute("SELECT COUNT(*) FROM recoveries").fetchone()[0]
        return {
            "status": "connected",
            "engine": "sqlite",
            "readings_count": int(r_cnt),
            "events_count": int(e_cnt),
            "recoveries_count": int(rec_cnt),
        }

    def close(self):
        with self.lock:
            self.conn.close()
