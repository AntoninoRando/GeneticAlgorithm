"""Planned (exploratory) probe of README.md: retrain the 20 `noprofile` seeds
exactly as run_ablation.train_one does, check the stored result is reproduced,
then put SEF = -job.executionTime into the final population and apply the
run's own fitness and selection.

Run from the repository root with the scheduler module on PYTHONPATH:
    GA_WORLDS_DIR=data/realistic/worlds python3 \
        thesis/experiments/results_sef_probe_realistic/probe.py
Writes probe.json next to this file and prints the analysis.
"""
import json
import os
import statistics as st
import sys
import time
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "thesis", "experiments"))
os.chdir(REPO)
os.environ.setdefault("GA_WORLDS_DIR", "data/realistic/worlds")

import scheduler                                                          # noqa: E402
import formula_io                                                         # noqa: E402
import run_experiments as rx                                              # noqa: E402
import run_ablation as ra                                                 # noqa: E402

CONFIG = "noprofile"
SEF = "(-job.executionTime)"
NAMES = [t.name for t in rx.REG]
_SNAPS = None


def _init():
    global _SNAPS
    _SNAPS = rx.load_all_worlds()[0]


def tree_of(text):
    return formula_io.to_node(formula_io.parse(text, NAMES), scheduler, NAMES)


def metrics(fe, ind, worlds):
    return [tuple(fe.evaluate_single(ind, w)) for w in worlds]


def probe(seed):
    opts = dict(ra.CONFIGS[CONFIG])
    drop = tuple(opts.pop("dropTerminals")) + ("pair.transferEstimate",)
    assert not opts, f"unexpected options {opts}"     # noprofile sets nothing else
    split = rx.split_for(seed, None)
    train = [_SNAPS[i] for i in split["train"]]
    test = [_SNAPS[i] for i in split["test"]]
    fe = scheduler.FitnessEvaluator(rx.REG)
    excluded = sorted({rx.TERM[n] for n in drop})

    # ── training, as run_ablation.train_one (k = 1, no options) ───────────────
    ga = scheduler.SchedulerGP([], [], seed=seed)
    ga.initialize(populationSize=ra.POP, maxDepth=ra.DEPTH, hoistRate=ra.HOIST,
                  excludedTerminals=excluded)
    P = ga.getPopulation()
    for g in range(ra.GENS):
        idx = (g // ra.SWITCH) % len(train)
        fe.evaluate(P, train[idx])
        if g < ra.GENS - 1:
            ga.solveNextGeneration()
    w_last = ((ra.GENS - 1) // ra.SWITCH) % len(train)

    def select():
        top = sorted(range(len(P)), key=lambda i: -P[i].fitness)[:rx.TOP_K]
        ranked = []
        for i in top:
            m = rx.mean_metrics(fe, P[i], train)
            ranked.append((-m[0], m[1], i))
        return min(ranked)[2], top

    sel, _ = select()
    C, R, E = rx.mean_metrics(fe, P[sel], test)
    sel_tree = rx.tostr(P[sel].tree)

    # ── probe 1: a rule behaving like SEF already in P? ──────────────────────
    holder_ga = scheduler.SchedulerGP([], [], seed=1)
    holder_ga.initialize(populationSize=2, maxDepth=2)
    holder = holder_ga.getPopulation()[0]
    holder.tree = tree_of(SEF)
    sef_train = metrics(fe, holder, train)
    present = [i for i in range(len(P)) if metrics(fe, P[i], train) == sef_train]

    # ── probe 2: SEF replaces the worst individual; the run's selection ──────
    sel_train = metrics(fe, P[sel], train)
    worst = min(range(len(P)), key=lambda i: P[i].fitness)
    worst_mw = tuple(fe.evaluate_single(P[worst], train[w_last]))
    others_mw = [tuple(fe.evaluate_single(P[i], train[w_last])) for i in range(len(P)) if i != worst]
    sched = [m for m in others_mw if m[0] > 0]
    sets_bound = {
        "R": bool(worst_mw[0] > 0 and sched and (worst_mw[1] < min(m[1] for m in sched)
                                                 or worst_mw[1] > max(m[1] for m in sched))),
        "E": bool(worst_mw[2] < min(m[2] for m in others_mw) or worst_mw[2] > max(m[2] for m in others_mw)),
    }
    P[worst].tree = tree_of(SEF)
    fe.evaluate(P, train[w_last])
    order = sorted(range(len(P)), key=lambda i: -P[i].fitness)
    rank = order.index(worst) + 1
    new_sel, top = select()
    selected = bool(new_sel == worst or metrics(fe, P[new_sel], train) == sef_train)

    # ── probe 3: SEF's fitness rank on each training world ────────────────────
    ranks = []
    for w in train:
        fe.evaluate(P, w)
        order = sorted(range(len(P)), key=lambda i: -P[i].fitness)
        ranks.append(order.index(worst) + 1)

    # ── probe 4: fixed-bound fitness, SEF against the selected rule ──────────
    fb = scheduler.FitnessEvaluator(rx.REG)
    fb.fixedBounds = True
    sel_index = sel if sel != worst else None
    fixed = {"sef": [], "selected": []}
    for w in train:
        fb.evaluate(P, w)
        fixed["sef"].append(P[worst].fitness)
        if sel_index is not None:
            fixed["selected"].append(P[sel_index].fitness)

    if rank <= rx.TOP_K:
        verdict = "missed" if selected else "in top K, not selected"
    else:
        verdict = "trade-off"
    mean3 = lambda rows: [st.fmean(r[k] for r in rows) for k in range(3)]
    return dict(seed=seed, fold=split["fold"], C=C, R=R, E=E, tree=sel_tree,
                present=len(present), worst_sets_bound=sets_bound,
                rank_last=rank, in_top_k=rank <= rx.TOP_K, selected=selected,
                verdict=verdict, ranks_train=ranks,
                first_in_worlds=sum(r == 1 for r in ranks),
                train_sef=mean3(sef_train), train_selected=mean3(sel_train),
                fixed_sef=st.fmean(fixed["sef"]),
                fixed_selected=st.fmean(fixed["selected"]) if fixed["selected"] else None)


def main():
    stored = {r["seed"]: r for r in json.load(open(os.path.join(
        HERE, "..", "results_nodec_realistic", "ablation.json"), encoding="utf-8"))
        if r["config"] == CONFIG}
    t0 = time.time()
    with Pool(min(os.cpu_count() or 1, 10), initializer=_init) as pool:
        out = pool.map(probe, range(20))
    print(f"{len(out)} runs in {time.time() - t0:.0f} s")
    bad = [r["seed"] for r in out
           if r["tree"] != stored[r["seed"]]["tree"] or r["C"] != stored[r["seed"]]["C"]]
    if bad:
        raise SystemExit(f"reproduction check failed for seeds {bad}")
    print("reproduction check: all 20 selected trees and test C equal the stored ones")
    json.dump(out, open(os.path.join(HERE, "probe.json"), "w", encoding="utf-8"), indent=1)

    print("\nseed run verdict                 rank@last topK sel present firstIn/20 "
          "medRank  trainC sef/sel   trainR sef/sel   fixed sef/sel  boundR/E")
    for r in out:
        fs = r["fixed_selected"]
        print(f"{r['seed']:4d} {r['fold']:3d} {r['verdict']:23s} {r['rank_last']:9d} "
              f"{str(r['in_top_k'])[0]:>4s} {str(r['selected'])[0]:>3s} {r['present']:7d} "
              f"{r['first_in_worlds']:10d} {st.median(r['ranks_train']):7.1f}  "
              f"{r['train_sef'][0]:.3f}/{r['train_selected'][0]:.3f}  "
              f"{r['train_sef'][1]:6.2f}/{r['train_selected'][1]:6.2f}  "
              f"{r['fixed_sef']:+.4f}/{(fs if fs is not None else float('nan')):+.4f}  "
              f"{str(r['worst_sets_bound']['R'])[0]}/{str(r['worst_sets_bound']['E'])[0]}")

    counts = {}
    for r in out:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    print("\nverdicts over 20 seeds:", counts)
    for f in range(5):
        print(f"  run {f}: " + ", ".join(r["verdict"] for r in out if r["fold"] == f))
    if counts.get("missed", 0) >= 16:
        reading = "search failure"
    elif counts.get("trade-off", 0) >= 16:
        reading = "the objective's choice"
    else:
        reading = "mixed"
    print(f"planned reading: {reading}")
    fb = [r for r in out if r["fixed_selected"] is not None]
    print(f"fixed-bound fitness: SEF higher than the selected rule in "
          f"{sum(r['fixed_sef'] > r['fixed_selected'] for r in fb)} of {len(fb)} seeds")
    print(f"a rule behaving like SEF already in the final population: "
          f"{sum(r['present'] > 0 for r in out)} of 20 seeds")


if __name__ == "__main__":
    main()
