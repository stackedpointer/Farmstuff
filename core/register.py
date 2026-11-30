"""Farmer registration in the terminal.

Each farmer:
  1. types in their profile (name, district, village, land, season, soil test)
  2. sees the top 3 crops for their field, with a reason for each
  3. picks one or more of them, and how many acres of each
The choices are saved to output/registered_farmers.csv (same columns as
data/sample/farmers.csv, one row per crop). When every farmer is done, the
government runs `python main.py distribute` to share the stock.
"""

import csv

from core import loader
from core.models import Farmer
from core.need import need_kg, required_kg
from core.pipeline import prepare

COLUMNS = ["farmer_id", "name", "district", "village", "lat", "lon", "acres", "season",
           "soil_n", "soil_p", "soil_k", "ph", "preferred_crop", "total_acres"]


# ---------------------------------------------------------------- asking
def ask_text(prompt):
    while True:
        answer = input(prompt).strip()
        if answer:
            return answer
        print("  Please type something.")


def ask_number(prompt, low, high, default=None):
    while True:
        answer = input(prompt).strip()
        if answer == "" and default is not None:
            return default
        try:
            value = float(answer)
        except ValueError:
            print("  Please type a number.")
            continue
        if low <= value <= high:
            return value
        print(f"  Please type a number between {low:g} and {high:g}.")


def ask_choice(prompt, options):
    """Show a numbered list and return the chosen option."""
    for i, option in enumerate(options):
        print(f"   {i + 1}. {option}")
    while True:
        answer = input(prompt).strip()
        if answer.isdigit() and 1 <= int(answer) <= len(options):
            return options[int(answer) - 1]
        print(f"  Please type a number from 1 to {len(options)}.")


def ask_yes_no(prompt):
    while True:
        answer = input(prompt).strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("  Please type y or n.")


def ask_picks(prompt, count):
    """Read one or more numbers like '1' or '1,3' or '1 2 3'."""
    while True:
        answer = input(prompt).replace(",", " ").split()
        picks = []
        ok = len(answer) > 0
        for part in answer:
            if not part.isdigit() or not 1 <= int(part) <= count:
                ok = False
                break
            if int(part) not in picks:
                picks.append(int(part))
        if ok:
            return picks
        print(f"  Please type one or more numbers from 1 to {count}, e.g. 1 or 1,3")


# ---------------------------------------------------------------- saving
def load_registered(path):
    if not path.exists():
        return []
    return loader.load_farmers(path)


def next_farmer_number(path):
    if not path.exists():
        return 1
    numbers = set()
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            numbers.add(row["farmer_id"].split("-")[0])
    return len(numbers) + 1


def save_rows(path, rows):
    new_file = not path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        if new_file:
            writer.writeheader()
        for row in rows:
            writer.writerow(row)


# ---------------------------------------------------------------- one farmer
def read_profile(number, districts, default_season):
    print(f"\n========== Farmer {number}: profile ==========")
    name = ask_text("Name: ")
    print("District:")
    district = ask_choice("Choose district number: ", sorted(districts))
    village = ask_text("Village: ")
    acres = ask_number("Total land (acres): ", 0.1, 200)
    if default_season:
        print(f"Season: {default_season} (same as the other farmers)")
        season = default_season
    else:
        print("Season:")
        season = ask_choice("Choose season number: ", ["kharif", "rabi"])

    soil = {"N": None, "P": None, "K": None, "ph": None}
    if ask_yes_no("Do you have a Soil Health Card? (y/n): "):
        soil["N"] = ask_number("  Soil N: ", 0, 300)
        soil["P"] = ask_number("  Soil P: ", 0, 300)
        soil["K"] = ask_number("  Soil K: ", 0, 300)
        soil["ph"] = ask_number("  Soil pH: ", 3, 11)

    d = districts[district]
    return Farmer(farmer_id=f"F{number:03d}", name=name, district=district, village=village,
                  lat=d["lat"], lon=d["lon"], acres=acres, season=season,
                  soil_n=soil["N"], soil_p=soil["P"], soil_k=soil["K"], ph=soil["ph"],
                  total_acres=acres)


def fertiliser_text(farmer, crop):
    """Roughly how much DAP / urea / MOP this crop needs on this field."""
    need = need_kg(required_kg(farmer, crop))
    dap = need["P"] / 0.46
    urea = max(0.0, need["N"] - dap * 0.18) / 0.46
    mop = need["K"] / 0.60
    parts = [f"DAP {dap:.0f} kg"]
    if urea >= 1:
        parts.append(f"urea {urea:.0f} kg")
    if mop >= 1:
        parts.append(f"MOP {mop:.0f} kg")
    return ", ".join(parts)


def show_recommendations(farmer, crops):
    soil_note = "from your Soil Health Card" if farmer.soil_source == "soil test" \
        else "estimated from nearby fields (no soil test)"
    print(f"\nYour soil: {soil_note}.")
    print(f"Top crops for {farmer.acres:g} acres in {farmer.district}, {farmer.season}:")
    for i, (crop, score, reason) in enumerate(farmer.recommendations):
        print(f"   {i + 1}. {crop:<12} score {score:.2f}   {reason}")
        print(f"      fertiliser for all your land: {fertiliser_text(farmer, crops[crop])}")


def split_land(total, chosen):
    """Ask how many acres go to each chosen crop."""
    if len(chosen) == 1:
        return [total]
    print(f"\nYou chose {len(chosen)} crops. Split your {total:g} acres between them.")
    plots = []
    left = total
    for i, crop in enumerate(chosen):
        crops_after = len(chosen) - i - 1
        if crops_after == 0:
            print(f"  {crop}: {left:g} acres (the rest)")
            plots.append(left)
            break
        most = round(left - 0.1 * crops_after, 2)
        acres = ask_number(f"  Acres of {crop} (up to {most:g}): ", 0.1, most)
        plots.append(acres)
        left = round(left - acres, 2)
    return plots


def register_one(path, stock, products, crops, districts, rules, predictor):
    existing = load_registered(path)
    season = existing[0].season if existing else None
    number = next_farmer_number(path)
    farmer = read_profile(number, districts, season)

    # recommend using everyone registered so far (for fertiliser availability)
    prepare(existing + [farmer], stock, products, crops, districts, rules, predictor)
    show_recommendations(farmer, crops)

    picks = ask_picks("\nChoose crop number(s), e.g. 1 or 1,3: ", len(farmer.recommendations))
    chosen = [farmer.recommendations[p - 1][0] for p in picks]
    plots = split_land(farmer.acres, chosen)

    rows = []
    for i, (crop, acres) in enumerate(zip(chosen, plots)):
        rows.append({
            "farmer_id": f"{farmer.farmer_id}-{i + 1}", "name": farmer.name,
            "district": farmer.district, "village": farmer.village,
            "lat": farmer.lat, "lon": farmer.lon, "acres": acres, "season": farmer.season,
            "soil_n": _blank(farmer, "soil_n"), "soil_p": _blank(farmer, "soil_p"),
            "soil_k": _blank(farmer, "soil_k"), "ph": _blank(farmer, "ph"),
            "preferred_crop": crop, "total_acres": farmer.acres,
        })
    save_rows(path, rows)

    print(f"\nSaved {farmer.name}: " + ", ".join(f"{c} on {a:g} acres" for c, a in zip(chosen, plots)))
    return rows


def _blank(farmer, field):
    """Keep only real soil-test values; estimates are recalculated later."""
    if farmer.soil_source != "soil test":
        return ""
    return getattr(farmer, field)


def register_loop(path, stock, products, crops, districts, rules, predictor):
    while True:
        register_one(path, stock, products, crops, districts, rules, predictor)
        if not ask_yes_no("\nRegister another farmer? (y/n): "):
            break
    count = next_farmer_number(path) - 1
    print(f"\n{count} farmers registered so far. When everyone is done, the government runs:")
    print("   python main.py distribute")
