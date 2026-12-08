"""Evaluation: proves the system works instead of just showing a dashboard.

  python evaluate.py                       # fresh synthetic test set
  python evaluate.py --data test.csv       # held-out CSV (must NOT be in the training CSV)

Reports, for every combination of available sensors:
  - state accuracy: SenseFusion vs. two naive baselines (missing=0, missing=mean)
  - reconstruction MAE / RMSE vs. a predict-the-mean baseline
  - expected calibration error (ECE) and mean uncertainty
  - detection latency for each fault type and recovery latency (in ticks)
"""
import argparse
import json

import numpy as np
import pandas as pd

from config import MODS, REPORT_PATH, TICK_SECONDS
from engine import Engine, subsets
from training import generate_synthetic


def ece(conf, correct, bins=10):
    edges = np.linspace(0, 1, bins + 1)
    total, n = 0.0, len(conf)
    for lo, hi in zip(edges[:-1], edges[1:]):
        mask = (conf > lo) & (conf <= hi)
        if mask.any():
            total += mask.sum() / n * abs(conf[mask].mean() - correct[mask].mean())
    return float(total)


def name(c):
    return "+".join(MODS[i] for i in c)


def evaluate_models(engine, df):
    X, y = df[MODS].values.astype(float), df["state"].values
    classes = np.array(engine.classes)
    full = tuple(range(3))
    means = engine.b["feature_means"]
    rows = []
    for c in subsets():
        P, spread = engine.classify(c, X[:, list(c)])
        pred = classes[P.argmax(1)]
        correct = (pred == y).astype(float)
        conf = P.max(1)
        unc = np.clip(np.maximum(1 - conf, 1 - engine.val_accuracy(c)) + spread, 0, 1)

        def full_model_acc(fill):
            Xf = X.copy()
            for j in range(3):
                if j not in c:
                    Xf[:, j] = fill[j]
            Pf, _ = engine.classify(full, Xf)
            return float((classes[Pf.argmax(1)] == y).mean())

        row = {"available": name(c), "n_available": len(c),
               "accuracy_sensefusion": round(float(correct.mean()), 4),
               "accuracy_naive_zero_fill": round(full_model_acc(np.zeros(3)), 4),
               "accuracy_mean_fill": round(full_model_acc(means), 4),
               "ece": round(ece(conf, correct), 4),
               "mean_uncertainty": round(float(unc.mean()), 4), "reconstruction": {}}
        for t in range(3):
            if t in c:
                continue
            est, _ = engine.estimate(t, c, X[:, list(c)])
            err = est - X[:, t]
            base = means[t] - X[:, t]
            row["reconstruction"][MODS[t]] = {
                "mae": round(float(np.abs(err).mean()), 4),
                "rmse": round(float(np.sqrt((err ** 2).mean())), 4),
                "mae_mean_baseline": round(float(np.abs(base).mean()), 4)}
        rows.append(row)
    return sorted(rows, key=lambda r: -r["n_available"])


def latency_test():
    """Ticks needed to detect each fault and to resume using a recovered sensor."""
    from pipeline import Pipeline
    p = Pipeline(use_db=False, engine=ENGINE)
    for _ in range(6):
        p.tick()
    out = {}
    for mode in ("missing", "degraded", "frozen"):
        p.set_fault("camera", mode)
        n = 0
        while p.tick()["sensors"]["camera"]["status"] == "OK" and n < 30:
            n += 1
        out[f"detect_{mode}_ticks"] = n + 1
        p.set_fault("camera", "normal")
        r = 0
        while p.tick()["sensors"]["camera"]["status"] != "OK" and r < 30:
            r += 1
        out[f"recover_after_{mode}_ticks"] = r + 1
    out["tick_seconds"] = TICK_SECONDS
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data")
    a = ap.parse_args()
    ENGINE = Engine.load_or_train()
    df = pd.read_csv(a.data) if a.data else generate_synthetic(800, seed=12345)
    rows = evaluate_models(ENGINE, df)
    lat = latency_test()
    report = {"test_rows": int(len(df)), "test_data": a.data or "fresh synthetic (seed 12345)",
              "model_origin": ENGINE.b["meta"]["origin"], "subsets": rows, "latency": lat}
    REPORT_PATH.write_text(json.dumps(report, indent=2))

    print(f"\nTest data: {report['test_data']}  ({len(df)} rows)   model: {report['model_origin']}\n")
    print(f"{'available sensors':<28}{'SenseFusion':>12}{'zero-fill':>11}{'mean-fill':>11}{'ECE':>8}{'uncert.':>9}")
    for r in rows:
        print(f"{r['available']:<28}{r['accuracy_sensefusion']:>12.3f}{r['accuracy_naive_zero_fill']:>11.3f}"
              f"{r['accuracy_mean_fill']:>11.3f}{r['ece']:>8.3f}{r['mean_uncertainty']:>9.3f}")
    print("\nReconstruction error (MAE)  SenseFusion vs predict-the-mean baseline")
    for r in rows:
        for t, v in r["reconstruction"].items():
            print(f"  {t:<10} from {r['available']:<26} MAE {v['mae']:.3f} (baseline {v['mae_mean_baseline']:.3f})  RMSE {v['rmse']:.3f}")
    print("\nLatency (ticks):", {k: v for k, v in lat.items() if k != 'tick_seconds'})
    print("Report saved to", REPORT_PATH)
