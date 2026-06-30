"""
src/constraints_flow.py - Flow conservation and routing constraints

Constraints:
  (C1)  Flow conservation at each customer node for each vehicle
  (C2)  Depot departure: each active vehicle leaves depot exactly once
  (C3)  Depot return: each active vehicle returns to depot exactly once
  (C4)  Vehicle activation linking: y[n,c] ≤ u_act[n]
  (C5)  Customer visit linking: sum_c y[n,c] ≥ u_act[n] (if activated, visits ≥1)
  (C6)  Arc-visit linking: x[n,DEPOT,c] + sum_cx x[n,cx,c] = y[n,c]
  (C7)  Single entry / single exit per (vehicle, customer)
"""

import logging
import pyomo.environ as pyo

from src.sets import ModelSets
from src.parameters import ModelParameters
from src.variables import DEPOT

logger = logging.getLogger(__name__)


def add_flow_constraints(model: pyo.ConcreteModel,
                         sets: ModelSets,
                         params: ModelParameters) -> pyo.ConcreteModel:
    """Add all flow conservation constraints to model."""

    s  = sets
    pr = params

    # ── C1: Flow conservation at customer nodes ───────────────────────────
    # For each vehicle n and customer c:
    #   in-flow = out-flow  (vehicle either visits and leaves, or doesn't visit)
    #   ∑_{i} x[n,i,c] = ∑_{j} x[n,c,j]  for all n, c
    def flow_conservation_rule(m, n, c):
        in_flow  = pyo.quicksum(
            m.x[n, i, c]
            for i in ([DEPOT] + s.C)
            if i != c and (n, i, c) in m.arc_set
        )
        out_flow = pyo.quicksum(
            m.x[n, c, j]
            for j in (s.C + [DEPOT])
            if j != c and (n, c, j) in m.arc_set
        )
        return in_flow == out_flow
    model.con_flow_conservation = pyo.Constraint(
        s.N, s.C, rule=flow_conservation_rule,
        doc="C1: Flow in = flow out at each customer for each vehicle"
    )

    # ── C2: Depot departure (at most once per active vehicle) ─────────────
    # ∑_c x[n,DEPOT,c] = u_act[n]  for all n
    def depot_departure_rule(m, n):
        depart = pyo.quicksum(
            m.x[n, DEPOT, c]
            for c in s.C
            if (n, DEPOT, c) in m.arc_set
        )
        return depart == m.u_act[n]
    model.con_depot_departure = pyo.Constraint(
        s.N, rule=depot_departure_rule,
        doc="C2: Active vehicle leaves depot exactly once"
    )

    # ── C3: Depot return (at most once per active vehicle) ────────────────
    # ∑_c x[n,c,DEPOT] = u_act[n]  for all n
    def depot_return_rule(m, n):
        ret = pyo.quicksum(
            m.x[n, c, DEPOT]
            for c in s.C
            if (n, c, DEPOT) in m.arc_set
        )
        return ret == m.u_act[n]
    model.con_depot_return = pyo.Constraint(
        s.N, rule=depot_return_rule,
        doc="C3: Active vehicle returns to depot exactly once"
    )

    # ── C4: Visit-activation linking ──────────────────────────────────────
    # y[n,c] ≤ u_act[n]  for all n, c
    def visit_activation_rule(m, n, c):
        return m.y[n, c] <= m.u_act[n]
    model.con_visit_activation = pyo.Constraint(
        s.N, s.C, rule=visit_activation_rule,
        doc="C4: Can only visit customer if vehicle is activated"
    )

    # ── C5: Arc-visit linking (in-flow defines visit) ─────────────────────
    # ∑_i x[n,i,c] = y[n,c]  for all n, c
    def arc_visit_link_rule(m, n, c):
        in_flow = pyo.quicksum(
            m.x[n, i, c]
            for i in ([DEPOT] + s.C)
            if i != c and (n, i, c) in m.arc_set
        )
        return in_flow == m.y[n, c]
    model.con_arc_visit_link = pyo.Constraint(
        s.N, s.C, rule=arc_visit_link_rule,
        doc="C5: y[n,c] = total in-flow to customer c for vehicle n"
    )

    # ── C6: Single exit from each customer ───────────────────────────────
    # ∑_j x[n,c,j] = y[n,c]  for all n, c
    def arc_exit_link_rule(m, n, c):
        out_flow = pyo.quicksum(
            m.x[n, c, j]
            for j in (s.C + [DEPOT])
            if j != c and (n, c, j) in m.arc_set
        )
        return out_flow == m.y[n, c]
    model.con_arc_exit_link = pyo.Constraint(
        s.N, s.C, rule=arc_exit_link_rule,
        doc="C6: y[n,c] = total out-flow from customer c for vehicle n"
    )

    logger.info("Flow conservation constraints added.")
    return model
