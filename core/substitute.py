"""Turn a farmer's nutrient need into actual products from stock.

Step 1 - phosphorus from DAP (what farmers normally ask for).
Step 2 - if DAP runs out, cover the rest of the phosphorus with substitutes
         (SSP, NPK mixes). The knapsack DP picks the cheapest mix of bags.
         "Cheapest" gives credit for bonus nitrogen/potash a product brings
         (NPK also carries potash, so less MOP is needed later).
Step 3 - top up nitrogen with urea and potash with MOP.

Products are given in 5 kg bags.
"""

from core.models import NUTRIENTS
from dsa.knapsack import min_cost_cover

BAG_KG = 5
P_SCALE = 10      # the DP counts phosphorus in 0.1 kg steps, so all gains are whole numbers


def bags_in_stock(kg):
    return int(kg // BAG_KG)


def add_product(use, delivered, product, kg):
    """Record `kg` of `product` in the plan and the nutrients it delivers."""
    use[product.name] = use.get(product.name, 0) + kg
    for n in NUTRIENTS:
        delivered[n] += kg * product.pct[n] / 100


def total_cost(use, products):
    cost = 0.0
    for name in use:
        cost += use[name] * products[name].price_rs_per_kg
    return cost


def plan(need, stock, products):
    """
    need:  {"N": kg, "P": kg, "K": kg}
    stock: {product: kg available}  (not changed here)
    Returns (use, delivered, cost) where use = {product: kg}.
    """
    use = {}
    delivered = {"N": 0.0, "P": 0.0, "K": 0.0}
    urea = products["urea"]
    mop = products["MOP"]

    # price of 1 kg of N from urea, and 1 kg of K from MOP (used as "credit")
    n_credit = 0.0
    if need["N"] > 0:
        n_credit = urea.price_rs_per_kg / (urea.pct["N"] / 100)
    k_credit = 0.0
    if need["K"] > 0:
        k_credit = mop.price_rs_per_kg / (mop.pct["K"] / 100)

    # ---- Step 1: phosphorus from DAP first ----
    dap = products["DAP"]
    if need["P"] > 0.01:
        per_bag = BAG_KG * dap.pct["P"] / 100
        bags_wanted = int(need["P"] / per_bag + 0.999)       # round up
        bags = min(bags_wanted, bags_in_stock(stock.get("DAP", 0)))
        if bags > 0:
            add_product(use, delivered, dap, bags * BAG_KG)

    # ---- Step 2: DAP ran out -> substitutes, chosen by the knapsack DP ----
    missing_p = need["P"] - delivered["P"]
    if missing_p > 0.01:
        items = []
        for name in products:
            prod = products[name]
            if name == "DAP" or prod.pct["P"] <= 0:
                continue
            gain = round(BAG_KG * prod.pct["P"] / 100 * P_SCALE)
            bonus = BAG_KG * prod.pct["N"] / 100 * n_credit + BAG_KG * prod.pct["K"] / 100 * k_credit
            cost = BAG_KG * prod.price_rs_per_kg - bonus
            if cost < 0.01:
                cost = 0.01
            items.append((name, gain, cost, bags_in_stock(stock.get(name, 0))))

        target = int(missing_p * P_SCALE + 0.999)      # round up
        _, _, bags_used = min_cost_cover(items, target)
        for name in bags_used:
            add_product(use, delivered, products[name], bags_used[name] * BAG_KG)

    # ---- Step 3: top up nitrogen (urea) and potash (MOP) ----
    for nutrient, prod in (("N", urea), ("K", mop)):
        missing = need[nutrient] - delivered[nutrient]
        if missing <= 0.01:
            continue
        per_bag = BAG_KG * prod.pct[nutrient] / 100
        bags_wanted = int(missing / per_bag + 0.999)          # round up
        bags_left = bags_in_stock(stock.get(prod.name, 0) - use.get(prod.name, 0))
        bags = min(bags_wanted, bags_left)
        if bags > 0:
            add_product(use, delivered, prod, bags * BAG_KG)

    return use, delivered, total_cost(use, products)


def scale_down(use, products, factor):
    """Shrink a plan, e.g. when the subsidy budget can only pay for part of it."""
    new_use = {}
    delivered = {"N": 0.0, "P": 0.0, "K": 0.0}
    for name in use:
        bags = int(use[name] * factor // BAG_KG)
        if bags > 0:
            add_product(new_use, delivered, products[name], bags * BAG_KG)
    return new_use, delivered, total_cost(new_use, products)
