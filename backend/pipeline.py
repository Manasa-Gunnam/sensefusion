"""The SenseFusion pipeline: sensors -> health -> fusion/reconstruction -> uncertainty -> recovery."""
import threading
import time
from collections import deque
from typing import Optional

import numpy as np

from config import DB_PATH, MODS, USE_REAL
from engine import Engine
from health import HealthMonitor
from sensors import FaultInjector, RealSource, SimulatedSource

STATUS_TEXT = {"OK": "online", "DEGRADED": "degraded", "FROZEN": "frozen", "MISSING": "disconnected"}


class CalibrationManager:
    """Manages continuous sensor recalibration when missing or degraded modalities recover.
    
    When a sensor returns after an outage:
    1. Compares observed reading with the last reconstructed cross-modal estimate.
    2. Calculates baseline sensor drift / residual bias.
    3. Dynamically updates sensor calibration offsets using exponential smoothing.
    4. Recalibrates sensor readings to eliminate long-term drift.
    """
    def __init__(self, alpha: float = 0.25):
        self.alpha = alpha
        self.offsets = {m: 0.0 for m in MODS}
        self.history = deque(maxlen=20)

    def recalibrate(self, sensor: str, actual: float, estimated: float, outage_duration: float) -> dict:
        residual = actual - estimated
        # Damped drift adjustment proportional to residual and outage duration
        damping = min(1.0, max(0.15, 1.0 / (1.0 + 0.03 * outage_duration)))
        drift_adj = round(float(residual * self.alpha * damping), 4)
        new_offset = round(float(np.clip(self.offsets[sensor] + drift_adj, -0.25, 0.25)), 4)
        self.offsets[sensor] = new_offset

        record = {
            "sensor": sensor,
            "actual": round(float(actual), 3),
            "estimated": round(float(estimated), 3),
            "residual_error": round(float(abs(residual)), 3),
            "drift_adjustment": drift_adj,
            "new_calibration_offset": new_offset,
            "outage_duration": round(float(outage_duration), 1),
            "recalibrated_at": time.time(),
        }
        self.history.appendleft(record)
        return record

    def get_calibrated_value(self, sensor: str, raw_value: Optional[float]) -> Optional[float]:
        if raw_value is None:
            return None
        return float(np.clip(raw_value - self.offsets[sensor], 0.0, 1.0))


class Pipeline:
    def __init__(self, use_db=True, real=None, engine=None):
        real = USE_REAL if real is None else real
        self.scenario = "active"
        get_state = lambda: self.scenario              # noqa: E731
        source = None
        if real:
            try:
                source = RealSource(get_state)
            except Exception as e:                     # noqa: BLE001
                print(f"[pipeline] real sensors unavailable ({e}); falling back to simulation")
        self.injector = FaultInjector(source or SimulatedSource(get_state))
        self.mode = self.injector.source.name
        self.health = HealthMonitor()
        self.engine = engine or Engine.load_or_train()
        self.calibrator = CalibrationManager()
        self.db = None
        if use_db:
            from db import Database
            self.db = Database(DB_PATH)

        self.prev = {m: {"usable": True, "status": "OK"} for m in MODS}
        self.outage = {}
        self.events = deque(maxlen=30)
        self.recoveries = deque(maxlen=20)
        self.stats = {m: {"count": 0, "err_sum": 0.0} for m in MODS}
        if self.db:
            self._hydrate_from_db()
        self.tick_count = 0
        self.last_msg = None
        self.camera_situation = None
        self.audio_situation = None
        self.lock = threading.Lock()

    def _hydrate_from_db(self):
        """Restore persisted events, recovery logs, stats, and calibration offsets from SQLite."""
        try:
            for ev in self.db.events(30):
                self.events.append({
                    "ts": ev["ts"],
                    "type": ev["type"],
                    "sensor": ev["sensor"],
                    "detail": ev["detail"],
                })
            for rec in self.db.recoveries(20):
                self.recoveries.append({
                    "ts": rec["ts"],
                    "sensor": rec["sensor"],
                    "estimated": round(float(rec["estimated"] or 0.0), 3),
                    "actual": round(float(rec["actual"] or 0.0), 3),
                    "error": round(float(rec["error"] or 0.0), 3),
                    "outage_seconds": round(float(rec["outage_seconds"] or 0.0), 1),
                    "recalibrated": True,
                    "drift_adjustment": round(float(rec.get("drift_adjustment") or 0.0), 4),
                    "calibration_offset": round(float(rec.get("calibration_offset") or 0.0), 4),
                })
            for m, summary in self.db.recovery_summary().items():
                if m in self.stats:
                    self.stats[m] = summary
                    self.calibrator.offsets[m] = round(
                        float(np.clip(summary.get("calibration_offset", 0.0), -0.25, 0.25)), 4
                    )
        except Exception as e:  # noqa: BLE001
            print(f"[pipeline] db hydration skipped: {e}")

    # ---- controls -------------------------------------------------------------
    def set_scenario(self, state):
        self.scenario = state

    def set_fault(self, sensor, mode):
        self.injector.set(sensor, mode)

    def set_sensor_override(self, sensor, value):
        self.injector.set_override(sensor, value)

    def switch_mode(self, mode: str):
        with self.lock:
            get_state = lambda: self.scenario
            if mode == "real":
                try:
                    self.injector.close()
                    source = RealSource(get_state)
                    self.injector = FaultInjector(source)
                    self.mode = "real"
                    return {"ok": True, "mode": "real"}
                except Exception as e:
                    source = SimulatedSource(get_state)
                    self.injector = FaultInjector(source)
                    self.mode = "simulated"
                    return {"ok": False, "mode": "simulated", "error": str(e)}
            else:
                self.injector.close()
                source = SimulatedSource(get_state)
                self.injector = FaultInjector(source)
                self.mode = "simulated"
                return {"ok": True, "mode": "simulated"}

    def get_camera_jpeg(self) -> bytes:
        return self.injector.get_frame_jpeg()

    def get_audio_wav(self) -> bytes:
        return self.injector.get_audio_wav()

    def reset(self):
        self.injector.reset()

    def close(self):
        self.injector.close()
        if self.db:
            self.db.close()

    # ---- helpers --------------------------------------------------------------
    def _event(self, now, type_, sensor, detail):
        self.events.appendleft({"ts": now, "type": type_, "sensor": sensor, "detail": detail})
        if self.db:
            self.db.log_event(now, type_, sensor, detail)

    # ---- one processing step --------------------------------------------------
    def tick(self):
        with self.lock:
            now = time.time()
            self.tick_count += 1
            readings = self.injector.read()
            health = self.health.assess(readings, now)

            # --- failure / recovery tracking -----------------------------------
            for m in MODS:
                h, p = health[m], self.prev[m]
                if h["status"] != p["status"]:
                    self._event(now, "status", m,
                                f"{m} {STATUS_TEXT[p['status']]} -> {STATUS_TEXT[h['status']]}")
                if p["usable"] and not h["usable"]:
                    self.outage[m] = {"start": now, "last_est": None}
                elif not p["usable"] and h["usable"]:
                    o = self.outage.pop(m, None)
                    if o and o["last_est"] is not None:
                        actual = readings[m].value
                        err = abs(actual - o["last_est"])
                        calib = self.calibrator.recalibrate(m, actual, o["last_est"], now - o["start"])
                        rec = {
                            "ts": now,
                            "sensor": m,
                            "estimated": round(o["last_est"], 3),
                            "actual": round(actual, 3),
                            "error": round(err, 3),
                            "outage_seconds": round(now - o["start"], 1),
                            "recalibrated": True,
                            "calibration_offset": calib["new_calibration_offset"],
                            "drift_adjustment": calib["drift_adjustment"],
                        }
                        self.recoveries.appendleft(rec)
                        self.stats[m]["count"] += 1
                        self.stats[m]["err_sum"] += err
                        self.stats[m]["calibration_offset"] = calib["new_calibration_offset"]
                        if self.db:
                            self.db.log_recovery(
                                now, m, rec["estimated"], rec["actual"],
                                rec["error"], rec["outage_seconds"],
                                rec["drift_adjustment"], rec["calibration_offset"]
                            )
                        self._event(
                            now, "recovery", m,
                            f"{m} recovered & recalibrated: offset adjusted by {calib['drift_adjustment']:+.3f} (error: {rec['error']:.2f})"
                        )
                self.prev[m] = {"usable": h["usable"], "status": h["status"]}

            usable = tuple(i for i, m in enumerate(MODS) if h_ok(health[m]))
            cal_values = {
                m: (
                    None
                    if readings[m].value is None
                    else round(self.calibrator.get_calibrated_value(m, readings[m].value), 3)
                )
                for m in MODS
            }
            sensors = {
                m: {
                    "status": health[m]["status"],
                    "reliability": health[m]["reliability"],
                    "quality": health[m]["quality"],
                    "value": cal_values[m],
                    "simulated": m in self.injector.simulated_modalities,
                    "fault": self.injector.faults[m],
                    "calibration_offset": self.calibrator.offsets[m],
                    "recalibrated": self.calibrator.offsets[m] != 0.0,
                }
                for m in MODS
            }

            # reliability-weighted activity index over sensors that still deliver data
            w = {m: health[m]["reliability"] for m in MODS if health[m]["status"] in ("OK", "DEGRADED")}
            wsum = sum(w.values())
            fused = (sum(w[m] * cal_values[m] for m in w) / wsum) if wsum > 0 else None

            msg = {"ts": now, "tick": self.tick_count, "mode": self.mode, "scenario": self.scenario,
                   "sensors": sensors, "usable": [MODS[i] for i in usable],
                   "observations": [], "inferences": [], "excluded": [], "warnings": [],
                   "fused_activity": None if fused is None else round(fused, 3),
                   "predicted_state": None, "probability": None, "uncertainty": 1.0,
                   "distribution": {}, "validation_accuracy": None, "message": None}

            for i, m in enumerate(MODS):
                if i in usable:
                    msg["observations"].append({"modality": m, "value": sensors[m]["value"],
                                                "reliability": sensors[m]["reliability"],
                                                "type": "OBSERVED"})
                else:
                    msg["excluded"].append({"modality": m, "status": health[m]["status"]})

            if not usable:
                msg["message"] = "Insufficient sensor information. The state cannot be reliably estimated."
                msg["warnings"].append("No usable sensors.")
            else:
                X = np.array([[cal_values[MODS[i]] for i in usable]])
                probs, spread = self.engine.classify(usable, X)
                k = int(probs[0].argmax())
                p, s = float(probs[0][k]), float(spread[0])
                val = self.engine.val_accuracy(usable)
                # Heuristic uncertainty: floor set by this sensor-subset's held-out error,
                # plus disagreement between ensemble members.
                unc = float(np.clip(max(1 - p, 1 - val) + s, 0, 1))
                msg.update(predicted_state=str(self.engine.classes[k]), probability=round(p, 3),
                           uncertainty=round(unc, 3), validation_accuracy=round(val, 3),
                           distribution={c: round(float(probs[0][j]), 3)
                                         for j, c in enumerate(self.engine.classes)})
                for i, m in enumerate(MODS):
                    if i in usable:
                        continue
                    mean, std = self.engine.estimate(i, usable, X)
                    est = float(np.clip(mean[0], 0, 1))
                    if m in self.outage:
                        self.outage[m]["last_est"] = est
                    msg["inferences"].append({"modality": m, "value": round(est, 3),
                                              "spread": round(float(std[0]), 3), "type": "INFERRED",
                                              "evidence": [MODS[j] for j in usable]})
                if len(usable) == 1:
                    msg["warnings"].append(f"Only {MODS[usable[0]]} is usable. Treat the estimate with caution.")
                if p < 0.6:
                    msg["warnings"].append("Low confidence: the evidence is ambiguous.")

            msg["audio_waveform"] = self.injector.get_audio_waveform()
            msg["vibration_waveform"] = self.injector.get_vibration_waveform()
            msg["camera_situation"] = self.camera_situation
            msg["audio_situation"] = self.audio_situation
            msg["events"] = list(self.events)[:10]
            msg["recoveries"] = list(self.recoveries)[:5]
            msg["recovery_stats"] = {m: {"count": v["count"],
                                         "mean_error": round(v["err_sum"] / v["count"], 3),
                                         "calibration_offset": v.get("calibration_offset", 0.0)}
                                     for m, v in self.stats.items() if v["count"]}
            msg["recalibrations"] = list(self.calibrator.history)
            msg["calibration_offsets"] = dict(self.calibrator.offsets)
            if self.db:
                try:
                    self.db.log_reading(now, sensors, msg["predicted_state"],
                                        msg["probability"], msg["uncertainty"])
                except Exception as e:                 # noqa: BLE001
                    print("[db]", e)
            self.last_msg = msg
            return msg


def h_ok(h):
    return h["usable"]
