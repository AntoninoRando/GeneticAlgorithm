"""POST HOC checks of the SEF probe (added after the referee review of
2026-12-11; not in the plan).  Same retraining as probe.py (reproduction
checked again), then on each final population P:

  A. every training world in the role of the last one: P is evaluated on that
     world after SEF replaced the lowest-fitness individual, the run's
     selection is applied, and the planned three-way verdict is recorded;
  B. SEF's rank on the last world with ties shown as a range, and with SEF in
     place of the median individual instead of the worst;
  C. selection over the WHOLE population by mean training C (then R): does it
     return SEF or a rule behaving like it?  How many rules of P have a higher
     mean training C than SEF?
  D. fixed-bound fitness: SEF's rank in P by its mean over the 20 training
     worlds, and the number of worlds where it is in the top 20;
  E. mechanism: on each training world, the mean response time of the jobs
     that SEF and the selected rule BOTH schedule, the number scheduled by
     each, and the mean execution time of the jobs each schedules.

Run from the repository root:
    GA_WORLDS_DIR=data/realistic/worlds python3 \
        thesis/experiments/results_sef_probe_realistic/posthoc.py
Writes posthoc.json next to this file and prints the summary.
"""
import json
import os
import statistics as st
import sys
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import probe                                                              # noqa: E402  (sets paths)
from probe import scheduler, rx, ra, tree_of, metrics, SEF, CONFIG       # noqa: E402

VERDICTS = ("missed", "in top K, not selected", "trade-off")


def _init():
    probe._init()


def check(seed):
    snaps = probe._SNAPS
    drop = tuple(ra.CONFIGS[CONFIG]["dropTerminals"]) + ("pair.transferEstimate",)
    split = rx.split_for(seed, None)
    train = [snaps[i] for i in split["train"]]
    fe = scheduler.FitnessEvaluator(rx.REG)
    ga = scheduler.SchedulerGP([], [], seed=seed)
    ga.initialize(populationSize=ra.POP, maxDepth=ra.DEPTH, hoistRate=ra.HOIST,
                  excludedTerminals=sorted({rx.TERM[n] for n in drop}))
    P = ga.getPopulation()
    for g in range(ra.GENS):
        fe.evaluate(P, train[(g // ra.SWITCH) % len(train)])
        if g < ra.GENS - 1:
            ga.solveNextGeneration()
    w_last = ((ra.GENS - 1) // ra.SWITCH) % len(train)

    cache = {}

    def mean_train(i):
        if i not in cache:
            cache[i] = rx.mean_metrics(fe, P[i], train)
        return cache[i]

    def select():
        top = sorted(range(len(P)), key=lambda i: -P[i].fitness)[:rx.TOP_K]
        return min((-mean_train(i)[0], mean_train(i)[1], i) for i in top)[2]

    sel = select()
    sel_tree = rx.tostr(P[sel].tree)
    hga = scheduler.SchedulerGP([], [], seed=1)
    hga.initialize(populationSize=2, maxDepth=2)
    holder = hga.getPopulation()[0]
    holder.tree = tree_of(SEF)
    sef_rows = metrics(fe, holder, train)
    sef_mean = [st.fmean(r[k] for r in sef_rows) for k in range(3)]
    sel_ind_tree = P[sel].tree
    sel_rows = metrics(fe, P[sel], train)

    order0 = sorted(range(len(P)), key=lambda i: -P[i].fitness)
    worst, median = order0[-1], order0[len(P) // 2]
    original = {worst: P[worst].tree, median: P[median].tree}

    # B (median replacement first, on the untouched population)
    P[median].tree = tree_of(SEF)
    fe.evaluate(P, train[w_last])
    rank_median = 1 + sum(P[i].fitness > P[median].fitness for i in range(len(P)))
    P[median].tree = original[median]

    # SEF in place of the worst individual, as in probe.py
    P[worst].tree = tree_of(SEF)
    cache.clear()
    like = lambda i: i == worst or metrics(fe, P[i], train) == sef_rows

    # A: every world as the last one
    per_world = []
    for w in train:
        fe.evaluate(P, w)
        f = P[worst].fitness
        hi = sum(P[i].fitness > f for i in range(len(P)))
        eq = sum(P[i].fitness == f for i in range(len(P)) if i != worst)
        s = select()
        if hi + 1 > rx.TOP_K:
            v = "trade-off"
        elif like(s):
            v = "missed"
        else:
            v = "in top K, not selected"
        per_world.append(dict(rank=[hi + 1, hi + 1 + eq], verdict=v))

    # C: whole-population selection by training C
    best_all = min((-mean_train(i)[0], mean_train(i)[1], i) for i in range(len(P)))[2]
    n_higher = sum(mean_train(i)[0] > sef_mean[0] + 1e-12 for i in range(len(P)))

    # D: fixed-bound fitness
    fb = scheduler.FitnessEvaluator(rx.REG)
    fb.fixedBounds = True
    table = []
    for w in train:
        fb.evaluate(P, w)
        table.append([P[i].fitness for i in range(len(P))])
    mean_fb = [st.fmean(row[i] for row in table) for i in range(len(P))]
    fb_rank = 1 + sum(mean_fb[i] > mean_fb[worst] for i in range(len(P)))
    fb_top = sum(1 + sum(row[i] > row[worst] for i in range(len(P))) <= rx.TOP_K for row in table)

    # E: mechanism, SEF against the selected rule
    sel_holder_ga = scheduler.SchedulerGP([], [], seed=1)
    sel_holder_ga.initialize(populationSize=2, maxDepth=2)
    sel_holder = sel_holder_ga.getPopulation()[0]
    sel_holder.tree = sel_ind_tree
    common = []
    for w in train:
        a = {j: end - w.jobs[j].arrivalTime for j, _, _, end in fe.schedule(holder, w)}
        b = {j: end - w.jobs[j].arrivalTime for j, _, _, end in fe.schedule(sel_holder, w)}
        both = set(a) & set(b)
        common.append(dict(
            n_sef=len(a), n_sel=len(b), n_both=len(both),
            r_sef=st.fmean(a[j] for j in both) if both else None,
            r_sel=st.fmean(b[j] for j in both) if both else None,
            exec_sef=st.fmean(float(w.jobs[j].executionTime) for j in a) if a else None,
            exec_sel=st.fmean(float(w.jobs[j].executionTime) for j in b) if b else None))

    return dict(seed=seed, fold=split["fold"], tree=sel_tree, w_last=w_last,
                sel_train=[st.fmean(r[k] for r in sel_rows) for k in range(3)],
                per_world=per_world, rank_median=rank_median,
                whole_pop_selects_sef=bool(like(best_all)), n_higher_train_C=n_higher,
                fb_rank_in_P=fb_rank, fb_top20_worlds=fb_top, common=common)


def main():
    stored = {r["seed"]: r for r in json.load(open(os.path.join(
        HERE, "..", "results_nodec_realistic", "ablation.json"), encoding="utf-8"))
        if r["config"] == CONFIG}
    with Pool(min(os.cpu_count() or 1, 10), initializer=_init) as pool:
        out = pool.map(check, range(20))
    if any(r["tree"] != stored[r["seed"]]["tree"] for r in out):
        raise SystemExit("reproduction check failed")
    print("reproduction check: all 20 selected trees equal the stored ones")
    json.dump(out, open(os.path.join(HERE, "posthoc.json"), "w", encoding="utf-8"), indent=1)

    behaviours = {tuple(round(x, 9) for x in r["sel_train"]) for r in out}
    print(f"distinct selected rules by training (C, R, E): {len(behaviours)} of 20")

    print("\nA. Each training world in the role of the last one (planned three-way verdict)")
    print("   world  missed  topK-not-sel  trade-off  reading")
    readings = {}
    for w in range(20):
        c = {v: sum(r["per_world"][w]["verdict"] == v for r in out) for v in VERDICTS}
        reading = ("search failure" if c["missed"] >= 16 else
                   "the objective's choice" if c["trade-off"] >= 16 else "mixed")
        readings[reading] = readings.get(reading, 0) + 1
        mark = "  <- the actual last world" if w == out[0]["w_last"] else ""
        print(f"   {w:5d}  {c['missed']:6d}  {c['in top K, not selected']:12d}  "
              f"{c['trade-off']:9d}  {reading}{mark}")
    print(f"   readings over the 20 worlds: {readings}")
    any_missed = sum(any(p["verdict"] == "missed" for p in r["per_world"]) for r in out)
    print(f"   seeds in which SEF is selected on at least one world: {any_missed} of 20")
    print("   per run (worlds, out of 20, on which each seed's selection returns SEF):")
    for f in range(5):
        print(f"     run {f}: " + ", ".join(
            str(sum(p["verdict"] == "missed" for p in r["per_world"])) for r in out if r["fold"] == f))

    print("\nB. Rank on the actual last world: tie range, and with SEF replacing the median")
    for r in out:
        lo, hi = r["per_world"][r["w_last"]]["rank"]
        print(f"   seed {r['seed']:2d}: worst replaced {lo}-{hi}, median replaced {r['rank_median']}")

    print("\nC. Selection by mean training C over the WHOLE population")
    print(f"   returns SEF (or a rule behaving like it): {sum(r['whole_pop_selects_sef'] for r in out)} of 20 seeds")
    print("   rules of P with a higher mean training C than SEF, per seed: "
          + ", ".join(str(r["n_higher_train_C"]) for r in out))

    print("\nD. Fixed-bound fitness inside P")
    print("   SEF's rank by mean over the 20 training worlds, per seed: "
          + ", ".join(str(r["fb_rank_in_P"]) for r in out))
    print("   training worlds (of 20) where SEF is in the top 20, per seed: "
          + ", ".join(str(r["fb_top20_worlds"]) for r in out))

    print("\nE. SEF against the selected rule, means over the 20 training worlds")
    print("   seed  jobs SEF/sel  common  R on common SEF/sel  exec of scheduled SEF/sel")
    lower = 0
    for r in out:
        cm = [c for c in r["common"] if c["n_both"]]
        m = lambda k: st.fmean(c[k] for c in cm)
        n = lambda k: st.fmean(c[k] for c in r["common"])
        if m("r_sef") < m("r_sel"):
            lower += 1
        print(f"   {r['seed']:4d}  {n('n_sef'):5.1f}/{n('n_sel'):5.1f}  {n('n_both'):6.1f}  "
              f"{m('r_sef'):8.2f}/{m('r_sel'):8.2f}  {m('exec_sef'):10.2f}/{m('exec_sel'):5.2f}")
    print(f"   SEF has the lower R on the jobs both schedule in {lower} of 20 seeds")


if __name__ == "__main__":
    main()
