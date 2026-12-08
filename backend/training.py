"""Train the SenseFusion models.

  python training.py                          # synthetic data
  python training.py --data ../dataset/real_data.csv
  python training.py --export-csv             # also write dataset/training_data.csv

CSV columns: camera,audio,vibration,state   (features in 0..1)

Missing-modality training: a separate ensemble is trained for EVERY subset of
sensors (classification) and for every (missing sensor, available subset)
pair (reconstruction), so the system never sees an input shape it was not
trained for. Each ensemble member is trained on a bootstrap resample, and the
spread between members is the uncertainty signal.
"""
import argparse
import itertools
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.model_selection import train_test_split

from config import (DATASET_DIR, ENSEMBLE, MODEL_PATH, MODS, STATES, SYNTH_CENTERS,
                    SYNTH_SIGMA, TREES)
from engine import subsets


def generate_synthetic(n_per_state=1200, seed=0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    frames = []
    for s in STATES:
        X = np.clip(rng.normal(SYNTH_CENTERS[s], SYNTH_SIGMA, (n_per_state, 3)), 0, 1)
        d = pd.DataFrame(X, columns=MODS)
        d["state"] = s
        frames.append(d)
    return pd.concat(frames, ignore_index=True)


def train(df: pd.DataFrame, n_ens=ENSEMBLE, trees=TREES, seed=0, origin="synthetic"):
    rng = np.random.default_rng(seed)
    X = df[MODS].values.astype(float)
    y = df["state"].values
    Xtr, Xva, ytr, yva = train_test_split(X, y, test_size=0.25, stratify=y, random_state=seed)
    classes = sorted(set(ytr))

    def bootstrap():
        while True:
            idx = rng.integers(0, len(Xtr), len(Xtr))
            if set(ytr[idx]) == set(classes):
                return idx

    clf, val_acc = {}, {}
    for c in subsets():
        members = []
        for k in range(n_ens):
            idx = bootstrap()
            m = RandomForestClassifier(trees, min_samples_leaf=3, random_state=seed * 100 + k,
                                       n_jobs=-1).fit(Xtr[idx][:, c], ytr[idx])
            m.set_params(n_jobs=1)
            members.append(m)
        clf[c] = members
        P = np.mean([m.predict_proba(Xva[:, c]) for m in members], axis=0)
        val_acc[c] = float((np.array(classes)[P.argmax(1)] == yva).mean())

    reg, reg_mae = {}, {}
    for i in range(3):
        others = [j for j in range(3) if j != i]
        for r in (1, 2):
            for c in itertools.combinations(others, r):
                members = []
                for k in range(n_ens):
                    idx = bootstrap()
                    m = RandomForestRegressor(trees, min_samples_leaf=3,
                                              random_state=seed * 100 + k,
                                              n_jobs=-1).fit(Xtr[idx][:, c], Xtr[idx][:, i])
                    m.set_params(n_jobs=1)
                    members.append(m)
                reg[(i, c)] = members
                pred = np.mean([m.predict(Xva[:, c]) for m in members], axis=0)
                reg_mae[(i, c)] = float(np.mean(np.abs(pred - Xva[:, i])))

    return {"clf": clf, "reg": reg, "val_acc": val_acc, "reg_val_mae": reg_mae,
            "classes": classes, "feature_means": Xtr.mean(0),
            "meta": {"origin": origin, "rows": int(len(df)), "trained_at": time.time()}}


def train_default(save_to=MODEL_PATH):
    bundle = train(generate_synthetic(), origin="synthetic")
    save_to.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, save_to)
    return bundle


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", help="CSV with camera,audio,vibration,state")
    ap.add_argument("--export-csv", action="store_true")
    a = ap.parse_args()
    if a.data:
        df, origin = pd.read_csv(a.data), a.data
        missing = set(MODS + ["state"]) - set(df.columns)
        if missing:
            raise SystemExit(f"CSV is missing columns: {missing}")
    else:
        df, origin = generate_synthetic(), "synthetic"
        if a.export_csv:
            DATASET_DIR.mkdir(exist_ok=True)
            df.to_csv(DATASET_DIR / "training_data.csv", index=False)
            print("wrote", DATASET_DIR / "training_data.csv")
    t = time.time()
    bundle = train(df, origin=origin)
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, MODEL_PATH)
    print(f"trained on {len(df)} rows from {origin} in {time.time() - t:.1f}s -> {MODEL_PATH}")
    for c, v in bundle["val_acc"].items():
        print("  validation accuracy", [MODS[i] for i in c], round(v, 3))
