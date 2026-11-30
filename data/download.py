"""Download the public datasets the project uses.

Real data:
  * crop_recommendation.csv  - soil N, P, K, pH + temperature, humidity,
    rainfall -> crop label (2,200 rows, 22 crops). Public Kaggle dataset,
    mirrored on GitHub.

Optional real data (place by hand in data/raw/ if you can get it):
  * crop_production.csv - India district crop area & production 1997-2015
    (Kaggle: "crop-production-in-india", from data.gov.in). If present,
    ml/train_yield_model.py uses it instead of the synthetic yield history.

Usage:  python data/download.py
"""

import pathlib
import urllib.request

RAW = pathlib.Path(__file__).resolve().parent / "raw"

SOURCES = {
    "crop_recommendation.csv": (
        "https://raw.githubusercontent.com/Gladiator07/Harvestify/"
        "master/Data-processed/crop_recommendation.csv"
    ),
}


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        dest = RAW / name
        if dest.exists():
            print(f"already have {dest}")
            continue
        print(f"downloading {name} ...")
        urllib.request.urlretrieve(url, dest)
        print(f"saved {dest}")


if __name__ == "__main__":
    main()
