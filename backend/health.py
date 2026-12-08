"""Sensor health monitoring + reliability estimation.

Status:  OK | DEGRADED | FROZEN | MISSING
Reliability  R = A * Q * F   (availability x quality x freshness), 0..1
A sensor is *usable* for inference only when its status is OK.
"""
from collections import deque
import time
from typing import Dict

from config import FROZEN_TICKS, MAX_DELAY, MODS, QUALITY_DEGRADED


class HealthMonitor:
    def __init__(self):
        self.hist = {m: deque(maxlen=FROZEN_TICKS) for m in MODS}

    def assess(self, readings, now=None) -> Dict[str, dict]:
        now = now if now is not None else time.time()
        out = {}
        for m in MODS:
            r = readings[m]
            age = now - r.ts
            if r.value is None or age > MAX_DELAY:
                self.hist[m].clear()
                out[m] = self._pack("MISSING", 0.0, r.quality, 0.0, age)
                continue

            self.hist[m].append(round(r.value, 6))
            h = self.hist[m]
            # Frozen = identical values repeating. Values pinned at 0 or 1 are
            # saturation (e.g. a very loud room), not a frozen sensor.
            if (len(h) == FROZEN_TICKS and len(set(h)) == 1 and 0.001 < h[-1] < 0.999):
                out[m] = self._pack("FROZEN", 0.0, r.quality, 1.0, age)
                continue

            freshness = max(0.0, 1.0 - age / MAX_DELAY)
            reliability = max(0.0, min(1.0, r.quality * freshness))
            status = "DEGRADED" if r.quality < QUALITY_DEGRADED else "OK"
            out[m] = self._pack(status, reliability, r.quality, freshness, age)
        return out

    @staticmethod
    def _pack(status, reliability, quality, freshness, age):
        return {"status": status, "reliability": round(reliability, 3),
                "quality": round(float(quality), 3), "freshness": round(freshness, 3),
                "age": round(age, 2), "usable": status == "OK"}
