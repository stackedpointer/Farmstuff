"""How much fertiliser a farmer needs, and how much extra income it creates.

1. Soil rating -> dose adjustment (standard soil-test practice):
       low soil nutrient  -> 125% of recommended dose
       medium             -> 100%
       high               ->  75%
   Thresholds are the 33rd / 67th percentiles of the soil values in
   crop_recommendation.csv (see notebooks/01_crop_recommendation_eda.ipynb).

2. required = recommended dose x soil adjustment x hectares
   need     = required x (1 - OWN_SHARE)
   OWN_SHARE is the part farmers usually manage on their own (default 20%).

3. Yield response (quadratic-plateau, Liebig's law of the minimum):
       x_n   = (own + applied_n) / required_n      capped at 1
       r_n   = r0 + (1 - r0) * (2x - x^2)
       R     = min over nutrients the crop needs of r_n
   extra income = yield_level x hectares x price x (R_with - R_without)
"""

from core.models import NUTRIENTS

ACRES_PER_HA = 2.471
OWN_SHARE = 0.20

# (low_below, high_above) on the crop_recommendation.csv soil scale
SOIL_THRESHOLDS = {"N": (26, 70), "P": (37, 61), "K": (23, 44)}
SOIL_MULTIPLIER = {"low": 1.25, "medium": 1.00, "high": 0.75}


def soil_rating(nutrient, value):
    low, high = SOIL_THRESHOLDS[nutrient]
    if value < low:
        return "low"
    if value > high:
        return "high"
    return "medium"


def soil_values(farmer):
    return {"N": farmer.soil_n, "P": farmer.soil_p, "K": farmer.soil_k}


def required_kg(farmer, crop):
    """kg of each nutrient this farmer's field needs for this crop."""
    ha = farmer.acres / ACRES_PER_HA
    soil = soil_values(farmer)
    out = {}
    for n in NUTRIENTS:
        mult = SOIL_MULTIPLIER[soil_rating(n, soil[n])]
        out[n] = crop.dose_kg_ha[n] * mult * ha
    return out


def need_kg(required):
    return {n: required[n] * (1 - OWN_SHARE) for n in NUTRIENTS}


def relative_yield(crop, required, applied):
    """Share of the full-dose yield reached with `applied` kg of nutrients."""
    r = 1.0
    for n in NUTRIENTS:
        if required[n] <= 0:
            continue
        x = min(1.0, (OWN_SHARE * required[n] + applied.get(n, 0.0)) / required[n])
        r = min(r, crop.r0 + (1 - crop.r0) * (2 * x - x * x))
    return r


def extra_income(farmer, crop, applied):
    """Extra income (Rs) from `applied` kg of nutrients vs. getting nothing."""
    ha = farmer.acres / ACRES_PER_HA
    base = relative_yield(crop, farmer.required, {})
    with_alloc = relative_yield(crop, farmer.required, applied)
    return farmer.yield_level_q_ha * ha * crop.price_rs_per_q * (with_alloc - base)


def standard_package_cost(need, products):
    """Cost of the usual request: DAP for P, MOP for K, urea for the rest of N."""
    dap, mop, urea = products["DAP"], products["MOP"], products["urea"]
    dap_kg = need["P"] / (dap.pct["P"] / 100)
    mop_kg = need["K"] / (mop.pct["K"] / 100)
    n_left = max(0.0, need["N"] - dap_kg * dap.pct["N"] / 100)
    urea_kg = n_left / (urea.pct["N"] / 100)
    return (dap_kg * dap.price_rs_per_kg + mop_kg * mop.price_rs_per_kg
            + urea_kg * urea.price_rs_per_kg)


def fraction_met(need, delivered):
    """Lowest share of need met across the nutrients the farmer needs."""
    shares = [delivered.get(n, 0.0) / need[n] for n in NUTRIENTS if need[n] > 0.01]
    return min(1.0, min(shares)) if shares else 1.0
