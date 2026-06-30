"""
src/utils.py - Utility functions: logging setup, validation helpers
"""

import logging
import sys
from pathlib import Path


def setup_logging(log_level: str = "INFO",
                  log_file: Path = None) -> None:
    """Configure root logger with console and optional file handler."""
    handlers = [logging.StreamHandler(sys.stdout)]
    if log_file:
        log_file.parent.mkdir(exist_ok=True)
        handlers.append(logging.FileHandler(log_file))

    logging.basicConfig(
        level=getattr(logging, log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        handlers=handlers,
    )


def minutes_to_hhmm(minutes: float) -> str:
    """Convert minute-of-day float to HH:MM string."""
    h = int(minutes) // 60
    m = int(minutes) % 60
    return f"{h:02d}:{m:02d}"


def validate_solution_feasibility(model, sets, params) -> bool:
    """
    Post-solve feasibility checker: verify key constraints numerically.
    Returns True if all checks pass, False otherwise.
    """
    import pyomo.environ as pyo
    from src.variables import DEPOT

    s  = sets
    pr = params
    ok = True

    def val(v):
        try:
            return pyo.value(v)
        except Exception:
            return 0.0

    for n in s.N:
        if val(model.u_act[n]) < 0.5:
            continue
        p = s.plant_of[n]
        v = s.vtype_of[n]

        # Check weight capacity
        total_wt = sum(val(model.f[n, l]) for l in s.L if (n, l) in model.fill_set)
        if total_wt > pr.MWL[(p, v)] + 1e-4:
            logging.getLogger("utils").error(
                "Vehicle %s exceeds weight cap: %.3f > %.3f", n, total_wt, pr.MWL[(p, v)])
            ok = False

        # Check time windows
        for c in s.C:
            if val(model.y[n, c]) < 0.5:
                continue
            arr = val(model.t_arr[n, c])
            dep = val(model.t_dep[n, c])
            if arr < pr.COT[c] + pr.CQT[c] - 1:
                logging.getLogger("utils").warning(
                    "Vehicle %s arrives too early at %s: %.1f < %.1f",
                    n, c, arr, pr.COT[c] + pr.CQT[c])
            if dep > pr.CCT[c] + 1:
                logging.getLogger("utils").error(
                    "Vehicle %s departs too late from %s: %.1f > %.1f",
                    n, c, dep, pr.CCT[c])
                ok = False

    return ok
