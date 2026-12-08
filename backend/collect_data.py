"""Record real webcam + microphone features for training.

  python collect_data.py --label idle     --seconds 180
  python collect_data.py --label active   --seconds 180   # move around, make normal noise
  python collect_data.py --label abnormal --seconds 180   # clap, shake the desk, be loud
  python training.py --data ../dataset/real_data.csv

Vibration is still simulated from the label (see README), so the vibration
column is simulated even when camera/audio are real. Keep your own notes on that.
"""
import argparse
import csv
import time

from config import DATASET_DIR, MODS, STATES, TICK_SECONDS
from sensors import RealSource

ap = argparse.ArgumentParser()
ap.add_argument("--label", required=True, choices=STATES)
ap.add_argument("--seconds", type=int, default=120)
ap.add_argument("--out", default=str(DATASET_DIR / "real_data.csv"))
a = ap.parse_args()

src = RealSource(lambda: a.label)
DATASET_DIR.mkdir(exist_ok=True)
new = not __import__("os").path.exists(a.out)
print(f"Recording '{a.label}' for {a.seconds}s -> {a.out}. Starting in 3 s...")
time.sleep(3)
n = 0
with open(a.out, "a", newline="") as f:
    w = csv.writer(f)
    if new:
        w.writerow(MODS + ["state"])
    end = time.time() + a.seconds
    while time.time() < end:
        r = src.read()
        if all(r[m].value is not None for m in MODS):
            w.writerow([round(r[m].value, 4) for m in MODS] + [a.label])
            n += 1
        time.sleep(TICK_SECONDS)
src.close()
print(f"Saved {n} rows.")
