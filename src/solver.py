"""
src/solver.py - Solve the VRPTW model with HiGHS or CBC

Handles:
- Solver selection and configuration
- Graceful infeasibility / time-limit handling
- Logging of solver statistics
"""

import logging
from typing import Dict, Any

import pyomo.environ as pyo
from pyomo.opt import SolverStatus, TerminationCondition

logger = logging.getLogger(__name__)


def solve_model(model: pyo.ConcreteModel,
                solver_name: str = "highs",
                time_limit: int = 300,
                mip_gap: float = 0.02,
                threads: int = 4) -> Dict[str, Any]:
    """
    Solve the model and return a results dictionary.

    Returns
    -------
    dict with keys:
        status        : str  - "optimal", "feasible", "infeasible", "error"
        objective     : float or None
        solver_time   : float
        gap           : float or None
        solver_log    : str
    """
    # ── Select solver ─────────────────────────────────────────────────────
    if solver_name == "highs":
        try:
            solver = pyo.SolverFactory("appsi_highs")
            solver.options["time_limit"]     = time_limit
            solver.options["mip_rel_gap"]    = mip_gap
            solver.options["threads"]        = threads
            solver.options["log_to_console"] = False
        except Exception:
            logger.warning("appsi_highs not available, falling back to highs via glpk bridge")
            solver = pyo.SolverFactory("highs")
    elif solver_name == "cbc":
        solver = pyo.SolverFactory("cbc")
        solver.options["sec"]      = time_limit
        solver.options["ratioGap"] = mip_gap
        solver.options["threads"]  = threads
    else:
        raise ValueError(f"Unsupported solver: {solver_name}")

    if not solver.available():
        raise RuntimeError(
            f"Solver '{solver_name}' is not available. "
            "Install with: pip install highspy   (for HiGHS) "
            "or: apt-get install coinor-cbc      (for CBC)"
        )

    logger.info("Solving with %s | time_limit=%ds | mip_gap=%.1f%%",
                solver_name, time_limit, mip_gap * 100)

    # ── Solve ─────────────────────────────────────────────────────────────
    results = solver.solve(model, tee=False)

    status    = str(results.solver.status)
    term_cond = str(results.solver.termination_condition)
    logger.info("Solver status: %s | termination: %s", status, term_cond)

    # ── Interpret result ──────────────────────────────────────────────────
    if results.solver.termination_condition in (
            TerminationCondition.optimal,
            TerminationCondition.feasible):
        obj_val = pyo.value(model.OBJ)
        out_status = (
            "optimal"  if results.solver.termination_condition ==
                          TerminationCondition.optimal
            else "feasible"
        )
    elif results.solver.termination_condition == TerminationCondition.maxTimeLimit:
        logger.warning("Time limit reached. Solution may not be optimal.")
        try:
            obj_val    = pyo.value(model.OBJ)
            out_status = "feasible"
        except Exception:
            obj_val    = None
            out_status = "no_solution_within_time_limit"
    elif results.solver.termination_condition == TerminationCondition.infeasible:
        logger.error("Model is INFEASIBLE. Check constraints and data.")
        obj_val    = None
        out_status = "infeasible"
    else:
        obj_val    = None
        out_status = "error"

    try:
        solver_time = getattr(results.solver, "wallclock_time", None)
        if solver_time is None:
            solver_time = getattr(results.solver, "time", 0.0)
        solver_time = float(solver_time)
    except (TypeError, ValueError):
        solver_time = 0.0

    return {
        "status":      out_status,
        "objective":   obj_val,
        "solver_time": solver_time,
        "gap":         getattr(results.solver, "gap", None),
        "solver_log":  str(results),
    }
