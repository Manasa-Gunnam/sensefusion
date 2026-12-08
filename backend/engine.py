"""Inference engine: state classification, missing-feature reconstruction, uncertainty."""
import itertools
from pathlib import Path

import joblib
import numpy as np

from config import MODEL_PATH


def subsets():
    return [c for r in (1, 2, 3) for c in itertools.combinations(range(3), r)]


class Engine:
    def __init__(self, bundle):
        self.b = bundle
        self.classes = list(bundle["classes"])

    @classmethod
    def load_or_train(cls, path=MODEL_PATH):
        if Path(path).exists():
            return cls(joblib.load(path))
        print("[engine] no trained model found - training on synthetic data (about 10-30 s)...")
        from training import train_default
        return cls(train_default(save_to=path))

    # --- state classification: one ensemble per available-sensor subset ---------
    def classify(self, usable, X):
        """Return (mean class probabilities (N,C), spread of the top class (N,))."""
        models = self.b["clf"][tuple(usable)]
        P = np.stack([m.predict_proba(X) for m in models])      # (E,N,C)
        mean = P.mean(0)
        top = mean.argmax(1)
        spread = P.std(0)[np.arange(len(X)), top]
        return mean, spread

    # --- reconstruction of a missing modality's feature --------------------------
    def estimate(self, target, usable, X):
        """Estimate feature `target` from `usable` columns. Returns (mean, std)."""
        models = self.b["reg"][(target, tuple(usable))]
        P = np.stack([m.predict(X) for m in models])
        return P.mean(0), P.std(0)

    def val_accuracy(self, usable):
        return float(self.b["val_acc"][tuple(usable)])
