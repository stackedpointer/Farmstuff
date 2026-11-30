"""Get every farmer ready before allocation.

For each farmer:
  1. land class (marginal / small / other) -> subsidy share and priority weight
  2. soil: use the soil test, or estimate it with the ML soil model
  3. ML crop fit + ML yield level for every crop of the season
  4. recommend the top 3 crops (also looking at what's in stock)
  5. chosen crop = farmer's own choice if given, otherwise our top pick
  6. need (kg N, P, K), expected extra income, and priority score
"""

from core import need as N
from core.recommend import climate, recommend, scarcity


def land_class(farmer, rules):
    """rules are sorted by max_acres: (name, max_acres, subsidy_share, weight).
    Uses the whole farm (total_acres), so splitting land between crops
    doesn't change a farmer's class."""
    farm = farmer.total_acres if farmer.total_acres else farmer.acres
    for name, max_acres, subsidy_share, weight in rules:
        if farm <= max_acres:
            return name, subsidy_share, weight
    name, _, subsidy_share, weight = rules[-1]
    return name, subsidy_share, weight


def fill_soil(farmer, predictor):
    if farmer.soil_n is not None and farmer.soil_p is not None \
            and farmer.soil_k is not None and farmer.ph is not None:
        farmer.soil_source = "soil test"
        return
    est = predictor.estimate_soil(farmer.lat, farmer.lon)
    if farmer.soil_n is None:
        farmer.soil_n = est["N"]
    if farmer.soil_p is None:
        farmer.soil_p = est["P"]
    if farmer.soil_k is None:
        farmer.soil_k = est["K"]
    if farmer.ph is None:
        farmer.ph = est["ph"]
    farmer.soil_source = "estimated (ML)"


def crops_by_season(crops):
    result = {}
    for name in crops:
        season = crops[name].season
        if season not in result:
            result[season] = []
        result[season].append(name)
    return result


def prepare(farmers, stock, products, crops, districts, rules, predictor):
    season_crops = crops_by_season(crops)

    # ---- pass 1: land class, soil, ML fit and ML yield for every crop ----
    fits = {}
    values = {}
    levels = {}
    for f in farmers:
        f.land_class, f.subsidy_share, f.priority_weight = land_class(f, rules)
        fill_soil(f, predictor)
        clim = climate(districts[f.district], f.season)
        features = {"N": f.soil_n, "P": f.soil_p, "K": f.soil_k, "ph": f.ph,
                    "temperature": clim["temperature"], "humidity": clim["humidity"],
                    "rainfall": clim["rainfall"]}
        candidates = season_crops[f.season]
        fits[f.farmer_id] = predictor.crop_fit(features, candidates)
        levels[f.farmer_id] = {}
        values[f.farmer_id] = {}
        for c in candidates:
            level = predictor.yield_level(f.district, c)      # assume a normal monsoon
            levels[f.farmer_id][c] = level
            values[f.farmer_id][c] = level * crops[c].price_rs_per_q

    # ---- total demand for each nutrient (using each farmer's likely crop) ----
    demand = {"N": 0.0, "P": 0.0, "K": 0.0}
    for f in farmers:
        likely = likely_crop(f, season_crops[f.season], fits[f.farmer_id], values[f.farmer_id])
        need = N.need_kg(N.required_kg(f, crops[likely]))
        for n in demand:
            demand[n] += need[n]
    scarce = scarcity(stock, products, demand)

    # ---- pass 2: recommend, choose crop, need, priority ----
    for f in farmers:
        candidates = season_crops[f.season]
        f.recommendations = recommend(candidates, fits[f.farmer_id], values[f.farmer_id],
                                      scarce, crops)
        if f.preferred_crop in candidates:
            f.crop = f.preferred_crop
            f.crop_source = "farmer's choice"
        else:
            f.crop = f.recommendations[0][0]
            f.crop_source = "recommended"

        crop = crops[f.crop]
        f.yield_level_q_ha = levels[f.farmer_id][f.crop]
        f.required = N.required_kg(f, crop)
        f.need = N.need_kg(f.required)
        f.full_gain_rs = N.extra_income(f, crop, f.need)
        f.full_cost_rs = N.standard_package_cost(f.need, products)
        # priority = extra income per rupee of fertiliser, times the small-farmer weight
        f.priority = f.priority_weight * f.full_gain_rs / max(f.full_cost_rs, 1.0)

    return scarce


def likely_crop(farmer, candidates, fit, value):
    """The farmer's choice if valid, otherwise the best mix of fit and value."""
    if farmer.preferred_crop in candidates:
        return farmer.preferred_crop
    max_value = max(value.values())
    best, best_score = None, -1.0
    for c in candidates:
        score = 0.6 * fit[c] + 0.4 * value[c] / max_value
        if score > best_score:
            best, best_score = c, score
    return best
