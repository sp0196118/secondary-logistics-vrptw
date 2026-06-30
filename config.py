"""
config.py - Global configuration for VRPTW Optimization Model
Secondary Logistics Optimization | Production-Quality Implementation
"""

import os
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────────
BASE_DIR   = Path(__file__).parent
DATA_DIR   = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "outputs"
LOG_DIR    = BASE_DIR / "logs"

for d in [DATA_DIR, OUTPUT_DIR, LOG_DIR]:
    d.mkdir(exist_ok=True)

# ── Solver Configuration ───────────────────────────────────────────────────
SOLVER_NAME        = "highs"          # "highs" or "cbc"
SOLVER_TIME_LIMIT  = 300              # seconds
SOLVER_MIP_GAP     = 0.02            # 2% optimality gap
SOLVER_THREADS     = 4

# ── Big-M ─────────────────────────────────────────────────────────────────
# Derived as max possible time window in minutes (24h * 60)
BIG_M_TIME = 1440
# Derived as max possible distance (km) in a planning horizon
BIG_M_DIST = 5000

# ── Planning Horizon ───────────────────────────────────────────────────────
PLANNING_HORIZON_MINUTES = 1440      # 24-hour planning window

# ── Subtour Elimination Method ─────────────────────────────────────────────
# "MTZ"  - Miller-Tucker-Zemlin (compact but weaker)
# "SCF"  - Single-Commodity Flow (stronger LP relaxation)
SUBTOUR_METHOD = "MTZ"

# ── Logging ────────────────────────────────────────────────────────────────
LOG_LEVEL = "INFO"
LOG_FILE  = LOG_DIR / "vrptw.log"
