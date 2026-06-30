"""
src/variables.py - Declare all Pyomo decision and auxiliary variables

Notation alignment:
  x[v,n,p,cx,cy]  - binary arc: vehicle n of type v departs cx→cy for plant p
                     (cx=p means depot departure, cy=p means depot return)
  y[v,n,p,c]      - binary: vehicle n of type v visits customer c from plant p
  z_bay[v,n,p,b]  - binary: vehicle n assigned to bay b at plant p
  q[v,n,p,cx,cy]  - MTZ order variable for subtour elimination
  f[n,l]          - continuous: fill quantity (MT) on vehicle n for line l
  u_act[v,n,p]    - binary: vehicle n of type v is activated for plant p
  t_load[v,n,p,b] - continuous: loading start time (min)
  t_arr[v,n,p,c]  - continuous: arrival time at customer c (min)
  t_dep[v,n,p,c]  - continuous: departure time from customer c (min)
  t_wait[v,n,p,c] - continuous: waiting time at customer c (min) [auxiliary]
  sq[vx,nx,vy,ny,p,b] - binary: loading sequence (ny after nx at same bay)
"""

import logging
from typing import Dict, Tuple, List, Set

import pyomo.environ as pyo

from src.sets import ModelSets
from src.parameters import ModelParameters

logger = logging.getLogger(__name__)

# Depot sentinel node (treated as a virtual node in the route graph)
DEPOT = "__DEPOT__"


def declare_variables(model: pyo.ConcreteModel,
                      sets: ModelSets,
                      params: ModelParameters) -> pyo.ConcreteModel:
    """Add all decision and auxiliary variables to the Pyomo model."""

    s = sets
    p_params = params

    # ── Helper: build arc set including depot ────────────────────────────
    # Nodes = {DEPOT} ∪ C for each plant
    # Arcs include (DEPOT→c), (c→DEPOT), (cx→cy) with cx≠cy
    # Flattened with (vehicle_id, arc_from, arc_to) keys

    # We index by (vehicle_id, from_node, to_node) to keep Pyomo concrete
    # vehicle_id implicitly carries (v, n, p)

    # Build explicit arc indices per vehicle
    arc_indices: List[Tuple[str, str, str]] = []
    for n in s.N:
        p = s.plant_of[n]
        # depot → c
        for c in s.C:
            arc_indices.append((n, DEPOT, c))
        # c → depot
        for c in s.C:
            arc_indices.append((n, c, DEPOT))
        # c → c'
        for (cx, cy) in s.CC_arcs:
            arc_indices.append((n, cx, cy))

    arc_set = pyo.Set(initialize=arc_indices, dimen=3)
    model.arc_set = arc_set

    # ── x[n, from, to] - route arc binary ────────────────────────────────
    model.x = pyo.Var(arc_set, domain=pyo.Binary,
                      doc="1 if vehicle n traverses arc (from→to)")

    # ── y[n, c] - customer visit binary ──────────────────────────────────
    visit_set = [(n, c) for n in s.N for c in s.C]
    model.visit_set = pyo.Set(initialize=visit_set, dimen=2)
    model.y = pyo.Var(visit_set, domain=pyo.Binary,
                      doc="1 if vehicle n visits customer c")

    # ── u_act[n] - vehicle activation binary ─────────────────────────────
    model.u_act = pyo.Var(s.N, domain=pyo.Binary,
                          doc="1 if vehicle n is activated for a delivery run")

    # ── z_bay[n, b] - bay assignment binary ──────────────────────────────
    bay_set: List[Tuple[str, str]] = []
    for n in s.N:
        p = s.plant_of[n]
        for b in s.B[p]:
            bay_set.append((n, b))
    model.bay_set = pyo.Set(initialize=bay_set, dimen=2)
    model.z_bay = pyo.Var(bay_set, domain=pyo.Binary,
                          doc="1 if vehicle n is assigned to bay b")

    # ── f[n, l] - fill quantity (MT) per delivery line per vehicle ────────
    fill_set: List[Tuple[str, str]] = []
    for n in s.N:
        p = s.plant_of[n]
        for l in s.L:
            li = s.line_info[l]
            if li["plant_id"] == p:
                fill_set.append((n, l))
    model.fill_set = pyo.Set(initialize=fill_set, dimen=2)
    model.f = pyo.Var(fill_set, domain=pyo.NonNegativeReals,
                      doc="Fill qty (MT) for vehicle n on delivery line l")

    # ── t_load[n, b] - loading start time (min) ──────────────────────────
    model.t_load = pyo.Var(bay_set, domain=pyo.NonNegativeReals,
                           bounds=(0, p_params.BM_TIME * 2),
                           doc="Loading start time for vehicle n at bay b")

    # ── t_arr[n, c] - arrival time at customer c (min) ───────────────────
    model.t_arr = pyo.Var(visit_set, domain=pyo.NonNegativeReals,
                          bounds=(0, p_params.BM_TIME * 2),
                          doc="Arrival time of vehicle n at customer c")

    # ── t_dep[n, c] - departure time from customer c (min) ───────────────
    model.t_dep = pyo.Var(visit_set, domain=pyo.NonNegativeReals,
                          bounds=(0, p_params.BM_TIME * 2),
                          doc="Departure time of vehicle n from customer c")

    # ── t_wait[n, c] - waiting time at customer c (min) [auxiliary] ──────
    model.t_wait = pyo.Var(visit_set, domain=pyo.NonNegativeReals,
                           doc="Waiting time of vehicle n at customer c")

    # ── q[n, c] - MTZ subtour elimination auxiliary (position in route) ──
    model.q = pyo.Var(visit_set, domain=pyo.NonNegativeReals,
                      bounds=(0, len(s.C)),
                      doc="MTZ position variable for vehicle n at customer c")

    # ── sq[nx, ny, b] - loading sequence binary ───────────────────────────
    # sq[(nx, ny, b)] = 1 means vehicle ny loads after vehicle nx at bay b
    # Only for vehicles belonging to the same plant
    seq_set: List[Tuple[str, str, str]] = []
    for p in s.P:
        vehicles_p = s.N_p[p]
        for i, nx in enumerate(vehicles_p):
            for ny in vehicles_p[i+1:]:  # avoid duplicates; handled symmetrically in constraints
                for b in s.B[p]:
                    seq_set.append((nx, ny, b))
    model.seq_set = pyo.Set(initialize=seq_set, dimen=3)
    model.sq = pyo.Var(seq_set, domain=pyo.Binary,
                       doc="1 if vehicle ny loads after vehicle nx at bay b")

    logger.info(
        "Variables declared: x=%d arcs, y=%d visits, f=%d fill slots, "
        "t_load=%d, t_arr=%d, q=%d",
        len(arc_indices), len(visit_set), len(fill_set),
        len(bay_set), len(visit_set), len(visit_set),
    )
    return model
