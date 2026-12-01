"""Save the season, and serve the waitlist when new stock arrives.

output/state.json keeps the remaining stock, the remaining budget, every
farmer and their allocation, so `restock` can continue where `allocate` stopped.
"""

import json

from core import need as N
from core.allocate import State, build_waitlist, compute_gains, remaining_need, serve
from core.models import Allocation, Farmer
from utils.ranking import MaxHeap


def save(path, farmers, allocations, state):
    """vars(obj) gives an object's fields as a dictionary, which JSON can store."""
    farmer_list = []
    for f in farmers:
        farmer_list.append(vars(f))
    alloc_list = []
    for fid in allocations:
        alloc_list.append(vars(allocations[fid]))
    data = {"stock": state.stock, "budget": state.budget,
            "farmers": farmer_list, "allocations": alloc_list}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1))


def copy_fields(obj, saved):
    """Put every saved field back onto the object."""
    for key in saved:
        setattr(obj, key, saved[key])
    return obj


def load(path):
    data = json.loads(path.read_text())
    farmers = []
    for d in data["farmers"]:
        f = Farmer(d["farmer_id"], d["name"], d["district"], d["village"],
                   d["lat"], d["lon"], d["acres"], d["season"])
        farmers.append(copy_fields(f, d))
    allocations = {}
    for d in data["allocations"]:
        allocations[d["farmer_id"]] = copy_fields(Allocation(d["farmer_id"]), d)
    return farmers, allocations, State(data["stock"], data["budget"])


def restock(farmers, allocations, state, products, crops, added_stock, added_budget=0.0):
    """Add new stock, then serve waitlisted farmers in priority order."""
    for name in added_stock:
        state.stock[name] = state.stock.get(name, 0) + added_stock[name]
    state.budget += added_budget

    waitlist = build_waitlist(farmers, allocations)
    served = []
    while not waitlist.is_empty():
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
    while not copy.is_empty():
        _, _, f = copy.pop()
        positions[f.farmer_id] = len(positions) + 1
    return positions
