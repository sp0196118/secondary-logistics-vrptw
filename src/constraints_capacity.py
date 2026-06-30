"""
src/constraints_capacity.py - Demand satisfaction and vehicle capacity constraints

Constraints:
  (C7)  Demand satisfaction: total fill ≤ delivery quantity per line
  (C8)  Demand satisfaction: fill > 0 only if vehicle visits customer
  (C9)  Max splits per customer
  (C10) Vehicle weight capacity (max)
  (C11) Vehicle weight capacity (min load factor)
  (C12) Vehicle volume capacity (max)
  (C13) Max vehicles per (plant, vehicle-type)
  (C14) Max stops per (plant, vehicle-type, vehicle)
  (C15) Vehicle compatibility (incompatible v-type cannot serve customer)
  (C16) Zone incompatibility (incompatible zones cannot be on same route)
  (C17) Fill quantity linked to visit indicator
"""

import logging
import pyomo.environ as pyo

from src.sets import ModelSets
from src.parameters import ModelParameters
from src.variables import DEPOT

logger = logging.getLogger(__name__)


def add_capacity_constraints(model: pyo.ConcreteModel,
                              sets: ModelSets,
                              params: ModelParameters) -> pyo.ConcreteModel:
    s  = sets
    pr = params

    # ── C7: Demand satisfaction (upper bound) ─────────────────────────────
    # ∑_n f[n,l] ≤ DQ_l   for all l
    def demand_ub_rule(m, l):
        fill = pyo.quicksum(
            m.f[n, l]
            for n in s.N
            if (n, l) in m.fill_set
        )
        return fill <= s.line_info[l]["qty_mt"]
    model.con_demand_ub = pyo.Constraint(
        s.L, rule=demand_ub_rule,
        doc="C7: Total fill ≤ delivery quantity per line"
    )

    # ── C8: Fill linkage to visit indicator ───────────────────────────────
    # f[n,l] ≤ DQ_l × y[n, customer(l)]   for all n, l
    def fill_visit_link_rule(m, n, l):
        c  = s.line_info[l]["customer_id"]
        dq = s.line_info[l]["qty_mt"]
        return m.f[n, l] <= dq * m.y[n, c]
    model.con_fill_visit = pyo.Constraint(
        [(n, l) for n in s.N for l in s.L if (n, l) in model.fill_set],
        rule=fill_visit_link_rule,
        doc="C8: Fill quantity = 0 if vehicle does not visit customer"
    )

    # ── C9: Max splits per customer ───────────────────────────────────────
    # ∑_n y[n,c] ≤ MSP_c   for all c
    def max_splits_rule(m, c):
        total_visits = pyo.quicksum(m.y[n, c] for n in s.N)
        return total_visits <= s.max_splits.get(c, 1)
    model.con_max_splits = pyo.Constraint(
        s.C, rule=max_splits_rule,
        doc="C9: Customer served by at most MSP vehicles (split delivery limit)"
    )

    # ── C10: Vehicle weight capacity (upper) ──────────────────────────────
    # ∑_{l on vehicle n} f[n,l] ≤ MWL[p,v]  for all n
    def weight_cap_ub_rule(m, n):
        p  = s.plant_of[n]
        v  = s.vtype_of[n]
        total_wt = pyo.quicksum(
            m.f[n, l]
            for l in s.L
            if (n, l) in m.fill_set
        )
        return total_wt <= pr.MWL[(p, v)]
    model.con_weight_cap_ub = pyo.Constraint(
        s.N, rule=weight_cap_ub_rule,
        doc="C10: Total weight on vehicle ≤ max weight capacity"
    )

    # ── C11: Vehicle weight capacity (minimum load) ───────────────────────
    # ∑_{l} f[n,l] ≥ LWL[p,v] × u_act[n]  for all n
    def weight_cap_lb_rule(m, n):
        p  = s.plant_of[n]
        v  = s.vtype_of[n]
        total_wt = pyo.quicksum(
            m.f[n, l]
            for l in s.L
            if (n, l) in m.fill_set
        )
        return total_wt >= pr.LWL[(p, v)] * m.u_act[n]
    model.con_weight_cap_lb = pyo.Constraint(
        s.N, rule=weight_cap_lb_rule,
        doc="C11: Activated vehicle must carry at least min load weight"
    )

    # ── C12: Vehicle volume capacity (upper) ──────────────────────────────
    # ∑_l f[n,l] × (GV_m / GW_m) ≤ MVL[p,v]  for all n
    # (weight fill MT → volume via density GV/GW per material)
    def volume_cap_rule(m, n):
        p = s.plant_of[n]
        v = s.vtype_of[n]
        total_vol = pyo.quicksum(
            m.f[n, l] * (pr.GV[s.line_info[l]["material_id"]]
                         / max(pr.GW[s.line_info[l]["material_id"]], 1e-9))
            for l in s.L
            if (n, l) in m.fill_set
        )
        return total_vol <= pr.MVL[(p, v)]
    model.con_volume_cap = pyo.Constraint(
        s.N, rule=volume_cap_rule,
        doc="C12: Total volume on vehicle ≤ volume capacity"
    )

    # ── C13: Max vehicles per (plant, vehicle-type) ───────────────────────
    # ∑_n u_act[n]  ≤ MV[p,v]   for all p, v
    def max_veh_rule(m, p, v):
        vehicles_pv = s.N_pv.get((p, v), [])
        if not vehicles_pv:
            return pyo.Constraint.Skip
        return pyo.quicksum(m.u_act[n] for n in vehicles_pv) <= pr.MV[(p, v)]
    model.con_max_veh = pyo.Constraint(
        [(p, v) for p in s.P for v in s.V if (p, v) in pr.MV],
        rule=max_veh_rule,
        doc="C13: Total activated vehicles of type v at plant p ≤ max available"
    )

    # ── C14: Max stops per vehicle ────────────────────────────────────────
    # ∑_c y[n,c] ≤ MS[p,v]   for all n
    def max_stops_rule(m, n):
        p = s.plant_of[n]
        v = s.vtype_of[n]
        return pyo.quicksum(m.y[n, c] for c in s.C) <= pr.MS[(p, v)]
    model.con_max_stops = pyo.Constraint(
        s.N, rule=max_stops_rule,
        doc="C14: Vehicle cannot make more than max stops"
    )

    # ── C15: Vehicle type compatibility ───────────────────────────────────
    # If (p, c, v) is incompatible: y[n,c] = 0  for all n of type v at plant p
    compat_pairs = []
    for (p, c), incomp_vtypes in s.INC_V.items():
        for v in incomp_vtypes:
            for n in s.N_pv.get((p, v), []):
                compat_pairs.append((n, c))

    if compat_pairs:
        def compat_rule(m, n, c):
            return m.y[n, c] == 0
        model.con_compat = pyo.Constraint(
            compat_pairs, rule=compat_rule,
            doc="C15: Incompatible vehicle type cannot serve customer"
        )

    # ── C16: Zone incompatibility ─────────────────────────────────────────
    # If zones za and zb are incompatible at plant p, then for each vehicle n:
    #   ∑_{c ∈ za} y[n,c] + ∑_{c ∈ zb} y[n,c]  ≤  |za|*y_za + |zb|*y_zb
    # Simpler linearisation: ∑_{c in za} y[n,c] + ∑_{c in zb} y[n,c] ≤
    #   BIG_M * (indicator_za + indicator_zb - 1) + |C|
    # Compact form: for each pair (za,zb) and vehicle n:
    #   ∑_{c ∈ za} y[n,c] × ∑_{c ∈ zb} y[n,c] = 0   (can't serve both zones)
    # Linearised: introduce z_zone[n,z] binary, then link
    zone_customers: dict = {}
    for c in s.C:
        z = s.zone_of[c]
        zone_customers.setdefault(z, []).append(c)

    zone_visit_pairs = [(n, z) for n in s.N for z in s.Z]
    model.zone_visit_set = pyo.Set(initialize=zone_visit_pairs, dimen=2)
    model.z_zone = pyo.Var(zone_visit_pairs, domain=pyo.Binary,
                           doc="1 if vehicle n visits any customer in zone z")

    # Link z_zone to y: z_zone[n,z] ≥ y[n,c] for c in zone z
    def zone_link_lb_rule(m, n, c):
        z = s.zone_of[c]
        return m.z_zone[n, z] >= m.y[n, c]
    model.con_zone_link_lb = pyo.Constraint(
        s.N, s.C, rule=zone_link_lb_rule,
        doc="Zone indicator ≥ visit to any customer in that zone"
    )

    def zone_link_ub_rule(m, n, z):
        custs_z = zone_customers.get(z, [])
        if not custs_z:
            return m.z_zone[n, z] == 0
        return m.z_zone[n, z] <= pyo.quicksum(m.y[n, c] for c in custs_z)
    model.con_zone_link_ub = pyo.Constraint(
        s.N, s.Z, rule=zone_link_ub_rule,
        doc="Zone indicator ≤ sum of visits to customers in that zone"
    )

    # Zone incompatibility: z_zone[n,za] + z_zone[n,zb] ≤ 1
    zone_incompat_constr_idx = []
    for p in s.P:
        for (za, zb) in s.INC_Z.get(p, set()):
            if za < zb:   # avoid duplicates
                for n in s.N_p.get(p, []):
                    zone_incompat_constr_idx.append((n, za, zb))

    if zone_incompat_constr_idx:
        def zone_incompat_rule(m, n, za, zb):
            return m.z_zone[n, za] + m.z_zone[n, zb] <= 1
        model.con_zone_incompat = pyo.Constraint(
            zone_incompat_constr_idx, rule=zone_incompat_rule,
            doc="C16: Vehicle cannot serve incompatible zones in same trip"
        )

    logger.info("Capacity constraints added.")
    return model
