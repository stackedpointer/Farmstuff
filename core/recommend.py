"""Crop recommendation that also looks at what fertiliser is in stock.

score = fit x (0.6 x value + 0.4 x availability)

  fit           how well the crop suits soil + climate (ML crop model), 0..1
  value         expected yield (ML yield model) x price, scaled 0..1
  availability  how well current stock covers the crop's nutrients, 0..1

Fit multiplies everything: a crop that doesn't suit the field scores low
no matter how good its price is.

Availability: for each nutrient, scarcity = stock supply / total demand
(at most 1). A crop that needs a lot of a scarce nutrient scores lower.
The top 3 crops are taken out of a max-heap.
"""

from core.models import NUTRIENTS
from dsa.heap import top_k

W_VALUE = 0.6
W_AVAIL = 0.4
NAMES = {"N": "nitrogen", "P": "phosphorus", "K": "potash"}


def climate(district_row, season):
    """Climate values on the same scale as the crop dataset.

    The dataset's 'rainfall' is roughly a monthly number, so kharif rain is
    divided by 3 (the main monsoon months). Rabi crops grow mostly on
    irrigation and stored moisture, so rabi rain is used as it is.
    """
    if season == "kharif":
        rain = district_row["kharif_rain_mm"] / 3
    else:
        rain = district_row["rabi_rain_mm"]
    return {
        "temperature": district_row[season + "_temp"],
        "humidity": district_row[season + "_humidity"],
        "rainfall": rain,
        "season_rain_mm": district_row[season + "_rain_mm"],
    }


def scarcity(stock, products, total_demand):
    """For each nutrient: supply / demand, capped at 1 (1 = enough for everyone)."""
    result = {}
    for n in NUTRIENTS:
        supply = 0.0
        for name in stock:
            if name in products:
                supply += stock[name] * products[name].pct[n] / 100
        if total_demand[n] <= 0:
            result[n] = 1.0
        else:
            result[n] = min(1.0, supply / total_demand[n])
    return result


def availability(crop, scarce):
    """Dose-weighted average of scarcity over the crop's nutrients."""
    total_dose = 0.0
    weighted = 0.0
    for n in NUTRIENTS:
        total_dose += crop.dose_kg_ha[n]
        weighted += crop.dose_kg_ha[n] * scarce[n]
    if total_dose == 0:
        return 1.0
    return weighted / total_dose


def recommend(candidates, fit, value, scarce, crops, k=3):
    """Returns [(crop, score, reason)], best first."""
    max_value = max(value.values())
    if max_value <= 0:
        max_value = 1.0

    scored = []
    for c in candidates:
        f = fit[c]
        v = value[c] / max_value
        a = availability(crops[c], scarce)
        score = f * (W_VALUE * v + W_AVAIL * a)
        scored.append((score, (c, f, v, a)))

    result = []
    for score, (c, f, v, a) in top_k(scored, k):
        result.append((c, round(score, 3), make_reason(f, v, a, crops[c], scarce)))
    return result


def make_reason(fit, value, avail, crop, scarce):
    parts = []
    if fit >= 0.3:
        parts.append("good soil/climate fit")
    elif fit >= 0.1:
        parts.append("fair soil/climate fit")
    else:
        parts.append("weak soil/climate fit")

    if value >= 0.8:
        parts.append("high expected value")

    short = []
    for n in NUTRIENTS:
        if scarce[n] < 0.8 and crop.dose_kg_ha[n] > 0:
            short.append(NAMES[n])
    if avail >= 0.9:
        parts.append("its fertiliser is in good supply")
    elif short:
        parts.append("needs " + "/".join(short) + ", which is short")
    return "; ".join(parts)
