# VRPTW Secondary Logistics Optimization

Production-quality MILP model for secondary sales delivery vehicle routing,
loading scheduling, and time-window-constrained dispatch. Built with Pyomo,
solved with free open-source solvers (HiGHS or CBC).

This project is a complete technical redesign of an internal Design
Document (v1.0). See `VRPTW_Technical_Review_and_Redesign_v2.docx` for the
full review table, mathematical formulation, and Big-M derivation.

---

## 1. Problem

Given a single distribution plant, a fleet of heterogeneous vehicles, and a
set of customer delivery line items (orders), determine:

- Which vehicle serves which delivery line (split deliveries allowed)
- The route sequence for each activated vehicle
- The loading bay and loading start time at the plant
- Arrival/departure times at each customer, respecting time windows

while minimizing fixed vehicle cost, freight (per-MT and per-km), dead
freight, stop charges, and non-delivery penalties.

This is a **Split-Delivery Vehicle Routing Problem with Time Windows
(SD-VRPTW)**, formulated as a Mixed-Integer Linear Program (MILP).

---

## 2. Installation

```bash
pip install -r requirements.txt
# requirements.txt: pyomo, highspy, pandas, numpy
```

For CBC instead of HiGHS:
```bash
# Linux
apt-get install -y coinor-cbc
# or via conda
conda install -c conda-forge coincbc
```

---

## 3. Folder Structure

```
vrptw_project/
├── README.md
├── requirements.txt
├── config.py                       # paths, solver settings, Big-M config
├── generate_data.py                # generates all dummy CSV inputs
├── main.py                         # CLI / Colab entry point
├── data/                           # input CSVs (15 files)
├── src/
│   ├── data_loader.py              # CSV loading + validation
│   ├── sets.py                     # builds all index sets
│   ├── parameters.py               # builds all parameter dicts, derives Big-M
│   ├── variables.py                # declares all Pyomo Var components
│   ├── objective.py                # 6-component objective function
│   ├── constraints_flow.py         # flow conservation, depot routing
│   ├── constraints_capacity.py     # demand, capacity, compatibility, zones
│   ├── constraints_time.py         # time windows, time propagation
│   ├── constraints_subtour.py      # MTZ subtour elimination
│   ├── solver.py                   # HiGHS/CBC solving with error handling
│   ├── results.py                  # solution extraction, CSV export
│   └── utils.py                    # logging, post-solve validation
├── notebooks/
│   └── VRPTW_Colab.ipynb           # 8-cell Google Colab notebook
├── outputs/                        # result CSVs (created on solve)
└── logs/                           # solve logs (created on solve)
```

---

## 4. Running the Model

### Generate data
```bash
python generate_data.py
```
Produces 15 CSV files: 1 plant, 15 customers, 4 vehicle types, 12 vehicles,
40 delivery lines, full distance matrices, compatibility, zones, costs.

### Solve
```bash
python main.py --solver highs --time-limit 300 --mip-gap 0.02
```

Options:
| Flag | Default | Description |
|---|---|---|
| `--solver` | `highs` | `highs` or `cbc` |
| `--time-limit` | `300` | seconds |
| `--mip-gap` | `0.02` | relative optimality gap (2%) |

### Google Colab
Open `notebooks/VRPTW_Colab.ipynb` in Colab. Cells install packages,
generate data, build the model, solve, and display results — all in
sequence, no manual file uploads required (re-create files via the cells
or upload the project as a zip first).

---

## 5. Input Files

| File | Purpose |
|---|---|
| `plants.csv` | Plant time windows, queue time, bay count |
| `customers.csv` | Customer time windows, zone assignment |
| `vehicle_types.csv` | Capacity (MT, m³), speed, load factors |
| `vehicles.csv` | Individual fleet units mapped to types/plants |
| `materials.csv` | SKU weight/volume density, non-delivery penalty rate |
| `orders.csv` | 40 delivery lines: plant, customer, material, quantity, due date |
| `distance_plant_customer.csv` | Plant→customer distance (km) |
| `distance_customer_customer.csv` | Customer→customer distance matrix |
| `vehicle_type_plant_params.csv` | Loading/unloading time, max stops, fixed cost |
| `loading_bays.csv` | Bay availability per plant |
| `cost_rates.csv` | Per-km, per-MT, per-stop freight rates |
| `compatibility.csv` | Vehicle-type × customer compatibility flags |
| `zone_incompatibilities.csv` | Zone pairs that cannot share a route |
| `customer_max_splits.csv` | Max number of vehicles per customer delivery |
| `parameters.csv` | Scalar values: current time, planning lead time, current date |

---

## 6. Output Files

Written to `outputs/` after a successful solve:

| File | Contents |
|---|---|
| `vehicle_routes.csv` | Full route string per active vehicle |
| `customer_sequence.csv` | Per-stop arrival/wait/departure times, on-time flag |
| `loading_schedule.csv` | Loading start/end and bay per vehicle |
| `bay_utilization.csv` | Vehicles scheduled per bay |
| `capacity_utilization.csv` | Load (MT) vs. capacity, utilization % |
| `fill_quantities.csv` | Fill qty per (vehicle, delivery line) |
| `split_deliveries.csv` | Lines served by more than one vehicle |
| `non_delivered_orders.csv` | Undelivered lines with penalty amount |
| `cost_breakdown.csv` | Fixed / per-km / stop / NDP / total cost |
| `solver_statistics.csv` | Status, objective, solve time, gap, vehicle count |

---

## 7. Model Assumptions

**Business:**
- Routing is planned against confirmed sales orders (inventory assumed available)
- Plant and customer queue times are uniform across vehicle types
- Vehicle speed is constant per type, independent of terrain/time of day
- Loading/unloading times are fixed per (plant, vehicle-type)
- Non-delivery penalty accrues only once a delivery is overdue (`CD > DD`)

**Mathematical:**
- All times are minutes-from-midnight; all weights in MT; all volumes in m³
- The depot is a virtual graph node distinct from the customer set
- Big-M values are derived from data (`BM_TIME = max(PCT) − min(POT)`)
- Subtour elimination uses Miller-Tucker-Zemlin (MTZ)
- The objective is strictly linear (bilinear terms were eliminated during
  redesign — see review item on dead-freight linearization)

---

## 8. Limitations

- Single depot per run (see Future Extensions for multi-depot)
- MTZ has a weaker LP relaxation than Single-Commodity-Flow (SCF); for
  50+ customer instances, consider switching `SUBTOUR_METHOD` in `config.py`
- No time-of-day traffic / variable speed modeling
- No driver working-hours / mandatory break constraints in this version
- Loading bay scheduling assumes strictly sequential (no parallel) loading
  per bay

---

## 9. Solver Options

- **HiGHS** (default, recommended): `pip install highspy`. Fast, free,
  actively maintained MIP solver.
- **CBC**: `apt-get install coinor-cbc`. Free alternative; generally
  slower than HiGHS on this problem class.
- Recommended MIP gap: 1–5% for production; the included dummy instance
  (12 vehicles, 15 customers, 40 lines → 4,680 variables, 8,801
  constraints) typically reaches a good feasible solution within 1–2
  minutes at a 5% gap.
- For infeasible models, check (in order): time window overlaps, vehicle
  availability vs. demand volume, minimum-load constraints vs. small
  orders, and compatibility/zone restrictions.

---

## 10. Future Improvements

- Multi-depot extension via a depot-selection binary `d[n,p]`
- Driver break / working-hours compliance constraints
- Rolling-horizon re-optimization for dynamic order arrival
- Time-of-day speed profiles from historical GPS data
- Column generation / set-partitioning for fleets beyond ~100 vehicles
- Single-Commodity-Flow subtour elimination for stronger LP bounds at scale

---

## 11. Code Quality

- PEP8-compliant, type-hinted, fully commented
- Modular: each constraint family lives in its own file
- Logging throughout via Python's `logging` module (`logs/vrptw.log`)
- Graceful handling of infeasible models (clear diagnostic messages)
- Post-solve numerical validator (`src/utils.validate_solution_feasibility`)
  re-checks weight capacity and time windows independent of the solver
