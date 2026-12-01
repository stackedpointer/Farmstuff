"""How good is the greedy heap order? Check against every possible order.

For a small group of farmers (default 6), try EVERY order of serving them
(6! = 720 orders), run the same serving step for each, and keep the best
total. Then compare with the order the max-heap picked.

Score = sum of (priority weight x extra income), the same thing the
heap tries to maximise.

This is slow on purpose: n farmers -> n! orders.
  6 farmers ->     720 orders
  8 farmers ->  40,320 orders
 10 farmers -> 3,628,800 orders (too slow)
"""

import itertools
import random

from core.allocate import State, remaining_need, serve
from core import need as N
from core.models import Allocation


def heap_order_key(farmer):
    """The heap serves the highest priority first; ties go to whoever came first."""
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
    """Returns a list of (heap_score, best_score, ratio), one per trial."""
    rng = random.Random(seed)
    results = []
    for _ in range(trials):
        group = rng.sample(farmers, n)

        # give the group only 40% of what they need, so there is real scarcity
        need = {"N": 0.0, "P": 0.0, "K": 0.0}
        for f in group:
            for nutrient in need:
                need[nutrient] += f.need[nutrient] * stock_share
        stock = {"DAP": need["P"] * 0.6 / 0.46, "SSP": need["P"] * 0.4 / 0.16,
                 "urea": need["N"] / 0.46, "MOP": need["K"] / 0.60 + 5}
        budget = 1e9                       # no budget limit: we only test the order

        # the order the heap would choose = highest priority first
        heap_order = sorted(group, key=heap_order_key)
        heap_score = run_order(heap_order, stock, budget, products, crops)

        best = 0.0
        for order in itertools.permutations(group):
            best = max(best, run_order(order, stock, budget, products, crops))

        results.append((heap_score, best, heap_score / best if best else 1.0))
    return results
