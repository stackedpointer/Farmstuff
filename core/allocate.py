from core import need as N
from core.models import NUTRIENTS, Allocation
from core.substitute import plan, scale_down
from utils.ranking import MaxHeap

SUBSTITUTES = ("SSP", "NPK_12_32_16", "NPK_10_26_26")
BASIC_PRODUCTS = ("urea", "DAP", "MOP")
FULL = 0.98


class State:

    def __init__(self, stock, budget):
        self.stock = dict(stock)
        self.budget = budget


def add_note(alloc, reason):
    if reason not in alloc.limited_by:
        alloc.limited_by.append(reason)


def serve(farmer, target, state, products, alloc):
    if max(target.values()) <= 0.01:
        return

    use, delivered, cost = plan(target, state.stock, products)

    subsidy = farmer.subsidy_share * cost
    if subsidy > state.budget + 1e-6:
        use, delivered, cost = scale_down(use, products, state.budget / subsidy)
        subsidy = farmer.subsidy_share * cost
        add_note(alloc, "subsidy budget")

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
        products = {name: products[name] for name in BASIC_PRODUCTS}

    state = State(stock, budget)
    allocations = {f.farmer_id: Allocation(f.farmer_id) for f in farmers}
    rounds = [min_share, 1.0] if 0 < min_share < 1 else [1.0]

    for share in rounds:
        heap = MaxHeap()
        for f in farmers:
            heap.push(f.priority, f.arrival, f)
        while not heap.is_empty():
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
