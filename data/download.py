import csv
import pathlib
import tempfile
import urllib.request

RAW = pathlib.Path(__file__).resolve().parent / "raw"

CSV_SOURCES = {
    "crop_recommendation.csv":
        "https://raw.githubusercontent.com/Gladiator07/Harvestify/master/"
        "Data-processed/crop_recommendation.csv",
    "crop_production.csv":
        "https://raw.githubusercontent.com/akberarshad1/"
        "Indian-Agriculture-Analysis-1997-2014-/main/crop_production.csv",
}
RAINFALL_RDA = "https://raw.githubusercontent.com/cran/IndiAPIs/master/data/rainfall_tbl_df.rda"


def download_csvs():
    for name in CSV_SOURCES:
        dest = RAW / name
        if dest.exists():
            print(f"already have {name}")
            continue
        print(f"downloading {name} ...")
        urllib.request.urlretrieve(CSV_SOURCES[name], dest)
        print(f"saved data/raw/{name}")


def download_rainfall():
    dest = RAW / "rainfall_haryana_monsoon.csv"
    if dest.exists():
        print("already have rainfall_haryana_monsoon.csv")
        return
    import pyreadr

    print("downloading rainfall (R format) ...")
    with tempfile.TemporaryDirectory() as tmp:
        rda = pathlib.Path(tmp) / "rainfall.rda"
        urllib.request.urlretrieve(RAINFALL_RDA, rda)
        table = list(pyreadr.read_r(str(rda)).values())[0]

    with open(dest, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["year", "jun_mm", "jul_mm", "aug_mm", "sep_mm", "jun_sep_mm"])
        for _, r in table.iterrows():
            if "HARYANA" not in r["subdivision"]:
                continue
            w.writerow([int(r["YEAR"]), r["JUN"], r["JUL"], r["AUG"], r["SEP"], r["JUN-SEP"]])
    print("saved data/raw/rainfall_haryana_monsoon.csv")


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    download_csvs()
    download_rainfall()


if __name__ == "__main__":
    main()
