INF = float("inf")


def min_cost_cover(items, target):
    if target <= 0:
        return 0, 0.0, {}

    bags = []
    for name, gain, cost, in_stock in items:
        if gain <= 0 or in_stock <= 0:
            continue
        useful = (target + gain - 1) // gain
        for _ in range(min(int(in_stock), useful)):
            bags.append((name, gain, cost))

    best = [INF] * (target + 1)
    best[0] = 0.0
    used = []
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

    achieved = target
    while achieved > 0 and best[achieved] == INF:
        achieved -= 1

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
