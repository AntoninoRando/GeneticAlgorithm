"""Smoke test of the driver's training path (run_confirm.py _one), NOT a result.

    python3 thesis/experiments/results_runfolds_confirm/smoke_test.py | tee \
        thesis/experiments/results_runfolds_confirm/smoke_output.txt

Runs dataset b = 3's seeds (115..119) and both arms through run_ablation, but on
data/realistic (the exploratory worlds, not a confirmatory dataset), with
2 generations and a population of 10, into a temporary folder that is deleted.
It checks only that every row has the planned test run and training runs and
the worker-side records; its C values mean nothing and are not printed.
"""
import argparse
import os
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "thesis", "experiments"))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import run_confirm as rc        # noqa: E402
import run_ablation as ra       # noqa: E402

ra.GENS, ra.POP = 2, 10                                        # smoke only
rc.dataset_dir = lambda b: os.path.join(ROOT, "data", "realistic")   # not a confirm dataset
b = 3
with tempfile.TemporaryDirectory() as out:
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        rc.cmd_one(argparse.Namespace(b=b, out=out, seed_start=rc.gp_seeds(b)[0], seeds=5,
                                      configs=",".join(rc.CONFIGS)))
    rows = rc._read_json(os.path.join(out, "ablation.json"))
bad = 0
for r in sorted(rows, key=lambda r: (r["seed"], r["config"])):
    f = r["seed"] % 5
    o = 1 + ((f + b) % 4)
    want = [x for x in range(5) if x != f] if r["config"] == "noleak" else [(f + o) % 5]
    ok = (r["fold"] == f and r["train_runs"] == want and r["n_test"] == 30
          and r["worker_worlds_dir"] == "data/realistic/worlds" and r["real_units"] is False
          and r["estimated"] is False and r["online"] is False and r["excluded"] == 3)
    bad += not ok
    print(f"{r['config']:22s} seed {r['seed']} test run {r['fold']} train runs {r['train_runs']} "
          f"worlds {r['worker_worlds_sha256'][:12]} module {r['worker_scheduler_sha256'][:12]} "
          f"{'OK' if ok else 'WRONG'}")
print(f"{len(rows)} rows, {bad} wrong")
sys.exit(1 if bad or len(rows) != 10 else 0)
