# Leakage audit of the default loader on `data/simulated`

Backs `thesis/literature_notes.md` section 25 and the caveats that point to it
(section 24, `thesis/chapters/method.tex` `sec:cross-source`, the guide's
`app.html#cross-source` and `simulated-data.html`, the warning of
`formula_test.py`). Descriptive: no GP run, no test, no interval. Nothing here
is an experiment in the sense of the `experiment-protocol` skill, and no
threshold on the AUCs was fixed before looking.

- `leak_audit.py`: every input a rule may read under the default loader (the
  19 registry inputs, `include/scheduler/registry.h`), as `main.load_world`
  builds it from the first 100 rows of each of the 150 worlds of
  `data/simulated/worlds`. Measure: AUC completed against rejected task (job
  inputs), satellite with against without a completed row (satellite inputs),
  pooled and per world, in the direction of sections 12, 20 and 22. Then the
  construction checks (the CPU demand rebuilt from every row and checked
  against `Energy_CPU`; the battery of rejected rows against the same
  server's completed rows), two counterfactual values (execution time := the
  demand; battery := the battery at the window's start, rebuilt from earlier
  completions only), within-type AUCs, and the hand-written rules scored on
  the worlds as logged and with the marks removed (O, E, B, T, EBT; see the
  docstring of `rule_scores`). `data/realistic/worlds` is printed after it
  with the same code, as a reference only (its pooled AUCs reproduce
  section 20's `leak_audit_output.txt` to three decimals); the sources are
  never pooled.
- `leak_audit_output.txt`: its output.

Run on 2026-12-12 in WSL, on branch `claude/gallant-kepler-869cd1` (base commit 4326521, the
commit of `tmp/refactor` at the time) with this folder and the rest of the change that
records it uncommitted; the commit that adds this folder holds exactly the code that
produced the stored output (the script was not edited after the last run). Module: built
from that working tree with
`g++ -O3 -funroll-loops -DNDEBUG -std=c++17 -fPIC -shared -fopenmp $(python -m pybind11 --includes) -I include bindings.cpp`
into `~/.cache/ga-scheduler-env/build-kepler` (`scheduler.optimized` True; the C++ sources
are those of 4326521). A referee sub-agent re-ran the script and got a byte-identical
output (before the last additions: the filter margin, the battery AUC without fall-backs,
R and energy per variant). The data is not in the repository: it was read from the main
checkout's `data/` (`--data-root`); the output prints a fingerprint of each worlds folder
(SHA-256 of the world files, first 16 hex digits). `AUDIT_COMMIT` passes the base commit,
because git inside WSL cannot read a worktree created on Windows.

Command (from the repository root, module on `PYTHONPATH`):

```
PYTHONPATH=~/.cache/ga-scheduler-env/build-kepler AUDIT_COMMIT=4326521 python3 thesis/experiments/leak_audit_simulated/leak_audit.py \
    --data-root /mnt/c/Users/anton/Documents/Projects/GeneticAlgorithm \
    > thesis/experiments/leak_audit_simulated/leak_audit_output.txt
```

Constants of the demand rebuild, from `SIMULATOR/config.json5` (the base
config of `data/simulated`; `report.json` lists no overrides):
`Bandwidth_to_GU_Bps` = 35 000 000 (the downlink after a Generic or
CPU-intensive task) and `available_bandwidth.min` = 2150 MB/s (the NET time
of a CPU-and-data task). The check that `Energy_CPU` / demand is one constant
per run (relative spread below 2e-11 in all five runs) is what confirms them.
