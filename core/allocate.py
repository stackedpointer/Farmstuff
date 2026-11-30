"""Fair allocation of fertiliser and subsidy using a max-heap.

1. Put every farmer in a max-heap, keyed on priority
   (extra income per rupee of fertiliser x small-farmer weight).
2. Pop the top farmer. Turn their need into products with the substitute
   finder (knapsack DP). Charge the subsidy. Take the stock.
3. Repeat until the heap is empty.
4. Optional fairness floor (--min-share 0.5): round 1 gives everyone up to
   50% of their need, round 2 tops up in priority order.
5. Anyone who got less than their need goes on the waitlist (another max-heap).

This is a greedy method: always serve the highest priority next.
eval/brute_force.py checks how close it gets to the best possible order.
"""

from core import need as N
from core.models import NUTRIENTS, Allocation
from core.substitute import plan, scale_down
from dsa.heap import MaxHeap

SUBSTITUTES = ("SSP", "NPK_12_32_16", "NPK_10_26_26")
BASIC_PRODUCTS = ("urea", "DAP", "MOP")
FULL = 0.98          # 98% of need counts as "fully served" (bags are 5 kg)


class State:
    """What is left: stock (kg per product) and subsidy budget (Rs)."""

    def __init__(self, stock, budget):
        self.stock = dict(stock)
        self.budget = budget


def add_note(alloc, reason):
    if reason not in alloc.limited_by:
        alloc.limited_by.append(reason)


def serve(farmer, target, state, products, alloc):
    """Give `farmer` up to `target` kg of each nutrient from what's left."""
    if target["N"] <= 0.01 and target["P"] <= 0.01 and target["K"] <= 0.01:
        return

    use, delivered, cost = plan(target, state.stock, products)

    # can the subsidy budget pay for it? if not, shrink the plan
    subsidy = farmer.subsidy_share * cost
    if subsidy > state.budget + 1e-6:
        factor = 0.0
        if subsidy > 0:
            factor = state.budget / subsidy
        use, delivered, cost = scale_down(use, products, factor)
        subsidy = farmer.subsidy_share * cost
        add_note(alloc, "subsidy budget")

    # take it out of stock and record it
    for name in use:
        state.stock[name] -= use[name]
        alloc.products[name] = alloc.products.get(name, 0) + use[name]
        if name in SUBSTITUTES:
            alloc.used_substitute = True
    for n in NUTRIENTS:
        alloc.delivered[n] += delivered[n]
    alloc.cost_rs += cost
    alloc.subsidy_rs += subsidy
    state.budget -= subsidy

    # if the target wasn't met, note what ran out
    if N.fraction_met(target, delivered) < FULL:
        if target["P"] - delivered["P"] > 0.5:
            add_note(alloc, "phosphorus stock (DAP and substitutes)")
        if target["N"] - delivered["N"] > 0.5 and state.stock.get("urea", 0) < 5:
            add_note(alloc, "urea stock")
        if target["K"] - delivered["K"] > 0.5 and state.stock.get("MOP", 0) < 5:
            add_note(alloc, "MOP stock")


def remaining_need(farmer, alloc, share=1.0):
    result = {}
    for n in NUTRIENTS:
        result[n] = max(0.0, farmer.need[n] * share - alloc.delivered[n])
    return result


def allocate(farmers, stock, budget, products, crops, min_share=0.0, substitutes=True):
    if not substitutes:
        # used in the comparison: same heap, but only urea / DAP / MOP allowed
        only_basic = {}
        for name in BASIC_PRODUCTS:
            only_basic[name] = products[name]
        products = only_basic

    state = State(stock, budget)
    allocations = {}
    for f in farmers:
        allocations[f.farmer_id] = Allocation(f.farmer_id)

    if 0 < min_share < 1:
        rounds = [min_share, 1.0]
    else:
        rounds = [1.0]

    for share in rounds:
        heap = MaxHeap()
        for f in farmers:
            heap.push(f.priority, f.arrival, f)
        while heap:
            _, _, f = heap.pop()
            alloc = allocations[f.farmer_id]
            serve(f, remaining_need(f, alloc, share), state, products, alloc)

    compute_gains(farmers, allocations, crops)
    return allocations, state, build_waitlist(farmers, allocations)


def compute_gains(farmers, allocations, crops):
    for f in farmers:
        alloc = allocations[f.farmer_id]
        alloc.gain_rs = N.extra_income(f, crops[f.crop], alloc.delivered)


def build_waitlist(farmers, allocations):
    waitlist = MaxHeap()
    for f in farmers:
        if N.fraction_met(f.need, allocations[f.farmer_id].delivered) < FULL:
            waitlist.push(f.priority, f.arrival, f)
    return waitlist
