"""Smoke test of the training path (run_noprofile.py _one), NOT a result.

    python3 thesis/experiments/results_runfolds_confirm_noprofile/smoke_test.py | tee \
        thesis/experiments/results_runfolds_confirm_noprofile/smoke_output.txt

Runs dataset b = 0's seeds (100..104) and both arms on the real dataset
data/realistic_confirm/b00, with 2 generations and a population of 10, into a
temporary folder that is deleted.  It checks every row against what
analysis_noprofile.py will require (worlds, terminal set, test and training
runs, no left-out input in any rule); its C values mean nothing and are not
printed.
"""
import argparse
import contextlib
import io
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_noprofile as rnp                                          # noqa: E402
import analysis_noprofile as anp                                     # noqa: E402

rc = rnp.rc
os.chdir(rc.ROOT)
sys.path.insert(0, rc.EXPERIMENTS)
import run_ablation as ra                                            # noqa: E402

rnp.configure()
ra.GENS, ra.POP = 2, 10                                              # smoke only
rnp.GP = (ra.POP, ra.DEPTH, ra.GENS, ra.HOIST, ra.SWITCH)            # so the guard lets it run
b = 0
e = rc._read_json(os.path.join(HERE, "datasets.json"))[b]
with tempfile.TemporaryDirectory() as out:
    with contextlib.redirect_stdout(io.StringIO()):
        rnp.cmd_one(argparse.Namespace(b=b, out=out, seed_start=rc.gp_seeds(b)[0], seeds=5,
                                       configs=",".join(rnp.CONFIGS)))
    rows = rc._read_json(os.path.join(out, "ablation.json"))
bad = 0
for r in sorted(rows, key=lambda r: (r["seed"], r["config"])):
    f = r["seed"] % 5
    o = 1 + ((f + b) % 4)
    want = [x for x in range(5) if x != f] if r["config"] == "noprofile" else [(f + o) % 5]
    reads = set(re.findall(r"(?:job|sat)\.[A-Za-z]+", r["tree"])) & set(anp.PROFILE)
    ok = (r["fold"] == f and r["train_runs"] == want and r["n_test"] == 30
          and r["worker_worlds_dir"] == e["dir"] + "/worlds"
          and r["worker_worlds_sha256"] == e["worlds_sha256"]
          and r["real_units"] is False and r["estimated"] is False and r["online"] is False
          and r["fixed_bounds"] is False and r["weights"] == anp.an.WEIGHTS
          and r["excluded"] == anp.EXCLUDED and not reads
          and r["gp"] == [10, 4, 2, 0.05, 10, 20, 100])
    bad += not ok
    print(f"{r['config']:25s} seed {r['seed']} test run {r['fold']} train runs {r['train_runs']} "
          f"excluded {r['excluded']} module {r['worker_scheduler_sha256'][:12]} "
          f"{'OK' if ok else 'WRONG'}")
print(f"{len(rows)} rows, {bad} wrong")
sys.exit(1 if bad or len(rows) != 10 else 0)
