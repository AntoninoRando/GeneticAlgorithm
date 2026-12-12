"""Task logs from the simulator in ``SIMULATOR/``, split into worlds.

``python3 -m data_processing.simulator_runs --runs 5 --seed 2026`` writes
``data/simulated/`` (see :mod:`data_processing.simulator_runs.generate`):
``trace.csv`` (the 27 columns of the simulator's result file), ``worlds/``,
``report.json`` and the raw output of every run under ``runs/``.

Unlike :mod:`data_processing.realistic_trace` (a re-implementation), this
package runs the simulator's own code, one subprocess per run.  Its README
names it SECMotionModel; whether it is the exact code behind
``data/example.csv`` is not verified (docs/onboarding/simulated-data.html).
The simulator needs ``simpy``, ``json5``, ``skyfield``, ``pulp`` and ``requests``; nothing
here is imported by ``main.py``.
"""

from .generate import (COLUMNS, SIMULATED_DIR, SIMULATOR_DIR, SimulatorError, build_config,
                       generate_trace, merge_runs, missing_packages, run_simulator,
                       topology_window)

__all__ = ["COLUMNS", "SIMULATED_DIR", "SIMULATOR_DIR", "SimulatorError", "build_config",
           "generate_trace", "merge_runs", "missing_packages", "run_simulator",
           "topology_window"]
