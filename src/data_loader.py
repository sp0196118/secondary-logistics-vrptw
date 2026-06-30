"""
src/data_loader.py - Load and validate all input CSV files
"""

import logging
import pandas as pd
from pathlib import Path
from typing import Dict

logger = logging.getLogger(__name__)


class DataLoader:
    """Loads all input CSV files, validates columns, and returns DataFrames."""

    REQUIRED_FILES = {
        "plants":           ("plants.csv",                   ["plant_id","opening_time_min","closing_time_min","queue_time_min","num_bays"]),
        "customers":        ("customers.csv",                ["customer_id","zone","opening_time_min","closing_time_min","queue_time_min"]),
        "vehicle_types":    ("vehicle_types.csv",            ["vehicle_type_id","weight_cap_mt","vol_cap_m3","speed_kmh","min_load_factor","max_load_factor"]),
        "vehicles":         ("vehicles.csv",                 ["vehicle_id","vehicle_type_id","plant_id","available"]),
        "materials":        ("materials.csv",                ["material_id","gross_weight_mt","gross_volume_m3","plant_id","ndp_per_mt"]),
        "orders":           ("orders.csv",                   ["order_id","delivery_line","plant_id","customer_id","material_id","delivery_qty_mt","delivery_date"]),
        "dist_pc":          ("distance_plant_customer.csv",  ["plant_id","customer_id","distance_km"]),
        "dist_cc":          ("distance_customer_customer.csv",["from_customer","to_customer","distance_km"]),
        "vt_plant":         ("vehicle_type_plant_params.csv",["plant_id","vehicle_type_id","loading_time_min","unloading_time_min","max_vehicles","max_stops","stop_radius_km","fixed_cost"]),
        "bays":             ("loading_bays.csv",             ["plant_id","bay_id"]),
        "costs":            ("cost_rates.csv",               ["plant_id","vehicle_type_id","customer_id","cost_per_km","cost_per_mt","cost_per_stop"]),
        "compatibility":    ("compatibility.csv",            ["plant_id","customer_id","vehicle_type_id","compatible"]),
        "zone_incompat":    ("zone_incompatibilities.csv",   ["plant_id","zone_a","zone_b"]),
        "max_splits":       ("customer_max_splits.csv",      ["customer_id","max_splits"]),
        "parameters":       ("parameters.csv",               ["parameter","value"]),
    }

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.data: Dict[str, pd.DataFrame] = {}

    def load_all(self) -> Dict[str, pd.DataFrame]:
        """Load every required CSV and return a keyed dictionary of DataFrames."""
        for key, (filename, required_cols) in self.REQUIRED_FILES.items():
            path = self.data_dir / filename
            if not path.exists():
                raise FileNotFoundError(f"Required data file not found: {path}")
            df = pd.read_csv(path)
            missing = set(required_cols) - set(df.columns)
            if missing:
                raise ValueError(f"{filename}: missing columns {missing}")
            self.data[key] = df
            logger.info("Loaded %s: %d rows", filename, len(df))

        self._validate()
        return self.data

    def _validate(self) -> None:
        """Cross-file referential integrity checks."""
        plant_ids   = set(self.data["plants"]["plant_id"])
        cust_ids    = set(self.data["customers"]["customer_id"])
        vtype_ids   = set(self.data["vehicle_types"]["vehicle_type_id"])
        mat_ids     = set(self.data["materials"]["material_id"])

        orders = self.data["orders"]
        assert set(orders["plant_id"]).issubset(plant_ids),    "Orders reference unknown plants"
        assert set(orders["customer_id"]).issubset(cust_ids),  "Orders reference unknown customers"
        assert set(orders["material_id"]).issubset(mat_ids),   "Orders reference unknown materials"

        vehs = self.data["vehicles"]
        assert set(vehs["vehicle_type_id"]).issubset(vtype_ids), "Vehicles reference unknown types"
        assert set(vehs["plant_id"]).issubset(plant_ids),        "Vehicles reference unknown plants"

        logger.info("Data validation passed.")

    def get_scalar_params(self) -> Dict[str, float]:
        """Return scalar parameters as a name→value dict."""
        params = self.data["parameters"]
        return {row["parameter"]: float(row["value"]) for _, row in params.iterrows()}
