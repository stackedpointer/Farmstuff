"""Make realistic SAMPLE farmers and stock for one kharif season in Haryana.

The farmers are made up (real farmer records are not public), but acres,
crops, soil ranges and doses follow real patterns:
  * ~45% marginal (< 2.47 acres), ~30% small, ~25% others
  * wetter eastern districts prefer rice, drier western ones cotton / pulses
  * ~40% have a soil test; the rest get an ML soil estimate
  * ~60% state a preferred crop; the rest ask for a recommendation
Stock is set so phosphorus (DAP) is clearly short, which is the common case.

Usage:  python data/sample/generate.py
"""

import csv
import pathlib
import random

HERE = pathlib.Path(__file__).resolve().parent
TABLES = HERE.parent / "tables"
SEED = 11
N_FARMERS = 60

FIRST = ["Ramesh", "Suresh", "Harpal", "Sunita", "Rajbir", "Kamla", "Mahender", "Anita",
         "Jagdish", "Savita", "Balwan", "Neelam", "Satbir", "Poonam", "Dharambir", "Kavita",
         "Rakesh", "Manju", "Naresh", "Santosh", "Vinod", "Usha", "Krishan", "Geeta"]
LAST = ["Singh", "Kumar", "Devi", "Malik", "Sangwan", "Dahiya", "Hooda", "Rana", "Saini",
        "Yadav", "Kadian", "Punia", "Sheoran", "Nain", "Lather"]
VILLAGE_SUFFIX = ["pur", "garh", "khera", "wala", "kalan", "majra"]

WET_CROPS = ["rice", "rice", "rice", "maize", "mungbean"]
DRY_CROPS = ["cotton", "cotton", "pigeonpeas", "mungbean", "mothbeans", "blackgram"]


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main():
    rng = random.Random(SEED)
    districts = read_csv(TABLES / "districts.csv")
    crops = {}
    for r in read_csv(TABLES / "crops.csv"):
        crops[r["crop"]] = r

    farmers = []
    need = {"N": 0.0, "P": 0.0, "K": 0.0}
    for i in range(N_FARMERS):
        d = rng.choice(districts)
        roll = rng.random()
        if roll < 0.45:
            acres = round(rng.uniform(0.5, 2.4), 1)
        elif roll < 0.75:
            acres = round(rng.uniform(2.5, 4.9), 1)
        else:
            acres = round(rng.uniform(5.0, 12.0), 1)

        wet = float(d["kharif_rain_mm"]) >= 450
        likely = rng.choice(WET_CROPS if wet else DRY_CROPS)
        preferred = likely if rng.random() < 0.6 else ""

        row = {
            "farmer_id": f"F{i + 1:03d}",
            "name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
            "district": d["district"],
            "village": d["district"][:3] + rng.choice(VILLAGE_SUFFIX),
            "lat": round(float(d["lat"]) + rng.gauss(0, 0.1), 4),
            "lon": round(float(d["lon"]) + rng.gauss(0, 0.1), 4),
            "acres": acres,
            "season": "kharif",
            "soil_n": "", "soil_p": "", "soil_k": "", "ph": "",
            "preferred_crop": preferred,
        }
        if rng.random() < 0.4:      # has a soil test
            row["soil_n"] = round(rng.uniform(15, 80))
            row["soil_p"] = round(rng.uniform(25, 75))
            row["soil_k"] = round(rng.uniform(25, 60))
            row["ph"] = round(rng.uniform(7.2, 8.6), 2)
        farmers.append(row)

        ha = acres / 2.471
        c = crops[likely]
        need["N"] += float(c["n_kg_ha"]) * ha * 0.8
        need["P"] += float(c["p_kg_ha"]) * ha * 0.8
        need["K"] += float(c["k_kg_ha"]) * ha * 0.8

    with open(HERE / "farmers.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(farmers[0].keys()))
        w.writeheader()
        w.writerows(farmers)

    # Stock: phosphorus short. DAP covers ~40% of P need, substitutes ~25% more.
    def bags(kg):
        return int(kg // 50) * 50
    stock = [
        ("DAP", bags(need["P"] * 0.40 / 0.46)),
        ("SSP", bags(need["P"] * 0.12 / 0.16)),
        ("NPK_12_32_16", bags(need["P"] * 0.08 / 0.32)),
        ("NPK_10_26_26", bags(need["P"] * 0.05 / 0.26)),
        ("urea", bags(need["N"] * 0.85 / 0.46)),
        ("MOP", bags(need["K"] * 0.70 / 0.60)),
        ("subsidy_budget_rs", 120000),
    ]
    with open(HERE / "stock.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["item", "amount"])
        w.writerows(stock)

    print(f"wrote {len(farmers)} farmers -> data/sample/farmers.csv")
    print("wrote stock -> data/sample/stock.csv")
    for item, amount in stock:
        print(f"  {item:<18} {amount:>10,}")


if __name__ == "__main__":
    main()
