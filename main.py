"""Crop Recommendation & Fair Resource Allocation System - terminal program.

Commands
--------
  python main.py setup                      download data, make synthetic + sample data, train ML
  python main.py train                      (re)train the 3 ML models
  python main.py recommend FARMERS STOCK    top 3 crops for each farmer
  python main.py allocate  FARMERS STOCK    share fertiliser + subsidy, save state
          [--min-share 0.25]                fairness floor: everyone gets up to 25% first (default)
  python main.py restock DAP 500 [SSP 200 ...] [--budget 20000]
                                            add stock and serve the waitlist
  python main.py compare   FARMERS STOCK    compare with first-come-first-served
  python main.py check     FARMERS STOCK    brute-force check of the heap order

FARMERS / STOCK default to data/sample/farmers.csv and data/sample/stock.csv
"""

import argparse
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from core import loader, report, waitlist                       # noqa: E402
from core.allocate import allocate                               # noqa: E402
from core.pipeline import prepare                                # noqa: E402
from eval.brute_force import check                               # noqa: E402
from eval.compare import compare                                 # noqa: E402
from ml.predict import Predictor                                 # noqa: E402

STATE = ROOT / "output" / "state.json"
DEFAULT_FARMERS = ROOT / "data" / "sample" / "farmers.csv"
DEFAULT_STOCK = ROOT / "data" / "sample" / "stock.csv"


def setup_season(farmers_path, stock_path):
    crops = loader.load_crops()
    products = loader.load_products()
    predictor = Predictor(crops)
    if predictor.using_fallback:
        print("NOTE: no trained model for: " + ", ".join(predictor.using_fallback)
              + " -> using simple defaults. Run `python main.py train`.")
    farmers = loader.load_farmers(farmers_path)
    stock, budget = loader.load_stock(stock_path)
    prepare(farmers, stock, products, crops, loader.load_districts(),
            loader.load_subsidy_rules(), predictor)
    return farmers, stock, budget, products, crops


def run_script(path):
    subprocess.run([sys.executable, str(ROOT / path)], check=True, cwd=ROOT)


def cmd_setup(args):
    run_script("data/download.py")
    run_script("data/generate_synthetic.py")
    run_script("data/sample/generate.py")
    cmd_train(args)


def cmd_train(args):
    start = time.time()
    run_script("ml/train_crop_model.py")
    run_script("ml/train_soil_model.py")
    run_script("ml/train_yield_model.py")
    print(f"training took {time.time() - start:.1f} s")


def cmd_recommend(args):
    farmers, *_ = setup_season(args.farmers, args.stock)
    report.print_recommendations(farmers)


def cmd_allocate(args):
    farmers, stock, budget, products, crops = setup_season(args.farmers, args.stock)
    allocations, state, wl = allocate(farmers, stock, budget, products, crops,
                                      min_share=args.min_share)
    report.print_allocations(farmers, allocations, wl, state, stock, budget)
    report.write_allocations_csv(ROOT / "output" / "allocations.csv", farmers, allocations, wl)
    waitlist.save(STATE, farmers, allocations, state)
    print("Saved output/allocations.csv and output/state.json")


def cmd_restock(args):
    if not STATE.exists():
        print("No saved season. Run `python main.py allocate` first.")
        return
    items = args.items
    if len(items) % 2 != 0:
        print("Give pairs: PRODUCT KG, e.g. restock DAP 500 SSP 200")
        return
    added = {}
    for i in range(0, len(items), 2):
        added[items[i]] = float(items[i + 1])

    crops = loader.load_crops()
    products = loader.load_products()
    for name in added:
        if name not in products:
            print(f"Unknown product '{name}'. Known: {', '.join(products)}")
            return

    farmers, allocations, state = waitlist.load(STATE)
    start_stock = dict(state.stock)
    for name in added:
        start_stock[name] = start_stock.get(name, 0) + added[name]
    start_budget = state.budget + args.budget

    served, wl = waitlist.restock(farmers, allocations, state, products, crops, added, args.budget)
    print(f"\nRestocked {added}. Served {len(served)} waitlisted farmers.")
    report.print_allocations(farmers, allocations, wl, state, start_stock, start_budget)
    report.write_allocations_csv(ROOT / "output" / "allocations.csv", farmers, allocations, wl)
    waitlist.save(STATE, farmers, allocations, state)


def cmd_compare(args):
    farmers, stock, budget, products, crops = setup_season(args.farmers, args.stock)
    results = compare(farmers, stock, budget, products, crops, orders=args.orders,
                      min_share=args.min_share)
    report.print_comparison(results)


def cmd_check(args):
    farmers, _, _, products, crops = setup_season(args.farmers, args.stock)
    start = time.time()
    results = check(farmers, products, crops, n=args.n, trials=args.trials)
    print(f"\nBRUTE-FORCE CHECK: {args.n} farmers, every serving order tried")
    for i, (heap_score, best, ratio) in enumerate(results):
        print(f"  trial {i + 1}: heap order {heap_score:,.0f} | best order {best:,.0f}"
              f" | heap reaches {ratio:.1%} of best")
    print(f"took {time.time() - start:.1f} s")


def main():
    parser = argparse.ArgumentParser(description="Crop recommendation & fair fertiliser allocation")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("setup").set_defaults(func=cmd_setup)
    sub.add_parser("train").set_defaults(func=cmd_train)

    for name, func in (("recommend", cmd_recommend), ("allocate", cmd_allocate),
                       ("compare", cmd_compare), ("check", cmd_check)):
        p = sub.add_parser(name)
        p.add_argument("farmers", nargs="?", default=DEFAULT_FARMERS, type=pathlib.Path)
        p.add_argument("stock", nargs="?", default=DEFAULT_STOCK, type=pathlib.Path)
        p.add_argument("--min-share", type=float, default=0.25,
                       help="round 1 gives everyone up to this share of their need (0 = off)")
        p.add_argument("--orders", type=int, default=20, help="random FCFS orders (compare)")
        p.add_argument("--n", type=int, default=6, help="farmers per brute-force trial (check)")
        p.add_argument("--trials", type=int, default=3)
        p.set_defaults(func=func)

    p = sub.add_parser("restock")
    p.add_argument("items", nargs="+", help="PRODUCT KG pairs, e.g. DAP 500 SSP 200")
    p.add_argument("--budget", type=float, default=0.0, help="extra subsidy budget (Rs)")
    p.set_defaults(func=cmd_restock)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
