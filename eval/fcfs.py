"""First-come-first-served (FCFS): how inputs are often handed out today.

Farmers are served in the order they arrived, using a FIFO queue.
Each asks for the standard package for their crop at the full recommended
dose (no soil test, no substitutes): DAP for phosphorus, MOP for potash,
urea for the rest of nitrogen. They get whatever is left.
"""

from core import need as N
from core.models import NUTRIENTS, Allocation
from dsa.queue import Queue


def standard_request(farmer, crop, products):
    """kg of DAP / MOP / urea a farmer asks for without a soil test."""
    ha = farmer.acres / N.ACRES_PER_HA
    want = {}
    for n in NUTRIENTS:
        want[n] = crop.dose_kg_ha[n] * ha * (1 - N.OWN_SHARE)
    dap = products["DAP"]
    mop = products["MOP"]
    urea = products["urea"]
    dap_kg = want["P"] / (dap.pct["P"] / 100)
    mop_kg = want["K"] / (mop.pct["K"] / 100)
    n_from_dap = dap_kg * dap.pct["N"] / 100
    urea_kg = max(0.0, want["N"] - n_from_dap) / (urea.pct["N"] / 100)
    return {"DAP": dap_kg, "MOP": mop_kg, "urea": urea_kg}


def fcfs(farmers, stock, budget, products, crops, order=None):
    """order: list of farmers in arrival order (default: row order of the CSV)."""
    stock = dict(stock)
    if order is None:
        order = farmers          # rows are already in arrival order
    queue = Queue(order)

    allocations = {}
    for f in farmers:
        allocations[f.farmer_id] = Allocation(f.farmer_id)

    while queue:
        f = queue.dequeue()
        alloc = allocations[f.farmer_id]
        request = standard_request(f, crops[f.crop], products)

        # take what is asked for, or whatever is left
        take = {}
        cost = 0.0
        for name in request:
            take[name] = min(request[name], stock.get(name, 0))
            cost += take[name] * products[name].price_rs_per_kg

        # subsidy budget may only cover part of it
        subsidy = f.subsidy_share * cost
        if subsidy > budget:
            factor = 0.0
            if subsidy > 0:
                factor = budget / subsidy
            for name in take:
                take[name] = take[name] * factor
            cost = cost * factor
            subsidy = budget

        for name in take:
            if take[name] <= 0:
                continue
            stock[name] -= take[name]
            alloc.products[name] = take[name]
            for n in NUTRIENTS:
                alloc.delivered[n] += take[name] * products[name].pct[n] / 100
        alloc.cost_rs = cost
        alloc.subsidy_rs = subsidy
        budget -= subsidy
        alloc.gain_rs = N.extra_income(f, crops[f.crop], alloc.delivered)

    return allocations
