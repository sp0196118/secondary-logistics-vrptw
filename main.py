"""
main.py - VRPTW Secondary Logistics Optimization
Entry point for command-line and Google Colab execution.

Usage:
    python main.py
    python main.py --solver highs --time-limit 600
"""

import argparse
import logging
import sys
from pathlib import Path

import pyomo.environ as pyo

# ── Path setup ────────────────────────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).parent))

import config
from src.utils       import setup_logging
from src.data_loader import DataLoader
from src.sets        import ModelSets
from src.parameters  import ModelParameters
from src.variables   import declare_variables
from src.objective   import build_objective
from src.constraints_flow       import add_flow_constraints
from src.constraints_capacity   import add_capacity_constraints
from src.constraints_time       import add_time_constraints
from src.constraints_subtour    import add_subtour_constraints
from src.solver      import solve_model
from src.results     import extract_results


def build_model(sets: ModelSets, params: ModelParameters) -> pyo.ConcreteModel:
    """Assemble all model components and return a ready-to-solve ConcreteModel."""
    model = pyo.ConcreteModel(name="VRPTW_Secondary_Logistics")

    model = declare_variables(model, sets, params)
    model = build_objective(model, sets, params)
    model = add_flow_constraints(model, sets, params)
    model = add_capacity_constraints(model, sets, params)
    model = add_time_constraints(model, sets, params)
    model = add_subtour_constraints(model, sets, params)

    return model


def main(solver_name: str = config.SOLVER_NAME,
         time_limit:  int = config.SOLVER_TIME_LIMIT,
         mip_gap:    float = config.SOLVER_MIP_GAP) -> None:

    setup_logging(config.LOG_LEVEL, config.LOG_FILE)
    logger = logging.getLogger(__name__)
    logger.info("=" * 60)
    logger.info("VRPTW Secondary Logistics Optimization")
    logger.info("=" * 60)

    # ── Load data ─────────────────────────────────────────────────────────
    loader = DataLoader(config.DATA_DIR)
    data   = loader.load_all()
    scalar = loader.get_scalar_params()

    # ── Build sets and parameters ─────────────────────────────────────────
    sets   = ModelSets(data)
    params = ModelParameters(data, sets, scalar)

    # ── Build model ───────────────────────────────────────────────────────
    logger.info("Building Pyomo model...")
    model = build_model(sets, params)

    # Count constraints and variables
    n_vars  = sum(1 for _ in model.component_data_objects(pyo.Var))
    n_cons  = sum(1 for _ in model.component_data_objects(pyo.Constraint, active=True))
    logger.info("Model size: %d variables, %d constraints", n_vars, n_cons)

    # ── Solve ─────────────────────────────────────────────────────────────
    solver_info = solve_model(
        model,
        solver_name=solver_name,
        time_limit=time_limit,
        mip_gap=mip_gap,
    )

    # ── Extract results ───────────────────────────────────────────────────
    if solver_info["status"] in ("optimal", "feasible"):
        output_dir = config.BASE_DIR / "outputs"
        extract_results(model, sets, params, solver_info, output_dir)
        from src.utils import validate_solution_feasibility
        valid = validate_solution_feasibility(model, sets, params)
        logger.info("Post-solve validation: %s", "PASSED" if valid else "WARNINGS - see log")
    else:
        logger.error("No feasible solution found. Status: %s", solver_info["status"])
        logger.error("Suggestions:")
        logger.error("  1. Check time windows for feasibility")
        logger.error("  2. Increase number of available vehicles")
        logger.error("  3. Relax minimum load constraints")
        logger.error("  4. Increase planning horizon")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="VRPTW Secondary Logistics Optimizer")
    parser.add_argument("--solver",     default=config.SOLVER_NAME,       help="Solver: highs or cbc")
    parser.add_argument("--time-limit", default=config.SOLVER_TIME_LIMIT, type=int)
    parser.add_argument("--mip-gap",    default=config.SOLVER_MIP_GAP,    type=float)
    args = parser.parse_args()

    main(
        solver_name=args.solver,
        time_limit=args.time_limit,
        mip_gap=args.mip_gap,
    )
