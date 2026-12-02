# Crop Recommendation & Fair Resource Allocation System

**Problem (statement 13):** agriculture departments hand out limited fertiliser and subsidy
without prioritisation or optimisation, which causes wastage or leaves critical needs unmet.

**What this program does** (terminal only):

1. **Recommends crops** that suit each farmer's soil and climate **and** can be supported with the fertiliser actually in stock.
2. **Works out each farmer's real need**, adjusted for their soil (ML estimate if there's no soil test).
3. **Shares fertiliser and subsidy fairly**, using a priority heap: expected extra income per rupee × a small-farmer bonus.
4. **Uses substitutes when DAP runs out** (SSP, NPK mixes). A knapsack DP picks the cheapest mix.
5. **Keeps a waitlist** that is served automatically when new stock arrives.
6. **Explains every decision** in one line.
7. **Compares itself with first-come-first-served (FCFS)** to show it's better.

**Novelty:** crop advice usually ignores whether fertiliser is available, and allocation is usually done by hand or FCFS.
This system links the two and adds substitutes and explanations.

---

## Quick start

```bash
pip install -r requirements.txt
python main.py setup          # download real data (~15 MB), make practice data, train the 3 ML models
```

### Easiest way: the menu

```bash
python main.py
```

```
===== Fair Fertiliser Sharing =====
1. Register farmers
2. Show registered farmers
3. Distribute stock (government)
4. New stock arrives (restock the waitlist)
5. Compare with first-come-first-served (60 demo farmers)
6. Check our order against brute force (demo farmers)
7. Train the ML models
0. Exit
Choose an option:
```

Type a number, answer the questions, and you come back to the menu. Ctrl+C cancels the current step.
The commands below do the same things without the menu.

### Main flow: farmers register, then the government distributes

```bash
python main.py register --reset   # start a season; each farmer types their profile,
                                  # sees the top 3 crops and picks one or more
python main.py farmers            # who has registered so far
python main.py distribute --stock my_stock.csv   # government shares the stock among them
python main.py restock DAP 500    # new stock arrives -> serve the waitlist
```

What a farmer sees:

```
========== Farmer 2: profile ==========
Name: Sunita Devi
District: (numbered list) ... 9
Village: Dabwali
Total land (acres): 6
Do you have a Soil Health Card? (y/n): y   -> N, P, K, pH

Top crops for 6 acres in Sirsa, kharif:
   1. pigeonpeas   score 0.25   good soil/climate fit; its fertiliser is in good supply
      fertiliser for all your land: DAP 211 kg, urea 23 kg
   2. mothbeans    score 0.12   fair soil/climate fit; its fertiliser is in good supply
   3. rice         score 0.12   fair soil/climate fit; its fertiliser is in good supply

Choose crop number(s), e.g. 1 or 1,3: 1,2
Acres of pigeonpeas (up to 5.9): 4        -> mothbeans gets the other 2
```

Each chosen crop is saved as its own request (`F002-1`, `F002-2`) in
`output/registered_farmers.csv`; the small-farmer class uses the farmer's whole farm.
`distribute` prints the allocation, a per-farmer summary, and saves `output/allocations.csv`.

### Dashboard

```bash
python main.py train              # once, if the models are not trained yet
streamlit run dashboard.py        # opens in the browser
```

Five tabs, in the order you use them:

1. **Stock & Settings**: pick a demo scenario (DAP shortage, small stock, plenty of stock) or type your own stock and subsidy budget; choose demo farmers, your own farmers or both; set the fairness floor.
2. **Farmers**: the 60 demo farmers, plus a form to add your own: it shows the top 3 crops with the fertiliser each needs, and the farmer picks one or more and splits the land.
3. **Distribute**: share the stock (rank, products, % of need met, subsidy, reason for every request); restock to serve the waitlist.
4. **Compare**: first come first served vs our method, on the same farmers and stock.
5. **Summary**: headline numbers, charts, per-farmer table, waitlist, and CSV / text downloads.

The dashboard calls the same code as the terminal program, so the numbers match.

### Other commands (sample season of 60 farmers)

```bash
python main.py recommend      # top 3 crops per farmer
python main.py allocate       # share stock + subsidy, save output/allocations.csv
python main.py restock DAP 1000            # new stock arrives -> serve the waitlist
python main.py compare        # full system vs first-come-first-served
python main.py check          # brute-force check of the greedy heap order
python -m pytest -q           # tests
```

Use your own files with `python main.py allocate my_farmers.csv my_stock.csv`
(same columns as `data/sample/`). `--min-share 0` turns off the fairness floor (default 25%).

## Results on the sample season (60 farmers, DAP short)

| Measure | FCFS (today) | Priority, no substitutes | **Full system** |
|---|---|---|---|
| Extra income created | ₹8.3 lakh | ₹12.1 lakh | **₹17.1 lakh** |
| Farmers fully served | 19 | 18 | **34** |
| Farmers with nothing | 37 | 0 | **0** |
| Avg need met: small + marginal | 37% | 57% | **76%** |
| Wasted nutrients (kg above need) | 395 | 131 | 182 |

Brute-force check: on groups of 6 farmers, the heap's order reaches **73–100%** of the best possible order.
Greedy is good but not perfect, because of diminishing returns (see notebook 04).

---

## How it works

```
farmers.csv + stock.csv
   │
   ├─ ML 2: soil estimate (if no soil test) ──► need = dose × soil adjustment × area
   ├─ ML 1: crop fit + ML 3: yield level ─────► top-3 crops (heap), chosen crop
   └─ ML 3: yield level + response curve ─────► extra income → priority score
                     │
   Max-heap allocation (round 1: everyone up to 25%, round 2: top up by priority)
      ├─ DAP first → if it runs out, knapsack DP picks substitutes
      └─ not enough → waitlist (max-heap) ◄── restock
                     │
   explanation per farmer → terminal table + output/allocations.csv
```

### Where ML is used

| Model | File | Data | Result |
|---|---|---|---|
| Crop fit (Random Forest) | `ml/train_crop_model.py` | `crop_recommendation.csv` (**real**, public) | 99.5% accuracy, but the data is very clean, so don't over-trust it (notebook 01) |
| Soil estimate (k-nearest neighbours) | `ml/train_soil_model.py` | `soil_samples_SYNTHETIC.csv` | about equal to the district average on this practice data (notebook 02) |
| Yield level (XGBoost) | `ml/train_yield_model.py` | `crop_production.csv` (**real**, Haryana 1997–2012) + IMD monsoon rainfall (**real**) | 15.3% error vs 16.3% for the 3-year-average baseline on 2008–12. A small gain; see notebook 03 for the full story |

### Where DSA is used

| Structure | File | Job |
|---|---|---|
| Max-heap (hand-written) | `utils/ranking.py` | serving order, waitlist, top-3 crops |
| Knapsack DP (hand-written) | `utils/knapsack.py` | cheapest substitute mix when DAP runs out |
| Queue (hand-written linked list) | `utils/queue.py` | first-come-first-served baseline |
| Python `sorted()` (built-in, stable) | `core/report.py` | ranking in reports |
| Hash maps (dict) | `core/loader.py` | O(1) lookup of crops, products, farmers |
| Greedy + brute force | `core/allocate.py`, `eval/brute_force.py` | allocation, and checking how good it is |

---

## What takes time (measured on the sample: 60 farmers)

| Step | Time | Grows with | Note |
|---|---|---|---|
| `python main.py train` (all 3 models) | ~7 s | dataset size | one-time. The Random Forest with 5-fold cross-validation is the slowest part |
| Loading the 3 saved models | ~0.7 s | — | every run |
| **ML predictions in `prepare`** | **~1.4 s** | farmers × crops | **biggest cost per run.** One `predict` call per farmer per crop (60 crop-fit + 420 yield calls). Fine for hundreds of farmers; for thousands, predict all farmers in one batch call |
| Allocation (heap + knapsack DP) | ~0.17 s | farmers × (bags × need) | the DP is `bags × T` per farmer; even a large farm (150 kg P) takes ~0.03 s |
| `compare` | ~3 s | farmers × FCFS orders | runs FCFS 20 times plus our method twice |
| **`check` (brute force)** | **~9 s** | **n! orders** | 6 farmers = 720 orders; 8 = 40,320 (minutes); 10 = 3.6 million (hours). Only for testing |
| Running all 4 notebooks | ~20 s | — | — |

## Data sources (all downloaded by `python data/download.py`)

| File | What | Source |
|---|---|---|
| `crop_recommendation.csv` | soil + climate → crop (2,200 rows) | Kaggle *Crop Recommendation Dataset*, GitHub mirror |
| `crop_production.csv` | district crop area and production, India 1997–2015 (246,091 rows) | data.gov.in via Kaggle *Crop Production in India*, GitHub mirror (not committed: 15 MB) |
| `rainfall_haryana_monsoon.csv` | IMD June–September rain, Haryana subdivision, 1901–2021 | Kaggle *rainfall-india*, via the CRAN package IndiAPIs (needs `pyreadr` to convert) |

## Honest limits

- **Soil data is practice data:** soil samples are **synthetic** (`soil_samples_SYNTHETIC.csv`), because Soil Health Card data couldn't be downloaded automatically. Same columns as the real data, so it can be swapped in later.
  Where to get real soil data (needs a browser; these sites are blocked from the build environment):
  [Dataful: Haryana Soil Health Card, village level](https://dataful.in/datasets/24068/) (N, P, K in kg/ha with coordinates),
  [AIKosh: national SHC dataset](https://aikosh.indiaai.gov.in/home/datasets/details/shc_dataset.html),
  [India Data Portal: Soil Nutrient Analysis](https://ckandev.indiadataportal.com/dataset/soil-health-card).
- **Yield data stops in 2012** for Haryana, so "recent yield" means 2010–2012 levels. Rainfall is one number per year for the whole state, so the ML gain from it is small.
- **Sample farmers are made up:** real farmer records aren't public. Doses, prices (≈ MSP 2025-26) and nutrient contents follow real figures.
- **Crop dataset:** it has no wheat or mustard and doesn't match Haryana's climate well (e.g. cotton is rarely recommended), and its units are unclear. Notebook 01 shows this.
- **Response curve is assumed:** fertiliser response uses a standard quadratic-plateau curve, not field trials.
- **Substitutes match nutrients:** SSP and DAP behave a little differently in soil. The tool matches N, P and K, which is the standard advice.

## Folder structure

```
main.py              terminal menu + commands
data/
  download.py        downloads the 3 real datasets
  generate_synthetic.py   practice soil + yield data
  tables/            crops, products, districts, subsidy rules
  sample/            sample farmers + stock (generate.py makes them)
  raw/               datasets
ml/                  3 training scripts + predict.py (one place to ask ML) + saved/
utils/               ranking (max-heap), queue, knapsack: all hand-written
core/                loader, register, need, recommend, pipeline, substitute, allocate, waitlist, explain, report
eval/                fcfs, compare, brute_force
notebooks/           01–04 EDA and results
tests/               DSA checked against brute force; allocation rules
```
