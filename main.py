"""Crop Recommendation & Fair Resource Allocation System - terminal program.

Menu
----
  python main.py                            shows a numbered menu (register, show farmers,
                                            distribute, restock, compare, check, train)

Commands (the same actions, typed directly)
-------------------------------------------
  Farmers and government (the main flow):
  python main.py register  [--stock STOCK] [--reset]
                                            each farmer enters their profile, sees the top
                                            crops and picks one or more
  python main.py farmers                    list everyone registered so far
  python main.py distribute [--stock STOCK] government shares the stock among them

  Other commands:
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

from core import loader, register, report, waitlist             # noqa: E402
from core.allocate import allocate                               # noqa: E402
from core.pipeline import prepare                                # noqa: E402
from eval.brute_force import check                               # noqa: E402
from eval.compare import compare                                 # noqa: E402
from ml.predict import Predictor                                 # noqa: E402

STATE = ROOT / "output" / "state.json"
REGISTERED = ROOT / "output" / "registered_farmers.csv"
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


def show_and_save(farmers, allocations, wl, state, start_stock, start_budget, per_farmer=False):
    """Print the allocation, then save it (CSV + state for restock)."""
    report.print_allocations(farmers, allocations, wl, state, start_stock, start_budget)
    if per_farmer:
        report.print_farmer_summary(farmers, allocations)
    report.write_allocations_csv(ROOT / "output" / "allocations.csv", farmers, allocations, wl)
    waitlist.save(STATE, farmers, allocations, state)
    print("Saved output/allocations.csv and output/state.json")


def cmd_allocate(args):
    farmers, stock, budget, products, crops = setup_season(args.farmers, args.stock)
    allocations, state, wl = allocate(farmers, stock, budget, products, crops, args.min_share)
    show_and_save(farmers, allocations, wl, state, stock, budget)


def cmd_restock(args):
    if not STATE.exists():
        print("No saved season. Run `python main.py allocate` first.")
        return
    items = args.items
    if len(items) % 2 != 0:
        print("Give pairs: PRODUCT KG, e.g. restock DAP 500 SSP 200")
        return
    crops = loader.load_crops()
    products = loader.load_products()
    added = {}
    for i in range(0, len(items), 2):
        if items[i] not in products:
            print(f"Unknown product '{items[i]}'. Known: {', '.join(products)}")
            return
        added[items[i]] = float(items[i + 1])

    farmers, allocations, state = waitlist.load(STATE)
    start_stock = dict(state.stock)
    for name in added:
        start_stock[name] = start_stock.get(name, 0) + added[name]
    start_budget = state.budget + args.budget

    served, wl = waitlist.restock(farmers, allocations, state, products, crops, added, args.budget)
    print(f"\nRestocked {added}. Served {len(served)} waitlisted farmers.")
    show_and_save(farmers, allocations, wl, state, start_stock, start_budget)


def cmd_register(args):
    if args.reset and REGISTERED.exists():
        REGISTERED.unlink()
        print("Started a new season: previous registrations cleared.")
    crops = loader.load_crops()
    products = loader.load_products()
    predictor = Predictor(crops)
    stock, _ = loader.load_stock(args.stock)
    try:
        register.register_loop(REGISTERED, stock, products, crops, loader.load_districts(),
                               loader.load_subsidy_rules(), predictor)
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Farmers saved so far are kept.")


def cmd_farmers(args):
    if not REGISTERED.exists():
        print("No farmers registered yet. Run `python main.py register`.")
        return
    farmers = loader.load_farmers(REGISTERED)
    print(f"\nREGISTERED FARMERS ({REGISTERED.relative_to(ROOT)})")
    report.line(90)
    print(f"{'ID':<9}{'Name':<18}{'District':<13}{'Village':<14}{'Crop':<12}{'Acres':>6}{'Farm':>7}")
    report.line(90)
    for f in farmers:
        print(f"{f.farmer_id:<9}{f.name[:17]:<18}{f.district:<13}{f.village[:13]:<14}"
              f"{f.preferred_crop:<12}{f.acres:>6g}{f.total_acres or f.acres:>7g}")
    report.line(90)


def cmd_distribute(args):
    if not REGISTERED.exists():
        print("No farmers registered yet. Run `python main.py register` first.")
        return
    farmers, stock, budget, products, crops = setup_season(REGISTERED, args.stock)
    print(f"\nGOVERNMENT DISTRIBUTION: {register.count_farmers(farmers)} farmers, "
          f"{len(farmers)} crop requests, stock from {args.stock.name}")
    allocations, state, wl = allocate(farmers, stock, budget, products, crops, args.min_share)
    show_and_save(farmers, allocations, wl, state, stock, budget, per_farmer=True)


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


# ---------------------------------------------------------------- menu
STOCK_FILES = {"Sample stock (DAP short)": DEFAULT_STOCK,
               "Small stock (tight on everything)": ROOT / "data" / "sample" / "stock_small.csv"}


def ask_stock():
    print("Which stock?")
    name = register.ask_choice("Choose stock number: ", list(STOCK_FILES))
    return STOCK_FILES[name]


def menu_register():
    reset = register.ask_yes_no("Start a new season (clear earlier farmers)? (y/n): ")
    cmd_register(argparse.Namespace(stock=DEFAULT_STOCK, reset=reset))


def menu_farmers():
    cmd_farmers(argparse.Namespace())


def menu_distribute():
    stock = ask_stock()
    share = register.ask_number("Fairness floor in % (Enter = 25): ", 0, 100, default=25) / 100
    cmd_distribute(argparse.Namespace(stock=stock, min_share=share))


def menu_restock():
    products = list(loader.load_products())
    print("Which product arrived?")
    product = register.ask_choice("Choose product number: ", products)
    kg = register.ask_number("How many kg? ", 1, 1_000_000)
    extra = register.ask_number("Extra subsidy in Rs (Enter = 0): ", 0, 10_000_000, default=0)
    cmd_restock(argparse.Namespace(items=[product, str(kg)], budget=extra))


def menu_compare():
    cmd_compare(argparse.Namespace(farmers=DEFAULT_FARMERS, stock=DEFAULT_STOCK, orders=20, min_share=0.25))


def menu_check():
    cmd_check(argparse.Namespace(farmers=DEFAULT_FARMERS, stock=DEFAULT_STOCK, n=6, trials=3))


def menu_train():
    cmd_train(argparse.Namespace())


MENU = [
    ("Register farmers", menu_register),
    ("Show registered farmers", menu_farmers),
    ("Distribute stock (government)", menu_distribute),
    ("New stock arrives (restock the waitlist)", menu_restock),
    ("Compare with first-come-first-served (60 demo farmers)", menu_compare),
    ("Check our order against brute force (demo farmers)", menu_check),
    ("Train the ML models", menu_train),
]


def menu():
    while True:
        print("\n===== Fair Fertiliser Sharing =====")
        for i, (label, _) in enumerate(MENU):
            print(f"{i + 1}. {label}")
        print("0. Exit")
        try:
            choice = input("Choose an option: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nGoodbye.")
            return
        if choice == "0":
            print("Goodbye.")
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(MENU):
            print(f"Please type a number from 0 to {len(MENU)}.")
            continue
        try:
            MENU[int(choice) - 1][1]()
        except (KeyboardInterrupt, EOFError):
            print("\nCancelled. Back to the menu.")


def main():
    if len(sys.argv) == 1:          # no command given: show the menu
        menu()
        return
    parser = argparse.ArgumentParser(description="Crop recommendation & fair fertiliser allocation")
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name, func, help_text):
        p = sub.add_parser(name, help=help_text)
        p.set_defaults(func=func)
        return p

    def min_share(p):
        p.add_argument("--min-share", type=float, default=0.25,
                       help="round 1 gives everyone up to this share of their need (0 = off)")

    # farmers and government
    p = command("register", cmd_register, "farmers enter details and pick crops")
    p.add_argument("--stock", default=DEFAULT_STOCK, type=pathlib.Path)
    p.add_argument("--reset", action="store_true", help="start a new season (clear registrations)")
    command("farmers", cmd_farmers, "list registered farmers")
    p = command("distribute", cmd_distribute, "government shares the stock")
    p.add_argument("--stock", default=DEFAULT_STOCK, type=pathlib.Path)
    min_share(p)

    # data, models and the sample season
    command("setup", cmd_setup, "download data, make sample data, train models")
    command("train", cmd_train, "train the 3 ML models")
    for name, func, help_text in (("recommend", cmd_recommend, "top 3 crops per farmer"),
                                  ("allocate", cmd_allocate, "share stock among farmers in a CSV"),
                                  ("compare", cmd_compare, "compare with first-come-first-served"),
                                  ("check", cmd_check, "brute-force check of the heap order")):
        p = command(name, func, help_text)
        p.add_argument("farmers", nargs="?", default=DEFAULT_FARMERS, type=pathlib.Path)
        p.add_argument("stock", nargs="?", default=DEFAULT_STOCK, type=pathlib.Path)
        if name in ("allocate", "compare"):
            min_share(p)
        if name == "compare":
            p.add_argument("--orders", type=int, default=20, help="random FCFS orders to average")
        if name == "check":
            p.add_argument("--n", type=int, default=6, help="farmers per trial")
            p.add_argument("--trials", type=int, default=3)

    p = command("restock", cmd_restock, "new stock arrives: serve the waitlist")
    p.add_argument("items", nargs="+", help="PRODUCT KG pairs, e.g. DAP 500 SSP 200")
    p.add_argument("--budget", type=float, default=0.0, help="extra subsidy budget (Rs)")

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
