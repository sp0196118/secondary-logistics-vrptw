"""
src/constraints_time.py - Time window and time propagation constraints

Constraints:
  (C17) Loading start ≥ max(CT + PT + PQT, POT + PQT)
  (C18) Loading must complete before plant closing: t_load + LT ≤ PCT
  (C19) Bay assignment: exactly one bay per activated vehicle
  (C20) Loading bay capacity: at most one vehicle loads per bay at a time
        (handled via sequence variable sq)
  (C21) Loading sequence ordering: t_load[ny,b] ≥ t_load[nx,b] + LT[vx] × sq[nx,ny,b]
  (C22) Arrival time at first customer (from depot via plant)
  (C23) Arrival time propagation: customer → next customer
  (C24) Customer time window (lower bound): t_arr ≥ COT + CQT
  (C25) Customer time window (upper bound): t_arr + ULT ≤ CCT
  (C26) Waiting time: t_wait = max(0, COT + CQT - t_arr)
  (C27) Departure time at customer: t_dep = t_arr + t_wait + ULT
  (C28) Vehicle route duration ≤ planning horizon
"""

import logging
import pyomo.environ as pyo

from src.sets import ModelSets
from src.parameters import ModelParameters
from src.variables import DEPOT

logger = logging.getLogger(__name__)


def add_time_constraints(model: pyo.ConcreteModel,
                         sets: ModelSets,
                         params: ModelParameters) -> pyo.ConcreteModel:
    s  = sets
    pr = params
    BM = pr.BM_TIME   # Big-M for time constraints

    # ── C17a: Loading start ≥ CT + PT + PQT ──────────────────────────────
    def load_start_plan_rule(m, n, b):
        p = s.plant_of[n]
        if (n, b) not in m.bay_set:
            return pyo.Constraint.Skip
        return m.t_load[n, b] >= (pr.CT + pr.PT + pr.PQT[p]) * m.z_bay[n, b]
    model.con_load_start_plan = pyo.Constraint(
        model.bay_set, rule=load_start_plan_rule,
        doc="C17a: Loading start ≥ planning lead time + queue"
    )

    # ── C17b: Loading start ≥ POT + PQT ──────────────────────────────────
    def load_start_open_rule(m, n, b):
        p = s.plant_of[n]
        if (n, b) not in m.bay_set:
            return pyo.Constraint.Skip
        return m.t_load[n, b] >= (pr.POT[p] + pr.PQT[p]) * m.z_bay[n, b]
    model.con_load_start_open = pyo.Constraint(
        model.bay_set, rule=load_start_open_rule,
        doc="C17b: Loading start ≥ plant opening time + queue"
    )

    # ── C18: Loading completion before plant closing ───────────────────────
    # t_load[n,b] + LT[p,v] × z_bay[n,b] ≤ PCT[p]
    def load_end_rule(m, n, b):
        p = s.plant_of[n]
        v = s.vtype_of[n]
        return m.t_load[n, b] + pr.LT[(p, v)] * m.z_bay[n, b] <= pr.PCT[p]
    model.con_load_end = pyo.Constraint(
        model.bay_set, rule=load_end_rule,
        doc="C18: Vehicle must finish loading before plant closes"
    )

    # ── C19: Each activated vehicle uses exactly one bay ─────────────────
    def bay_assign_rule(m, n):
        p = s.plant_of[n]
        return pyo.quicksum(
            m.z_bay[n, b] for b in s.B[p] if (n, b) in m.bay_set
        ) == m.u_act[n]
    model.con_bay_assign = pyo.Constraint(
        s.N, rule=bay_assign_rule,
        doc="C19: Activated vehicle gets exactly one bay; inactive gets none"
    )

    # ── C20: Loading sequence: if ny loads after nx at same bay ───────────
    # t_load[ny,b] ≥ t_load[nx,b] + LT[p,vx] - BM*(1 - sq[nx,ny,b])
    # sq[nx,ny,b] + sq[ny,nx,b] ≥ z_bay[nx,b] + z_bay[ny,b] - 1  (order forced)
    def seq_time_rule(m, nx, ny, b):
        p  = s.plant_of[nx]
        vx = s.vtype_of[nx]
        return (m.t_load[ny, b]
                >= m.t_load[nx, b] + pr.LT[(p, vx)]
                   - BM * (1 - m.sq[nx, ny, b]))
    model.con_seq_time = pyo.Constraint(
        model.seq_set, rule=seq_time_rule,
        doc="C20: If ny loads after nx at same bay, time must be sequenced"
    )

    # Symmetry breaking: exactly one order between each pair sharing a bay
    def seq_order_rule(m, nx, ny, b):
        if (nx, ny, b) not in m.seq_set:
            return pyo.Constraint.Skip
        # If both use bay b, one must be after the other
        return m.sq[nx, ny, b] + m.sq.get((ny, nx, b), 0) >= \
               m.z_bay[nx, b] + m.z_bay[ny, b] - 1
    # Build explicit set for this constraint
    seq_order_idx = list(model.seq_set)
    def seq_order_rule2(m, nx, ny, b):
        rev = (ny, nx, b)
        sq_rev = m.sq[rev] if rev in m.seq_set else 0
        return m.sq[nx, ny, b] + sq_rev >= m.z_bay[nx, b] + m.z_bay[ny, b] - 1
    model.con_seq_order = pyo.Constraint(
        model.seq_set, rule=seq_order_rule2,
        doc="C20b: One of the two sequence orderings must hold when sharing bay"
    )

    # ── C21: t_load linked to u_act via Big-M ────────────────────────────
    # t_load[n,b] ≤ BM × z_bay[n,b]
    def load_bigm_rule(m, n, b):
        return m.t_load[n, b] <= BM * m.z_bay[n, b]
    model.con_load_bigm = pyo.Constraint(
        model.bay_set, rule=load_bigm_rule,
        doc="C21: Loading time is 0 if bay not assigned"
    )

    # ── C22: Arrival at first customer (depot → c) ────────────────────────
    # t_arr[n,c] ≥ t_load[n,b] + LT[p,v] + DIST_PC[p,c]/SPD[v]*60 + CQT[c]
    #            - BM*(1 - x[n,DEPOT,c]) - BM*(1 - z_bay[n,b])
    # (Must hold for the actual bay assigned, hence Big-M on inactive bay)
    def arr_first_rule(m, n, c):
        p = s.plant_of[n]
        v = s.vtype_of[n]
        dist = pr.DIST_PC.get((p, c), 0)
        travel = dist / max(pr.SPD[v], 1) * 60  # km/(km/h) * 60 = minutes
        rhs = travel + pr.CQT[c]
        # Sum over bays with Big-M relaxation when bay not used
        bay_load = pyo.quicksum(
            m.t_load[n, b] + pr.LT[(p, v)] * m.z_bay[n, b]
            - BM * (1 - m.z_bay[n, b])
            for b in s.B[p]
            if (n, b) in m.bay_set
        )
        return m.t_arr[n, c] >= bay_load + rhs - BM * (1 - m.x[n, DEPOT, c])
    model.con_arr_first = pyo.Constraint(
        s.N, s.C, rule=arr_first_rule,
        doc="C22: Arrival at first customer accounts for loading + travel time"
    )

    # ── C23: Arrival propagation between customers ────────────────────────
    # t_arr[n,cy] ≥ t_dep[n,cx] + DIST_CC[cx,cy]/SPD[v]*60 + CQT[cy]
    #             - BM*(1 - x[n,cx,cy])
    def arr_prop_rule(m, n, cx, cy):
        if cx == cy:
            return pyo.Constraint.Skip
        if (n, cx, cy) not in m.arc_set:
            return pyo.Constraint.Skip
        v    = s.vtype_of[n]
        dist = pr.DIST_CC.get((cx, cy), 0)
        travel = dist / max(pr.SPD[v], 1) * 60
        return (m.t_arr[n, cy]
                >= m.t_dep[n, cx] + travel + pr.CQT[cy]
                   - BM * (1 - m.x[n, cx, cy]))
    arr_prop_idx = [(n, cx, cy) for n in s.N for (cx, cy) in s.CC_arcs
                    if (n, cx, cy) in model.arc_set]
    model.con_arr_prop = pyo.Constraint(
        arr_prop_idx, rule=arr_prop_rule,
        doc="C23: Arrival at cy ≥ departure from cx + travel + queue"
    )

    # ── C24: Customer time window lower bound ─────────────────────────────
    # t_arr[n,c] ≥ (COT[c] + CQT[c]) × y[n,c]  -- but better:
    # t_arr[n,c] ≥ COT[c] + CQT[c] - BM*(1 - y[n,c])
    def tw_lb_rule(m, n, c):
        return (m.t_arr[n, c]
                >= pr.COT[c] + pr.CQT[c] - BM * (1 - m.y[n, c]))
    model.con_tw_lb = pyo.Constraint(
        s.N, s.C, rule=tw_lb_rule,
        doc="C24: Arrival at customer ≥ opening + queue time"
    )

    # ── C25: Customer time window upper bound ─────────────────────────────
    # t_arr[n,c] + ULT[p,v] ≤ CCT[c] + BM*(1 - y[n,c])
    def tw_ub_rule(m, n, c):
        p = s.plant_of[n]
        v = s.vtype_of[n]
        return (m.t_arr[n, c] + pr.ULT[(p, v)]
                <= pr.CCT[c] + BM * (1 - m.y[n, c]))
    model.con_tw_ub = pyo.Constraint(
        s.N, s.C, rule=tw_ub_rule,
        doc="C25: Unloading must complete before customer closes"
    )

    # ── C26: Waiting time ─────────────────────────────────────────────────
    # t_wait[n,c] ≥ COT[c] + CQT[c] - t_arr[n,c]
    # t_wait[n,c] ≥ 0  (already in domain)
    def waiting_rule(m, n, c):
        return m.t_wait[n, c] >= pr.COT[c] + pr.CQT[c] - m.t_arr[n, c]
    model.con_waiting = pyo.Constraint(
        s.N, s.C, rule=waiting_rule,
        doc="C26: Waiting time = max(0, window open - arrival)"
    )

    # ── C27: Departure time at customer ───────────────────────────────────
    # t_dep[n,c] = t_arr[n,c] + t_wait[n,c] + ULT[p,v]
    def departure_rule(m, n, c):
        p = s.plant_of[n]
        v = s.vtype_of[n]
        return m.t_dep[n, c] == m.t_arr[n, c] + m.t_wait[n, c] + pr.ULT[(p, v)]
    model.con_departure = pyo.Constraint(
        s.N, s.C, rule=departure_rule,
        doc="C27: Departure = arrival + wait + unloading time"
    )

    # ── C28: t_arr and t_dep = 0 for unvisited customers (Big-M) ─────────
    def arr_bigm_rule(m, n, c):
        return m.t_arr[n, c] <= BM * m.y[n, c]
    model.con_arr_bigm = pyo.Constraint(
        s.N, s.C, rule=arr_bigm_rule,
        doc="C28: Arrival time is 0 for unvisited customers"
    )

    logger.info("Time window constraints added.")
    return model
