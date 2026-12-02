"""Dashboard for the Crop Recommendation & Fair Resource Allocation System.

Run:   streamlit run dashboard.py

Five tabs, in the order you use them:
  1. Stock & Settings  - pick a demo scenario or type your own stock and budget
  2. Farmers           - demo farmers, your own farmers (top 3 crops, pick one or more)
  3. Distribute        - share the stock; restock the waitlist
  4. Compare           - the same farmers shared first-come-first-served vs our method
  5. Summary           - headline numbers, charts, per-farmer table, downloads

The dashboard only calls the existing code (core/, ml/, eval/), so its numbers
are exactly what the terminal program gives.
"""

import pathlib

import pandas as pd
import streamlit as st

from core import loader
from core import need as N
from core import waitlist as WL
from core.allocate import FULL, SUBSTITUTES, allocate
from core.explain import explain
from core.models import Farmer
from core.pipeline import prepare
from core.register import fertiliser_text
from core.report import priority_order, priority_ranks, products_text
from eval.compare import compare
from ml.predict import Predictor

ROOT = pathlib.Path(__file__).resolve().parent
SAMPLE_FARMERS = ROOT / "data" / "sample" / "farmers.csv"
SCENARIOS = {
    "DAP shortage (60-farmer sample)": (ROOT / "data" / "sample" / "stock.csv", 1.0),
    "Small stock (tight on everything)": (ROOT / "data" / "sample" / "stock_small.csv", 1.0),
    "Plenty of stock": (ROOT / "data" / "sample" / "stock.csv", 3.0),
}
MODES = ["Demo farmers only", "My farmers only", "Both"]
PRODUCTS = ("DAP", "SSP", "NPK_12_32_16", "NPK_10_26_26", "urea", "MOP")
NAVY, MAROON, GREY, MID = "#002060", "#820019", "#BFBFBF", "#8497B0"

st.set_page_config(page_title="Fair Fertiliser Sharing", layout="wide")

# ---------------------------------------------------------------- loaded once per session
if "predictor" not in st.session_state:
    st.session_state.crops = loader.load_crops()
    st.session_state.products = loader.load_products()
    st.session_state.districts = loader.load_districts()
    st.session_state.rules = loader.load_subsidy_rules()
    st.session_state.predictor = Predictor(st.session_state.crops)
    st.session_state.my_farmers = []          # rows typed in on the Farmers tab
    st.session_state.pending = None           # a farmer waiting to pick crops
    st.session_state.results = None           # the last distribution
    st.session_state.comparison = None

crops = st.session_state.crops
products = st.session_state.products
districts = st.session_state.districts
rules = st.session_state.rules
predictor = st.session_state.predictor


# ---------------------------------------------------------------- helpers
def scenario_stock(name):
    path, factor = SCENARIOS[name]
    stock, budget = loader.load_stock(path)
    for p in stock:
        stock[p] = stock[p] * factor
    return stock, budget * factor


def build_farmers(mode):
    """Fresh Farmer objects for the chosen mode (demo, mine or both)."""
    farmers = []
    if mode in ("Demo farmers only", "Both"):
        farmers.extend(loader.load_farmers(SAMPLE_FARMERS))
    if mode in ("My farmers only", "Both"):
        for row in st.session_state.my_farmers:
            farmers.append(Farmer(**row))
    for i, f in enumerate(farmers):
        f.arrival = i                          # order of arrival (for first-come-first-served)
    return farmers


def season_of(farmers):
    return farmers[0].season if farmers else None


def results_table(res):
    farmers, allocations, wl = res["farmers"], res["allocations"], res["waitlist"]
    ranks = priority_ranks(farmers)
    positions = WL.waitlist_positions(wl)
    rows = []
    for f in priority_order(farmers):
        a = allocations[f.farmer_id]
        rows.append({
            "Rank": ranks[f.farmer_id], "ID": f.farmer_id, "Name": f.name, "Class": f.land_class,
            "Acres": f.acres, "Crop": f.crop, "Products (kg)": products_text(a.products),
            "Need met": round(N.fraction_met(f.need, a.delivered) * 100),
            "Subsidy (₹)": round(a.subsidy_rs),
            "Reason": explain(f, a, ranks[f.farmer_id], positions.get(f.farmer_id)),
        })
    return pd.DataFrame(rows)


def farmer_summary(res):
    """One row per farmer (adds up all their crops)."""
    totals = {}
    for f in res["farmers"]:
        base = f.farmer_id.split("-")[0]
        a = res["allocations"][f.farmer_id]
        if base not in totals:
            totals[base] = {"ID": base, "Name": f.name, "Class": f.land_class, "Crops": [],
                            "Fertiliser (kg)": 0.0, "Subsidy (₹)": 0.0, "Extra income (₹)": 0.0,
                            "need": {"N": 0.0, "P": 0.0, "K": 0.0}, "got": {"N": 0.0, "P": 0.0, "K": 0.0}}
        t = totals[base]
        t["Crops"].append(f"{f.crop} {f.acres:g} ac")
        t["Fertiliser (kg)"] += sum(a.products.values())
        t["Subsidy (₹)"] += a.subsidy_rs
        t["Extra income (₹)"] += a.gain_rs
        for n in ("N", "P", "K"):
            t["need"][n] += f.need[n]
            t["got"][n] += a.delivered[n]
    rows = []
    for t in totals.values():
        rows.append({"ID": t["ID"], "Name": t["Name"], "Class": t["Class"], "Crops": ", ".join(t["Crops"]),
                     "Fertiliser (kg)": round(t["Fertiliser (kg)"]),
                     "Need met (%)": round(N.fraction_met(t["need"], t["got"]) * 100),
                     "Subsidy (₹)": round(t["Subsidy (₹)"]), "Extra income (₹)": round(t["Extra income (₹)"])})
    return pd.DataFrame(rows)


def summary_numbers(res):
    farmers, allocations = res["farmers"], res["allocations"]
    s = {"full": 0, "partial": 0, "nothing": 0, "gain": 0.0, "cost": 0.0, "subsidy": 0.0}
    for f in farmers:
        a = allocations[f.farmer_id]
        met = N.fraction_met(f.need, a.delivered)
        if met >= FULL:
            s["full"] += 1
        elif met <= 0.01:
            s["nothing"] += 1
        else:
            s["partial"] += 1
        s["gain"] += a.gain_rs
        s["cost"] += a.cost_rs
        s["subsidy"] += a.subsidy_rs
    return s


def summary_text(res, settings):
    s = summary_numbers(res)
    lines = ["FAIR FERTILISER SHARING: SUMMARY", "",
             f"Scenario: {settings['scenario']}   Farmers: {settings['mode']}   Fairness floor: {settings['min_share']:.0%}",
             f"Crop requests: {len(res['farmers'])}",
             f"Fully served: {s['full']}   Partly served: {s['partial']}   With nothing: {s['nothing']}",
             f"Extra crop income created: Rs {s['gain']:,.0f}",
             f"Fertiliser given: Rs {s['cost']:,.0f}   Subsidy used: Rs {s['subsidy']:,.0f} of Rs {res['start_budget']:,.0f}",
             f"Extra crop per Rs 1 of fertiliser: Rs {s['gain'] / max(s['cost'], 1):.1f}", "", "STOCK USED"]
    for p in PRODUCTS:
        if p in res["start_stock"]:
            used = res["start_stock"][p] - res["state"].stock.get(p, 0)
            lines.append(f"  {p:<14} {used:>9,.0f} of {res['start_stock'][p]:>9,.0f} kg")
    lines += ["", f"Waitlist: {res['waitlist'].size()} crop requests still short"]
    return "\n".join(lines)


# ================================================================ header
st.title("Fair Fertiliser Sharing")
st.caption("Crop recommendation and fair sharing of scarce fertiliser and subsidy: "
           "priority queue (max-heap) + knapsack DP, with ML for the numbers.")
if predictor.using_fallback:
    st.warning("No trained model for: " + ", ".join(predictor.using_fallback)
               + ". Run `python main.py train` once, then reload this page.")

tab_stock, tab_farmers, tab_share, tab_compare, tab_summary = st.tabs(
    ["1 · Stock & Settings", "2 · Farmers", "3 · Distribute", "4 · Compare", "5 · Summary"])

# ================================================================ 1. STOCK & SETTINGS
with tab_stock:
    left, right = st.columns([1, 1])
    with left:
        scenario = st.radio("Demo scenario", list(SCENARIOS), help="Pick one, then change any number below.")
        demo_stock, demo_budget = scenario_stock(scenario)
        stock_rows = []
        for p in PRODUCTS:
            stock_rows.append({"Product": p, "Stock (kg)": round(demo_stock.get(p, 0))})
        edited = st.data_editor(pd.DataFrame(stock_rows), key="stock_" + scenario, hide_index=True,
                                disabled=["Product"], width="stretch")
        budget = st.number_input("Subsidy budget (₹)", min_value=0, value=int(demo_budget), step=5000,
                                 key="budget_" + scenario)
    with right:
        mode = st.radio("Which farmers?", MODES, help="Demo = the 60 sample farmers.")
        min_share = st.slider("Fairness floor: everyone first gets up to this share of their need",
                              0, 75, 25, step=5, format="%d%%") / 100
        st.info("**Round 1** gives every farmer up to the floor. **Round 2** tops up by priority "
                "(extra income per ₹ × small-farmer bonus). When DAP runs out, the knapsack DP "
                "picks the cheapest SSP / NPK mix with the same phosphorus.")

    stock = {}
    for _, row in edited.iterrows():
        stock[row["Product"]] = float(row["Stock (kg)"])
    settings = {"scenario": scenario, "mode": mode, "min_share": min_share,
                "signature": (scenario, mode, min_share, budget, tuple(stock.values()),
                              len(st.session_state.my_farmers))}

# ================================================================ 2. FARMERS
with tab_farmers:
    current = build_farmers(mode)
    if mode in ("Demo farmers only", "Both"):
        with st.expander("Demo farmers (60, kharif season)", expanded=False):
            demo = loader.load_farmers(SAMPLE_FARMERS)
            demo_rows = []
            for f in demo:
                demo_rows.append({"ID": f.farmer_id, "Name": f.name, "District": f.district, "Acres": f.acres,
                                  "Preferred crop": f.preferred_crop or "(asks for advice)",
                                  "Soil test": "yes" if f.soil_n is not None else "no"})
            st.dataframe(pd.DataFrame(demo_rows), hide_index=True, width="stretch")

    st.subheader("My farmers")
    if st.session_state.my_farmers:
        mine_rows = []
        for r in st.session_state.my_farmers:
            mine_rows.append({"ID": r["farmer_id"], "Name": r["name"], "District": r["district"],
                              "Crop": r["preferred_crop"], "Acres": r["acres"], "Whole farm": r["total_acres"]})
        st.dataframe(pd.DataFrame(mine_rows), hide_index=True, width="stretch")
        if st.button("Remove all my farmers"):
            st.session_state.my_farmers = []
            st.rerun()
    else:
        st.write("None yet. Add one below.")
    if mode == "Demo farmers only":
        st.caption("Your farmers are only used when “Which farmers?” is “My farmers only” or “Both”.")

    st.subheader("Add a farmer")
    fixed_season = season_of(current)
    with st.form("new_farmer"):
        c1, c2, c3 = st.columns(3)
        name = c1.text_input("Name", "Sunita Devi")
        district = c2.selectbox("District", sorted(districts))
        village = c3.text_input("Village", "Dabwali")
        c4, c5, c6 = st.columns(3)
        acres = c4.number_input("Total land (acres)", 0.1, 200.0, 6.0, step=0.5)
        if fixed_season:
            season = fixed_season
            c5.text_input("Season", fixed_season, disabled=True)
        else:
            season = c5.selectbox("Season", ["kharif", "rabi"])
        has_card = c6.checkbox("Has a Soil Health Card")
        c7, c8, c9, c10 = st.columns(4)
        soil_n = c7.number_input("Soil N", 0.0, 300.0, 40.0)
        soil_p = c8.number_input("Soil P", 0.0, 300.0, 55.0)
        soil_k = c9.number_input("Soil K", 0.0, 300.0, 35.0)
        ph = c10.number_input("Soil pH", 3.0, 11.0, 8.1)
        if st.form_submit_button("Show top 3 crops"):
            number = 1
            for r in st.session_state.my_farmers:
                number = max(number, int(r["farmer_id"][1:4]) + 1)
            args = {"farmer_id": f"M{number:03d}", "name": name.strip() or "Farmer", "district": district,
                    "village": village.strip() or "-", "lat": districts[district]["lat"],
                    "lon": districts[district]["lon"], "acres": float(acres), "season": season,
                    "total_acres": float(acres)}
            if has_card:
                args.update({"soil_n": soil_n, "soil_p": soil_p, "soil_k": soil_k, "ph": ph})
            new = Farmer(**args)
            prepare(current + [new], stock, products, crops, districts, rules, predictor)
            st.session_state.pending = {"args": args, "recs": new.recommendations,
                                        "fert": [fertiliser_text(new, crops[c]) for c, _, _ in new.recommendations],
                                        "soil": new.soil_source}

    pending = st.session_state.pending
    if pending:
        st.markdown(f"**Top crops for {pending['args']['name']}** "
                    f"({pending['args']['acres']:g} acres in {pending['args']['district']}, "
                    f"{pending['args']['season']}; soil: {pending['soil']})")
        rec_rows = []
        for (crop, score, reason), fert in zip(pending["recs"], pending["fert"]):
            rec_rows.append({"Crop": crop, "Score": score, "Why": reason, "Fertiliser for all the land": fert})
        st.dataframe(pd.DataFrame(rec_rows), hide_index=True, width="stretch")
        options = [c for c, _, _ in pending["recs"]]
        chosen = st.multiselect("Choose one or more crops", options, default=options[:1])
        plots = []
        if len(chosen) > 1:
            left_acres = pending["args"]["acres"]
            cols = st.columns(len(chosen))
            for i, crop in enumerate(chosen[:-1]):
                a = cols[i].number_input(f"Acres of {crop}", 0.1, max(0.1, left_acres - 0.1),
                                         min(left_acres / len(chosen), left_acres - 0.1), key="acres_" + crop)
                plots.append(a)
                left_acres = round(left_acres - a, 2)
            cols[-1].metric(f"Acres of {chosen[-1]}", f"{max(left_acres, 0):g}")
            plots.append(left_acres)
        elif chosen:
            plots = [pending["args"]["acres"]]
        if st.button("Save farmer", type="primary", disabled=not chosen or min(plots or [0]) <= 0):
            for i, (crop, a) in enumerate(zip(chosen, plots)):
                row = dict(pending["args"])
                row.update({"farmer_id": f"{row['farmer_id']}-{i + 1}", "acres": a, "preferred_crop": crop})
                st.session_state.my_farmers.append(row)
            st.session_state.pending = None
            st.rerun()

# ================================================================ 3. DISTRIBUTE
with tab_share:
    farmers_now = build_farmers(mode)
    st.write(f"**{len(farmers_now)} crop requests** ({mode.lower()}), stock: {scenario}, "
             f"fairness floor {min_share:.0%}.")
    if st.button("Share the stock", type="primary", disabled=not farmers_now):
        prepare(farmers_now, stock, products, crops, districts, rules, predictor)
        allocations, state, wl = allocate(farmers_now, stock, budget, products, crops, min_share)
        st.session_state.results = {"farmers": farmers_now, "allocations": allocations, "state": state,
                                    "waitlist": wl, "start_stock": dict(stock), "start_budget": budget,
                                    "signature": settings["signature"], "settings": dict(settings)}
    if not farmers_now:
        st.warning("No farmers yet: choose demo farmers, or add your own on the Farmers tab.")

    res = st.session_state.results
    if res:
        if res["signature"] != settings["signature"]:
            st.info("Settings or farmers changed since this result. Press **Share the stock** again to update.")
        table = results_table(res)
        st.dataframe(table, hide_index=True, width="stretch", height=420,
                     column_config={"Need met": st.column_config.ProgressColumn("Need met", format="%d%%",
                                                                                min_value=0, max_value=100)})
        with st.expander("New stock arrives: serve the waitlist"):
            r1, r2, r3, r4 = st.columns([2, 2, 2, 1])
            product = r1.selectbox("Product", PRODUCTS)
            kg = r2.number_input("Kg arriving", 0, 100000, 500, step=50)
            extra = r3.number_input("Extra subsidy (₹)", 0, 1000000, 0, step=5000)
            if r4.button("Restock"):
                served, wl = WL.restock(res["farmers"], res["allocations"], res["state"], products, crops,
                                        {product: kg}, extra)
                res["waitlist"] = wl
                res["start_stock"][product] = res["start_stock"].get(product, 0) + kg
                res["start_budget"] += extra
                st.session_state.message = f"Restocked {kg:,} kg of {product}: served {len(served)} waitlisted crop requests."
                st.rerun()
        if st.session_state.get("message"):
            st.success(st.session_state.message)
            st.session_state.message = None

# ================================================================ 4. COMPARE
with tab_compare:
    st.write("The same farmers and stock, shared three ways. First-come-first-served is averaged over 20 random arrival orders.")
    if st.button("Run comparison", disabled=not build_farmers(mode)):
        with st.spinner("Comparing..."):
            fs = build_farmers(mode)
            prepare(fs, stock, products, crops, districts, rules, predictor)
            st.session_state.comparison = {"metrics": compare(fs, stock, budget, products, crops, 20, 42, min_share),
                                           "signature": settings["signature"]}
    comp = st.session_state.comparison
    if comp:
        if comp["signature"] != settings["signature"]:
            st.info("Settings changed since this comparison. Run it again to update.")
        names = list(comp["metrics"])
        labels = ["FCFS", "No substitutes", "Full system"]
        st.caption("FCFS = first come, first served (today's method). No substitutes = our priority queue, but only DAP, urea and MOP.")
        m = [comp["metrics"][n] for n in names]
        c1, c2, c3 = st.columns(3)
        income = pd.DataFrame({"Method": labels, "Extra income (₹ lakh)": [round(x["extra_income_rs"] / 1e5, 1) for x in m]})
        c1.markdown("**Extra crop income (₹ lakh)**")
        c1.bar_chart(income, x="Method", y="Extra income (₹ lakh)", color=NAVY, sort=False, x_label="", y_label="₹ lakh")
        served = pd.DataFrame({"Method": labels, "Fully served": [round(x["full"]) for x in m],
                               "Partly served": [round(x["partial"]) for x in m],
                               "Nothing": [round(x["nothing"]) for x in m]})
        c2.markdown("**Farmers served**")
        c2.bar_chart(served, x="Method", y=["Fully served", "Partly served", "Nothing"],
                     color=[NAVY, MID, MAROON], sort=False, x_label="", y_label="crop requests")
        fair = pd.DataFrame({"Method": labels, "Small + marginal": [round(x["small_need_met"] * 100) for x in m],
                             "Other farmers": [round(x["other_need_met"] * 100) for x in m]})
        c3.markdown("**Average need met (%)**")
        c3.bar_chart(fair, x="Method", y=["Small + marginal", "Other farmers"], color=[NAVY, GREY],
                     stack=False, sort=False, x_label="", y_label="% of need")

# ================================================================ 5. SUMMARY
with tab_summary:
    res = st.session_state.results
    if not res:
        st.info("Share the stock on the **Distribute** tab first.")
    else:
        if res["signature"] != settings["signature"]:
            st.info("This summary is for the last distribution; settings have changed since.")
        s = summary_numbers(res)
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Extra crop income", f"₹{s['gain'] / 1e5:.1f} lakh")
        k2.metric("Fully served", s["full"], help="crop requests with ≥ 98% of their need")
        k3.metric("Partly served", s["partial"])
        k4.metric("With nothing", s["nothing"])
        k5.metric("₹ extra crop per ₹1 fertiliser", f"{s['gain'] / max(s['cost'], 1):.1f}")
        k6, k7, k8 = st.columns(3)
        k6.metric(f"Subsidy used (of ₹{res['start_budget']:,.0f})", f"₹{s['subsidy']:,.0f}")
        k7.metric("Waitlist", res["waitlist"].size())
        dap_used = res["start_stock"].get("DAP", 0) - res["state"].stock.get("DAP", 0)
        k8.metric(f"DAP used (of {res['start_stock'].get('DAP', 0):,.0f} kg)", f"{dap_used:,.0f} kg")

        g1, g2 = st.columns(2)
        by_class = {}
        for f in res["farmers"]:
            a = res["allocations"][f.farmer_id]
            row = by_class.setdefault(f.land_class, {p: 0.0 for p in ("DAP", "SSP", "NPK_12_32_16", "NPK_10_26_26")})
            for p in row:
                row[p] += a.products.get(p, 0)
        class_rows = []
        for c in ("marginal", "small", "other"):
            if c in by_class:
                class_rows.append({"Class": c, **by_class[c]})
        class_df = pd.DataFrame(class_rows)
        g1.markdown("**Phosphorus products by land class (kg)**")
        g1.bar_chart(class_df, x="Class", y=["DAP", "SSP", "NPK_12_32_16", "NPK_10_26_26"],
                     color=[NAVY, MID, MAROON, "#D9A6B0"], sort=False, x_label="", y_label="kg")
        used_rows = []
        for p in PRODUCTS:
            if res["start_stock"].get(p, 0) > 0:
                used = res["start_stock"][p] - res["state"].stock.get(p, 0)
                used_rows.append({"Product": p, "Used (%)": round(used / res["start_stock"][p] * 100)})
        g2.markdown("**Share of each product's stock used (%)**")
        g2.bar_chart(pd.DataFrame(used_rows), x="Product", y="Used (%)", color=NAVY, horizontal=True,
                     sort=False, x_label="", y_label="% used")

        st.subheader("Per farmer")
        st.dataframe(farmer_summary(res), hide_index=True, width="stretch",
                     column_config={"Need met (%)": st.column_config.ProgressColumn(
                         "Need met", format="%d%%", min_value=0, max_value=100)})

        st.subheader("Waitlist")
        positions = WL.waitlist_positions(res["waitlist"])
        if positions:
            wait_rows = []
            for f in res["farmers"]:
                if f.farmer_id in positions:
                    met = N.fraction_met(f.need, res["allocations"][f.farmer_id].delivered)
                    wait_rows.append({"Place": positions[f.farmer_id], "ID": f.farmer_id, "Name": f.name,
                                      "Crop": f.crop, "Need met (%)": round(met * 100)})
            wait_df = pd.DataFrame(wait_rows).sort_values("Place")
            st.dataframe(wait_df, hide_index=True, width="stretch")
        else:
            st.write("Nobody is waiting: every request got its full need.")

        d1, d2 = st.columns(2)
        d1.download_button("Download allocations (CSV)", results_table(res).to_csv(index=False),
                           "allocations.csv", "text/csv")
        d2.download_button("Download summary (text)", summary_text(res, res["settings"]),
                           "summary.txt", "text/plain")
