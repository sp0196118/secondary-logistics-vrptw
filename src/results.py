"""
src/results.py - Extract solution values and export all result CSVs

Outputs:
  - vehicle_routes.csv
  - customer_sequence.csv
  - arrival_departure_times.csv
  - loading_schedule.csv
  - bay_utilization.csv
  - capacity_utilization.csv
  - cost_breakdown.csv
  - non_delivered_orders.csv
  - split_deliveries.csv
  - solver_statistics.csv
"""

import logging
from pathlib import Path
from typing import Dict, Any

import pandas as pd
import pyomo.environ as pyo

from src.sets import ModelSets
from src.parameters import ModelParameters
from src.variables import DEPOT

logger = logging.getLogger(__name__)


def extract_results(model: pyo.ConcreteModel,
                    sets: ModelSets,
                    params: ModelParameters,
                    solver_info: Dict[str, Any],
                    output_dir: Path) -> None:
    """Extract all solution values and write CSV outputs."""

    output_dir.mkdir(exist_ok=True)
    s  = sets
    pr = params

    # Helper: safe value extraction
    def val(v):
        try:
            return pyo.value(v)
        except Exception:
            return 0.0

    # ── Active vehicles and routes ────────────────────────────────────────
    active_vehicles = [n for n in s.N if val(model.u_act[n]) > 0.5]
    logger.info("Active vehicles: %d", len(active_vehicles))

    # ── Vehicle Routes ────────────────────────────────────────────────────
    route_rows = []
    for n in active_vehicles:
        p  = s.plant_of[n]
        v  = s.vtype_of[n]
        visited = [c for c in s.C if val(model.y[n, c]) > 0.5]

        # Reconstruct route order using MTZ q values
        visited_sorted = sorted(visited, key=lambda c: val(model.q[n, c]))

        route_rows.append({
            "vehicle_id":      n,
            "vehicle_type":    v,
            "plant_id":        p,
            "num_stops":       len(visited_sorted),
            "route_sequence":  " → ".join([p] + visited_sorted + [p]),
        })

    pd.DataFrame(route_rows).to_csv(output_dir / "vehicle_routes.csv", index=False)

    # ── Customer Sequence & Arrival/Departure Times ───────────────────────
    seq_rows = []
    for n in active_vehicles:
        p  = s.plant_of[n]
        v  = s.vtype_of[n]
        visited = [c for c in s.C if val(model.y[n, c]) > 0.5]
        visited_sorted = sorted(visited, key=lambda c: val(model.q[n, c]))

        for pos, c in enumerate(visited_sorted, 1):
            bay = next((b for b in s.B[p] if val(model.z_bay[n, b]) > 0.5), "N/A")
            seq_rows.append({
                "vehicle_id":      n,
                "vehicle_type":    v,
                "plant_id":        p,
                "stop_sequence":   pos,
                "customer_id":     c,
                "arrival_time":    round(val(model.t_arr[n, c]), 1),
                "wait_time":       round(val(model.t_wait[n, c]), 1),
                "departure_time":  round(val(model.t_dep[n, c]), 1),
                "window_open":     pr.COT[c],
                "window_close":    pr.CCT[c],
                "on_time":         pr.COT[c] <= val(model.t_arr[n, c]) <= pr.CCT[c],
            })

    pd.DataFrame(seq_rows).to_csv(output_dir / "customer_sequence.csv", index=False)

    # ── Loading Schedule ──────────────────────────────────────────────────
    load_rows = []
    for n in active_vehicles:
        p  = s.plant_of[n]
        v  = s.vtype_of[n]
        bay = next((b for b in s.B[p] if val(model.z_bay[n, b]) > 0.5), None)
        if bay:
            t_start = val(model.t_load[n, bay])
            t_end   = t_start + pr.LT[(p, v)]
            load_rows.append({
                "vehicle_id":    n,
                "vehicle_type":  v,
                "plant_id":      p,
                "bay_id":        bay,
                "load_start":    round(t_start, 1),
                "load_end":      round(t_end, 1),
                "load_time_min": pr.LT[(p, v)],
            })
    pd.DataFrame(load_rows).to_csv(output_dir / "loading_schedule.csv", index=False)

    # ── Bay Utilization ───────────────────────────────────────────────────
    bay_util = {}
    for p in s.P:
        for b in s.B[p]:
            vehicles_in_bay = [n for n in s.N_p.get(p, [])
                                if n in active_vehicles and val(model.z_bay[n, b]) > 0.5]
            bay_util[(p, b)] = {
                "plant_id": p, "bay_id": b,
                "vehicles_scheduled": len(vehicles_in_bay),
                "vehicle_ids": ";".join(vehicles_in_bay),
            }
    pd.DataFrame(list(bay_util.values())).to_csv(output_dir / "bay_utilization.csv", index=False)

    # ── Capacity Utilization ──────────────────────────────────────────────
    cap_rows = []
    for n in active_vehicles:
        p = s.plant_of[n]
        v = s.vtype_of[n]
        total_wt = sum(val(model.f[n, l]) for l in s.L if (n, l) in model.fill_set)
        wt_cap   = pr.MWL[(p, v)]
        cap_rows.append({
            "vehicle_id":      n,
            "vehicle_type":    v,
            "load_mt":         round(total_wt, 3),
            "capacity_mt":     wt_cap,
            "utilization_pct": round(total_wt / max(wt_cap, 1e-9) * 100, 1),
        })
    pd.DataFrame(cap_rows).to_csv(output_dir / "capacity_utilization.csv", index=False)

    # ── Fill Quantities / Split Deliveries ────────────────────────────────
    fill_rows = []
    split_rows = []
    for l in s.L:
        li = s.line_info[l]
        fills = [(n, val(model.f[n, l])) for n in s.N if (n, l) in model.fill_set
                 and val(model.f[n, l]) > 1e-4]
        total_fill = sum(f for _, f in fills)
        undelivered = max(0, li["qty_mt"] - total_fill)
        for n, f in fills:
            fill_rows.append({
                "delivery_line": l,
                "order_id":      li["order_id"],
                "plant_id":      li["plant_id"],
                "customer_id":   li["customer_id"],
                "material_id":   li["material_id"],
                "vehicle_id":    n,
                "fill_qty_mt":   round(f, 4),
                "total_qty_mt":  li["qty_mt"],
                "undelivered_mt": round(undelivered, 4),
            })
        if len(fills) > 1:
            split_rows.append({
                "delivery_line": l,
                "order_id":      li["order_id"],
                "customer_id":   li["customer_id"],
                "material_id":   li["material_id"],
                "num_vehicles":  len(fills),
                "vehicle_ids":   ";".join(n for n, _ in fills),
            })

    pd.DataFrame(fill_rows).to_csv(output_dir / "fill_quantities.csv", index=False)
    pd.DataFrame(split_rows).to_csv(output_dir / "split_deliveries.csv", index=False)

    # ── Non-Delivered Orders ──────────────────────────────────────────────
    nd_rows = []
    for l in s.L:
        li  = s.line_info[l]
        total_fill = sum(val(model.f[n, l]) for n in s.N if (n, l) in model.fill_set)
        undelivered = li["qty_mt"] - total_fill
        if undelivered > 1e-4:
            ndp_rate = pr.NDP.get((li["plant_id"], li["material_id"]), 0)
            delay    = max(0, pr.CD - li.get("delivery_date", pr.CD))
            nd_rows.append({
                "delivery_line":     l,
                "order_id":          li["order_id"],
                "plant_id":          li["plant_id"],
                "customer_id":       li["customer_id"],
                "material_id":       li["material_id"],
                "ordered_mt":        li["qty_mt"],
                "filled_mt":         round(total_fill, 4),
                "undelivered_mt":    round(undelivered, 4),
                "delay_days":        delay,
                "ndp_per_mt":        ndp_rate,
                "penalty":           round(ndp_rate * undelivered * delay, 2),
            })
    pd.DataFrame(nd_rows).to_csv(output_dir / "non_delivered_orders.csv", index=False)

    # ── Cost Breakdown ────────────────────────────────────────────────────
    total_fixed  = sum(pr.FC[(s.plant_of[n], s.vtype_of[n])] * val(model.u_act[n])
                       for n in s.N)
    total_km     = sum(
        pr.CPKM.get((s.plant_of[n], s.vtype_of[n], c), 0)
        * pr.DIST_PC.get((s.plant_of[n], c), 0) * val(model.x[n, DEPOT, c])
        for n in s.N for c in s.C if (n, DEPOT, c) in model.arc_set
    ) + sum(
        pr.CPKM.get((s.plant_of[n], s.vtype_of[n], cy), 0)
        * pr.DIST_CC.get((cx, cy), 0) * val(model.x[n, cx, cy])
        for n in s.N for (cx, cy) in s.CC_arcs if (n, cx, cy) in model.arc_set
    )
    total_ndp = sum(nd["penalty"] for nd in nd_rows) if nd_rows else 0
    total_stops = sum(
        pr.CPS.get((s.plant_of[n], s.vtype_of[n], cy), 0) * val(model.x[n, cx, cy])
        for n in s.N for (cx, cy) in s.CC_arcs if (n, cx, cy) in model.arc_set
    )

    cost_df = pd.DataFrame([
        {"cost_component": "Vehicle Fixed Cost",  "amount": round(total_fixed, 2)},
        {"cost_component": "Freight per KM",      "amount": round(total_km, 2)},
        {"cost_component": "Stop Charges",        "amount": round(total_stops, 2)},
        {"cost_component": "Non-Delivery Penalty","amount": round(total_ndp, 2)},
        {"cost_component": "TOTAL",               "amount": round(total_fixed+total_km+total_stops+total_ndp, 2)},
    ])
    cost_df.to_csv(output_dir / "cost_breakdown.csv", index=False)

    # ── Solver Statistics ─────────────────────────────────────────────────
    raw_time = solver_info.get("solver_time")
    try:
        safe_time = float(raw_time)
    except (TypeError, ValueError):
        safe_time = 0.0

    pd.DataFrame([{
        "status":          solver_info.get("status"),
        "objective_value": solver_info.get("objective"),
        "solver_time_sec": safe_time,
        "mip_gap":         solver_info.get("gap"),
        "active_vehicles": len(active_vehicles),
        "total_stops":     sum(len([c for c in s.C if val(model.y[n,c])>0.5]) for n in active_vehicles),
        "delivery_lines":  len(s.L),
    }]).to_csv(output_dir / "solver_statistics.csv", index=False)

    logger.info("All results exported to %s", output_dir)
    obj_val_disp = solver_info.get('objective')
    time_disp = solver_info.get('solver_time', 0)
    try:
        time_disp = float(time_disp)
    except (TypeError, ValueError):
        time_disp = 0.0

    print(f"\n{'='*60}")
    print(f"  STATUS         : {solver_info.get('status','').upper()}")
    print(f"  OBJECTIVE      : {obj_val_disp:.2f}" if obj_val_disp is not None else "  OBJECTIVE      : N/A")
    print(f"  SOLVER TIME    : {time_disp:.1f}s")
    print(f"  ACTIVE VEHICLES: {len(active_vehicles)}")
    print(f"  OUTPUTS DIR    : {output_dir}")
    print(f"{'='*60}\n")
