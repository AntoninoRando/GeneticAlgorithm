"""Driver of the fixed-bound confirmatory run (README.md in this folder).

The design of ``../results_runfolds_confirm_noprofile`` with the arms of this
plan (option 3, the user's choice of 2026-12-11): the default fitness P
(``noprofile``) against the fixed-bound fitness with the default weights Fb
(``noprofile_fixed``) and without the energy term Fc
(``noprofile_fixed_noenergy``).  All three arms are trained on folds over runs
(``runfolds``).  Same 20 datasets (``data/realistic_confirm``, checked
against the copies of ``datasets.json`` and ``checks.json`` here), same GP
seeds 100..199, same failure rule.  It reuses
``../results_runfolds_confirm/run_confirm.py`` and changes only its arms, its
output folder and what each worker records:

    python3 thesis/experiments/results_fixed_confirm/run_fixed.py train

Every row also holds the counterfactual picks of README.md ("Was it the
evolution or the final filter?"): run_ablation.train_one computes them when a
configuration carries ``counterfactualPicks``, which ``_one`` adds to the three
arms when the call starts (the shared configurations stay as committed).

``train`` refuses an uncommitted tree; ``_one`` refuses configurations or GP
settings other than the planned ones and records the settings in every row.
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXPERIMENTS = os.path.dirname(HERE)
FIRST = os.path.join(EXPERIMENTS, "results_runfolds_confirm")
NOPROFILE = os.path.join(EXPERIMENTS, "results_runfolds_confirm_noprofile")
sys.path.insert(0, NOPROFILE)
sys.path.insert(0, FIRST)
import run_confirm as rc                                             # noqa: E402
import run_noprofile as rnp                                          # noqa: E402

# --- Pre-registered (README.md, "Arms") ---------------------------------------
CONFIGS = ("noprofile", "noprofile_fixed", "noprofile_fixed_noenergy")
DROP = rnp.DROP                           # the noprofile terminal set (nine inputs)
PLANNED = {                               # run_ablation's entries, checked at call time
    "noprofile": dict(dropTerminals=DROP),
    "noprofile_fixed": dict(dropTerminals=DROP, fixedBounds=True),
    "noprofile_fixed_noenergy": dict(dropTerminals=DROP, fixedBounds=True,
                                     weights=(0.60, 0.25, 0.0)),
}
PICKS = {"Fb": (0.60, 0.25, 0.15), "Fc": (0.60, 0.25, 0.0)}   # fixed-bound filters tried on every arm
GP = rnp.GP                               # POP, DEPTH, GENS, HOIST, SWITCH
RX = rnp.RX                               # TOP_K, ROW_LIMIT
OWN = os.path.relpath(HERE, rc.ROOT).replace(os.sep, "/")
ANALYSIS_FILES = [os.path.join(FIRST, "analysis.py"), os.path.join(HERE, "analysis_fixed.py"),
                  os.path.join(HERE, "score_rules.py")]
_FIRST_PROVENANCE = rc.provenance


def configure():
    """Point run_confirm at this experiment: its arms, its folder, its files."""
    rc.HERE = HERE
    rc.CONFIGS = CONFIGS
    rc.DROP = DROP
    # This folder; formula_io (the lossless trees of the picks); the noprofile
    # rerun's folder, whose run_noprofile.py gives DROP, GP and RX and whose
    # rows the analysis compares with Arm P.
    for path in (OWN, "formula_io.py", "thesis/experiments/results_runfolds_confirm_noprofile"):
        if path not in rc.IMPORTED:
            rc.IMPORTED = rc.IMPORTED + [path]
    if "formula_io.py" not in rc.PLAN_FILES:
        rc.PLAN_FILES = rc.PLAN_FILES + ["formula_io.py"]
    rc.run_one = run_one
    rc.provenance = provenance
    # Outputs that may be uncommitted while the run goes on.
    rc.OUTPUT = re.compile(r"^(provenance\.json|analysis\.json|analysis_output\.txt|scores\.json|"
                           r"score_output\.txt|train_output\.txt|b\d\d/.*)$")
    if "GA_SATELLITES" not in rc.FOREIGN_ENV:
        rc.FOREIGN_ENV = rc.FOREIGN_ENV + ("GA_SATELLITES",)


def provenance(commit):
    """run_confirm.provenance, plus the hashes of the analysis code (checked at analysis)."""
    return dict(_FIRST_PROVENANCE(commit),
                analysis_sha256_lf={os.path.relpath(p, rc.ROOT).replace(os.sep, "/"): rc.sha256_lf(p)
                                    for p in ANALYSIS_FILES})


def run_one(b, seeds, configs, out):
    """run_confirm.run_one, but the subprocess is THIS driver's _one."""
    import datetime as dt
    import subprocess
    stale = os.path.join(out, "ablation.json")
    if os.path.isfile(stale):
        os.remove(stale)
    cmd = [sys.executable, os.path.abspath(__file__), "_one", str(b), "--out", out,
           "--seed-start", str(seeds[0]), "--seeds", str(len(seeds)), "--configs", ",".join(configs)]
    with open(os.path.join(out, "run_output.txt"), "a") as log:
        log.write(f"\n# {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')} "
                  f"seeds {seeds[0]}..{seeds[-1]} configs {','.join(configs)}\n")
        log.flush()
        try:
            return subprocess.run(cmd, cwd=rc.ROOT, stdout=log, stderr=subprocess.STDOUT,
                                  timeout=rc.CALL_TIMEOUT_S).returncode
        except subprocess.TimeoutExpired:
            log.write(f"# TIMEOUT after {rc.CALL_TIMEOUT_S} s\n")
            return None


def register(ra):
    """Check run_ablation's arms against the plan, then add the picks to them."""
    for name, want in PLANNED.items():
        got = dict(ra.CONFIGS.get(name, {}))
        if "dropTerminals" in got:
            got["dropTerminals"] = tuple(got["dropTerminals"])
        if "weights" in got:
            got["weights"] = tuple(got["weights"])
        if got != want:
            raise SystemExit(f"run_ablation's {name!r} is {got}, not the planned {want} (README.md)")
    for name in CONFIGS:
        ra.CONFIGS[name] = dict(PLANNED[name], counterfactualPicks=dict(PICKS))


def cmd_one(a):
    """Internal: one run_ablation call on dataset b, with the picks registered."""
    if not set(range(a.seed_start, a.seed_start + a.seeds)) <= set(rc.gp_seeds(a.b)):
        raise SystemExit(f"b{a.b:02d}: seeds must lie in {rc.gp_seeds(a.b)} (README.md)")
    if not set(a.configs.split(",")) <= set(CONFIGS):
        raise SystemExit(f"configs must be among {CONFIGS}")
    for k in rc.FOREIGN_ENV:
        os.environ.pop(k, None)
    sys.path.insert(0, rc.EXPERIMENTS)
    sys.path.insert(0, rc.ROOT)
    import run_ablation as ra                                        # noqa: E402
    register(ra)
    gp, rx = (ra.POP, ra.DEPTH, ra.GENS, ra.HOIST, ra.SWITCH), (ra.rx.TOP_K, ra.rx.ROW_LIMIT)
    if gp != GP or rx != RX:
        raise SystemExit(f"GP settings {gp} {rx} are not the planned {GP} {RX} (README.md)")
    rc._ORIGINAL_TRAIN_ONE = ra.train_one
    ra.train_one = _recorded_train_one
    sys.argv = ["run_ablation.py", "--seeds", str(a.seeds), "--seed-start", str(a.seed_start),
                "--configs", a.configs, "--reference", "noprofile", "--split", "runfolds",
                "--worlds-dir", os.path.join(rc.dataset_dir(a.b), "worlds"), "--out", a.out]
    ra.main()


def _recorded_train_one(args):
    """run_confirm's worker record, plus the GP settings this worker ran with."""
    import run_ablation as ra                                        # noqa: E402
    row = rc._recorded_train_one(args)
    row["gp"] = [ra.POP, ra.DEPTH, ra.GENS, ra.HOIST, ra.SWITCH, ra.rx.TOP_K, ra.rx.ROW_LIMIT]
    return row


def main():
    configure()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train", help="the 300 GP runs, one process per dataset")
    t.add_argument("--datasets", default=None, help="comma-separated dataset indices (default all)")
    t.add_argument("--force", action="store_true",
                   help="retrain a block that has failures.json (a deviation: record it)")
    o = sub.add_parser("_one")
    o.add_argument("b", type=int)
    o.add_argument("--out", required=True)
    o.add_argument("--seed-start", type=int, required=True)
    o.add_argument("--seeds", type=int, required=True)
    o.add_argument("--configs", required=True)
    a = ap.parse_args()
    if a.cmd == "train":
        for name in ("datasets.json", "checks.json"):
            if rc.sha256(os.path.join(HERE, name)) != rc.sha256(os.path.join(FIRST, name)):
                raise SystemExit(f"{name} differs from the first rerun's copy")
        rc.cmd_train(a)
    else:
        cmd_one(a)


if __name__ == "__main__":
    main()
