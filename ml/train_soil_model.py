"""ML 2: soil nutrient estimate for farmers without a soil test.

Data:   data/raw/soil_samples_SYNTHETIC.csv (stand-in for Soil Health Card
        samples; same columns, so real data can replace it)
Model:  k-nearest-neighbours regression on location (lat, lon)
        -> "your soil is probably like the soil of the nearest tested fields"
Output: N, P, K, pH
Baseline to beat: the district average.
"""

import json
import pathlib

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import train_test_split
from sklearn.neighbors import KNeighborsRegressor

ROOT = pathlib.Path(__file__).resolve().parent.parent
SAVED = ROOT / "ml" / "saved"
TARGETS = ["N", "P", "K", "ph"]


def main():
    df = pd.read_csv(ROOT / "data" / "raw" / "soil_samples_SYNTHETIC.csv")
    tr, te = train_test_split(df, test_size=0.2, random_state=42)

    model = KNeighborsRegressor(n_neighbors=80)
    model.fit(tr[["lat", "lon"]], tr[TARGETS])
    pred = model.predict(te[["lat", "lon"]])

    district_mean = tr.groupby("district")[TARGETS].mean()
    base = district_mean.loc[te["district"]].to_numpy()

    metrics = {"rows": len(df), "data": "SYNTHETIC", "mae": {}, "baseline_mae": {}}
    for i, t in enumerate(TARGETS):
        metrics["mae"][t] = round(mean_absolute_error(te[t], pred[:, i]), 3)
        metrics["baseline_mae"][t] = round(mean_absolute_error(te[t], base[:, i]), 3)

    # refit on all rows for use in the app
    model.fit(df[["lat", "lon"]], df[TARGETS])
    SAVED.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, SAVED / "soil_model.pkl")
    (SAVED / "metrics_soil.json").write_text(json.dumps(metrics, indent=2))
    print("[soil]  MAE model vs district-average baseline: " + ", ".join(
        f"{t} {metrics['mae'][t]} vs {metrics['baseline_mae'][t]}" for t in TARGETS))


if __name__ == "__main__":
    np.random.seed(0)
    main()
