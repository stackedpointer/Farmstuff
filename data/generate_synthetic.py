"""Generate SYNTHETIC soil samples for the soil model.

Why synthetic: Soil Health Card samples could not be downloaded
automatically. This file copies the *shape* of the real data (same columns)
with realistic Haryana-like values, so the soil model and pipeline can be
built and tested now. Replace it with real data when available. The file
name ends in _SYNTHETIC on purpose.

Output: data/raw/soil_samples_SYNTHETIC.csv  (lat, lon, district, N, P, K, ph)

Soil values use the same scale as crop_recommendation.csv so both models
use the same units.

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


def main():
    rng = np.random.default_rng(SEED)
    districts = pd.read_csv(ROOT / "tables" / "districts.csv")
    RAW.mkdir(parents=True, exist_ok=True)

    soil = make_soil(rng, districts)
    soil.to_csv(RAW / "soil_samples_SYNTHETIC.csv", index=False)
    print(f"soil samples:  {len(soil)} rows -> data/raw/soil_samples_SYNTHETIC.csv")


if __name__ == "__main__":
    main()
