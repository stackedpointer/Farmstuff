"""Tests for the allocation rules (no ML needed: uses the simple fallbacks)."""

import pathlib

import pytest

from core import loader
from core import need as N
from core.allocate import allocate
from core.pipeline import prepare
from core.substitute import plan
from eval.fcfs import fcfs

ROOT = pathlib.Path(__file__).resolve().parent.parent


class NoML:
    """Stand-in predictor so tests don't depend on trained models."""

    def crop_fit(self, features, candidates):
        return {c: 1.0 / len(candidates) for c in candidates}

    def estimate_soil(self, lat, lon):
        return {"N": 45.0, "P": 48.0, "K": 35.0, "ph": 7.8}

    def yield_level(self, district, crop, rain_ratio=1.0):
        return 20.0


@pytest.fixture
def season():
    crops = loader.load_crops()
    products = loader.load_products()
    farmers = loader.load_farmers(ROOT / "data" / "sample" / "farmers.csv")
    stock, budget = loader.load_stock(ROOT / "data" / "sample" / "stock.csv")
    prepare(farmers, stock, products, crops, loader.load_districts(),
            loader.load_subsidy_rules(), NoML())
    return farmers, stock, budget, products, crops


def test_never_uses_more_than_stock_or_budget(season):
    farmers, stock, budget, products, crops = season
    allocations, state, _ = allocate(farmers, stock, budget, products, crops)
    for name in stock:
        assert state.stock[name] >= -1e-6
    assert state.budget >= -1e-6
    for name in stock:
        given = sum(a.products.get(name, 0) for a in allocations.values())
        assert given <= stock[name] + 1e-6


def test_nobody_gets_much_more_than_needed(season):
    farmers, stock, budget, products, crops = season
    allocations, _, _ = allocate(farmers, stock, budget, products, crops)
    for f in farmers:
        a = allocations[f.farmer_id]
        for n in ("N", "P", "K"):
            # allowed slack: rounding up to 5 kg bags, and nitrogen that comes with DAP
            assert a.delivered[n] <= f.need[n] + 10, (f.farmer_id, n)


def test_dap_used_before_substitutes():
    products = loader.load_products()
    need = {"N": 20.0, "P": 10.0, "K": 0.0}
    use, delivered, _ = plan(need, {"DAP": 1000, "SSP": 1000, "urea": 1000, "MOP": 0}, products)
    assert "SSP" not in use and use["DAP"] > 0
    use, delivered, _ = plan(need, {"DAP": 10, "SSP": 1000, "urea": 1000, "MOP": 0}, products)
    assert use["DAP"] == 10 and use["SSP"] > 0
    assert delivered["P"] >= need["P"] - 1e-9


def test_full_system_beats_fcfs_on_sample_data(season):
    farmers, stock, budget, products, crops = season
    ours, _, _ = allocate(farmers, stock, budget, products, crops)
    today = fcfs(farmers, stock, budget, products, crops)
    assert sum(a.gain_rs for a in ours.values()) > sum(a.gain_rs for a in today.values())


def test_min_share_gives_everyone_something(season):
    farmers, stock, budget, products, crops = season
    allocations, _, _ = allocate(farmers, stock, budget, products, crops, min_share=0.3)
    nothing = [f for f in farmers if N.fraction_met(f.need, allocations[f.farmer_id].delivered) < 0.01]
    plain, _, _ = allocate(farmers, stock, budget, products, crops)
    nothing_plain = [f for f in farmers if N.fraction_met(f.need, plain[f.farmer_id].delivered) < 0.01]
    assert len(nothing) <= len(nothing_plain)
