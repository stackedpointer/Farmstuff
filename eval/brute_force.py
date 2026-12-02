import itertools
import random

from core.allocate import State, remaining_need, serve
from core import need as N
from core.models import Allocation


def heap_order_key(farmer):
    return (-farmer.priority, farmer.arrival)


def run_order(order, stock, budget, products, crops):
    state = State(stock, budget)
    score = 0.0
    for f in order:
        alloc = Allocation(f.farmer_id)
        serve(f, remaining_need(f, alloc), state, products, alloc)
        score += f.priority_weight * N.extra_income(f, crops[f.crop], alloc.delivered)
    return score


def check(farmers, products, crops, n=6, trials=3, stock_share=0.4, seed=1):
    rng = random.Random(seed)
    results = []
    for _ in range(trials):
        group = rng.sample(farmers, n)

        need = {"N": 0.0, "P": 0.0, "K": 0.0}
        for f in group:
            for nutrient in need:
                need[nutrient] += f.need[nutrient] * stock_share
        stock = {"DAP": need["P"] * 0.6 / 0.46, "SSP": need["P"] * 0.4 / 0.16,
                 "urea": need["N"] / 0.46, "MOP": need["K"] / 0.60 + 5}
        budget = 1e9

        heap_order = sorted(group, key=heap_order_key)
        heap_score = run_order(heap_order, stock, budget, products, crops)

        best = 0.0
        for order in itertools.permutations(group):
            best = max(best, run_order(order, stock, budget, products, crops))

        results.append((heap_score, best, heap_score / best if best else 1.0))
    return results
