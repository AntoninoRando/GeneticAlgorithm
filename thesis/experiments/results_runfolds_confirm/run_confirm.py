"""Driver of the pre-registered confirmatory rerun (README.md in this folder).

Three steps, each a subcommand, run from the repository root in WSL, each only
on a committed tree (see "Run log" in README.md for the full sequence):

    python3 thesis/experiments/results_runfolds_confirm/run_confirm.py generate
    python3 thesis/experiments/results_runfolds_confirm/run_confirm.py check
    python3 thesis/experiments/results_runfolds_confirm/run_confirm.py train

``generate`` makes the 20 datasets ``data/realistic_confirm/bNN`` with the
README's rules (data seeds, start times, pinned energy frequency), applies
check 1 (150 worlds, 5 runs; one regeneration with seed + 5, then stop) and
writes ``datasets.json`` after every dataset, with the commit and a hash of
each dataset's world files.  A dataset that already exists is kept only if its
report matches the rules.  ``check`` writes the descriptive checks 2 and 3 to
``checks.json``; they never exclude a dataset.  ``train`` writes
``provenance.json`` (refusing a second call from another commit or module),
then runs ONE ``run_ablation`` process per dataset: a shared pool would score
every job on one dataset, because the workers load their worlds once, from the
inherited GA_WORLDS_DIR.  Each WORKER records in its own result row the worlds
directory it loaded, a hash of those world files and of the compiled module it
imported; ``analysis.py`` checks them against ``datasets.json`` and
``provenance.json``.

All three refuse to run while a file the run imports is uncommitted.  Nothing
here reads a GP result to decide anything except the failure rule of the
README (a crashed run or a non-finite C is rerun once with the same seed).
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
EXPERIMENTS = os.path.join(ROOT, "thesis", "experiments")

# --- Pre-registered constants (README.md, "Data" and "Configurations") -------
B = 20                                   # datasets
RUNS = 5                                 # simulation runs per dataset
WORLDS = RUNS * 30                       # 30 windows of 10 s per run
DATA_ROOT = os.path.join(ROOT, "data", "realistic_confirm")
ORBITS = os.path.join(ROOT, "data", "orbits", "starlink_partial_2026-11-19.csv")
ORBITS_SHA256 = "50968adefe3c25dc0656b132291856c3ffdf151b040119788c38d9d617e91039"
ENERGY_CPU_HZ = "4641588833.612779"      # fitted for data/realistic (report.json)
EPOCH = dt.datetime(2026, 11, 19, 10, 10, 44, tzinfo=dt.timezone.utc)
SLOT_S = 3000                            # 5 runs x 600 s
SEED_START = 100                         # GP seeds of dataset b: 100 + 5b .. 104 + 5b
CONFIGS = ("noleak", "noleak_onerun_rotated")
DROP = ("job.numberOfHops", "job.transferTime")       # the noleak terminal set
CALL_TIMEOUT_S = 2 * 3600                # one dataset normally takes about 4 minutes

# Files whose code the run imports or that produced the data and the module.
# They must be committed before any step runs (README.md, "Provenance").
IMPORTED = ["utils.py", "data_processing", "include/scheduler", "bindings.cpp", "CMakeLists.txt",
            "thesis/experiments/run_ablation.py", "thesis/experiments/run_experiments.py",
            "thesis/experiments/world_split.py", "thesis/experiments/transfer_controls.py",
            "thesis/experiments/results_runfolds_confirm"]
# This experiment's own outputs, which may be uncommitted while it runs.
OUTPUT = re.compile(r"^((datasets|checks|provenance|analysis)\.json|analysis_output\.txt|b\d\d/.*)$")
# Files whose plan-time hashes the README lists (Deviation 1 is checked against these).
PLAN_FILES = ["thesis/experiments/run_ablation.py", "thesis/experiments/run_experiments.py",
              "thesis/experiments/world_split.py", "thesis/experiments/transfer_controls.py",
              "data_processing/data_factory.py", "data_processing/realistic_trace/generate.py",
              "data_processing/realistic_trace/simulator.py", "include/scheduler/fitness_evaluator.h",
              "include/scheduler/types.h", "include/scheduler/registry.h", "bindings.cpp"]
# Environment variables that would silently change the problem in the workers.
FOREIGN_ENV = ("GA_REAL_UNITS", "GA_LINK_DELAY_S", "GA_REACH", "GA_SPLIT")


def _read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)


def data_seed(b, replaced=False):
    return 3000 + 10 * b + (5 if replaced else 0)


def start_of(b):
    """b even: 11:00:44 + (b/2) x 3000 s; b odd: 10:10:44 - ((b+1)/2) x 3000 s."""
    if b % 2 == 0:
        return EPOCH + dt.timedelta(seconds=SLOT_S + (b // 2) * SLOT_S)
    return EPOCH - dt.timedelta(seconds=((b + 1) // 2) * SLOT_S)


def gp_seeds(b):
    return list(range(SEED_START + 5 * b, SEED_START + 5 * b + 5))


def dataset_dir(b):
    return os.path.join(DATA_ROOT, f"b{b:02d}")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_lf(path):
    """Hash with CRLF turned into LF, so a checkout's line endings do not matter."""
    with open(path, "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


def worlds_hash(worlds_dir):
    """One hash over what the GP loads: the worlds directory (manifest and world
    files, sorted by name) and the report.json next to it (runs, windows)."""
    h = hashlib.sha256()
    names = sorted(os.listdir(worlds_dir))
    files = [os.path.join(worlds_dir, n) for n in names]
    files.append(os.path.join(os.path.dirname(worlds_dir.rstrip("/")), "report.json"))
    for p in files:
        h.update(os.path.basename(p).encode() + b"\0" + sha256(p).encode() + b"\n")
    return h.hexdigest()


def world_files(d):
    w = os.path.join(d, "worlds")
    return sorted(p for p in os.listdir(w) if p.startswith("world_") and p.endswith(".csv")) \
        if os.path.isdir(w) else []


def check1(d):
    """Check 1 of the README: 150 worlds and a report with 5 runs."""
    report = os.path.join(d, "report.json")
    if not os.path.isfile(report):
        return "no report.json"
    runs = _read_json(report).get("runs")
    if runs != RUNS:
        return f"report.json says {runs} runs"
    n = len(world_files(d))
    return None if n == WORLDS else f"{n} worlds, expected {WORLDS}"


def follows_rules(b, report, replaced):
    """Problems of an existing dataset's report against the README's rules."""
    want = dict(seed=data_seed(b, replaced), runs=RUNS,
                first_start_utc=start_of(b).strftime("%Y-%m-%dT%H:%M:%SZ"),
                energy_cpu_hz_used=[float(ENERGY_CPU_HZ)], orbit=ORBITS_SHA256)
    got = dict(seed=report.get("seed"), runs=report.get("runs"),
               first_start_utc=report.get("first_start_utc"),
               energy_cpu_hz_used=report.get("energy_cpu_hz_used"),
               orbit=report.get("orbits", {}).get("file_sha256"))
    # The generator keeps the start as a Julian-day float and prints it cut to
    # whole seconds (e.g. 11:50:43 for 11:50:44 - 1e-5 s): compare within 1 s.
    try:
        reported = dt.datetime.strptime(got["first_start_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=dt.timezone.utc)
        if abs((reported - start_of(b)).total_seconds()) <= 1.0:
            got["first_start_utc"] = want["first_start_utc"]
    except (TypeError, ValueError):
        pass
    return [f"{k}: {got[k]!r}, rule {want[k]!r}" for k in want if got[k] != want[k]]


# --- Provenance ---------------------------------------------------------------

def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout


def uncommitted(porcelain):
    """Lines of ``git status --porcelain`` that block a step: any change to an
    imported file, except this experiment's own outputs (OUTPUT)."""
    own = os.path.relpath(HERE, ROOT).replace(os.sep, "/") + "/"
    keep = []
    for line in porcelain.splitlines():
        path = line[3:].strip().strip('"')
        if path.startswith(own) and OUTPUT.match(path[len(own):]):
            continue
        keep.append(line)
    return "\n".join(keep)


def require_committed():
    """The commit every step runs from; stops if an imported file is not committed."""
    dirty = uncommitted(_git("status", "--porcelain", "--untracked-files=all", "--", *IMPORTED))
    if dirty:
        raise SystemExit("Uncommitted changes in files the run imports (README.md, "
                         "'Provenance'): commit and push them first.\n" + dirty)
    return _git("rev-parse", "HEAD").strip()


def module_info():
    import scheduler                                                 # noqa: E402
    return dict(scheduler_file=scheduler.__file__, scheduler_sha256=sha256(scheduler.__file__),
                scheduler_build_type=getattr(scheduler, "build_type", None),
                scheduler_optimized=bool(scheduler.optimized))


def provenance(commit):
    info = module_info()
    if not info["scheduler_optimized"] or info["scheduler_build_type"] != "RelWithDebInfo":
        raise SystemExit(f"the scheduler module is a {info['scheduler_build_type']} build "
                         f"(optimised: {info['scheduler_optimized']}); build RelWithDebInfo from "
                         "this commit first (AGENT.md, README.md 'Run log' step 1)")
    return dict(commit=commit, branch=_git("rev-parse", "--abbrev-ref", "HEAD").strip(),
                python=sys.version.split()[0], **info,
                plan_files_sha256_lf={p: sha256_lf(os.path.join(ROOT, p)) for p in PLAN_FILES},
                git_status=_git("status", "--porcelain", "--untracked-files=all"),
                note="Module built from this commit's C++ sources by the Run log's step 1; "
                     "every worker also records the hash of the module it imported.")


# --- generate -------------------------------------------------------------------

def generate_one(b, replaced):
    d = dataset_dir(b)
    if os.path.isdir(d):
        shutil.rmtree(d)                  # only ever a dataset of this experiment
    cmd = [sys.executable, "-m", "data_processing.realistic_trace", "--orbits", ORBITS,
           "--output-dir", d, "--runs", str(RUNS), "--seed", str(data_seed(b, replaced)),
           "--start", start_of(b).strftime("%Y-%m-%dT%H:%M:%S"),
           "--energy-cpu-hz", ENERGY_CPU_HZ]
    print("  " + " ".join(os.path.relpath(c, ROOT) if c.startswith(ROOT) else c for c in cmd),
          flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True, stdout=subprocess.DEVNULL)


def cmd_generate(a):
    commit = require_committed()
    if sha256(ORBITS) != ORBITS_SHA256:
        raise SystemExit(f"{ORBITS}: not the orbit file of the plan (sha256 differs)")
    index = os.path.join(HERE, "datasets.json")
    old = {e["dataset"]: e for e in _read_json(index)} if os.path.isfile(index) else {}
    entries = []
    for b in range(B):
        d = dataset_dir(b)
        if os.path.exists(d) and not a.force:
            if b not in old:
                raise SystemExit(f"b{b:02d}: {d} exists but is not in datasets.json; "
                                 "delete it or use --force")
            replaced = bool(old[b].get("replaced"))
            problem = check1(d)
            if problem:
                raise SystemExit(f"b{b:02d}: the kept dataset fails check 1 ({problem}); "
                                 "regenerate it with --force")
            wrong = follows_rules(b, _read_json(os.path.join(d, "report.json")), replaced)
            if wrong:
                raise SystemExit(f"b{b:02d}: the kept dataset breaks the rules: {wrong}")
            print(f"b{b:02d}: exists and follows the rules, kept")
            made_at = old[b].get("commit")
        else:
            replaced = False
            generate_one(b, False)
            problem = check1(d)
            if problem:
                print(f"b{b:02d}: check 1 failed ({problem}); regenerating once with seed + 5")
                generate_one(b, True)
                replaced = True
                problem = check1(d)
            if problem:
                raise SystemExit(f"b{b:02d}: check 1 failed twice ({problem}). Stop: revise the "
                                 "plan under 'Deviations' before any GP run (README.md, check 1).")
            made_at = commit
        report = _read_json(os.path.join(d, "report.json"))
        wrong = follows_rules(b, report, replaced)
        if wrong:
            raise SystemExit(f"b{b:02d}: generated dataset breaks the rules: {wrong}")
        entries.append(dict(
            dataset=b, dir=os.path.relpath(d, ROOT).replace(os.sep, "/"),
            start_utc=start_of(b).isoformat(), data_seed=data_seed(b, replaced), replaced=replaced,
            commit=made_at, energy_cpu_hz_used=report.get("energy_cpu_hz_used"),
            orbit_sha256=report["orbits"]["file_sha256"],
            report_sha256=sha256(os.path.join(d, "report.json")),
            trace_sha256=sha256(os.path.join(d, "trace.csv")),
            worlds_sha256=worlds_hash(os.path.join(d, "worlds")),
            worlds=len(world_files(d))))
        _write_json(index, entries + [old[k] for k in sorted(old) if k > b])   # after every dataset
        e = entries[-1]
        print(f"b{b:02d}: start {e['start_utc']}, seed {e['data_seed']}, {e['worlds']} worlds"
              + (" (REPLACED)" if replaced else ""), flush=True)
    _write_json(index, entries)
    print(f"wrote {os.path.relpath(index, ROOT)} (commit {commit})")


# --- check ----------------------------------------------------------------------

def _satellites(path, limit):
    names = set()
    with open(path, newline="") as f:
        for k, row in enumerate(csv.DictReader(f)):
            if k >= limit:
                break
            name = (row.get("Server Name") or "").strip()
            if name and name != "N/A":
                names.add(name)
    return names


def _jaccard(a, b):
    return len(a & b) / len(a | b) if a | b else 0.0


def cmd_check(a):
    """Checks 2 and 3 of the README.  Descriptive only: never exclude a dataset.
    Check 3 is run_experiments.py --baselines-only's computation, per test run."""
    commit = require_committed()
    for k in FOREIGN_ENV:
        os.environ.pop(k, None)
    sys.path.insert(0, EXPERIMENTS)
    sys.path.insert(0, ROOT)
    import run_experiments as rx                                     # noqa: E402
    from world_split import world_runs                              # noqa: E402
    from data_processing.csv_preprocessing import load_world_paths  # noqa: E402
    from scheduler import FitnessEvaluator, SchedulerGP              # noqa: E402

    per_dataset, run_sets = [], {}
    for b in range(B):
        d = dataset_dir(b)
        paths = [str(p) for p in load_world_paths(os.path.join(d, "worlds"))]
        runs = world_runs(paths)
        sets = {}
        for p, r in zip(paths, runs):
            sets.setdefault(r, set()).update(_satellites(p, rx.ROW_LIMIT))
        run_sets[b] = set().union(*sets.values())
        within = [_jaccard(sets[i], sets[j]) for i in sets for j in sets if i < j]

        os.environ[rx.WORLDS_DIR_ENV] = os.path.join(d, "worlds")
        snaps, world_run = rx.load_all_worlds()
        ga = SchedulerGP([], [], seed=0)
        ga.initialize(populationSize=2, maxDepth=3, hoistRate=0.0)
        fe, P = FitnessEvaluator(rx.REG), ga.getPopulation()
        rules = {}
        for name, tree in rx.BASELINES.items():
            P[0].tree = tree
            rules[name] = {str(f): rx.mean_metrics(fe, P[0], [snaps[i] for i in range(len(snaps))
                                                              if world_run[i] == f])
                           for f in sorted(set(world_run))}
        upper, feasible = rx.completion_ceiling(snaps)
        per_dataset.append(dict(dataset=b, within_run_jaccard_max=max(within),
                                within_run_jaccard_mean=sum(within) / len(within),
                                satellites=len(run_sets[b]), rules_by_test_run=rules,
                                ceiling_upper=upper, ceiling_feasible=feasible))
        sjf = [round(v[0], 3) for v in rules["Shortest job first"].values()]
        print(f"b{b:02d}: within-run Jaccard max {max(within):.2f}; shortest job first C by run "
              f"{sjf}; ceiling {upper:.3f}", flush=True)
    between = [_jaccard(run_sets[i], run_sets[j]) for i in range(B) for j in range(i + 1, B)]
    _write_json(os.path.join(HERE, "checks.json"), dict(
        note="Checks 2 and 3 of README.md: descriptive, never a reason to exclude.",
        commit=commit, between_dataset_jaccard_max=max(between),
        between_dataset_jaccard_mean=sum(between) / len(between), datasets=per_dataset))
    print(f"between datasets: Jaccard max {max(between):.2f}, "
          f"mean {sum(between) / len(between):.3f}")


# --- train ----------------------------------------------------------------------

def _rows(path):
    return _read_json(path) if os.path.isfile(path) else []


def _ok(row):
    """The README's failure rule: a non-finite C (only C)."""
    return math.isfinite(row["C"])


def run_one(b, seeds, configs, out):
    """One run_ablation process on dataset b (a fresh pool, its own worlds).
    Returns the exit code, or None if it ran past the timeout."""
    stale = os.path.join(out, "ablation.json")
    if os.path.isfile(stale):
        os.remove(stale)                  # never read rows of an earlier, failed call
    cmd = [sys.executable, os.path.abspath(__file__), "_one", str(b), "--out", out,
           "--seed-start", str(seeds[0]), "--seeds", str(len(seeds)), "--configs", ",".join(configs)]
    with open(os.path.join(out, "run_output.txt"), "a") as log:
        log.write(f"\n# {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')} "
                  f"seeds {seeds[0]}..{seeds[-1]} configs {','.join(configs)}\n")
        log.flush()
        try:
            return subprocess.run(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                  timeout=CALL_TIMEOUT_S).returncode
        except subprocess.TimeoutExpired:
            log.write(f"# TIMEOUT after {CALL_TIMEOUT_S} s\n")
            return None


def cmd_train(a):
    commit = require_committed()
    entries = _read_json(os.path.join(HERE, "datasets.json"))
    prov_path = os.path.join(HERE, "provenance.json")
    prov = provenance(commit)
    if os.path.isfile(prov_path):
        first = _read_json(prov_path)
        if (first["commit"], first["scheduler_sha256"]) != (prov["commit"], prov["scheduler_sha256"]):
            raise SystemExit(f"provenance.json is from commit {first['commit']} with module "
                             f"{first['scheduler_sha256'][:12]}; this call is {prov['commit']} / "
                             f"{prov['scheduler_sha256'][:12]}. Blocks must not mix code.")
        calls = first.get("calls", [])
    else:
        first, calls = prov, []
    calls.append(dict(started_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                      datasets=a.datasets or "all", git_status=prov["git_status"]))
    _write_json(prov_path, dict(first, calls=calls))
    print(f"commit {commit}, module {prov['scheduler_sha256'][:12]}", flush=True)

    todo = [int(x) for x in a.datasets.split(",")] if a.datasets else list(range(B))
    for b in todo:
        e = entries[b]
        d = os.path.join(ROOT, e["dir"])
        if worlds_hash(os.path.join(d, "worlds")) != e["worlds_sha256"] or \
                sha256(os.path.join(d, "trace.csv")) != e["trace_sha256"]:
            raise SystemExit(f"b{b:02d}: dataset changed since datasets.json was written")
        out = os.path.join(HERE, f"b{b:02d}")
        os.makedirs(out, exist_ok=True)
        final = os.path.join(out, "ablation.json")
        failed = os.path.join(out, "failures.json")
        if os.path.isfile(final) and not (a.force and os.path.isfile(failed)):
            # Finished, with or without failures: the failure rule allows ONE rerun,
            # already spent.  --force retrains a block with failures (a deviation).
            print(f"b{b:02d}: done already" + (" (with failures.json)" if os.path.isfile(failed)
                                                else ""), flush=True)
            continue
        if os.path.isfile(failed):
            os.remove(failed)
            print(f"b{b:02d}: retraining a block with failures (--force): record it under "
                  "'Deviations'", flush=True)
        t0 = time.time()
        expected = {(c, s) for c in CONFIGS for s in gp_seeds(b)}
        tmp = os.path.join(out, "_call")
        os.makedirs(tmp, exist_ok=True)
        code = run_one(b, gp_seeds(b), CONFIGS, tmp)
        rows = {(r["config"], r["seed"]): r for r in _rows(os.path.join(tmp, "ablation.json"))}
        failures, reruns = [], []
        for key in sorted(expected):
            if key in rows and _ok(rows[key]):
                continue
            # Failure rule (README.md): rerun once with the same seed, report it.
            c, s = key
            print(f"b{b:02d}: {c} seed {s} failed (call exit {code}); rerunning once", flush=True)
            single = os.path.join(out, f"_rerun_{c}_{s}")
            os.makedirs(single, exist_ok=True)
            code2 = run_one(b, [s], [c], single)
            again = {(r["config"], r["seed"]): r for r in _rows(os.path.join(single, "ablation.json"))}
            reruns.append(dict(config=c, seed=s, first_exit=code, rerun_exit=code2))
            if key in again and _ok(again[key]):
                rows[key] = dict(again[key], rerun=True)
            else:
                rows.pop(key, None)
                failures.append(dict(config=c, seed=s))
        for r in rows.values():
            r.update(dataset=b, report_sha256=e["report_sha256"], trace_sha256=e["trace_sha256"],
                     commit=commit)
        if reruns:
            _write_json(os.path.join(out, "reruns.json"), reruns)
        if failures:
            _write_json(os.path.join(out, "failures.json"), failures)
        _write_json(final, sorted(rows.values(), key=lambda r: (r["config"], r["seed"])))
        print(f"b{b:02d}: {len(rows)} of {len(expected)} runs in {time.time() - t0:.0f} s"
              + (f", MISSING {failures}" if failures else ""), flush=True)


# --- _one (internal) ------------------------------------------------------------

_ORIGINAL_TRAIN_ONE = None
_WORKER = {}


def _recorded_train_one(args):
    """run_ablation.train_one, plus what THIS worker actually loaded and imported."""
    row = _ORIGINAL_TRAIN_ONE(args)
    if not _WORKER:
        import scheduler                                             # noqa: E402
        wd = os.environ["GA_WORLDS_DIR"]
        _WORKER.update(worker_worlds_dir=os.path.relpath(os.path.abspath(wd), ROOT).replace(os.sep, "/"),
                       worker_worlds_sha256=worlds_hash(wd),
                       worker_scheduler_sha256=sha256(scheduler.__file__),
                       worker_build_type=getattr(scheduler, "build_type", None))
    row.update(_WORKER)
    return row


def cmd_one(a):
    """Internal: one run_ablation call on dataset b, with the rotated arm registered."""
    global _ORIGINAL_TRAIN_ONE
    if not set(range(a.seed_start, a.seed_start + a.seeds)) <= set(gp_seeds(a.b)):
        raise SystemExit(f"b{a.b:02d}: seeds must lie in {gp_seeds(a.b)} (README.md)")
    if not set(a.configs.split(",")) <= set(CONFIGS):
        raise SystemExit(f"configs must be among {CONFIGS}")
    for k in FOREIGN_ENV:
        os.environ.pop(k, None)           # never the real-units or another problem
    sys.path.insert(0, EXPERIMENTS)
    sys.path.insert(0, ROOT)
    import run_ablation as ra                                        # noqa: E402
    # The one-run arm of the plan, registered here (when the call starts) so the
    # shared run_ablation.py is not edited.
    ra.CONFIGS["noleak_onerun_rotated"] = dict(dropTerminals=DROP, split="onerun_rotated")
    # Workers are forked (Linux): they inherit this wrapper, and run_ablation.main
    # looks train_one up in its module at call time.
    _ORIGINAL_TRAIN_ONE = ra.train_one
    ra.train_one = _recorded_train_one
    sys.argv = ["run_ablation.py", "--seeds", str(a.seeds), "--seed-start", str(a.seed_start),
                "--configs", a.configs, "--reference", "noleak", "--split", "runfolds",
                "--worlds-dir", os.path.join(dataset_dir(a.b), "worlds"), "--out", a.out]
    ra.main()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate", help="make the 20 datasets and apply check 1")
    g.add_argument("--force", action="store_true", help="regenerate datasets that exist")
    sub.add_parser("check", help="descriptive checks 2 and 3")
    t = sub.add_parser("train", help="the 200 GP runs, one process per dataset")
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
    {"generate": cmd_generate, "check": cmd_check, "train": cmd_train, "_one": cmd_one}[a.cmd](a)


if __name__ == "__main__":
    main()
