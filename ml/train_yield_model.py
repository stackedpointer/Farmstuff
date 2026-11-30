"""ML 3: yield level (q/ha) for a crop in a district.

What the allocation needs: "how much crop can this field produce?"
We split that into two parts:
  * yield LEVEL here this season  -> learned here
  * how yield RESPONDS to the dose -> agronomic curve (core/need.py)
Fertiliser is deliberately not a feature: in district statistics its effect
is mixed up with better seeds, irrigation, etc.

How the level is predicted
--------------------------
  recent  = this district's average yield for this crop over the previous 3 years
  ratio   = ML prediction of (this year's yield / recent), from:
              crop, recent, monsoon rain this year / normal rain
  yield   = recent x ratio

So the ML learns "how much a wet or dry monsoon pushes each crop above or
below its recent level".

Data (real):  data/raw/crop_production.csv            (Haryana, 1997-2012)
              data/raw/rainfall_haryana_monsoon.csv    (IMD, 1901-2021)
Fallback:     data/raw/yield_history_SYNTHETIC.csv if the real files are missing.

Split by time: train on years up to 2007, test on 2008-2012.
Baseline to beat: "recent" on its own (last-3-year average).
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
TEST_YEARS = 5
FEATURES = ["crop", "recent", "rain_ratio"]

# name used in crop_production.csv -> name used in this project
REAL_CROP_NAMES = {
    "Rice": "rice", "Maize": "maize", "Cotton(lint)": "cotton",
    "Moong(Green Gram)": "mungbean", "Urad": "blackgram", "Arhar/Tur": "pigeonpeas",
    "Moth": "mothbeans", "Gram": "chickpea", "Masoor": "lentil",
}

# Unit fixes so yield matches the price in crops.csv:
#   rice:   dataset gives milled rice; price is for paddy -> x 1.5
#   cotton: dataset gives bales (170 kg) of lint; price is for raw cotton (kapas),
#           which is ~34% lint -> quintals of kapas = bales x 1.7 / 0.34
TONNES_TO_PRICE_UNIT = {"rice": 10 * 1.5, "cotton": 1.7 / 0.34}
MIN_AREA_HA = 100        # tiny plots give very noisy yields


# ---------------------------------------------------------------- loading
def load_rain_ratio():
    """year -> monsoon rain / normal (normal = 1971-2000 average)."""
    rain = pd.read_csv(RAW / "rainfall_haryana_monsoon.csv")
    normal = rain[(rain["year"] >= 1971) & (rain["year"] <= 2000)]["jun_sep_mm"].mean()
    ratio = {}
    for _, r in rain.iterrows():
        ratio[int(r["year"])] = r["jun_sep_mm"] / normal
    return ratio


def load_real():
    raw = pd.read_csv(RAW / "crop_production.csv")
    crops = pd.read_csv(ROOT / "data" / "tables" / "crops.csv").set_index("crop")
    rain_ratio = load_rain_ratio()

    rows = []
    for _, r in raw.iterrows():
        if str(r["State_Name"]).strip() != "Haryana":
            continue
        crop = REAL_CROP_NAMES.get(str(r["Crop"]).strip())
        if crop is None:
            continue
        season = str(r["Season"]).strip().lower()
        if season != crops.loc[crop, "season"] and season != "whole year":
            continue                      # e.g. a stray kharif row for a rabi crop
        if pd.isna(r["Production"]) or r["Area"] < MIN_AREA_HA or r["Production"] <= 0:
            continue
        factor = TONNES_TO_PRICE_UNIT.get(crop, 10)      # tonnes -> quintals is x 10
        rows.append({"district": str(r["District_Name"]).strip().title(), "crop": crop,
                     "year": int(r["Crop_Year"]), "area_ha": r["Area"],
                     "production_q": r["Production"] * factor})
    df = pd.DataFrame(rows)

    # one row per district, crop and year (add up seasons)
    df = df.groupby(["district", "crop", "year"], as_index=False)[["area_ha", "production_q"]].sum()
    df["yield_q_ha"] = df["production_q"] / df["area_ha"]

    # drop data-entry spikes: more than 2.5x that crop's usual yield
    median = df.groupby("crop")["yield_q_ha"].transform("median")
    df = df[df["yield_q_ha"] <= 2.5 * median].reset_index(drop=True)
    df["rain_ratio"] = df["year"].map(rain_ratio)
    return df


def load_synthetic():
    df = pd.read_csv(RAW / "yield_history_SYNTHETIC.csv")
    districts = pd.read_csv(ROOT / "data" / "tables" / "districts.csv").set_index("district")
    ratios = []
    for _, r in df.iterrows():
        ratios.append(r["rainfall_mm"] / districts.loc[r["district"], r["season"] + "_rain_mm"])
    df["rain_ratio"] = ratios
    return df[["district", "crop", "year", "yield_q_ha", "rain_ratio"]]


def load_history():
    if (RAW / "crop_production.csv").exists() and (RAW / "rainfall_haryana_monsoon.csv").exists():
        return load_real(), "real (crop_production.csv + IMD rainfall, Haryana)"
    return load_synthetic(), "SYNTHETIC"


# ---------------------------------------------------------------- features
def build_history_table(df):
    """(district, crop) -> {year: yield}, a hash map for quick lookups."""
    table = {}
    for _, r in df.iterrows():
        key = (r["district"], r["crop"])
        if key not in table:
            table[key] = {}
        table[key][int(r["year"])] = r["yield_q_ha"]
    return table


def recent_average(history, district, crop, year):
    """Average yield over the 3 years before `year` (None if no history)."""
    years = history.get((district, crop), {})
    values = []
    for y in (year - 1, year - 2, year - 3):
        if y in years:
            values.append(years[y])
    if not values:
        return None
    return sum(values) / len(values)


def add_recent(df, history):
    recent = []
    for _, r in df.iterrows():
        recent.append(recent_average(history, r["district"], r["crop"], int(r["year"])))
    df = df.copy()
    df["recent"] = recent
    return df.dropna(subset=["recent", "rain_ratio"]).reset_index(drop=True)


def model_input(df, crop_names):
    X = pd.DataFrame({"crop": pd.Categorical(df["crop"], categories=crop_names),
                      "recent": df["recent"].astype(float),
                      "rain_ratio": df["rain_ratio"].astype(float)})
    return X


def new_model():
    # small on purpose: about 1,000 rows and only ~15 different rain years
    return XGBRegressor(n_estimators=100, max_depth=2, learning_rate=0.05, subsample=0.9,
                        enable_categorical=True, tree_method="hist", random_state=42)


def main():
    df, source = load_history()
    history = build_history_table(df)
    data = add_recent(df, history)
    crop_names = sorted(data["crop"].unique())

    last = int(data["year"].max())
    train = data[data["year"] <= last - TEST_YEARS]
    test = data[data["year"] > last - TEST_YEARS]

    model = new_model()
    model.fit(model_input(train, crop_names), train["yield_q_ha"] / train["recent"])
    pred = test["recent"].to_numpy() * model.predict(model_input(test, crop_names))

    mae = mean_absolute_error(test["yield_q_ha"], pred)
    base_mae = mean_absolute_error(test["yield_q_ha"], test["recent"])
    mean_y = test["yield_q_ha"].mean()

    # refit on all years for use in the app
    model = new_model()
    model.fit(model_input(data, crop_names), data["yield_q_ha"] / data["recent"])

    # the "recent" level for the coming season = average of the last 3 years we have
    recent_now = {}
    for (district, crop) in history:
        value = recent_average(history, district, crop, last + 1)
        if value is not None:
            recent_now[district + "|" + crop] = value

    SAVED.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "crop_names": crop_names, "recent_now": recent_now,
                 "data_until": last}, SAVED / "yield_model.pkl")
    metrics = {
        "data": source, "rows": len(data), "train_years": f"{int(data['year'].min())}-{last - TEST_YEARS}",
        "test_years": f"{last - TEST_YEARS + 1}-{last}",
        "mae_q_ha": round(float(mae), 3), "baseline_mae_q_ha": round(float(base_mae), 3),
        "mae_pct": round(float(mae / mean_y * 100), 2),
        "baseline_mae_pct": round(float(base_mae / mean_y * 100), 2),
        "baseline": "average of the previous 3 years",
    }
    (SAVED / "metrics_yield.json").write_text(json.dumps(metrics, indent=2))
    print(f"[yield] data={source} | MAE {mae:.2f} q/ha ({metrics['mae_pct']}%) "
          f"vs 3-year-average baseline {base_mae:.2f} q/ha ({metrics['baseline_mae_pct']}%)")


if __name__ == "__main__":
    np.random.seed(0)
    main()
