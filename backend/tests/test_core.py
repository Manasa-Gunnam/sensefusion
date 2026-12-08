"""Run:  python tests/test_core.py   (or pytest)"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine import Engine                      # noqa: E402
from health import HealthMonitor               # noqa: E402
from pipeline import Pipeline                  # noqa: E402
from sensors import Reading                    # noqa: E402
import time                                    # noqa: E402

ENGINE = Engine.load_or_train()


def mk(**kw):
    now = time.time()
    base = {m: Reading(0.5, 0.95, now) for m in ("camera", "audio", "vibration")}
    base.update(kw)
    return base


def test_health_states():
    h = HealthMonitor()
    now = time.time()
    assert h.assess(mk(), now)["camera"]["status"] == "OK"
    assert h.assess(mk(camera=Reading(None, 0, now)), now)["camera"]["status"] == "MISSING"
    assert h.assess(mk(camera=Reading(0.5, 0.2, now)), now)["camera"]["status"] == "DEGRADED"
    h = HealthMonitor()
    for _ in range(5):
        res = h.assess(mk(), now)
    assert res["camera"]["status"] == "FROZEN"
    h = HealthMonitor()
    for _ in range(6):
        res = h.assess(mk(audio=Reading(1.0, 0.95, now)), now)
    assert res["audio"]["status"] == "OK"        # saturation is not a frozen sensor


def test_camera_failure_reconstruction_and_recovery():
    p = Pipeline(use_db=False, real=False, engine=ENGINE)
    p.set_scenario("active")
    for _ in range(3):
        p.tick()
    p.set_fault("camera", "missing")
    m = p.tick()
    assert m["sensors"]["camera"]["status"] == "MISSING"
    assert m["sensors"]["camera"]["value"] is None            # a gap, never a fake observation
    assert [o["modality"] for o in m["observations"]] == ["audio", "vibration"]
    inf = [i for i in m["inferences"] if i["modality"] == "camera"]
    assert inf and inf[0]["type"] == "INFERRED" and inf[0]["evidence"] == ["audio", "vibration"]
    p.tick()
    p.set_fault("camera", "normal")
    m = p.tick()
    assert m["recoveries"] and m["recoveries"][0]["sensor"] == "camera"
    assert m["recoveries"][0]["error"] < 0.5


def test_all_missing_gives_no_prediction():
    p = Pipeline(use_db=False, real=False, engine=ENGINE)
    for s in ("camera", "audio", "vibration"):
        p.set_fault(s, "missing")
    m = p.tick()
    assert m["predicted_state"] is None and m["uncertainty"] == 1.0
    assert "Insufficient" in m["message"]


def test_uncertainty_rises_as_sensors_are_lost():
    p = Pipeline(use_db=False, real=False, engine=ENGINE)
    p.set_scenario("active")

    def avg():
        return float(np.mean([p.tick()["uncertainty"] for _ in range(150)]))

    u3 = avg()
    p.set_fault("camera", "missing"); u2 = avg()
    p.set_fault("audio", "missing"); u1 = avg()
    assert u3 < u1 and u2 < u1, (u3, u2, u1)       # clearly higher with one sensor left
    assert u2 > u3 - 0.03, (u3, u2)                # losing a sensor never makes it clearly safer


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)
