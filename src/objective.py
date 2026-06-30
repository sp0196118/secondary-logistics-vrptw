"""
src/objective.py - Build the complete objective function

Minimize:
  (1) Vehicle Fixed Cost       - activated vehicle fixed costs
  (2) Freight Per MT           - per-MT cost × vehicle capacity × route indicator
  (3) Dead Freight Per MT      - (capacity - actual load) × per-MT cost
  (4) Freight Per KM           - distance × per-km cost for every arc traversed
  (5) Stop Charges             - per-stop penalty beyond first delivery
  (6) Non-Delivery Penalty     - penalty for undelivered quantity × delay days
"""

import logging
from typing import Dict, Any

import pyomo.environ as pyo

from src.sets import ModelSets
from src.parameters import ModelParameters
from src.variables import DEPOT

logger = logging.getLogger(__name__)


def build_objective(model: pyo.ConcreteModel,
                    sets: ModelSets,
                    params: ModelParameters) -> pyo.ConcreteModel:
    """Attach minimisation objective to model."""

    s  = sets
    pr = params

    def obj_rule(m: pyo.ConcreteModel) -> pyo.Expression:

        # ── (1) Vehicle Fixed Cost ──────────────────────────────────────
        fixed_cost = pyo.quicksum(
            pr.FC[(s.plant_of[n], s.vtype_of[n])] * m.u_act[n]
            for n in s.N
        )

        # ── (2) Freight Per MT (full-truck rate × capacity) ─────────────
        # Assessed on activated vehicles that depart to at least one customer.
        # Per-MT rate × vehicle weight capacity × first arc from depot used.
        freight_mt = pyo.quicksum(
            pr.CPMT[(s.plant_of[n], s.vtype_of[n], c)]
            * pr.WC[s.vtype_of[n]]
            * m.x[n, DEPOT, c]
            for n in s.N
            for c in s.C
            if (n, DEPOT, c) in m.arc_set
        )

        # ── (3) Dead Freight Per MT ─────────────────────────────────────
        # Dead freight = (capacity - actual loaded weight) × per-MT rate.
        # NOTE: To keep the objective LINEAR (required by HiGHS/CBC MIP
        # solvers), dead freight is charged on the *vehicle-type* CPMT rate
        # at the plant (averaged across destination customers in
        # pre-processing per the source document's own stated convention:
        # "CPMT is a zone-level rate converted to customer level"). Because
        # CPMT is realistically near-uniform across customers served by the
        # same vehicle type from a given plant, we use the plant-level
        # average per-MT rate for vehicle type v. This avoids the bilinear
        # term CPMT[p,v,c] × u_act[n] × x[n,DEPOT,c], which is non-linear
        # (binary × binary × continuous) and unsupported by MIP solvers.
        avg_cpmt: Dict[str, float] = {}
        for v in s.V:
            rates = [pr.CPMT[k] for k in pr.CPMT if k[1] == v]
            avg_cpmt[v] = sum(rates) / len(rates) if rates else 0.0

        dead_freight_mt = pyo.quicksum(
            avg_cpmt[s.vtype_of[n]]
            * (
                pr.WC[s.vtype_of[n]] * m.u_act[n]
                - pyo.quicksum(
                    m.f[n, l]
                    for l in s.L
                    if (n, l) in m.fill_set
                )
            )
            for n in s.N
        )

        # ── (4) Freight Per KM ──────────────────────────────────────────
        # Depot → first customer arcs
        freight_km_depot = pyo.quicksum(
            pr.CPKM[(s.plant_of[n], s.vtype_of[n], c)]
            * pr.DIST_PC[(s.plant_of[n], c)]
            * m.x[n, DEPOT, c]
            for n in s.N
            for c in s.C
            if (n, DEPOT, c) in m.arc_set
            and (s.plant_of[n], c) in pr.DIST_PC
        )

        # Customer → customer arcs
        freight_km_cc = pyo.quicksum(
            pr.CPKM[(s.plant_of[n], s.vtype_of[n], cy)]
            * pr.DIST_CC[(cx, cy)]
            * m.x[n, cx, cy]
            for n in s.N
            for (cx, cy) in s.CC_arcs
            if (n, cx, cy) in m.arc_set
            and (cx, cy) in pr.DIST_CC
        )

        # ── (5) Stop Charges ────────────────────────────────────────────
        # Charged on every customer-to-customer arc (i.e., multi-stop)
        stop_charges = pyo.quicksum(
            pr.CPS[(s.plant_of[n], s.vtype_of[n], cy)]
            * m.x[n, cx, cy]
            for n in s.N
            for (cx, cy) in s.CC_arcs
            if (n, cx, cy) in m.arc_set
        )

        # ── (6) Non-Delivery Penalty ────────────────────────────────────
        # NDP per MT × undelivered qty × max(0, current_date - delivery_date)
        # Undelivered qty for line l = max(0, DQ_l - sum_n f[n,l])
        # We introduce penalty as: NDP × (DQ_l - sum_n f[n,l]) for overdue lines
        ndp_penalty = pyo.quicksum(
            pr.NDP.get((s.line_info[l]["plant_id"], s.line_info[l]["material_id"]), 0)
            * max(0, pr.CD - s.line_info[l].get("delivery_date", pr.CD))
            * (
                s.line_info[l]["qty_mt"]
                - pyo.quicksum(
                    m.f[n, l]
                    for n in s.N
                    if (n, l) in m.fill_set
                )
            )
            for l in s.L
        )

        return (fixed_cost + freight_mt + dead_freight_mt
                + freight_km_depot + freight_km_cc
                + stop_charges + ndp_penalty)

    model.OBJ = pyo.Objective(rule=obj_rule, sense=pyo.minimize)
    logger.info("Objective function built.")
    return model
