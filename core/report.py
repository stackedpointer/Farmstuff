"""Print tables in the terminal and write CSV files."""

import csv

from core import need as N
from core.explain import explain
from core.waitlist import waitlist_positions

PRODUCT_ORDER = ("DAP", "SSP", "NPK_12_32_16", "NPK_10_26_26", "urea", "MOP")
SHORT = {"NPK_12_32_16": "NPK12", "NPK_10_26_26": "NPK10"}


def line(width=118):
    print("-" * width)


def products_text(products):
    parts = []
    for name in PRODUCT_ORDER:
        kg = products.get(name, 0)
        if kg >= 1:
            parts.append(f"{SHORT.get(name, name)} {kg:.0f}")
    return ", ".join(parts) if parts else "-"


def get_priority(farmer):
    return farmer.priority


def priority_order(farmers):
    """Farmers from highest to lowest priority (sorted() keeps ties in their order)."""
    return sorted(farmers, key=get_priority, reverse=True)


def priority_ranks(farmers):
    ranks = {}
    for i, f in enumerate(priority_order(farmers)):
        ranks[f.farmer_id] = i + 1
    return ranks


def print_recommendations(farmers):
    print("\nCROP RECOMMENDATIONS (score = fit x (0.6 value + 0.4 fertiliser availability))")
    line()
    print(f"{'ID':<6}{'Name':<18}{'District':<12}{'Soil':<10}{'Top 3 crops (score)':<56}{'Chosen'}")
    line()
    for f in farmers:
        top = ", ".join(f"{crop} ({score:.2f})" for crop, score, _ in f.recommendations)
        soil = "test" if f.soil_source == "soil test" else "ML est."
        chosen = f.crop + (" *" if f.crop_source == "farmer's choice" else "")
        print(f"{f.farmer_id:<6}{f.name[:17]:<18}{f.district:<12}{soil:<10}{top:<56}{chosen}")
        print(f"{'':<6}  why #1: {f.recommendations[0][2]}")
    line()
    print("* = farmer's own choice (kept even if it is not our #1)")


def print_allocations(farmers, allocations, waitlist, state, start_stock, start_budget):
    ranks = priority_ranks(farmers)
    positions = waitlist_positions(waitlist)
    ordered = priority_order(farmers)

    print("\nALLOCATION (in priority order)")
    line()
    print(f"{'#':<4}{'ID':<8}{'Name':<15}{'Class':<10}{'Acres':>6}  {'Crop':<12}"
          f"{'Products (kg)':<46}{'Met':>5}{'Subsidy':>10}")
    line()
    for f in ordered:
        a = allocations[f.farmer_id]
        met = N.fraction_met(f.need, a.delivered)
        print(f"{ranks[f.farmer_id]:<4}{f.farmer_id:<8}{f.name[:14]:<15}{f.land_class:<10}"
              f"{f.acres:>6.1f}  {f.crop:<12}{products_text(a.products):<46}"
              f"{met:>5.0%}{a.subsidy_rs:>10,.0f}")
        print(f"{'':<10}-> {explain(f, a, ranks[f.farmer_id], positions.get(f.farmer_id))}")
    line()

    print("\nSTOCK USED")
    for name in PRODUCT_ORDER:
        if name in start_stock:
            used = start_stock[name] - state.stock.get(name, 0)
            print(f"  {name:<14} used {used:>8,.0f} kg of {start_stock[name]:>8,.0f} kg"
                  f"   (left {state.stock.get(name, 0):,.0f})")
    print(f"  {'subsidy':<14} used Rs {start_budget - state.budget:>10,.0f} of Rs {start_budget:,.0f}")
    print(f"\nWaitlist: {waitlist.size()} farmers. Run `python main.py restock DAP 500` when stock arrives.")


def write_allocations_csv(path, farmers, allocations, waitlist):
    ranks = priority_ranks(farmers)
    positions = waitlist_positions(waitlist)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f_out:
        w = csv.writer(f_out)
        w.writerow(["priority_rank", "farmer_id", "name", "district", "village", "land_class",
                    "acres", "crop", "crop_source", "soil_source"]
                   + [p + "_kg" for p in PRODUCT_ORDER]
                   + ["need_N", "need_P", "need_K", "got_N", "got_P", "got_K", "share_met",
                      "subsidy_rs", "extra_income_rs", "waitlist_position", "explanation"])
        for f in priority_order(farmers):
            a = allocations[f.farmer_id]
            row = [ranks[f.farmer_id], f.farmer_id, f.name, f.district, f.village, f.land_class,
                   f.acres, f.crop, f.crop_source, f.soil_source]
            for p in PRODUCT_ORDER:
                row.append(round(a.products.get(p, 0), 1))
            for n in ("N", "P", "K"):
                row.append(round(f.need[n], 1))
            for n in ("N", "P", "K"):
                row.append(round(a.delivered[n], 1))
            row += [round(N.fraction_met(f.need, a.delivered), 3), round(a.subsidy_rs),
                    round(a.gain_rs), positions.get(f.farmer_id, ""),
                    explain(f, a, ranks[f.farmer_id], positions.get(f.farmer_id))]
            w.writerow(row)


def print_comparison(results):
    names = list(results.keys())
    print("\nCOMPARISON: same farmers, same stock")
    line(128)
    header = f"{'Measure':<44}"
    for n in names:
        header += f"{n[:27]:>28}"
    print(header)
    line(128)
    rows = [
        ("Extra income created (Rs)", "extra_income_rs", "{:,.0f}"),
        ("Farmers fully served", "full", "{:.1f}"),
        ("Farmers partly served", "partial", "{:.1f}"),
        ("Farmers with nothing", "nothing", "{:.1f}"),
        ("Avg need met: small + marginal farmers", "small_need_met", "{:.0%}"),
        ("Avg need met: other farmers", "other_need_met", "{:.0%}"),
        ("Phosphorus going to small + marginal", "p_to_small", "{:.0%}"),
        ("Wasted nutrients (kg above field need)", "waste_kg", "{:,.0f}"),
        ("Subsidy used (Rs)", "subsidy_rs", "{:,.0f}"),
    ]
    for label, key, fmt in rows:
        text = f"{label:<44}"
        for n in names:
            text += f"{fmt.format(results[n][key]):>28}"
        print(text)
    line(128)


def print_farmer_summary(farmers, allocations):
    """One line per farmer (adds up all their crops)."""
    totals = {}
    for f in farmers:
        base = f.farmer_id.split("-")[0]
        if base not in totals:
            totals[base] = {"name": f.name, "class": f.land_class, "crops": [], "kg": 0.0,
                            "subsidy": 0.0, "need": {"N": 0.0, "P": 0.0, "K": 0.0},
                            "got": {"N": 0.0, "P": 0.0, "K": 0.0}}
        t = totals[base]
        a = allocations[f.farmer_id]
        t["crops"].append(f"{f.crop} {f.acres:g} ac")
        t["kg"] += sum(a.products.values())
        t["subsidy"] += a.subsidy_rs
        for n in ("N", "P", "K"):
            t["need"][n] += f.need[n]
            t["got"][n] += a.delivered[n]

    print("\nPER FARMER")
    line()
    print(f"{'ID':<6}{'Name':<18}{'Class':<10}{'Crops':<42}{'Fertiliser':>12}{'Met':>6}{'Subsidy':>11}")
    line()
    for base, t in totals.items():
        met = N.fraction_met(t["need"], t["got"])
        print(f"{base:<6}{t['name'][:17]:<18}{t['class']:<10}{', '.join(t['crops'])[:41]:<42}"
              f"{t['kg']:>9,.0f} kg{met:>6.0%}{t['subsidy']:>11,.0f}")
    line()
