"""Read the CSV files into hash maps (Python dicts) for O(1) lookups."""

import csv
import pathlib

from core.models import Crop, Farmer, Product

ROOT = pathlib.Path(__file__).resolve().parent.parent
TABLES = ROOT / "data" / "tables"


def _rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _num(value):
    value = (value or "").strip()
    return float(value) if value else None


def load_crops():
    crops = {}
    for r in _rows(TABLES / "crops.csv"):
        crops[r["crop"]] = Crop(
            name=r["crop"],
            season=r["season"],
            dose_kg_ha={"N": float(r["n_kg_ha"]), "P": float(r["p_kg_ha"]), "K": float(r["k_kg_ha"])},
            price_rs_per_q=float(r["price_rs_per_q"]),
            typical_yield_q_ha=float(r["typical_yield_q_ha"]),
            r0=float(r["r0"]),
        )
    return crops


def load_products():
    products = {}
    for r in _rows(TABLES / "products.csv"):
        products[r["product"]] = Product(
            name=r["product"],
            pct={"N": float(r["n_pct"]), "P": float(r["p_pct"]), "K": float(r["k_pct"])},
            price_rs_per_kg=float(r["price_rs_per_kg"]),
        )
    return products


def load_districts():
    out = {}
    for r in _rows(TABLES / "districts.csv"):
        row = {}
        for key in r:
            if key == "district":
                row[key] = r[key]
            else:
                row[key] = float(r[key])
        out[r["district"]] = row
    return out


def load_subsidy_rules():
    """Ordered list of (land_class, max_acres, subsidy_share, priority_weight)."""
    rules = []
    for r in _rows(TABLES / "subsidy_rates.csv"):
        rules.append((r["land_class"], float(r["max_acres"]),
                      float(r["subsidy_share"]), float(r["priority_weight"])))
    # the file is already ordered from smallest to largest land size
    return rules


def load_farmers(path):
    farmers = []
    for i, r in enumerate(_rows(path)):
        pref = (r.get("preferred_crop") or "").strip().lower() or None
        farmers.append(Farmer(
            farmer_id=r["farmer_id"].strip(),
            name=r["name"].strip(),
            district=r["district"].strip(),
            village=r["village"].strip(),
            lat=float(r["lat"]),
            lon=float(r["lon"]),
            acres=float(r["acres"]),
            season=r["season"].strip().lower(),
            soil_n=_num(r.get("soil_n")),
            soil_p=_num(r.get("soil_p")),
            soil_k=_num(r.get("soil_k")),
            ph=_num(r.get("ph")),
            preferred_crop=pref,
            arrival=i,  # row order = order of arrival (used by first-come-first-served)
            total_acres=_num(r.get("total_acres")),
        ))
    return farmers


def load_stock(path):
    """Returns (stock_kg: dict product -> kg, subsidy_budget_rs: float)."""
    stock, budget = {}, 0.0
    for r in _rows(path):
        item, amount = r["item"].strip(), float(r["amount"])
        if item == "subsidy_budget_rs":
            budget = amount
        else:
            stock[item] = amount
    return stock, budget
