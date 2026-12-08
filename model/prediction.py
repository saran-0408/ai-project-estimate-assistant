"""Load the trained ML model and produce effort predictions with
prediction intervals."""

from __future__ import annotations

import json
import math
import os
import threading

import joblib
import pandas as pd

from model import train_model

# z-value for a two-sided 90 % interval of a normal distribution.
Z_90 = 1.6449


class EffortPredictor:
    """Thin wrapper around the saved scikit-learn model.

    The model is trained automatically on first use when no saved model
    exists (or the saved one cannot be loaded, e.g. after upgrading
    scikit-learn).
    """

    def __init__(self):
        self._model = None
        self._metrics = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    def _load(self):
        with self._lock:
            if self._model is not None:
                return
            try:
                self._model = joblib.load(train_model.MODEL_PATH)
                with open(train_model.METRICS_PATH, encoding="utf-8") as fh:
                    self._metrics = json.load(fh)
            except Exception:  # missing or incompatible model -> retrain
                train_model.train(verbose=False)
                self._model = joblib.load(train_model.MODEL_PATH)
                with open(train_model.METRICS_PATH, encoding="utf-8") as fh:
                    self._metrics = json.load(fh)

    def retrain(self) -> dict:
        with self._lock:
            metrics = train_model.train(verbose=False)
            self._model = joblib.load(train_model.MODEL_PATH)
            self._metrics = metrics
            return metrics

    @property
    def metrics(self) -> dict:
        self._load()
        return self._metrics

    # ------------------------------------------------------------------
    def predict(self, kloc: float, developer_count: int, complexity: str,
                project_type: str, team_experience: str, tech_stack: str) -> dict:
        self._load()
        row = pd.DataFrame([{
            "kloc": float(kloc),
            "developer_count": int(developer_count),
            "complexity": complexity,
            "project_type": project_type,
            "team_experience": team_experience,
            "tech_stack": tech_stack,
        }])
        effort = float(self._model.predict(row)[0])

        m = self._metrics
        lo_k, hi_k = m["kloc_range"]
        lo_d, hi_d = m["developer_range"]
        extrapolating = not (lo_k <= kloc <= hi_k) or not (lo_d <= developer_count <= hi_d)

        result = {
            "effort": round(effort, 2),
            "interval_level": 90,
            "extrapolating": extrapolating,
            "is_synthetic": m.get("is_synthetic", True),
            "low": None,
            "high": None,
        }
        # The interval assumes log-normal residuals with the spread measured
        # on the held-out test set. It is only reported inside the range of
        # the training data, where that assumption is supported.
        if not extrapolating:
            sigma = m["residual_sigma_log"]
            result["low"] = round(effort * math.exp(-Z_90 * sigma), 2)
            result["high"] = round(effort * math.exp(Z_90 * sigma), 2)
        return result


predictor = EffortPredictor()
