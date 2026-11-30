"""Compare three ways of handing out the same stock:

  1. FCFS                - first come first served (today), averaged over
                           many random arrival orders
  2. Priority, no subs   - our heap, but only urea / DAP / MOP
  3. Full system         - our heap + soil-based need + substitutes

Measures (all in plain numbers):
  * total extra income created (Rs, no fairness weights)
  * farmers fully served / partly served / with nothing
  * average share of need met for small+marginal farmers vs others
  * share of the phosphorus that went to small+marginal farmers
  * wasted nutrients: kg given above what the field needed
"""

import random

from core import need as N
from core.allocate import FULL, allocate
from eval.fcfs import fcfs


def metrics(farmers, allocations):
    m = {"extra_income_rs": 0.0, "full": 0, "partial": 0, "nothing": 0,
         "waste_kg": 0.0, "subsidy_rs": 0.0}
    small_met, other_met = [], []
    p_small, p_total = 0.0, 0.0

    for f in farmers:
        a = allocations[f.farmer_id]
        met = N.fraction_met(f.need, a.delivered)
        m["extra_income_rs"] += a.gain_rs
        m["subsidy_rs"] += a.subsidy_rs
        if met >= FULL:
            m["full"] += 1
        elif met <= 0.01:
            m["nothing"] += 1
        else:
            m["partial"] += 1

        if f.land_class in ("marginal", "small"):
            small_met.append(met)
            p_small += a.delivered["P"]
        else:
            other_met.append(met)
        p_total += a.delivered["P"]

        for n in ("N", "P", "K"):
            extra = a.delivered[n] - f.need[n]
            if extra > 0:
                m["waste_kg"] += extra

    m["small_need_met"] = sum(small_met) / len(small_met) if small_met else 0.0
    m["other_need_met"] = sum(other_met) / len(other_met) if other_met else 0.0
    m["p_to_small"] = p_small / p_total if p_total else 0.0
    return m


def average(list_of_metrics):
    result = {}
    for key in list_of_metrics[0]:
        total = 0.0
        for m in list_of_metrics:
            total += m[key]
        result[key] = total / len(list_of_metrics)
    return result


def compare(farmers, stock, budget, products, crops, orders=20, seed=42, min_share=0.0):
    rng = random.Random(seed)
    fcfs_runs = []
    for _ in range(orders):
        order = list(farmers)
        rng.shuffle(order)
        fcfs_runs.append(metrics(farmers, fcfs(farmers, stock, budget, products, crops, order)))

    no_subs, _, _ = allocate(farmers, stock, budget, products, crops,
                             min_share=min_share, substitutes=False)
    full, _, _ = allocate(farmers, stock, budget, products, crops, min_share=min_share)

    return {
        f"FCFS (avg of {orders} orders)": average(fcfs_runs),
        "Priority, no substitutes": metrics(farmers, no_subs),
        "Full system": metrics(farmers, full),
    }
