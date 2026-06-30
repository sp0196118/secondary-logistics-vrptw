"""
src/constraints_subtour.py - Subtour elimination via Miller-Tucker-Zemlin (MTZ)

The MTZ formulation introduces an auxiliary position variable q[n,c] ∈ [1, |C|]
representing the visit sequence index of customer c on vehicle n's route.

Constraint:
  q[n,cx] - q[n,cy] + |C| × x[n,cx,cy] ≤ |C| - 1
  for all n, (cx,cy) ∈ CC_arcs (customer→customer arcs only)

This prevents sub-tours not involving the depot.
"""

import logging
import pyomo.environ as pyo

from src.sets import ModelSets
from src.parameters import ModelParameters
from src.variables import DEPOT

logger = logging.getLogger(__name__)


def add_subtour_constraints(model: pyo.ConcreteModel,
                             sets: ModelSets,
                             params: ModelParameters) -> pyo.ConcreteModel:
    s  = sets
    nc = len(s.C)

    # ── MTZ position bounds ───────────────────────────────────────────────
    # q[n,c] ∈ [1, nc] when y[n,c]=1; = 0 when y[n,c]=0
    # Already bounded in variable declaration; add lower bound link:
    def q_lb_rule(m, n, c):
        return m.q[n, c] >= m.y[n, c]
    model.con_q_lb = pyo.Constraint(
        s.N, s.C, rule=q_lb_rule,
        doc="MTZ: q[n,c] ≥ 1 if customer c is visited"
    )

    def q_ub_rule(m, n, c):
        return m.q[n, c] <= nc * m.y[n, c]
    model.con_q_ub = pyo.Constraint(
        s.N, s.C, rule=q_ub_rule,
        doc="MTZ: q[n,c] = 0 if customer c is not visited"
    )

    # ── MTZ subtour elimination ───────────────────────────────────────────
    # q[n,cx] - q[n,cy] + nc × x[n,cx,cy] ≤ nc - 1
    # for all n, (cx,cy) in CC_arcs
    def mtz_rule(m, n, cx, cy):
        if (n, cx, cy) not in m.arc_set:
            return pyo.Constraint.Skip
        return (m.q[n, cx] - m.q[n, cy]
                + nc * m.x[n, cx, cy]) <= nc - 1
    mtz_idx = [(n, cx, cy) for n in s.N for (cx, cy) in s.CC_arcs
               if (n, cx, cy) in model.arc_set]
    model.con_mtz = pyo.Constraint(
        mtz_idx, rule=mtz_rule,
        doc="MTZ subtour elimination: prevents sub-cycles among customers"
    )

    logger.info("MTZ subtour elimination constraints added (%d constraints).",
                len(mtz_idx))
    return model
