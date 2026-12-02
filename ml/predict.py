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

    def estimate_soil(self, lat, lon):
        if self._soil is None:
            return {"N": 45.0, "P": 48.0, "K": 42.0, "ph": 7.8}
        n, p, k, ph = self._soil.predict(pd.DataFrame([{"lat": lat, "lon": lon}]))[0]
        return {"N": float(n), "P": float(p), "K": float(k), "ph": float(ph)}

    def yield_level(self, district, crop, rain_ratio=1.0):
        typical = self.crops[crop].typical_yield_q_ha
        if self._yield is None:
            return typical
        bundle = self._yield
        recent = bundle["recent_now"].get(district + "|" + crop)
        if recent is None:
            values = []
            for key in bundle["recent_now"]:
                if key.endswith("|" + crop):
                    values.append(bundle["recent_now"][key])
            if not values:
                return typical
            recent = sum(values) / len(values)
        if crop not in bundle["crop_names"]:
            return recent
        X = pd.DataFrame({"crop": pd.Categorical([crop], categories=bundle["crop_names"]),
                          "recent": [recent], "rain_ratio": [rain_ratio]})
        return float(recent * bundle["model"].predict(X)[0])
