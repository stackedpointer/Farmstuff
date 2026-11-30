"""ML 3: yield level (q/ha) for a crop in a district and season.

The allocation needs "how much extra crop does fertiliser create". We split
that into two parts:
  * yield LEVEL in this district this season  -> learned here (ML)
  * how yield RESPONDS to the dose             -> agronomic curve (core/need.py)
Fertiliser is deliberately not a feature: in district data its effect is mixed
up with better seeds, irrigation, etc., so a model's slope would be misleading.

Data:   data/raw/crop_production.csv if you add the real Kaggle file,
        otherwise data/raw/yield_history_SYNTHETIC.csv
Model:  XGBoost regressor
Split:  by time - train on earlier years, test on the most recent 5 years
        (a random split would leak future information)
Baseline to beat: the district's historical average yield for that crop.
"""

import json
import pathlib

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error
from xgboost import XGBRegressor

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
SAVED = ROOT / "ml" / "saved"

# name used in crop_production.csv -> name used in this project
REAL_CROP_NAMES = {
    "Rice": "rice", "Maize": "maize", "Cotton(lint)": "cotton",
    "Moong(Green Gram)": "mungbean", "Urad": "blackgram", "Arhar/Tur": "pigeonpeas",
    "Moth": "mothbeans", "Gram": "chickpea", "Masoor": "lentil", "Rajmash Kholar": "kidneybeans",
}


def load_history():
    real = RAW / "crop_production.csv"
    if real.exists():
        df = pd.read_csv(real)
        df = df[df["State_Name"].str.strip() == "Haryana"].copy()
        df["crop"] = df["Crop"].map(REAL_CROP_NAMES)
        df = df.dropna(subset=["crop", "Area", "Production"])
        df = df[df["Area"] > 0]
        out = pd.DataFrame({
            "district": df["District_Name"].str.strip().str.title(),
            "crop": df["crop"],
            "season": df["Season"].str.strip().str.lower(),
            "year": df["Crop_Year"].astype(int),
            # production is in tonnes, area in hectares -> quintal / ha
            "yield_q_ha": df["Production"] / df["Area"] * 10,
        })
        return out, "real (crop_production.csv)"
    df = pd.read_csv(RAW / "yield_history_SYNTHETIC.csv")
    return df, "SYNTHETIC"


def features(df, has_rain):
    X = pd.DataFrame({
        "district": df["district"].astype("category"),
        "crop": df["crop"].astype("category"),
        "year": df["year"],
    })
    if has_rain:
        X["rainfall_mm"] = df["rainfall_mm"]
    return X


def main():
    df, source = load_history()
    has_rain = "rainfall_mm" in df.columns
    cats = {"district": sorted(df["district"].unique()), "crop": sorted(df["crop"].unique())}
    for col, values in cats.items():
        df[col] = pd.Categorical(df[col], categories=values)

    last = df["year"].max()
    train, test = df[df["year"] <= last - 5], df[df["year"] > last - 5]

    model = XGBRegressor(n_estimators=400, max_depth=4, learning_rate=0.05,
                         subsample=0.9, enable_categorical=True, tree_method="hist",
                         random_state=42)
    model.fit(features(train, has_rain), train["yield_q_ha"])
    pred = model.predict(features(test, has_rain))

    hist_mean = train.groupby(["district", "crop"], observed=True)["yield_q_ha"].mean()
    base = hist_mean.reindex(pd.MultiIndex.from_arrays([test["district"], test["crop"]])).to_numpy()

    mae, base_mae = mean_absolute_error(test["yield_q_ha"], pred), mean_absolute_error(test["yield_q_ha"], base)
    mean_y = test["yield_q_ha"].mean()

    # refit on everything for use in the app
    model.fit(features(df, has_rain), df["yield_q_ha"])
    SAVED.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "categories": cats, "has_rain": has_rain,
                 "last_year": int(last)}, SAVED / "yield_model.pkl")
    metrics = {
        "data": source, "rows": len(df), "test_years": f"{last - 4}-{last}",
        "mae_q_ha": round(float(mae), 3), "baseline_mae_q_ha": round(float(base_mae), 3),
        "mae_pct": round(float(mae / mean_y * 100), 2),
        "baseline_mae_pct": round(float(base_mae / mean_y * 100), 2),
    }
    (SAVED / "metrics_yield.json").write_text(json.dumps(metrics, indent=2))
    print(f"[yield] data={source} | MAE {mae:.2f} q/ha ({metrics['mae_pct']}%) "
          f"vs baseline {base_mae:.2f} q/ha ({metrics['baseline_mae_pct']}%)")


if __name__ == "__main__":
    np.random.seed(0)
    main()
