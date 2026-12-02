import json
import pathlib

import joblib
import pandas as pd
from sklearn.metrics import mean_absolute_error
from xgboost import XGBRegressor

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
SAVED = ROOT / "ml" / "saved"
TEST_YEARS = 5

REAL_CROP_NAMES = {
    "Rice": "rice", "Maize": "maize", "Cotton(lint)": "cotton",
    "Moong(Green Gram)": "mungbean", "Urad": "blackgram", "Arhar/Tur": "pigeonpeas",
    "Moth": "mothbeans", "Gram": "chickpea", "Masoor": "lentil",
}

TONNES_TO_PRICE_UNIT = {"rice": 10 * 1.5, "cotton": 1.7 / 0.34}
MIN_AREA_HA = 100


def load_rain_ratio():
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
            continue
        if pd.isna(r["Production"]) or r["Area"] < MIN_AREA_HA or r["Production"] <= 0:
            continue
        factor = TONNES_TO_PRICE_UNIT.get(crop, 10)
        rows.append({"district": str(r["District_Name"]).strip().title(), "crop": crop,
                     "year": int(r["Crop_Year"]), "area_ha": r["Area"],
                     "production_q": r["Production"] * factor})
    df = pd.DataFrame(rows)

    df = df.groupby(["district", "crop", "year"], as_index=False)[["area_ha", "production_q"]].sum()
    df["yield_q_ha"] = df["production_q"] / df["area_ha"]

    median = df.groupby("crop")["yield_q_ha"].transform("median")
    df = df[df["yield_q_ha"] <= 2.5 * median].reset_index(drop=True)
    df["rain_ratio"] = df["year"].map(rain_ratio)
    return df


def load_history():
    for name in ("crop_production.csv", "rainfall_haryana_monsoon.csv"):
        if not (RAW / name).exists():
            raise SystemExit(f"Missing data/raw/{name}. Run `python data/download.py` first.")
    return load_real(), "real (crop_production.csv + IMD rainfall, Haryana)"


def build_history_table(df):
    table = {}
    for _, r in df.iterrows():
        table.setdefault((r["district"], r["crop"]), {})[int(r["year"])] = r["yield_q_ha"]
    return table


def recent_average(history, district, crop, year):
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
    return pd.DataFrame({"crop": pd.Categorical(df["crop"], categories=crop_names),
                         "recent": df["recent"].astype(float),
                         "rain_ratio": df["rain_ratio"].astype(float)})


def new_model():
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

    model = new_model()
    model.fit(model_input(data, crop_names), data["yield_q_ha"] / data["recent"])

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
    main()
