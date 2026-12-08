CREATE TABLE IF NOT EXISTS readings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts REAL NOT NULL,
  camera REAL, audio REAL, vibration REAL,
  camera_status TEXT, audio_status TEXT, vibration_status TEXT,
  predicted_state TEXT, probability REAL, uncertainty REAL
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts REAL NOT NULL, type TEXT NOT NULL, sensor TEXT, detail TEXT
);
CREATE TABLE IF NOT EXISTS recoveries (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts REAL NOT NULL, sensor TEXT NOT NULL,
  estimated REAL, actual REAL, error REAL, outage_seconds REAL,
  drift_adjustment REAL DEFAULT 0.0,
  calibration_offset REAL DEFAULT 0.0
);
CREATE INDEX IF NOT EXISTS idx_readings_ts ON readings(ts);
