from core.models import NUTRIENTS
from utils.knapsack import min_cost_cover

BAG_KG = 5
P_SCALE = 10


def bags_in_stock(kg):
    return int(kg // BAG_KG)


def add_product(use, delivered, product, kg):
    use[product.name] = use.get(product.name, 0) + kg
    for n in NUTRIENTS:
        delivered[n] += kg * product.pct[n] / 100


def give_bags(use, delivered, product, nutrient, missing, stock):
    per_bag = BAG_KG * product.pct[nutrient] / 100
    wanted = int(missing / per_bag + 0.999)
    left = bags_in_stock(stock.get(product.name, 0) - use.get(product.name, 0))
    bags = min(wanted, left)
    if bags > 0:
        add_product(use, delivered, product, bags * BAG_KG)


def total_cost(use, products):
    cost = 0.0
    for name in use:
        cost += use[name] * products[name].price_rs_per_kg
    return cost


def plan(need, stock, products):
    use = {}
    delivered = {"N": 0.0, "P": 0.0, "K": 0.0}
    urea, mop = products["urea"], products["MOP"]

    if need["P"] > 0.01:
        give_bags(use, delivered, products["DAP"], "P", need["P"], stock)

    missing_p = need["P"] - delivered["P"]
    if missing_p > 0.01:
        n_credit = urea.price_rs_per_kg / (urea.pct["N"] / 100) if need["N"] > 0 else 0.0
        k_credit = mop.price_rs_per_kg / (mop.pct["K"] / 100) if need["K"] > 0 else 0.0
        items = []
        for name in products:
            prod = products[name]
            if name == "DAP" or prod.pct["P"] <= 0:
                continue
            gain = round(BAG_KG * prod.pct["P"] / 100 * P_SCALE)
            bonus = BAG_KG * (prod.pct["N"] * n_credit + prod.pct["K"] * k_credit) / 100
            cost = max(0.01, BAG_KG * prod.price_rs_per_kg - bonus)
            items.append((name, gain, cost, bags_in_stock(stock.get(name, 0))))
        _, _, bags_used = min_cost_cover(items, int(missing_p * P_SCALE + 0.999))
        for name in bags_used:
            add_product(use, delivered, products[name], bags_used[name] * BAG_KG)

    for nutrient, prod in (("N", urea), ("K", mop)):
        missing = need[nutrient] - delivered[nutrient]
        if missing > 0.01:
            give_bags(use, delivered, prod, nutrient, missing, stock)

    return use, delivered, total_cost(use, products)


def scale_down(use, products, factor):
    new_use = {}
    delivered = {"N": 0.0, "P": 0.0, "K": 0.0}
    for name in use:
        bags = int(use[name] * factor // BAG_KG)
        if bags > 0:
            add_product(new_use, delivered, products[name], bags * BAG_KG)
    return new_use, delivered, total_cost(new_use, products)
