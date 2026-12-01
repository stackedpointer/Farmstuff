"""Registration: a farmer types answers, picks two crops, and is saved as two plots."""

import builtins
import csv

from core import loader, register
from core.allocate import allocate
from core.pipeline import prepare
from tests.test_allocation import NoML


def type_answers(monkeypatch, answers):
    queue = list(answers)

    def fake_input(prompt=""):
        return queue.pop(0)

    monkeypatch.setattr(builtins, "input", fake_input)


def test_register_two_crops_then_distribute(tmp_path, monkeypatch):
    path = tmp_path / "registered.csv"
    crops = loader.load_crops()
    products = loader.load_products()
    districts = loader.load_districts()
    rules = loader.load_subsidy_rules()
    stock = {"DAP": 100, "SSP": 200, "NPK_12_32_16": 0, "NPK_10_26_26": 0,
             "urea": 500, "MOP": 100}

    # farmer 1: Karnal, 2 acres, kharif, no soil card, picks crop 1
    type_answers(monkeypatch, ["Ramesh", "6", "Rampur", "2", "1", "n", "1"])
    register.register_one(path, stock, products, crops, districts, rules, NoML())

    # farmer 2: Sirsa, 6 acres, has a soil card, picks crops 1 and 2, 4 acres to the first
    type_answers(monkeypatch, ["Sunita", "9", "Dabwali", "6", "y", "40", "55", "35", "8.1", "1,2", "4"])
    register.register_one(path, stock, products, crops, districts, rules, NoML())

    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["farmer_id"] for r in rows] == ["F001-1", "F002-1", "F002-2"]
    assert float(rows[1]["acres"]) + float(rows[2]["acres"]) == 6
    assert rows[1]["preferred_crop"] != rows[2]["preferred_crop"]
    assert rows[1]["soil_p"] == "55.0" and rows[0]["soil_p"] == ""

    # government step: 6-acre farmer stays "other" even though each plot is smaller
    farmers = loader.load_farmers(path)
    prepare(farmers, stock, products, crops, districts, rules, NoML())
    assert farmers[1].land_class == "other" and farmers[2].land_class == "other"
    assert farmers[0].land_class == "marginal"
    allocations, state, _ = allocate(farmers, stock, 1e6, products, crops, min_share=0.25)
    for name in stock:
        assert state.stock[name] >= -1e-6


def test_bad_answers_are_asked_again(monkeypatch):
    type_answers(monkeypatch, ["", "abc", "0", "5"])
    assert register.ask_number("acres: ", 0.1, 10) == 5
    type_answers(monkeypatch, ["9", "1,9", "2, 1"])
    assert register.ask_picks("pick: ", 3) == [2, 1]
