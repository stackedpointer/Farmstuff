from core.models import NUTRIENTS

ACRES_PER_HA = 2.471
OWN_SHARE = 0.20

SOIL_THRESHOLDS = {"N": (26, 70), "P": (37, 61), "K": (23, 44)}
SOIL_MULTIPLIER = {"low": 1.25, "medium": 1.00, "high": 0.75}


def soil_rating(nutrient, value):
    low, high = SOIL_THRESHOLDS[nutrient]
    if value < low:
        return "low"
    if value > high:
        return "high"
    return "medium"


def required_kg(farmer, crop):
    ha = farmer.acres / ACRES_PER_HA
    soil = {"N": farmer.soil_n, "P": farmer.soil_p, "K": farmer.soil_k}
    out = {}
    for n in NUTRIENTS:
        mult = SOIL_MULTIPLIER[soil_rating(n, soil[n])]
        out[n] = crop.dose_kg_ha[n] * mult * ha
    return out


def need_kg(required):
    return {n: required[n] * (1 - OWN_SHARE) for n in NUTRIENTS}


def relative_yield(crop, required, applied):
    r = 1.0
    for n in NUTRIENTS:
        if required[n] <= 0:
            continue
        x = min(1.0, (OWN_SHARE * required[n] + applied.get(n, 0.0)) / required[n])
        r = min(r, crop.r0 + (1 - crop.r0) * (2 * x - x * x))
    return r


def extra_income(farmer, crop, applied):
    ha = farmer.acres / ACRES_PER_HA
    base = relative_yield(crop, farmer.required, {})
    with_alloc = relative_yield(crop, farmer.required, applied)
    return farmer.yield_level_q_ha * ha * crop.price_rs_per_q * (with_alloc - base)


def standard_package_cost(need, products):
    dap, mop, urea = products["DAP"], products["MOP"], products["urea"]
    dap_kg = need["P"] / (dap.pct["P"] / 100)
    mop_kg = need["K"] / (mop.pct["K"] / 100)
    n_left = max(0.0, need["N"] - dap_kg * dap.pct["N"] / 100)
    urea_kg = n_left / (urea.pct["N"] / 100)
    return (dap_kg * dap.price_rs_per_kg + mop_kg * mop.price_rs_per_kg
            + urea_kg * urea.price_rs_per_kg)


def fraction_met(need, delivered):
    shares = [delivered.get(n, 0.0) / need[n] for n in NUTRIENTS if need[n] > 0.01]
    return min(1.0, min(shares)) if shares else 1.0
