"""Driver of the noprofile rerun with new GP seeds (README.md in this folder).

The design of ``../results_runfolds_confirm_noprofile`` (both arms on the
``noprofile`` terminal set) with ONE change: the GP seeds are 1100 + 5b + f
instead of 100 + 5b + f, as in ``../results_runfolds_confirm_reseed``.  Same 20
datasets (checked against the copy of ``datasets.json`` in this folder), same
split rules, same failure rule.  The new seeds keep every run's test run and
training runs (s mod 5 is unchanged; floor(s / 5) grows by 200, a multiple of
4, so the rotation offset is unchanged).  It reuses
``../results_runfolds_confirm/run_confirm.py`` and changes only its arms, seeds
and output folder:

    python3 thesis/experiments/results_runfolds_confirm_noprofile_reseed/run_np_reseed.py reproduce
    python3 thesis/experiments/results_runfolds_confirm_noprofile_reseed/run_np_reseed.py train

``reproduce`` reruns, on the pre-registered blocks REPRO_BLOCKS, at this run's
commit and module and with each run's own driver (untouched): the noprofile
rerun's two arms with its seeds 100.. (run_noprofile.py _one), and the
reseeded noleak rerun's two arms with its seeds 1100.. (run_reseed.py _one).
It compares C and the selected tree with the stored rows.  Together they bind
every cell the analysis compares with this run (NP1, NL2; NL1 is reproduced
at NL2's commit by that run's own check) to this commit and module.

Both subcommands refuse an uncommitted tree; ``_one`` refuses GP settings
other than the planned ones and records them in every row.
"""
import argparse
import datetime as dt
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
FIRST = os.path.join(EXP, "results_runfolds_confirm")
NOPROFILE = os.path.join(EXP, "results_runfolds_confirm_noprofile")
RESEED = os.path.join(EXP, "results_runfolds_confirm_reseed")
sys.path.insert(0, FIRST)
import run_confirm as rc                                             # noqa: E402

# --- Pre-registered (README.md, "The one change") ------------------------------
SEED_START = 1100                         # GP seeds of dataset b: 1100 + 5b .. 1104 + 5b
FIRST_SEED_START = 100                    # the second rerun's
CONFIGS = ("noprofile", "noprofile_onerun_rotated")
DROP = ("job.numberOfHops", "job.transferTime", "job.ram", "sat.elevationAngle",
        "sat.latency", "sat.bandwidth", "sat.networkCapacity", "sat.cpuCapacity",
        "sat.loadRatio")                  # run_ablation's "noprofile" (checked at call time)
OWN = os.path.relpath(HERE, rc.ROOT).replace(os.sep, "/")
GP = (100, 4, 300, 0.05, 10)              # run_ablation's POP, DEPTH, GENS, HOIST, SWITCH
RX = (20, 100)                            # run_experiments' TOP_K, ROW_LIMIT
REPRO_BLOCKS = (0, 1)                     # fixed in the plan, before any result
NOLEAK_CONFIGS = ("noleak", "noleak_onerun_rotated")
# (label, driver, configs, seed start, folder of the stored rows)
REPRO_RUNS = (("np1", os.path.join(NOPROFILE, "run_noprofile.py"), CONFIGS, FIRST_SEED_START, NOPROFILE),
              ("nl2", os.path.join(RESEED, "run_reseed.py"), NOLEAK_CONFIGS, SEED_START, RESEED))
ANALYSIS_FILES = [os.path.join(FIRST, "analysis.py"), os.path.join(HERE, "analysis_np_reseed.py")]
_FIRST_PROVENANCE = rc.provenance


def configure():
    """Point run_confirm at this experiment: its arms, seeds, folder and files."""
    rc.HERE = HERE
    rc.SEED_START = SEED_START
    rc.CONFIGS = CONFIGS
    rc.DROP = DROP
    if OWN not in rc.IMPORTED:
        rc.IMPORTED = rc.IMPORTED + [OWN]
    rc.run_one = run_one
    rc.provenance = provenance
    rc.OUTPUT = re.compile(r"^(provenance\.json|analysis\.json|analysis_output\.txt|"
                           r"b\d\d/.*|reproduce/.*)$")
    if "GA_SATELLITES" not in rc.FOREIGN_ENV:
        rc.FOREIGN_ENV = rc.FOREIGN_ENV + ("GA_SATELLITES",)


def same_split_seed(s):
    """The earlier reruns' seed with the same dataset, test run and training runs."""
    return s - (SEED_START - FIRST_SEED_START)


def provenance(commit):
    """run_confirm.provenance, plus the seeds and the hashes of the analysis code."""
    return dict(_FIRST_PROVENANCE(commit), seed_start=SEED_START,
                analysis_sha256_lf={os.path.relpath(p, rc.ROOT).replace(os.sep, "/"): rc.sha256_lf(p)
                                    for p in ANALYSIS_FILES})


def run_one(b, seeds, configs, out):
    """run_confirm.run_one, but the subprocess is THIS driver's _one."""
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


def cmd_one(a):
    """Internal: one run_ablation call on dataset b, with the rotated arm registered."""
    if rc.SEED_START != SEED_START:
        raise SystemExit("run_confirm is not configured for this experiment's seeds")
    if not set(range(a.seed_start, a.seed_start + a.seeds)) <= set(rc.gp_seeds(a.b)):
        raise SystemExit(f"b{a.b:02d}: seeds must lie in {rc.gp_seeds(a.b)} (README.md)")
    if not set(a.configs.split(",")) <= set(CONFIGS):
        raise SystemExit(f"configs must be among {CONFIGS}")
    for k in rc.FOREIGN_ENV:
        os.environ.pop(k, None)
    sys.path.insert(0, rc.EXPERIMENTS)
    sys.path.insert(0, rc.ROOT)
    import run_ablation as ra                                        # noqa: E402
    if tuple(ra.CONFIGS["noprofile"].get("dropTerminals", ())) != DROP or \
            set(ra.CONFIGS["noprofile"]) != {"dropTerminals"}:
        raise SystemExit("run_ablation's 'noprofile' is not the planned terminal set")
    gp, rx = (ra.POP, ra.DEPTH, ra.GENS, ra.HOIST, ra.SWITCH), (ra.rx.TOP_K, ra.rx.ROW_LIMIT)
    if gp != GP or rx != RX:
        raise SystemExit(f"GP settings {gp} {rx} are not the planned {GP} {RX} (README.md)")
    ra.CONFIGS["noprofile_onerun_rotated"] = dict(dropTerminals=DROP, split="onerun_rotated")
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


def cmd_reproduce(a):
    """NP1's and NL2's arms and seeds on REPRO_BLOCKS, with their own drivers, here."""
    commit = rc.require_committed()
    prov = provenance(commit)
    result = dict(commit=commit, scheduler_sha256=prov["scheduler_sha256"], runs={})
    for label, driver, configs, start, folder in REPRO_RUNS:
        blocks = {}
        for b in REPRO_BLOCKS:
            out = os.path.join(HERE, "reproduce", label, f"b{b:02d}")
            os.makedirs(out, exist_ok=True)
            cmd = [sys.executable, driver, "_one", str(b), "--out", out,
                   "--seed-start", str(start + 5 * b), "--seeds", "5", "--configs", ",".join(configs)]
            with open(os.path.join(out, "run_output.txt"), "w") as log:
                try:
                    code = subprocess.run(cmd, cwd=rc.ROOT, stdout=log, stderr=subprocess.STDOUT,
                                          timeout=rc.CALL_TIMEOUT_S).returncode
                except subprocess.TimeoutExpired:
                    log.write(f"# TIMEOUT after {rc.CALL_TIMEOUT_S} s\n")
                    code = None
            new = {(r["config"], r["seed"]): r for r in rc._rows(os.path.join(out, "ablation.json"))}
            old = {(r["config"], r["seed"]): r for r in rc._read_json(
                os.path.join(folder, f"b{b:02d}", "ablation.json"))}
            same = {f"{c},{s}": ((c, s) in new and new[(c, s)]["C"] == old[(c, s)]["C"]
                                 and new[(c, s)]["tree"] == old[(c, s)]["tree"])
                    for (c, s) in sorted(old)}
            blocks[str(b)] = dict(exit=code, runs=len(new), identical=same)
            print(f"{label} b{b:02d}: {sum(same.values())} of {len(same)} stored runs identical "
                  f"(C and tree)", flush=True)
        result["runs"][label] = blocks
    result["reproduced"] = all(all(v["identical"].values()) and len(v["identical"]) == 10
                               and v["runs"] == 10
                               for blocks in result["runs"].values() for v in blocks.values())
    rc._write_json(os.path.join(HERE, "reproduce", "result.json"), result)
    print("REPRODUCED" if result["reproduced"] else "NOT REPRODUCED: the comparisons with the "
          "earlier reruns are confounded with the code change (README.md)", flush=True)


def main():
    configure()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train", help="the 200 GP runs, one process per dataset")
    t.add_argument("--datasets", default=None, help="comma-separated dataset indices (default all)")
    t.add_argument("--force", action="store_true",
                   help="retrain a block that has failures.json (a deviation: record it)")
    sub.add_parser("reproduce", help="NP1's and NL2's runs on REPRO_BLOCKS, here")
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
    elif a.cmd == "reproduce":
        cmd_reproduce(a)
    else:
        cmd_one(a)


if __name__ == "__main__":
    main()
