"""Tests for the hand-written data structures.

Each one is checked against a simple, obviously-correct version
(Python's sorted(), or trying every combination).
"""

import itertools
import random

from dsa.heap import MaxHeap, top_k
from dsa.knapsack import min_cost_cover
from dsa.merge_sort import merge_sort
from dsa.queue import Queue


def test_heap_pops_in_descending_order():
    rng = random.Random(0)
    keys = [rng.randint(0, 50) for _ in range(200)]
    heap = MaxHeap()
    for i, k in enumerate(keys):
        heap.push(k, i, f"item{i}")
    popped = []
    while heap:
        popped.append(heap.pop()[0])
    assert popped == sorted(keys, reverse=True)


def test_heap_ties_go_to_smaller_tie_number():
    heap = MaxHeap()
    heap.push(5, 2, "late")
    heap.push(5, 1, "early")
    assert heap.pop()[2] == "early"


def test_heap_build_from_list_matches_push():
    items = [(3, 0, "a"), (9, 1, "b"), (1, 2, "c"), (9, 3, "d")]
    heap = MaxHeap(items)
    assert [heap.pop()[2] for _ in range(4)] == ["b", "d", "a", "c"]


def test_top_k():
    assert top_k([(1, "x"), (5, "y"), (3, "z")], 2) == [(5, "y"), (3, "z")]


def test_queue_is_first_in_first_out():
    q = Queue([1, 2, 3])
    q.enqueue(4)
    out = []
    while q:
        out.append(q.dequeue())
    assert out == [1, 2, 3, 4]


def test_merge_sort_matches_sorted_and_is_stable():
    rng = random.Random(1)
    rows = [(rng.randint(0, 5), i) for i in range(100)]
    assert merge_sort(rows, key=lambda r: r[0]) == sorted(rows, key=lambda r: r[0])
    assert merge_sort(rows, key=lambda r: r[0], reverse=True) == \
        sorted(rows, key=lambda r: r[0], reverse=True)


def brute_force_cover(items, target):
    """Try every combination of bag counts; return the lowest cost reaching target."""
    ranges = [range(stock + 1) for _, _, _, stock in items]
    best_amount, best_cost = 0, 0.0
    for counts in itertools.product(*ranges):
        amount = 0
        cost = 0.0
        for c, (_, gain, price, _) in zip(counts, items):
            amount += c * gain
            cost += c * price
        amount = min(amount, target)
        if amount > best_amount or (amount == best_amount and cost < best_cost):
            best_amount, best_cost = amount, cost
    return best_amount, best_cost


def test_knapsack_matches_brute_force():
    rng = random.Random(2)
    for _ in range(40):
        items = []
        for name in ("A", "B", "C"):
            items.append((name, rng.randint(1, 9), rng.randint(1, 20), rng.randint(0, 4)))
        target = rng.randint(1, 40)
        achieved, cost, used = min_cost_cover(items, target)
        exp_amount, exp_cost = brute_force_cover(items, target)
        assert achieved == exp_amount
        assert abs(cost - exp_cost) < 1e-9
        # the bags it says it used really give that amount and cost
        gain = {n: g for n, g, _, _ in items}
        price = {n: p for n, _, p, _ in items}
        stock = {n: s for n, _, _, s in items}
        assert sum(used[n] * price[n] for n in used) == cost
        assert min(target, sum(used[n] * gain[n] for n in used)) == achieved
        assert all(used[n] <= stock[n] for n in used)
