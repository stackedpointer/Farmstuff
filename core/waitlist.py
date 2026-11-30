"""Save the season, and serve the waitlist when new stock arrives.

output/state.json keeps the remaining stock, the remaining budget, every
farmer and their allocation, so `restock` can continue where `allocate` stopped.
"""

import json
from dataclasses import asdict

from core import need as N
from core.allocate import State, build_waitlist, compute_gains, remaining_need, serve
from core.models import Allocation, Farmer
from dsa.heap import MaxHeap


def save(path, farmers, allocations, state):
    farmer_list = []
    for f in farmers:
        farmer_list.append(asdict(f))
    alloc_dict = {}
    for fid in allocations:
        alloc_dict[fid] = asdict(allocations[fid])
    data = {"stock": state.stock, "budget": state.budget,
            "farmers": farmer_list, "allocations": alloc_dict}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1))


def load(path):
    data = json.loads(path.read_text())
    farmers = []
    for d in data["farmers"]:
        farmers.append(Farmer(**d))
    allocations = {}
    for fid in data["allocations"]:
        allocations[fid] = Allocation(**data["allocations"][fid])
    return farmers, allocations, State(data["stock"], data["budget"])


def restock(farmers, allocations, state, products, crops, added_stock, added_budget=0.0):
    """Add new stock, then serve waitlisted farmers in priority order."""
    for name in added_stock:
        state.stock[name] = state.stock.get(name, 0) + added_stock[name]
    state.budget += added_budget

    waitlist = build_waitlist(farmers, allocations)
    served = []
    while waitlist:
        _, _, f = waitlist.pop()
        alloc = allocations[f.farmer_id]
        before = N.fraction_met(f.need, alloc.delivered)
        alloc.limited_by = []
        serve(f, remaining_need(f, alloc), state, products, alloc)
        if N.fraction_met(f.need, alloc.delivered) > before + 1e-6:
            alloc.served_from_waitlist = True
            served.append(f.farmer_id)

    compute_gains(farmers, allocations, crops)
    return served, build_waitlist(farmers, allocations)


def waitlist_positions(waitlist):
    """farmer_id -> position (1 = next to be served). Pops a copy of the heap."""
    copy = MaxHeap(waitlist.items())
    positions = {}
    position = 1
    while copy:
        _, _, f = copy.pop()
        positions[f.farmer_id] = position
        position += 1
    return positions
