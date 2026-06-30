"""
generate_data.py - Realistic dummy data generator for VRPTW model
Produces all required CSV input files in the data/ directory.
Run: python generate_data.py
"""

import numpy as np
import pandas as pd
from pathlib import Path
import random
import math

random.seed(42)
np.random.seed(42)

DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(exist_ok=True)

# ── 1. Plants (Depots) ────────────────────────────────────────────────────
plants = pd.DataFrame([
    {
        "plant_id":    "P001",
        "plant_name":  "Central Depot Mumbai",
        "latitude":    19.0760,
        "longitude":   72.8777,
        "opening_time_min": 360,   # 06:00
        "closing_time_min": 1320,  # 22:00
        "queue_time_min":   20,
        "num_bays":    4,
    }
])
plants.to_csv(DATA_DIR / "plants.csv", index=False)

# ── 2. Customers ──────────────────────────────────────────────────────────
# 15 customers spread around Mumbai with realistic coords
cust_data = [
    ("C001","Andheri Distributor",    19.1136, 72.8697, "Z1", 480,  900,  15),
    ("C002","Borivali Retailer",      19.2307, 72.8567, "Z1", 540,  960,  15),
    ("C003","Dadar Whole-seller",     19.0178, 72.8478, "Z2", 420,  840,  20),
    ("C004","Thane Super-store",      19.2183, 72.9781, "Z2", 480,  900,  20),
    ("C005","Navi Mumbai Hub",        19.0330, 73.0297, "Z3", 540, 1020,  15),
    ("C006","Panvel Depot",           18.9894, 73.1175, "Z3", 600, 1080,  25),
    ("C007","Vashi Trade Centre",     19.0759, 73.0074, "Z3", 480,  960,  15),
    ("C008","Kalyan Branch",          19.2403, 73.1305, "Z4", 540, 1020,  20),
    ("C009","Dombivli Agent",         19.2183, 73.0878, "Z4", 480,  900,  15),
    ("C010","Ulhasnagar Store",       19.2167, 73.1500, "Z4", 420,  840,  20),
    ("C011","Vasai Distributor",      19.3641, 72.8395, "Z1", 600, 1080,  15),
    ("C012","Virar Outlet",           19.4647, 72.8114, "Z1", 540, 1020,  15),
    ("C013","Bhiwandi Warehouse",     19.2967, 73.0631, "Z4", 480,  960,  30),
    ("C014","Airoli Supermart",       19.1536, 72.9988, "Z3", 540,  960,  15),
    ("C015","Kurla Hub",              19.0726, 72.8792, "Z2", 420,  900,  15),
]
customers = pd.DataFrame(cust_data, columns=[
    "customer_id","customer_name","latitude","longitude","zone",
    "opening_time_min","closing_time_min","queue_time_min"
])
customers.to_csv(DATA_DIR / "customers.csv", index=False)

# ── 3. Vehicle Types ──────────────────────────────────────────────────────
vehicle_types = pd.DataFrame([
    # type, name, wt_cap_mt, vol_cap_m3, speed_kmh, min_load_pct, max_load_pct
    ("VT1","Mini Truck 1T",   1.0,  4.0,  40, 0.60, 1.00),
    ("VT2","LCV 2.5T",        2.5,  9.0,  45, 0.55, 1.00),
    ("VT3","Medium 5T",       5.0, 18.0,  50, 0.50, 1.00),
    ("VT4","Large Truck 10T", 10.0, 35.0, 55, 0.45, 1.00),
], columns=["vehicle_type_id","vehicle_type_name","weight_cap_mt","vol_cap_m3",
            "speed_kmh","min_load_factor","max_load_factor"])
vehicle_types.to_csv(DATA_DIR / "vehicle_types.csv", index=False)

# ── 4. Vehicles (fleet) ───────────────────────────────────────────────────
vehicle_rows = []
fleet = [
    ("VT1", 3), ("VT2", 4), ("VT3", 3), ("VT4", 2)
]
vid = 1
for vtype, count in fleet:
    for i in range(1, count + 1):
        vehicle_rows.append({
            "vehicle_id":       f"V{vid:03d}",
            "vehicle_type_id":  vtype,
            "plant_id":         "P001",
            "registration":     f"MH-{vid:04d}",
            "available":        1,
        })
        vid += 1
vehicles = pd.DataFrame(vehicle_rows)
vehicles.to_csv(DATA_DIR / "vehicles.csv", index=False)

# ── 5. Materials ──────────────────────────────────────────────────────────
materials = pd.DataFrame([
    ("M001","SKU-Beverage-500ml",  0.0005,  0.0006, "P001", 5000),
    ("M002","SKU-Snack-200g",      0.0002,  0.0003, "P001", 2000),
    ("M003","SKU-Dairy-1L",        0.0010,  0.0010, "P001", 4000),
    ("M004","SKU-Homecare-2kg",    0.0020,  0.0025, "P001", 3000),
    ("M005","SKU-Confect-100g",    0.0001,  0.0002, "P001", 2500),
], columns=["material_id","material_name","gross_weight_mt","gross_volume_m3",
            "plant_id","ndp_per_mt"])
materials.to_csv(DATA_DIR / "materials.csv", index=False)

# ── 6. Orders & Delivery Lines (40 lines) ────────────────────────────────
order_rows = []
order_ids  = [f"ORD{i:04d}" for i in range(1, 16)]
cust_ids   = [r[0] for r in cust_data]
mat_ids    = ["M001","M002","M003","M004","M005"]
line_id    = 1
for idx, (cid, oid) in enumerate(zip(cust_ids, order_ids)):
    n_lines = random.randint(2, 3)
    for _ in range(n_lines):
        if line_id > 40:
            break
        mat = random.choice(mat_ids)
        qty = round(random.uniform(0.1, 0.8), 3)   # MT
        dd  = 20250113 + random.randint(0, 2)   # due on/before planning date 20250115
        order_rows.append({
            "order_id":       oid,
            "delivery_line":  f"DL{line_id:04d}",
            "plant_id":       "P001",
            "customer_id":    cid,
            "material_id":    mat,
            "delivery_qty_mt": qty,
            "delivery_date":  dd,
        })
        line_id += 1
    if line_id > 40:
        break

# pad to exactly 40 lines if needed
while line_id <= 40:
    cid = random.choice(cust_ids)
    oid = f"ORD{line_id:04d}"
    mat = random.choice(mat_ids)
    qty = round(random.uniform(0.1, 0.5), 3)
    order_rows.append({
        "order_id":        oid,
        "delivery_line":   f"DL{line_id:04d}",
        "plant_id":        "P001",
        "customer_id":     cid,
        "material_id":     mat,
        "delivery_qty_mt": qty,
        "delivery_date":   20250114,
    })
    line_id += 1

orders = pd.DataFrame(order_rows)
orders.to_csv(DATA_DIR / "orders.csv", index=False)

# ── 7. Distance Matrix: Plant → Customer ─────────────────────────────────
plant_lat, plant_lon = 19.0760, 72.8777

def haversine(lat1, lon1, lat2, lon2):
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * \
        math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
    return R * 2 * math.asin(math.sqrt(a))

dm_pc_rows = []
for _, crow in customers.iterrows():
    d = haversine(plant_lat, plant_lon, crow.latitude, crow.longitude)
    dm_pc_rows.append({
        "plant_id":    "P001",
        "customer_id": crow.customer_id,
        "distance_km": round(d * 1.25, 2),   # road factor 1.25
    })
dm_plant_cust = pd.DataFrame(dm_pc_rows)
dm_plant_cust.to_csv(DATA_DIR / "distance_plant_customer.csv", index=False)

# ── 8. Customer-to-Customer Distance Matrix ───────────────────────────────
cc_rows = []
for _, r1 in customers.iterrows():
    for _, r2 in customers.iterrows():
        if r1.customer_id != r2.customer_id:
            d = haversine(r1.latitude, r1.longitude, r2.latitude, r2.longitude)
            cc_rows.append({
                "from_customer": r1.customer_id,
                "to_customer":   r2.customer_id,
                "distance_km":   round(d * 1.25, 2),
            })
dm_cc = pd.DataFrame(cc_rows)
dm_cc.to_csv(DATA_DIR / "distance_customer_customer.csv", index=False)

# ── 9. Vehicle-Type Plant Parameters ─────────────────────────────────────
vt_plant_rows = []
loading_times  = {"VT1": 30, "VT2": 45, "VT3": 60, "VT4": 90}
unload_times   = {"VT1": 20, "VT2": 30, "VT3": 45, "VT4": 60}
max_stops      = {"VT1":  3, "VT2":  4, "VT3":  5, "VT4":  6}
stop_radius    = {"VT1": 15, "VT2": 20, "VT3": 30, "VT4": 40}
max_vehicles   = {"VT1":  3, "VT2":  4, "VT3":  3, "VT4":  2}

for vt in ["VT1","VT2","VT3","VT4"]:
    vt_plant_rows.append({
        "plant_id":          "P001",
        "vehicle_type_id":   vt,
        "loading_time_min":  loading_times[vt],
        "unloading_time_min": unload_times[vt],
        "max_vehicles":      max_vehicles[vt],
        "max_stops":         max_stops[vt],
        "stop_radius_km":    stop_radius[vt],
        "fixed_cost":        {"VT1":80,"VT2":120,"VT3":160,"VT4":220}[vt],
    })
vt_plant = pd.DataFrame(vt_plant_rows)
vt_plant.to_csv(DATA_DIR / "vehicle_type_plant_params.csv", index=False)

# ── 10. Loading Bays ──────────────────────────────────────────────────────
bays = pd.DataFrame([
    {"plant_id":"P001","bay_id":f"B{i}","bay_name":f"Bay {i}","active":1}
    for i in range(1, 5)
])
bays.to_csv(DATA_DIR / "loading_bays.csv", index=False)

# ── 11. Cost Rates ────────────────────────────────────────────────────────
cost_rows = []
cpkm  = {"VT1": 12, "VT2": 18, "VT3": 25, "VT4": 40}
cpmt  = {"VT1": 80, "VT2": 60, "VT3": 45, "VT4": 35}
cps   = {"VT1": 30, "VT2": 40, "VT3": 50, "VT4": 60}
for _, crow in customers.iterrows():
    for vt in ["VT1","VT2","VT3","VT4"]:
        cost_rows.append({
            "plant_id":       "P001",
            "vehicle_type_id": vt,
            "customer_id":    crow.customer_id,
            "cost_per_km":    cpkm[vt],
            "cost_per_mt":    cpmt[vt],
            "cost_per_stop":  cps[vt],
        })
costs = pd.DataFrame(cost_rows)
costs.to_csv(DATA_DIR / "cost_rates.csv", index=False)

# ── 12. Vehicle Compatibility ─────────────────────────────────────────────
# Some small customers only allow small/medium vehicles
compat_rows = []
small_only = {"C006", "C010", "C012"}   # remote/narrow access
for _, crow in customers.iterrows():
    for vt in ["VT1","VT2","VT3","VT4"]:
        if crow.customer_id in small_only and vt == "VT4":
            compat_rows.append({"plant_id":"P001","customer_id":crow.customer_id,
                                 "vehicle_type_id":vt,"compatible":0})
        else:
            compat_rows.append({"plant_id":"P001","customer_id":crow.customer_id,
                                 "vehicle_type_id":vt,"compatible":1})
compat = pd.DataFrame(compat_rows)
compat.to_csv(DATA_DIR / "compatibility.csv", index=False)

# ── 13. Zone Incompatibilities ────────────────────────────────────────────
# A vehicle cannot serve Z1+Z3 or Z1+Z4 in the same trip (far apart)
zone_incompat = pd.DataFrame([
    {"plant_id":"P001","zone_a":"Z1","zone_b":"Z3"},
    {"plant_id":"P001","zone_a":"Z1","zone_b":"Z4"},
])
zone_incompat.to_csv(DATA_DIR / "zone_incompatibilities.csv", index=False)

# ── 14. Max Splits per Customer ───────────────────────────────────────────
splits = pd.DataFrame([
    {"customer_id": cid, "max_splits": random.randint(1, 2)}
    for cid in cust_ids
])
splits.to_csv(DATA_DIR / "customer_max_splits.csv", index=False)

# ── 15. Parameters summary (scalars) ─────────────────────────────────────
params = pd.DataFrame([
    {"parameter":"current_time_min",   "value": 420,  "description":"Current planning start (07:00)"},
    {"parameter":"planning_time_min",  "value":  60,  "description":"Time for indent + vehicle reporting"},
    {"parameter":"planning_date",      "value": 20250115, "description":"Today's date (integer)"},
])
params.to_csv(DATA_DIR / "parameters.csv", index=False)

print("✅ All data files generated in data/")
for f in sorted(DATA_DIR.glob("*.csv")):
    df = pd.read_csv(f)
    print(f"   {f.name:<45} {len(df):>4} rows")
