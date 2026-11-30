"""One place the rest of the program asks ML questions.

    crop_fit(features, candidates)   -> {crop: probability}
    estimate_soil(lat, lon)          -> {"N", "P", "K", "ph"}
    yield_level(district, crop, rain_ratio)        -> q/ha

If a model hasn't been trained yet, a simple fallback is used so the program
still runs (and `predictor.using_fallback` says which ones).
"""

import pathlib
import warnings

import joblib
import pandas as pd

SAVED = pathlib.Path(__file__).resolve().parent / "saved"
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
    def yield_level(self, district, crop, rain_ratio=1.0):
        """Expected yield (q/ha) this season.

        recent level (last 3 years in the data) x ML adjustment for the monsoon.
        rain_ratio = expected monsoon rain / normal (1.0 = a normal year).
        """
        typical = self.crops[crop].typical_yield_q_ha
        if self._yield is None:
            return typical
        bundle = self._yield
        recent = bundle["recent_now"].get(district + "|" + crop)
        if recent is None:
            # no history for this district: use the crop's average over all districts
            values = []
            for key in bundle["recent_now"]:
                if key.endswith("|" + crop):
                    values.append(bundle["recent_now"][key])
            if not values:
                return typical          # crop not in the data at all (e.g. kidney beans)
            recent = sum(values) / len(values)
        if crop not in bundle["crop_names"]:
            return recent
        X = pd.DataFrame({"crop": pd.Categorical([crop], categories=bundle["crop_names"]),
                          "recent": [recent], "rain_ratio": [rain_ratio]})
        return float(recent * bundle["model"].predict(X)[0])
