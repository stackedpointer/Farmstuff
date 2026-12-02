from core.models import NUTRIENTS
from utils.ranking import top_k

W_VALUE = 0.6
W_AVAIL = 0.4
NAMES = {"N": "nitrogen", "P": "phosphorus", "K": "potash"}


def climate(district_row, season):
    if season == "kharif":
        rain = district_row["kharif_rain_mm"] / 3
    else:
        rain = district_row["rabi_rain_mm"]
    return {
        "temperature": district_row[season + "_temp"],
        "humidity": district_row[season + "_humidity"],
        "rainfall": rain,
    }


def scarcity(stock, products, total_demand):
    result = {}
    for n in NUTRIENTS:
        supply = 0.0
        for name in stock:
            if name in products:
                supply += stock[name] * products[name].pct[n] / 100
        result[n] = min(1.0, supply / total_demand[n]) if total_demand[n] > 0 else 1.0
    return result


def availability(crop, scarce):
    total_dose = 0.0
    weighted = 0.0
    for n in NUTRIENTS:
        total_dose += crop.dose_kg_ha[n]
        weighted += crop.dose_kg_ha[n] * scarce[n]
    return weighted / total_dose if total_dose else 1.0


def recommend(candidates, fit, value, scarce, crops, k=3):
    max_value = max(value.values()) or 1.0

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
