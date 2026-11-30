"""Knapsack DP: cheapest way to give a farmer at least T units of a nutrient.

The problem
-----------
A farmer needs at least T units of phosphorus. Several products carry
phosphorus (DAP, SSP, NPK mixes). Each bag of a product gives some units
and costs some money, and only a limited number of bags is in stock.
Which bags should we give so the farmer gets >= T units at the lowest cost?

The idea (0/1 knapsack, one bag at a time)
------------------------------------------
best[x] = lowest cost found so far to give AT LEAST x units.

Start: best[0] = 0, everything else = infinity (not possible yet).
For every bag, for x from T down to 1:
    if we use this bag, we only need (x - gain) more units from earlier bags
    best[x] = min(best[x], best[max(0, x - gain)] + cost)

Going from T down to 1 makes sure each bag is used at most once.

If stock can't reach T, we return the largest amount it can reach.

Time:  number_of_bags x T   (see README "What takes time")
"""

INF = float("inf")


def min_cost_cover(items, target):
    """
    items:  list of (name, gain_per_bag, cost_per_bag, bags_in_stock)
            gain_per_bag and target must be whole numbers.
    target: units needed.

    Returns (achieved, cost, bags_used) where bags_used is {name: count}.
    """
    if target <= 0:
        return 0, 0.0, {}

    # 1. make a list with one entry per bag we might use
    #    (never more bags of one product than it would take to cover T alone)
    bags = []
    for name, gain, cost, in_stock in items:
        if gain <= 0 or in_stock <= 0:
            continue
        useful = (target + gain - 1) // gain          # ceil(target / gain)
        for _ in range(min(int(in_stock), useful)):
            bags.append((name, gain, cost))

    # 2. fill the table
    best = [INF] * (target + 1)
    best[0] = 0.0
    used = []                       # used[b][x] = True if bag b improved best[x]
    for name, gain, cost in bags:
        improved = [False] * (target + 1)
        for x in range(target, 0, -1):
            before = x - gain
            if before < 0:
                before = 0
            if best[before] + cost < best[x]:
                best[x] = best[before] + cost
                improved[x] = True
        used.append(improved)

    # 3. the largest amount we can actually reach (target if stock allows)
    achieved = target
    while achieved > 0 and best[achieved] == INF:
        achieved -= 1

    # 4. walk backwards through the bags to see which ones were used
    bags_used = {}
    x = achieved
    for b in range(len(bags) - 1, -1, -1):
        if x <= 0:
            break
        if used[b][x]:
            name, gain, _ = bags[b]
            bags_used[name] = bags_used.get(name, 0) + 1
            x = x - gain
            if x < 0:
                x = 0

    return achieved, best[achieved], bags_used
