"""
src/parameters.py - Build all model parameters as lookup dictionaries

Every parameter here maps directly to the mathematical formulation.
"""

import logging
from typing import Dict, Tuple

import pandas as pd

from src.sets import ModelSets

logger = logging.getLogger(__name__)


class ModelParameters:
    """Loads and exposes every numerical parameter used in the model."""

    def __init__(self, data: Dict[str, pd.DataFrame], sets: ModelSets,
                 scalar_params: Dict[str, float]) -> None:
        self.data   = data
        self.sets   = sets
        self.scalar = scalar_params
        self._build()

    def _build(self) -> None:
        d  = self.data
        s  = self.sets
        sc = self.scalar

        # ── Scalar parameters ────────────────────────────────────────────
        self.CT: float = sc["current_time_min"]     # current time (min)
        self.PT: float = sc["planning_time_min"]    # planning lead time (min)
        self.CD: int   = int(sc["planning_date"])   # current date (integer)

        # ── Plant time parameters ─────────────────────────────────────────
        plants = d["plants"].set_index("plant_id")
        self.POT: Dict[str, float] = plants["opening_time_min"].to_dict()   # plant open
        self.PCT: Dict[str, float] = plants["closing_time_min"].to_dict()   # plant close
        self.PQT: Dict[str, float] = plants["queue_time_min"].to_dict()      # plant queue

        # ── Customer time parameters ──────────────────────────────────────
        custs = d["customers"].set_index("customer_id")
        self.COT: Dict[str, float] = custs["opening_time_min"].to_dict()    # cust open
        self.CCT: Dict[str, float] = custs["closing_time_min"].to_dict()    # cust close
        self.CQT: Dict[str, float] = custs["queue_time_min"].to_dict()      # cust queue

        # ── Material parameters ───────────────────────────────────────────
        mats = d["materials"].set_index("material_id")
        self.GW: Dict[str, float]  = mats["gross_weight_mt"].to_dict()      # MT per unit
        self.GV: Dict[str, float]  = mats["gross_volume_m3"].to_dict()      # m3 per unit
        # NDP indexed (plant, material)
        self.NDP: Dict[Tuple[str, str], float] = {}
        for _, row in d["materials"].iterrows():
            self.NDP[(row["plant_id"], row["material_id"])] = row["ndp_per_mt"]

        # ── Vehicle type parameters ───────────────────────────────────────
        vtypes = d["vehicle_types"].set_index("vehicle_type_id")
        self.WC: Dict[str, float]  = vtypes["weight_cap_mt"].to_dict()     # weight cap (MT)
        self.VC: Dict[str, float]  = vtypes["vol_cap_m3"].to_dict()        # volume cap (m3)
        self.SPD: Dict[str, float] = vtypes["speed_kmh"].to_dict()         # speed (km/h)

        # ── Vehicle-type × plant parameters ──────────────────────────────
        vtp = d["vt_plant"]
        self.LT:  Dict[Tuple[str, str], float] = {}  # loading time (p,v)
        self.ULT: Dict[Tuple[str, str], float] = {}  # unloading time (p,v)
        self.MV:  Dict[Tuple[str, str], int]   = {}  # max vehicles (p,v)
        self.MS:  Dict[Tuple[str, str], int]   = {}  # max stops (p,v)
        self.SR:  Dict[Tuple[str, str], float] = {}  # stop radius km (p,v)
        self.FC:  Dict[Tuple[str, str], float] = {}  # fixed cost (p,v)

        # Min/max load derived from vehicle type caps × factors
        self.LWL: Dict[Tuple[str, str], float] = {}  # min weight load (MT) (p,v)
        self.MWL: Dict[Tuple[str, str], float] = {}  # max weight load (MT) (p,v)
        self.MVL: Dict[Tuple[str, str], float] = {}  # max volume load (m3) (p,v)

        for _, row in vtp.iterrows():
            p, v = row["plant_id"], row["vehicle_type_id"]
            self.LT[(p, v)]  = float(row["loading_time_min"])
            self.ULT[(p, v)] = float(row["unloading_time_min"])
            self.MV[(p, v)]  = int(row["max_vehicles"])
            self.MS[(p, v)]  = int(row["max_stops"])
            self.SR[(p, v)]  = float(row["stop_radius_km"])
            self.FC[(p, v)]  = float(row["fixed_cost"])
            wc = vtypes.loc[v, "weight_cap_mt"]
            voc = vtypes.loc[v, "vol_cap_m3"]
            min_f = vtypes.loc[v, "min_load_factor"]
            max_f = vtypes.loc[v, "max_load_factor"]
            self.LWL[(p, v)] = wc * min_f
            self.MWL[(p, v)] = wc * max_f
            self.MVL[(p, v)] = voc * max_f

        # ── Distance parameters ───────────────────────────────────────────
        self.DIST_PC: Dict[Tuple[str, str], float] = {}
        for _, row in d["dist_pc"].iterrows():
            self.DIST_PC[(row["plant_id"], row["customer_id"])] = row["distance_km"]

        self.DIST_CC: Dict[Tuple[str, str], float] = {}
        for _, row in d["dist_cc"].iterrows():
            self.DIST_CC[(row["from_customer"], row["to_customer"])] = row["distance_km"]

        # ── Cost parameters ───────────────────────────────────────────────
        self.CPKM: Dict[Tuple[str, str, str], float] = {}   # (p,v,c)
        self.CPMT: Dict[Tuple[str, str, str], float] = {}   # (p,v,c)
        self.CPS:  Dict[Tuple[str, str, str], float] = {}   # (p,v,c)
        for _, row in d["costs"].iterrows():
            k = (row["plant_id"], row["vehicle_type_id"], row["customer_id"])
            self.CPKM[k] = float(row["cost_per_km"])
            self.CPMT[k] = float(row["cost_per_mt"])
            self.CPS[k]  = float(row["cost_per_stop"])

        # ── Big-M derivation ──────────────────────────────────────────────
        # BM_TIME: max possible planning window in minutes
        self.BM_TIME: float = max(self.PCT.values()) - min(self.POT.values())
        # BM_DIST: max distance in problem
        all_dists = list(self.DIST_PC.values()) + list(self.DIST_CC.values())
        self.BM_DIST: float = max(all_dists)

        logger.info(
            "Parameters built | BM_TIME=%.0f min | BM_DIST=%.1f km",
            self.BM_TIME, self.BM_DIST
        )
