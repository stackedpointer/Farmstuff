"""One plain-language line per farmer explaining the decision."""

from core import need as N
from core.allocate import FULL, SUBSTITUTES


def explain(farmer, alloc, priority_rank, waitlist_pos):
    met = N.fraction_met(farmer.need, alloc.delivered)
    parts = []

    # 1. how much they got
    if met >= FULL:
        if farmer.land_class == "marginal":
            parts.append(f"Full share: marginal farmer, priority #{priority_rank}")
        elif farmer.land_class == "small":
            parts.append(f"Full share: small farmer, priority #{priority_rank}")
        else:
            parts.append(f"Full share: priority #{priority_rank}")
    elif met <= 0.01:
        parts.append("Nothing yet")
    else:
        parts.append(f"Got {met:.0%} of need")

    # 2. substitutes
    if alloc.used_substitute:
        subs = []
        for name in alloc.products:
            if name in SUBSTITUTES:
                subs.append(name)
        parts.append("got " + " + ".join(subs) + " instead of DAP (DAP ran out, same phosphorus)")

    # 3. what ran out
    if met < FULL and alloc.limited_by:
        parts.append("limited by " + " and ".join(alloc.limited_by))

    # 4. soil
    rating = N.soil_rating("P", farmer.soil_p)
    if rating == "high":
        parts.append("soil already rich in phosphorus, so a smaller dose")
    elif rating == "low":
        parts.append("phosphorus-poor soil, so a larger dose")
    if farmer.soil_source.startswith("estimated"):
        parts.append("soil estimated (no soil test)")

    # 5. waitlist
    if alloc.served_from_waitlist:
        parts.append("topped up from the waitlist after restock")
    if waitlist_pos:
        parts.append(f"waitlist #{waitlist_pos}")

    return "; ".join(parts) + "."
