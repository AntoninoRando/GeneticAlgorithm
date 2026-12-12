"""Smoke test of the training path (run_np_reseed.py _one), NOT a result.

    python3 thesis/experiments/results_runfolds_confirm_noprofile_reseed/smoke_test.py | tee \
        thesis/experiments/results_runfolds_confirm_noprofile_reseed/smoke_output.txt

Runs dataset b = 0's seeds (1100..1104) and both noprofile arms on the real dataset
data/realistic_confirm/b00, with 2 generations and a population of 10, into a
temporary folder that is deleted.  It checks every row against what
analysis_np_reseed.py will require (worlds, terminal set, the noprofile rerun's test
and training runs for seed - 1000, no excluded input in any rule); its C values
mean nothing and are not printed.
"""
import argparse
import contextlib
import io
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_np_reseed as rrs                                          # noqa: E402
import analysis_np_reseed as ars                                     # noqa: E402

rc = rrs.rc
os.chdir(rc.ROOT)
sys.path.insert(0, rc.EXPERIMENTS)
import run_ablation as ra                                            # noqa: E402

rrs.configure()
ra.GENS, ra.POP = 2, 10                                              # smoke only
rrs.GP = (ra.POP, ra.DEPTH, ra.GENS, ra.HOIST, ra.SWITCH)            # so the guard lets it run
b = 0
e = rc._read_json(os.path.join(HERE, "datasets.json"))[b]
np1 = {(r["config"], r["seed"]): r for r in rc._read_json(
    os.path.join(rrs.NOPROFILE, f"b{b:02d}", "ablation.json"))}
with tempfile.TemporaryDirectory() as out:
    with contextlib.redirect_stdout(io.StringIO()):
        rrs.cmd_one(argparse.Namespace(b=b, out=out, seed_start=rc.gp_seeds(b)[0], seeds=5,
                                       configs=",".join(rrs.CONFIGS)))
    rows = rc._read_json(os.path.join(out, "ablation.json"))
bad = 0
for r in sorted(rows, key=lambda r: (r["seed"], r["config"])):
    o = np1[(r["config"], rrs.same_split_seed(r["seed"]))]
    reads = set(ars.NAMES.findall(r["tree"])) & set(ars.LEFT_OUT)
    ok = (1100 <= r["seed"] <= 1104
          and (r["fold"], r["train_runs"], r["n_test"]) == (o["fold"], o["train_runs"], o["n_test"])
          and r["worker_worlds_dir"] == e["dir"] + "/worlds"
          and r["worker_worlds_sha256"] == e["worlds_sha256"]
          and r["real_units"] is False and r["estimated"] is False and r["online"] is False
          and r["fixed_bounds"] is False and r["weights"] == ars.an.WEIGHTS
          and r["excluded"] == ars.EXCLUDED and not reads
          and r["gp"] == [10, 4, 2, 0.05, 10, 20, 100])
    bad += not ok
    print(f"{r['config']:24s} seed {r['seed']} test run {r['fold']} train runs {r['train_runs']} "
          f"(noprofile rerun, seed {rrs.same_split_seed(r['seed'])}: {o['fold']} {o['train_runs']}) "
          f"excluded {r['excluded']} module {r['worker_scheduler_sha256'][:12]} "
          f"{'OK' if ok else 'WRONG'}")
print(f"{len(rows)} rows, {bad} wrong")
sys.exit(1 if bad or len(rows) != 10 else 0)
