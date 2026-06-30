"""
src/sets.py - Build all model sets from loaded data

Sets defined here correspond exactly to the mathematical formulation:

  P   - Plants (depots)
  C   - Customers
  N   - Vehicles (individual units)
  V   - Vehicle types
  M   - Materials
  O   - Orders
  L   - Delivery lines
  B   - Loading bays per plant
  Z   - Zones
  A   - Arcs (i,j) where i,j ∈ C ∪ {depot}
  INC_C(p) - Incompatible customer pairs for plant p
  INC_V(p,c) - Incompatible vehicle types for customer c at plant p
  INC_Z(p) - Incompatible zone pairs for plant p
"""

import logging
from typing import Dict, List, Set, Tuple, Any

import pandas as pd

logger = logging.getLogger(__name__)


class ModelSets:
    """Container for all index sets used in the VRPTW model."""

    def __init__(self, data: Dict[str, pd.DataFrame]) -> None:
        self.data = data
        self._build()

    def _build(self) -> None:
        d = self.data

        # Primary sets
        self.P: List[str] = d["plants"]["plant_id"].tolist()
        self.C: List[str] = d["customers"]["customer_id"].tolist()
        self.V: List[str] = d["vehicle_types"]["vehicle_type_id"].tolist()
        self.M: List[str] = d["materials"]["material_id"].tolist()
        self.Z: List[str] = d["customers"]["zone"].unique().tolist()

        # Loading bays per plant
        self.B: Dict[str, List[str]] = {
            p: d["bays"][d["bays"]["plant_id"] == p]["bay_id"].tolist()
            for p in self.P
        }

        # Vehicles per plant and per (plant, vehicle_type)
        vehs = d["vehicles"][d["vehicles"]["available"] == 1]
        self.N_p: Dict[str, List[str]] = {
            p: vehs[vehs["plant_id"] == p]["vehicle_id"].tolist()
            for p in self.P
        }
        self.N_pv: Dict[Tuple[str, str], List[str]] = {}
        for p in self.P:
            for v in self.V:
                mask = (vehs["plant_id"] == p) & (vehs["vehicle_type_id"] == v)
                self.N_pv[(p, v)] = vehs[mask]["vehicle_id"].tolist()

        # Vehicle type of each vehicle_id
        self.vtype_of: Dict[str, str] = dict(
            zip(vehs["vehicle_id"], vehs["vehicle_type_id"])
        )
        self.plant_of: Dict[str, str] = dict(
            zip(vehs["vehicle_id"], vehs["plant_id"])
        )

        # All vehicle ids
        self.N: List[str] = vehs["vehicle_id"].tolist()

        # Orders and delivery lines
        orders = d["orders"]
        self.O: List[str] = orders["order_id"].unique().tolist()
        self.L: List[str] = orders["delivery_line"].unique().tolist()

        # Delivery line lookup: line → (plant, customer, order, material, qty)
        self.line_info: Dict[str, Any] = {
            row["delivery_line"]: {
                "plant_id":      row["plant_id"],
                "customer_id":   row["customer_id"],
                "order_id":      row["order_id"],
                "material_id":   row["material_id"],
                "qty_mt":        row["delivery_qty_mt"],
                "delivery_date": int(row["delivery_date"]),
            }
            for _, row in orders.iterrows()
        }

        # Delivery lines per (plant, customer)
        self.L_pc: Dict[Tuple[str, str], List[str]] = {}
        for _, row in orders.iterrows():
            key = (row["plant_id"], row["customer_id"])
            self.L_pc.setdefault(key, []).append(row["delivery_line"])

        # Customer arcs: all ordered pairs (cx, cy) where cx ≠ cy
        self.CC_arcs: List[Tuple[str, str]] = [
            (r["from_customer"], r["to_customer"])
            for _, r in d["dist_cc"].iterrows()
        ]

        # Incompatible vehicle types per (plant, customer)
        compat = d["compatibility"]
        self.INC_V: Dict[Tuple[str, str], Set[str]] = {}
        inc = compat[compat["compatible"] == 0]
        for _, row in inc.iterrows():
            key = (row["plant_id"], row["customer_id"])
            self.INC_V.setdefault(key, set()).add(row["vehicle_type_id"])

        # Incompatible zone pairs per plant
        zi = d["zone_incompat"]
        self.INC_Z: Dict[str, Set[Tuple[str, str]]] = {}
        for _, row in zi.iterrows():
            self.INC_Z.setdefault(row["plant_id"], set()).add(
                (row["zone_a"], row["zone_b"])
            )
            self.INC_Z[row["plant_id"]].add((row["zone_b"], row["zone_a"]))

        # Zone of each customer
        self.zone_of: Dict[str, str] = dict(
            zip(d["customers"]["customer_id"], d["customers"]["zone"])
        )

        # Max splits per customer
        ms = d["max_splits"]
        self.max_splits: Dict[str, int] = dict(
            zip(ms["customer_id"], ms["max_splits"].astype(int))
        )

        logger.info(
            "Sets built: %d plants, %d customers, %d vehicles, %d vtypes, "
            "%d materials, %d delivery lines",
            len(self.P), len(self.C), len(self.N),
            len(self.V), len(self.M), len(self.L),
        )
