"""Scores of the fixed-bound run that need the module and the worlds (README.md,
"Secondary" and "Rules"), written to scores.json for analysis_fixed.py:

    python3 thesis/experiments/results_fixed_confirm/score_rules.py | tee \
        thesis/experiments/results_fixed_confirm/score_output.txt

Run after ``run_fixed.py train``, with the module of the run (its hash must be
provenance.json's).  For every dataset b, checked against datasets.json:

* ``rmax``: per test run f, the bound Rmax of each test world;
* ``sef``: per test run f, the per-world (C, R, E) of "shortest execution
  first", -job.executionTime, on the 30 test worlds of run f;
* per seed and arm: the per-world (C, R, E) of the selected rule, rebuilt from
  its lossless tree (row["counterfactual"]["selected"]["tree_json"]).  Their
  means must equal the row's C, R, E (a check that the rebuilt rule is the
  trained one), and ``like_sef`` says whether they equal SEF's on all 30 worlds;
* ``common``: per seed, fixed-bound arm F and test world, the number of tasks
  both F's and P's selected rules schedule and the mean response
  (completion - arrival) of each rule over those tasks.

It prints only checks, never a result.  The scores use the default evaluator:
C, R and E do not depend on the fitness, so they are the trained arms' own.
"""
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_fixed as rf                                               # noqa: E402

rc = rf.rc
rf.configure()                    # this experiment's IMPORTED and OUTPUT for require_committed
os.chdir(rc.ROOT)
sys.path.insert(0, rc.EXPERIMENTS)
sys.path.insert(0, rc.ROOT)
import formula_io                                                    # noqa: E402
import run_experiments as rx                                         # noqa: E402
import scheduler                                                     # noqa: E402

ARMS = rf.CONFIGS                     # P, Fb, Fc
FIXED = {"Fb": ARMS[1], "Fc": ARMS[2]}
SEF = "(-job.executionTime)"
NAMES = [t.name for t in rx.REG]


def holder():
    ga = scheduler.SchedulerGP([], [], seed=1)
    ga.initialize(populationSize=2, maxDepth=2)
    return ga.getPopulation()[0]


def per_world(fe, ind, worlds):
    return [list(fe.evaluate_single(ind, w)) for w in worlds]


def responses(fe, ind, w):
    return {j: end - w.jobs[j].arrivalTime for j, _, _, end in fe.schedule(ind, w)}


def score_dataset(b, entry, rows, fe):
    wd = os.path.join(rc.ROOT, entry["dir"], "worlds")
    if rc.worlds_hash(wd) != entry["worlds_sha256"]:
        raise SystemExit(f"b{b:02d}: worlds differ from datasets.json")
    os.environ[rx.WORLDS_DIR_ENV] = wd
    rx._ALL_WORLDS.clear()
    snaps, _ = rx.load_all_worlds()
    sef, rule = holder(), holder()
    sef.tree = formula_io.to_node(formula_io.parse(SEF, NAMES), scheduler, NAMES)
    out = dict(worlds_sha256=entry["worlds_sha256"], sef={}, rmax={}, seeds={})
    checks = 0
    for f in range(rc.RUNS):
        s = rc.SEED_START + 5 * b + f
        split = rx.split_for(s, "runfolds")
        if split["fold"] != f:
            raise SystemExit(f"b{b:02d} seed {s}: test run {split['fold']}, expected {f}")
        test = [snaps[i] for i in split["test"]]
        out["sef"][str(f)] = per_world(fe, sef, test)
        # Rmax of each test world, for the fixed-bound time term R~ (method.tex, eq:Rtilde).
        out["rmax"][str(f)] = [scheduler.FitnessEvaluator.world_bounds(w)[0] for w in test]
        seed = dict(arms={}, common={})
        sched = {}
        for arm in ARMS:
            r = rows[(arm, s)]
            rule.tree = formula_io.to_node(r["counterfactual"]["selected"]["tree_json"],
                                           scheduler, NAMES)
            pw = per_world(fe, rule, test)
            means = [st.fmean(x[k] for x in pw) for k in range(3)]
            if any(abs(m - r[k]) > 1e-9 for m, k in zip(means, ("C", "R", "E"))):
                raise SystemExit(f"b{b:02d} {arm} seed {s}: rebuilt rule scores {means}, "
                                 f"row {r['C'], r['R'], r['E']}")
            checks += 1
            seed["arms"][arm] = dict(per_world=pw, like_sef=pw == out["sef"][str(f)])
            sched[arm] = [responses(fe, rule, w) for w in test]
        for label, arm in FIXED.items():
            common = []
            for a, p in zip(sched[arm], sched[ARMS[0]]):
                both = set(a) & set(p)
                common.append(dict(n_both=len(both),
                                   r_f=st.fmean(a[j] for j in both) if both else None,
                                   r_p=st.fmean(p[j] for j in both) if both else None))
            seed["common"][label] = common
        out["seeds"][str(s)] = seed
    return out, checks


def main():
    prov = rc._read_json(os.path.join(HERE, "provenance.json"))
    # The scoring code must be the run's: a committed tree at the run's commit.
    head = rc.require_committed()
    if head != prov["commit"]:
        raise SystemExit(f"HEAD is {head}, the run is {prov['commit']}: score at the run's commit")
    for k in rc.FOREIGN_ENV:              # as run_fixed._one: no other loader, split or set
        os.environ.pop(k, None)
    module = rc.sha256(scheduler.__file__)
    if module != prov["scheduler_sha256"]:
        raise SystemExit("the scheduler module is not the one the run used (provenance.json)")
    datasets = rc._read_json(os.path.join(HERE, "datasets.json"))
    fe = scheduler.FitnessEvaluator(rx.REG)            # default decoder; C, R, E only
    result = dict(module_sha256=module, run_commit=prov["commit"], head=head,
                  score_rules_sha256_lf=rc.sha256_lf(os.path.abspath(__file__)),
                  datasets={})
    total = 0
    for b, entry in enumerate(datasets):
        path = os.path.join(HERE, f"b{b:02d}", "ablation.json")
        if not os.path.isfile(path):
            print(f"b{b:02d}: no rows, skipped", flush=True)
            continue
        rows = {(r["config"], r["seed"]): r for r in rc._read_json(path)}
        if not all((a, rc.SEED_START + 5 * b + f) in rows for a in ARMS for f in range(rc.RUNS)):
            print(f"b{b:02d}: incomplete block, skipped", flush=True)
            continue
        result["datasets"][str(b)], n = score_dataset(b, entry, rows, fe)
        total += n
        print(f"b{b:02d}: {n} rebuilt rules reproduce their rows", flush=True)
    rc._write_json(os.path.join(HERE, "scores.json"), result)
    print(f"{total} rules checked; scores.json written")


if __name__ == "__main__":
    main()
