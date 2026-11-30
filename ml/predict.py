"""One place the rest of the program asks ML questions.

    crop_fit(features, candidates)   -> {crop: probability}
    estimate_soil(lat, lon)          -> {"N", "P", "K", "ph"}
    yield_level(district, crop, season, rainfall_mm) -> q/ha

If a model hasn't been trained yet, a simple fallback is used so the program
still runs (and `predictor.using_fallback` says which ones).
"""

import pathlib
import warnings

import joblib
import pandas as pd

SAVED = pathlib.Path(__file__).resolve().parent / "saved"
CURRENT_YEAR = 2026
CROP_FEATURES = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]


class Predictor:
    def __init__(self, crops):
        self.crops = crops
        self.using_fallback = []
        self._crop = self._load("crop_model.pkl", "crop recommendation")
        self._soil = self._load("soil_model.pkl", "soil estimate")
        self._yield = self._load("yield_model.pkl", "yield level")

    def _load(self, name, label):
        path = SAVED / name
        if path.exists():
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                return joblib.load(path)
        self.using_fallback.append(label)
        return None

    # ---- ML 1 -------------------------------------------------------
    def crop_fit(self, features, candidates):
        if self._crop is None:
            return {c: 1.0 / len(candidates) for c in candidates}
        X = pd.DataFrame([features])[CROP_FEATURES]
        probs = dict(zip(self._crop.classes_, self._crop.predict_proba(X)[0]))
        fit = {c: probs.get(c, 0.0) for c in candidates}
        total = sum(fit.values())
        if total <= 0:
            return {c: 1.0 / len(candidates) for c in candidates}
        return {c: v / total for c, v in fit.items()}

    # ---- ML 2 -------------------------------------------------------
    def estimate_soil(self, lat, lon):
        if self._soil is None:
            return {"N": 45.0, "P": 48.0, "K": 42.0, "ph": 7.8}  # Haryana-like averages
        n, p, k, ph = self._soil.predict(pd.DataFrame([{"lat": lat, "lon": lon}]))[0]
        return {"N": float(n), "P": float(p), "K": float(k), "ph": float(ph)}

    # ---- ML 3 -------------------------------------------------------
    def yield_level(self, district, crop, season, rainfall_mm):
        typical = self.crops[crop].typical_yield_q_ha
        if self._yield is None:
            return typical
        bundle = self._yield
        cats = bundle["categories"]
        if district not in cats["district"] or crop not in cats["crop"]:
            return typical
        row = {
            "district": pd.Categorical([district], categories=cats["district"]),
            "crop": pd.Categorical([crop], categories=cats["crop"]),
            "year": [CURRENT_YEAR],
        }
        if bundle["has_rain"]:
            row["rainfall_mm"] = [rainfall_mm]
        return float(bundle["model"].predict(pd.DataFrame(row))[0])
