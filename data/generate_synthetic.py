"""Generate SYNTHETIC training data for the soil and yield models.

Why synthetic: Soil Health Card samples and district yield history could not
be downloaded automatically. These files copy the *shape* of the real data
(same columns a real file would have) and use realistic Haryana-like values,
so the models and pipeline can be built and tested now. Replace them with
real data when available. Every file name ends in _SYNTHETIC on purpose.

Outputs (data/raw/):
  soil_samples_SYNTHETIC.csv   lat, lon, district, N, P, K, ph
  yield_history_SYNTHETIC.csv  district, crop, season, year, rainfall_mm,
                               area_ha, production_t, yield_q_ha

Soil values use the same scale as crop_recommendation.csv so both models
speak the same units.

Usage:  python data/generate_synthetic.py
"""

import pathlib

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent
RAW = ROOT / "raw"
SEED = 7


def soil_field(lat, lon):
    """Smooth 'true' soil pattern over Haryana (east = wetter, more N)."""
    east = (lon - 75.0) / 2.0          # 0 in the west (Sirsa) .. ~1 in the east
    north = (lat - 28.7) / 1.3         # 0 in the south .. ~1 in the north
    n = 32 + 30 * east + 6 * north
    p = 38 + 18 * north + 6 * east
    k = 48 - 12 * east + 4 * north
    ph = 8.3 - 0.5 * east
    return n, p, k, ph


def make_soil(rng, districts, per_district=150):
    rows = []
    for d in districts.itertuples():
        lat = rng.normal(d.lat, 0.15, per_district)
        lon = rng.normal(d.lon, 0.15, per_district)
        n, p, k, ph = soil_field(lat, lon)
        rows.append(pd.DataFrame({
            "district": d.district,
            "lat": lat.round(4),
            "lon": lon.round(4),
            "N": np.clip(n + rng.normal(0, 9, per_district), 0, 140).round(0),
            "P": np.clip(p + rng.normal(0, 9, per_district), 5, 145).round(0),
            "K": np.clip(k + rng.normal(0, 7, per_district), 5, 205).round(0),
            "ph": np.clip(ph + rng.normal(0, 0.25, per_district), 5.5, 9.5).round(2),
        }))
    return pd.concat(rows, ignore_index=True)


# how strongly each crop's yield reacts to a wet / dry season
RAIN_SENSITIVITY = {
    "rice": 0.15, "maize": 0.30, "cotton": 0.20, "mungbean": 0.35,
    "blackgram": 0.35, "pigeonpeas": 0.30, "mothbeans": 0.40,
    "chickpea": 0.30, "lentil": 0.30, "kidneybeans": 0.30,
}


def make_yield(rng, districts, crops, years=range(2000, 2024)):
    rows = []
    for d in districts.itertuples():
        for c in crops.itertuples():
            season = c.season
            normal = getattr(d, f"{season}_rain_mm")
            district_factor = rng.normal(1.0, 0.12)
            # wetter (eastern) districts suit rice better, drier ones suit pulses
            wet = (normal - 400) / 400
            if c.crop == "rice":
                district_factor *= 1 + 0.25 * wet
            elif c.crop in ("mothbeans", "mungbean", "pigeonpeas"):
                district_factor *= 1 - 0.15 * wet
            base_area = rng.uniform(500, 40000)
            for y in years:
                rain = normal * rng.lognormal(0, 0.25)
                dev = np.clip(np.log(rain / normal), -0.7, 0.5)
                trend = 1 + 0.015 * (y - 2000)
                rain_effect = 1 + RAIN_SENSITIVITY[c.crop] * dev
                noise = rng.normal(1.0, 0.06)
                yld = c.typical_yield_q_ha * 0.8 * district_factor * trend * rain_effect * noise
                area = base_area * rng.uniform(0.85, 1.15)
                rows.append({
                    "district": d.district, "crop": c.crop, "season": season,
                    "year": y, "rainfall_mm": round(rain, 1),
                    "area_ha": round(area, 0),
                    "production_t": round(area * yld / 10, 1),
                    "yield_q_ha": round(yld, 2),
                })
    return pd.DataFrame(rows)


def main():
    rng = np.random.default_rng(SEED)
    districts = pd.read_csv(ROOT / "tables" / "districts.csv")
    crops = pd.read_csv(ROOT / "tables" / "crops.csv")
    RAW.mkdir(parents=True, exist_ok=True)

    soil = make_soil(rng, districts)
    soil.to_csv(RAW / "soil_samples_SYNTHETIC.csv", index=False)
    print(f"soil samples:  {len(soil)} rows -> data/raw/soil_samples_SYNTHETIC.csv")

    yld = make_yield(rng, districts, crops)
    yld.to_csv(RAW / "yield_history_SYNTHETIC.csv", index=False)
    print(f"yield history: {len(yld)} rows -> data/raw/yield_history_SYNTHETIC.csv")


if __name__ == "__main__":
    main()
