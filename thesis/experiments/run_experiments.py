"""Experiments for the thesis: train GP schedulers on training worlds and
evaluate them on held-out worlds against hand-written baselines.

Run from the project root (where the compiled `scheduler` module lives):
    python3 thesis/experiments/run_experiments.py --out thesis/experiments/results
"""
import argparse, json, os, sys, time, statistics as st

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scheduler import (SchedulerGP, FitnessEvaluator, SimulationSnapshot,
                       buildTerminalRegistry, ExprNode, NodeType)
from data_processing.data_factory import create_jobs_from_csv, create_satellites_from_csv
from data_processing.csv_preprocessing import load_world_paths
from world_split import N_TRAIN, SPLITS, split_indices, world_runs

ROW_LIMIT, TOP_K = 100, 20                       # 20 training worlds (N_TRAIN), see world_split.py
# Worlds to train and test on.  The default is the real simulator log.  Set the
# environment variable GA_WORLDS_DIR (or pass --worlds-dir, which sets it) to
# use another set, e.g. data/realistic/worlds from data_processing/realistic_trace.
# An environment variable, so that the worker processes of run_ablation.py see it.
WORLDS_DIR_ENV, DEFAULT_WORLDS_DIR = "GA_WORLDS_DIR", "data/worlds"
# Train/test split (world_split.py), an environment variable for the same reason.
# "auto": folds over simulation runs when the worlds come from several runs
# (data/realistic), worlds 0..19 / 20.. on a single run (data/worlds).  Results
# from before 2026-12-11 on data/realistic used "first20".
SPLIT_ENV = "GA_SPLIT"
# GA_REAL_UNITS=1 (or --real-units) loads the worlds with the trace's real values
# (data_processing/real_units.py) instead of the rescaled ones: another
# problem, never to be pooled with the default (literature_notes.md section 17).
REAL_UNITS_ENV = "GA_REAL_UNITS"
# Propagation delay of real-unit worlds.  Unset: per (job, satellite) pair from the
# data set's geometry files when it has them, else the constant 659 km / c
# (literature_notes.md section 18).  Only for the sensitivity analysis of
# online_posthoc.py: never pool results obtained with different values.
LINK_DELAY_ENV = "GA_LINK_DELAY_S"      # a number of seconds: one constant delay instead of the geometry
REACH_ENV = "GA_REACH"                  # which satellites get a link: one of real_units.REACH (default "neighbours")
# Which satellites a real-units world has: one of real_units.SATELLITE_SETS.
# "named" (default): those the log names in the window; "dome": every satellite
# in view (literature_notes.md section 22).  Another problem: never pool the two.
SATELLITES_ENV = "GA_SATELLITES"
REG = buildTerminalRegistry()
TERM = {t.name: i for i, t in enumerate(REG)}
OPS = {NodeType.ADD: "+", NodeType.SUB: "-", NodeType.MUL: "*", NodeType.DIV: "/?",
       NodeType.MAX_OP: "MAX", NodeType.MIN_OP: "MIN"}
UN = {NodeType.NEG: "-", NodeType.ABS: "ABS", NodeType.INV: "INV"}


def tostr(n):
    if n.nodeType == NodeType.TERMINAL: return REG[n.terminalIndex].name
    if n.nodeType == NodeType.CONST: return "c"
    ch = [tostr(c) for c in n.children]
    if n.nodeType in OPS:
        o = OPS[n.nodeType]
        return f"({ch[0]} {o} {ch[1]})" if o in "+-*" or o == "/?" else f"{o}({ch[0]}, {ch[1]})"
    return f"{UN[n.nodeType]}({ch[0]})"


def term(name):
    n = ExprNode(); n.nodeType = NodeType.TERMINAL; n.terminalIndex = TERM[name]; return n


def op(t, *kids):
    n = ExprNode(); n.nodeType = t; n.children = list(kids); return n


# pair.transferEstimate (registry entry 18) exists only for the estimated
# transfer model (FitnessEvaluator.estimatedTransfer).  Every run here uses the
# logged model, so it is left out; being the last entry, leaving it out draws
# terminals exactly as before it existed, and earlier results reproduce.
LOGGED_MODEL_EXCLUDED = [TERM["pair.transferEstimate"]]


BASELINES = {
    "FCFS (first-fit)":      op(NodeType.NEG, term("job.arrivalTime")),
    "Shortest job first":    op(NodeType.NEG, op(NodeType.ADD, term("job.executionTime"), term("job.transferTime"))),
    "Least-loaded satellite": op(NodeType.NEG, term("sat.completedTasks")),
    "Most energy left":      term("sat.remainingEnergy"),
}


_ALL_WORLDS = {}


def real_units_on():
    return os.environ.get(REAL_UNITS_ENV, "") not in ("", "0")


def satellite_set():
    """Which satellites a real-units world has: "named" (default) or "dome"
    (literature_notes.md section 22).  Two problems: never pool their results."""
    return os.environ.get(SATELLITES_ENV) or "named"


def provenance(worlds_dir=None):
    """One line for the head of a stored output: commit of the code, a
    fingerprint of the data, and the satellite set of a real-units world."""
    import hashlib
    import subprocess
    worlds_dir = worlds_dir or os.environ.get(WORLDS_DIR_ENV, DEFAULT_WORLDS_DIR)
    try:
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                              text=True, timeout=20).stdout.strip() or "unknown"
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                               capture_output=True, text=True, timeout=60).stdout.strip()
        code = head + (" + uncommitted changes" if dirty else "")
    except Exception:                                   # no git here
        code = "unknown"
    digest = hashlib.sha256()
    parent = os.path.dirname(os.path.abspath(worlds_dir))
    for path in (os.path.join(worlds_dir, "manifest.json"), os.path.join(parent, "report.json")):
        if os.path.isfile(path):
            with open(path, "rb") as handle:
                digest.update(handle.read().replace(b"\r\n", b"\n"))
    line = (f"Code: commit {code}. Data fingerprint (sha256 of manifest.json and report.json): "
            f"{digest.hexdigest()[:16]}.")
    if real_units_on():
        line += f" Satellites of a world: {satellite_set()}."
    return line


def load_all_worlds():
    """Every world of the worlds directory as a snapshot, and the simulation run
    of each (world_split.world_runs).  Loaded once per process."""
    worlds_dir = os.environ.get(WORLDS_DIR_ENV, DEFAULT_WORLDS_DIR)
    key = (worlds_dir, real_units_on(), os.environ.get(LINK_DELAY_ENV), os.environ.get(REACH_ENV),
           os.environ.get(SATELLITES_ENV))
    if key not in _ALL_WORLDS:
        paths = [str(p) for p in load_world_paths(worlds_dir)]
        if len(paths) <= N_TRAIN:
            raise SystemExit(f"{worlds_dir}: {len(paths)} world(s) found, but more than "
                             f"{N_TRAIN} are needed.")
        snaps = []
        if real_units_on():
            from data_processing import real_units as ru
            # The CPU power and the battery timeline are read from all worlds,
            # training and test: they describe the system, not a rule.
            # Propagation delay: per pair from the data set's geometry files
            # when it has them (literature_notes.md section 18); a number in
            # GA_LINK_DELAY_S gives one constant instead.
            delay = os.environ.get(LINK_DELAY_ENV)
            for w in ru.load_real_worlds(paths, limit=ROW_LIMIT, worlds_dir=worlds_dir,
                                         seeds=[1000 + i for i in range(len(paths))],
                                         link_delay_s=float(delay) if delay else None,
                                         reach=os.environ.get(REACH_ENV, "neighbours"),
                                         satellites=os.environ.get(SATELLITES_ENV) or "named"):
                snaps.append(SimulationSnapshot(w.minute, w.satellites, w.jobs, w.energy_rate))
        else:
            for i, p in enumerate(paths):
                seed = 1000 + i                  # same world for every method
                jobs = create_jobs_from_csv(p, limit=ROW_LIMIT, random_sample=False,
                                            sample_seed=seed)
                minute = float(max((j.arrivalTime for j in jobs), default=0))
                sats = create_satellites_from_csv(p, limit=ROW_LIMIT, seed=seed,
                                                  random_sample=False, sample_seed=seed,
                                                  snapshot_minute=minute)
                snaps.append(SimulationSnapshot(minute, sats, jobs))
        _ALL_WORLDS[key] = (snaps, world_runs(paths))
    return _ALL_WORLDS[key]


def split_for(seed=None, split=None):
    """The train/test split of one seed (world_split.split_indices): a dict with
    the index lists, the split used and the test run ("fold")."""
    _, runs = load_all_worlds()
    try:
        return split_indices(runs, split or os.environ.get(SPLIT_ENV, "auto"), seed)
    except ValueError as error:
        raise SystemExit(f"{os.environ.get(WORLDS_DIR_ENV, DEFAULT_WORLDS_DIR)}: {error}")


def load_worlds(seed=None, split=None):
    """(training snapshots, test snapshots) of one seed.  With folds over runs
    the test run depends on the seed; "first20" needs none."""
    snaps, _ = load_all_worlds()
    info = split_for(seed, split)
    return [snaps[i] for i in info["train"]], [snaps[i] for i in info["test"]]


# Hand-written rules for the online decoder (FitnessEvaluator.onlineDecoder).
# There the rule only chooses the satellite of the job that has just arrived,
# so job-only rules (FCFS, shortest job first) all reduce to "first feasible
# satellite": they are represented by the constant rule.
ONLINE_BASELINES = {
    "First feasible satellite": op(NodeType.SUB, term("job.arrivalTime"), term("job.arrivalTime")),
    "Earliest start":           op(NodeType.NEG, term("sat.cpuBusyUntil")),
    "Least-loaded satellite":   op(NodeType.NEG, term("sat.completedTasks")),
    "Most energy left":         term("sat.remainingEnergy"),
    "Fastest link":             op(NodeType.NEG, term("pair.transferEstimate")),
}


def pair_duration(j, s, delays=None):
    """d(j, s) of the estimated transfer model, e_j + payload_j / linkRate_s +
    delay(j, s), or None when s has no link to j (a negative entry of
    Job.linkDelays; detail::jobDuration and pairLinked in the core).
    ``delays`` is j.linkDelays, to read it once per job."""
    if delays is None:
        delays = j.linkDelays
    delay = (delays[s.id] if 0 <= s.id < len(delays) else -1.0) if delays else j.linkDelay
    if delay < 0:
        return None
    return j.executionTime + j.payload / s.linkRate + delay


def online_ceiling(snaps, estimated=True):
    """Upper bound on the success rate C of ANY rule under the online decoder.

    A relaxation, per world: a job can count only if some satellite could run
    it ALONE (idle, with its initial battery) within the deadline, the sunset
    and the battery; and the cheapest such jobs must fit in the pooled
    batteries.  Returns (mean bound, mean share of jobs feasible alone).
    No schedule of the online decoder completes more; the bound need not be
    reachable.  Derived here, not from a paper.
    """
    upper, alone = [], []
    for snap in snaps:
        jobs = [j for j in snap.jobs if j.arrivalTime <= snap.currentMinute]
        rate = list(snap.energyPerMinute)
        costs = []
        for j in jobs:
            best, delays = None, j.linkDelays
            for k, s in enumerate(snap.satellites):
                d = pair_duration(j, s, delays) if estimated else (j.executionTime + j.transferTime)
                if d is None:                    # no link: s is never offered j
                    continue
                cost = j.energy if j.energy > 0 else rate[k] * d
                # An idle satellite is free from cpuBusyUntil on (its dome entry).
                end = max(j.arrivalTime, s.cpuBusyUntil) + d
                if (end <= s.operationalUntil
                        and (j.deadline <= 0 or end - j.arrivalTime <= j.deadline)
                        and cost <= s.remainingEnergy):
                    best = cost if best is None else min(best, cost)
            if best is not None:
                costs.append(best)
        costs.sort()
        pool, k = sum(max(s.remainingEnergy, 0.0) for s in snap.satellites), 0
        for c in costs:
            if c > pool:
                break
            pool -= c
            k += 1
        n = max(1, len(jobs))
        upper.append(k / n)
        alone.append(len(costs) / n)
    return st.fmean(upper), st.fmean(alone)


def mean_metrics(fe, ind, snaps):
    r = [fe.evaluate_single(ind, s) for s in snaps]
    return [st.fmean(x[k] for x in r) for k in range(3)]       # C, R, E


def completion_ceiling(snaps, estimated=False):
    """Bounds on the completion ratio C that ANY rule can reach, from energy alone.

    The decoder accepts job j on satellite s only if rate_s * d_j is at most the
    remaining energy E_s (d_j = executionTime + transferTime), and then deducts
    it.  With the default rate of 1, a schedule is therefore a packing of job
    durations into satellite batteries.  Per world:

      upper     the largest k such that the k shortest jobs fit in the TOTAL
                energy sum_s E_s (a relaxation: batteries pooled), capped by
                sum_s floor(E_s / d_min).  No schedule completes more jobs.
      feasible  the number of jobs placed by first-fit, shortest job first: a
                real packing, so at least this many can be completed.

    Both ignore the sunset constraint, which makes "upper" still valid and
    "feasible" exact only when no sunset binds (true for worlds built by
    data_factory: the window is 300+ and jobs last at most 38).  Returns the
    two means over the worlds.

    With ``estimated`` the duration depends on the satellite,
    d(j, s) = e_j + payload_j / linkRate_s + linkDelay_j: "upper" packs each job
    at its shortest duration over the satellites (still a relaxation), and
    first-fit charges each satellite its own d(j, s).
    """
    upper, feasible = [], []
    def dur(j, sat):
        if estimated:
            d = pair_duration(j, sat)
            return float("inf") if d is None else d          # no link: never runs there
        return j.executionTime + j.transferTime

    for s in snaps:
        caps = [sat.remainingEnergy for sat in s.satellites]
        if not s.jobs or not caps:
            continue
        # Jobs ordered by their shortest duration (= the duration when it is
        # the same on every satellite, the logged model).
        order = sorted(s.jobs, key=lambda j: min(dur(j, sat) for sat in s.satellites))
        d = [min(dur(j, sat) for sat in s.satellites) for j in order]
        total, k, acc = sum(caps), 0, 0.0
        for x in d:
            if acc + x > total:
                break
            acc += x
            k += 1
        k = min(k, sum(int(c // d[0]) for c in caps))
        left, done = list(caps), 0
        for j in order:
            for i, c in enumerate(left):
                x = dur(j, s.satellites[i])
                if x <= c:
                    left[i] = c - x
                    done += 1
                    break
        upper.append(k / len(d))
        feasible.append(done / len(d))
    return st.fmean(upper), st.fmean(feasible)


def train(seed, pop, depth, gens, hoist, w, switch, train_s, test_s, ckpt=50):
    ga = SchedulerGP([], [], seed=seed)
    ga.initialize(populationSize=pop, maxDepth=depth, hoistRate=hoist,
                  excludedTerminals=LOGGED_MODEL_EXCLUDED)
    fe = FitnessEvaluator(REG)
    fe.weightJobs, fe.weightTime, fe.weightEnergy = w
    P = ga.getPopulation()
    rnd = [mean_metrics(fe, P[i], test_s) for i in range(len(P))]       # untrained trees
    rand_mean = [st.fmean(x[k] for x in rnd) for k in range(3)]
    curve = []
    for g in range(gens):
        snap = train_s[(g // switch) % len(train_s)]
        fe.evaluate(P, snap)
        if g % ckpt == 0 or g == gens - 1:
            b = max(range(len(P)), key=lambda i: P[i].fitness)
            curve.append([g + 1] + mean_metrics(fe, P[b], test_s))
        if g < gens - 1: ga.solveNextGeneration()
    top = sorted(range(len(P)), key=lambda i: -P[i].fitness)[:TOP_K]
    sc = []
    for i in top:
        m = mean_metrics(fe, P[i], train_s)
        sc.append((-m[0], m[1], i))              # max completion, then min response
    i = min(sc)[2]
    return dict(test=mean_metrics(fe, P[i], test_s), train=mean_metrics(fe, P[i], train_s),
                random=rand_mean, curve=curve, tree=tostr(P[i].tree), size=P[i].tree.size())


DEF = dict(pop=100, depth=4, gens=300, hoist=0.05, w=(0.60, 0.25, 0.15), switch=10)
SWEEPS = {
    "depth":  ("depth",  [2, 3, 4, 5, 6, 7]),
    "pop":    ("pop",    [20, 50, 100, 200, 400]),
    "gens":   ("gens",   [50, 100, 300, 1000]),
    "hoist":  ("hoist",  [0.0, 0.05, 0.2]),
    "switch": ("switch", [1, 10, 50, 10**9]),
    "weights": ("w", [(0.60, 0.25, 0.15), (1.0, 0.0, 0.0), (0.34, 0.33, 0.33), (0.2, 0.4, 0.4)]),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="thesis/experiments/results")
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--worlds-dir", default=None,
                    help="Directory of pre-split worlds (default data/worlds, or $GA_WORLDS_DIR).")
    ap.add_argument("--real-units", action="store_true",
                    help="Load the worlds with the trace's real values (milliseconds, joules, real "
                         "sunsets, deadlines; data_processing/real_units.py). With "
                         "--baselines-only it prints the hand-written rules under the online "
                         "decoder with the estimated transfer time.")
    ap.add_argument("--baselines-only", action="store_true",
                    help="Print the hand-written baselines on the test worlds and stop. They are "
                         "deterministic, take a second and write no file: a quick way to compare "
                         "two sets of worlds.")
    ap.add_argument("--split", choices=SPLITS, default=None,
                    help="Train/test split (thesis/experiments/world_split.py; default auto, or "
                         "$GA_SPLIT): folds over simulation runs on multi-run worlds, worlds "
                         "0..19 / 20.. otherwise. 'first20' reproduces results from before "
                         "2026-12-11.")
    a = ap.parse_args()
    if a.worlds_dir:
        os.environ[WORLDS_DIR_ENV] = a.worlds_dir
    if a.split:
        os.environ[SPLIT_ENV] = a.split
    if a.real_units:
        os.environ[REAL_UNITS_ENV] = "1"
    if real_units_on() and not a.baselines_only:
        raise SystemExit("--real-units is for --baselines-only here: the staged experiments below "
                         "are those of the rescaled problem. Train on real units with "
                         "run_ablation.py --real-units --configs online.")
    if not a.baselines_only:
        os.makedirs(a.out, exist_ok=True)
    snaps, world_run = load_all_worlds()
    n_runs = len(set(world_run))
    # The split of each seed.  With folds over runs, seed s is tested on run
    # s mod R, so --baselines-only shows every run once (seeds 0..R-1).
    seeds = range(n_runs if a.baselines_only else a.seeds)
    splits = {s: split_for(s) for s in seeds}
    first = splits[seeds[0]]
    print(f"split {first['split']}: {len(first['train'])} train worlds, "
          f"{len(first['test'])} test worlds per seed, {n_runs} simulation run(s)", flush=True)
    if first["fold"] is not None and len(seeds) % n_runs:
        print(f"WARNING: {len(seeds)} seeds do not cover the {n_runs} test runs equally.")

    # Baselines (deterministic) on the test worlds: on every test set used, and
    # on their union (each world once), which is what the GP means are set against.
    ga = SchedulerGP([], [], seed=0); ga.initialize(populationSize=2, maxDepth=3, hoistRate=0.0)
    fe = FitnessEvaluator(REG); P = ga.getPopulation()
    folds = sorted({sp["fold"] for sp in splits.values()}, key=lambda f: (f is None, f))
    fold_test = {f: next(sp["test"] for sp in splits.values() if sp["fold"] == f) for f in folds}
    union = sorted({i for t in fold_test.values() for i in t})
    if real_units_on():
        # Hand-written rules under the online decoder.  Nothing is trained, so
        # with folds over runs every world is scored once and each run is shown.
        fe.onlineDecoder = True; fe.estimatedTransfer = True
        print("REAL UNITS, online decoder, estimated transfer time (ms, J); hand-written rules")
        print(f"Satellites of a world: {satellite_set()} (\"named\" and \"dome\" are two problems)")
        print(f"{'baseline':26s} {'C':>7s} {'R ms':>8s} {'E J':>10s}"
              + ("".join(f" {'C run ' + str(f):>8s}" for f in folds) if len(folds) > 1 else ""))
        for name, tree in ONLINE_BASELINES.items():
            P[0].tree = tree
            c, r, e = mean_metrics(fe, P[0], [snaps[i] for i in union])
            per = ("".join(f" {mean_metrics(fe, P[0], [snaps[i] for i in fold_test[f]])[0]:8.3f}"
                           for f in folds) if len(folds) > 1 else "")
            print(f"{name:26s} {c:7.3f} {r:8.1f} {e:10.0f}{per}")
        upper, alone = online_ceiling([snaps[i] for i in union])
        print(f"\nCeiling on C for any rule (see online_ceiling): at most {upper:.3f}; "
              f"{alone:.3f} of the jobs can be run by some satellite on its own.")
        return
    base, base_by_fold = {}, {}
    for name, tree in BASELINES.items():
        P[0].tree = tree
        base[name] = mean_metrics(fe, P[0], [snaps[i] for i in union])
        base_by_fold[name] = {str(f): mean_metrics(fe, P[0], [snaps[i] for i in fold_test[f]])
                              for f in folds}
    if a.baselines_only:
        print(f"{'baseline':26s} {'C':>7s} {'R':>8s} {'E':>8s}"
              + ("".join(f" {'C run ' + str(f):>8s}" for f in folds) if len(folds) > 1 else ""))
        for name, (c, r, e) in base.items():
            per = ("".join(f" {base_by_fold[name][str(f)][0]:8.3f}" for f in folds)
                   if len(folds) > 1 else "")
            print(f"{name:26s} {c:7.3f} {r:8.2f} {e:8.1f}{per}")
        upper, feasible = completion_ceiling([snaps[i] for i in union])
        print(f"\nEnergy ceiling on C for any rule (see completion_ceiling): at most {upper:.3f}; "
              f"{feasible:.3f} is reached by packing the shortest jobs first.")
        return
    res = dict(baselines=base, baselines_by_fold=base_by_fold,
               defaults={k: (list(v) if isinstance(v, tuple) else v) for k, v in DEF.items()},
               n_train=len(first["train"]), n_test=len(first["test"]), split=first["split"],
               folds={str(s): sp["fold"] for s, sp in splits.items()},
               worlds_dir=os.environ.get(WORLDS_DIR_ENV, DEFAULT_WORLDS_DIR), runs=[])

    cache = {}
    def run(cfg, seed):
        key = (json.dumps(cfg, sort_keys=True), seed)
        if key not in cache:
            t = time.time()
            c = dict(cfg)
            train_s = [snaps[i] for i in splits[seed]["train"]]
            test_s = [snaps[i] for i in splits[seed]["test"]]
            cache[key] = train(seed, c["pop"], c["depth"], c["gens"], c["hoist"], tuple(c["w"]),
                               c["switch"], train_s, test_s, ckpt=50 if c["gens"] >= 300 else 10)
            cache[key]["seconds"] = time.time() - t
            cache[key]["fold"] = splits[seed]["fold"]
        return cache[key]

    jobs = [("main", dict(DEF, gens=1000), None)]
    jobs += [("default300", dict(DEF), None)]
    for sw, (k, vals) in SWEEPS.items():
        for v in vals:
            jobs.append((f"sweep:{sw}", dict(DEF, **{k: v}), v))
    for tag, cfg, v in jobs:
        for s in range(a.seeds):
            r = run(cfg, s)
            res["runs"].append(dict(tag=tag, value=(list(v) if isinstance(v, tuple) else v),
                                    cfg={k: (list(x) if isinstance(x, tuple) else x) for k, x in cfg.items()},
                                    seed=s, **r))
        print(tag, v, "done", flush=True)
        json.dump(res, open(os.path.join(a.out, "results.json"), "w"))


if __name__ == "__main__":
    main()
