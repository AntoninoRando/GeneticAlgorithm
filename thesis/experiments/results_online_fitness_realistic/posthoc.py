"""Analysis planned in README.md (written before the run): four fitnesses under the
online decoder, paired by seed (same initial population, training set and test run).

    python3 thesis/experiments/results_online_fitness_realistic/posthoc.py

Reads ablation.json and baselines.json in this folder.  The helpers are standard
library only; main() also imports mann_whitney_p from run_ablation.py, which
needs the scheduler module.
"""
import json
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

CHOSEN = "online+cr"
FAMILY = ("online", "online+c", "online+fixed")      # H1 (primary), H2, H3: CHOSEN minus each
ARMS = ("online", "online+fixed", "online+cr", "online+c")
LABEL = {"online": "default (population-relative, with energy)",
         "online+fixed": "fixed bounds, with energy",
         "online+cr": "fixed bounds, no energy (the choice)",
         "online+c": "C alone"}


def wilcoxon_exact_p(diffs):
    """Two-sided exact p-value of the Wilcoxon signed-rank test
    [wilcoxon1945individual] (the test only; the handling of zeros and ties
    is this script's own convention, as in results_runfolds_realistic/posthoc.py).

    Zero differences are dropped; tied |d| get mid-ranks, and the exact null
    distribution is enumerated over the (doubled, so integer) ranks.
    """
    d = [x for x in diffs if x != 0]
    n = len(d)
    if n == 0:
        return 1.0
    order = sorted(range(n), key=lambda i: abs(d[i]))
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(d[order[j + 1]]) == abs(d[order[i]]):
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    doubled = [int(round(2 * r)) for r in ranks]
    w_plus = sum(r for r, x in zip(doubled, d) if x > 0)
    total = sum(doubled)
    counts = {0: 1}                         # distribution of W+ under H0
    for r in doubled:
        nxt = dict(counts)
        for s, c in counts.items():
            nxt[s + r] = nxt.get(s + r, 0) + c
        counts = nxt
    lo = min(w_plus, total - w_plus)
    tail = sum(c for s, c in counts.items() if s <= lo)
    return min(1.0, 2 * tail / 2 ** n)


def holm(pvalues):
    """Holm's step-down adjusted p-values [holm1979simple], in the input order."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adjusted, running = [0.0] * m, 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


def bootstrap_mean_ci(diffs, reps=10000, seed=0):
    rng = random.Random(seed)
    means = sorted(st.fmean(rng.choice(diffs) for _ in diffs) for _ in range(reps))
    return means[int(0.025 * reps)], means[int(0.975 * reps) - 1]


def a12(x, y):
    """Vargha-Delaney A12 = P(X > Y) + P(X = Y)/2 [vargha2000a12]."""
    return sum((a > b) + 0.5 * (a == b) for a in x for b in y) / (len(x) * len(y))


def mann_whitney_p(a, b):
    sys.path.insert(0, os.path.dirname(HERE))
    from run_ablation import mann_whitney_p as test
    return test(a, b)


def quartiles(v):
    q = st.quantiles(v, n=4, method="inclusive")
    return q[0], st.median(v), q[2]


def compare(x, y):
    """One line for the per-seed values x against y (paired)."""
    diffs = [a - b for a, b in zip(x, y)]
    lo, hi = bootstrap_mean_ci(diffs)
    return (diffs, f"mean diff {st.fmean(diffs):+.4f} (95% CI {lo:+.4f}, {hi:+.4f}), median "
                   f"{st.median(diffs):+.4f}; higher/equal/lower in "
                   f"{sum(d > 0 for d in diffs)}/{sum(d == 0 for d in diffs)}/{sum(d < 0 for d in diffs)}; "
                   f"A12 = {a12(x, y):.2f}")


def main():
    runs = json.load(open(os.path.join(HERE, "ablation.json")))
    by = {}
    for r in runs:
        by.setdefault(r["config"], {})[r["seed"]] = r
    seeds = sorted(by[CHOSEN])
    for name in ARMS:
        assert sorted(by[name]) == seeds, f"{name}: seeds differ from {CHOSEN}"
        for s in seeds:
            assert by[name][s]["fold"] == by[CHOSEN][s]["fold"], "test runs differ"
            assert by[name][s]["train_runs"] == by[CHOSEN][s]["train_runs"], "training runs differ"
            assert by[name][s]["online"] and by[name][s]["real_units"] and by[name][s]["estimated"]
            assert (by[name][s].get("satellites") or "named") == "named", "runs on another satellite set"
    folds = sorted({by[CHOSEN][s]["fold"] for s in seeds})
    value = lambda name, key: [by[name][s][key] for s in seeds]

    print(f"{len(seeds)} seeds; test run = seed mod {len(folds)}; split "
          f"{sorted({r['split'] for r in runs})}; {sorted({r['n_test'] for r in runs})} test worlds; "
          "GENERATED data (data/realistic/worlds), real units, online decoder\n")
    print(f"{'config':14s} {'fitness':44s} {'C median [IQR]':>26s} {'C mean':>8s} {'R mean':>8s} "
          f"{'E mean':>10s} {'train C':>8s} {'size':>6s} {'rules':>6s} {'outcomes':>9s}")
    for name in ARMS:
        q1, med, q3 = quartiles(value(name, "C"))
        outcomes = {(round(by[name][s]["C"], 12), round(by[name][s]["R"], 9)) for s in seeds}
        print(f"{name:14s} {LABEL[name]:44s} {med:9.4f} [{q1:.4f}, {q3:.4f}] {st.fmean(value(name, 'C')):8.4f} "
              f"{st.fmean(value(name, 'R')):8.2f} {st.fmean(value(name, 'E')):10.0f} "
              f"{st.fmean(value(name, 'C_train')):8.4f} {st.fmean(value(name, 'size')):6.1f} "
              f"{len({by[name][s]['tree'] for s in seeds}):6d} {len(outcomes):9d}")

    print(f"\nPLANNED, CONFIRMATORY: test C, {CHOSEN} minus each arm, paired by seed; exact Wilcoxon "
          "signed-rank; Holm over the three")
    lines, ps = [], []
    for name in FAMILY:
        diffs, text = compare(value(CHOSEN, "C"), value(name, "C"))
        ps.append(wilcoxon_exact_p(diffs))
        lines.append((name, diffs, text))
    for (name, diffs, text), p, adj in zip(lines, ps, holm(ps)):
        tag = "H1, primary" if name == FAMILY[0] else ("H2" if name == FAMILY[1] else "H3")
        print(f"  vs {name:13s} ({tag}): {text}; Wilcoxon p = {p:.4f}, Holm-adjusted p = {adj:.4f}")

    print("\nTest runs as units (descriptive): per-run mean difference of C, and the same test over the runs")
    for name, diffs, _ in lines:
        per = [st.fmean(d for d, s in zip(diffs, seeds) if by[CHOSEN][s]["fold"] == f) for f in folds]
        print(f"  vs {name:13s}: " + ", ".join(f"{d:+.4f}" for d in per)
              + f"; positive in {sum(d > 0 for d in per)} of {len(per)} runs; Wilcoxon p = "
              f"{wilcoxon_exact_p(per):.4f} (cannot be below {2 / 2 ** len(per):.4f})")

    print("\nSECONDARY (uncorrected, not for claims on their own)")
    for key in ("R", "E"):
        for name in FAMILY:
            diffs, text = compare(value(CHOSEN, key), value(name, key))
            print(f"  {key}, {CHOSEN} minus {name}: {text}; Wilcoxon p = {wilcoxon_exact_p(diffs):.4f}")
    print("  Rule selected from the WHOLE final population (mean training C, then R), test C:")
    for name in ARMS:
        print(f"    {name:14s} mean C {st.fmean(value(name, 'C_all')):.4f} (planned selection "
              f"{st.fmean(value(name, 'C')):.4f}); the two selections differ in "
              f"{sum(by[name][s]['C_all'] != by[name][s]['C'] for s in seeds)} of {len(seeds)} seeds")
    for name in FAMILY:
        diffs, text = compare(value(CHOSEN, "C_all"), value(name, "C_all"))
        print(f"    {CHOSEN} minus {name}: {text}; Wilcoxon p = {wilcoxon_exact_p(diffs):.4f}")
    print("  Mann-Whitney U (ignores the pairing), test C:")
    for name in FAMILY:
        print(f"    {CHOSEN} vs {name}: p = {mann_whitney_p(value(CHOSEN, 'C'), value(name, 'C')):.4f}")

    path = os.path.join(HERE, "baselines.json")
    if os.path.exists(path):
        base = {b["seed"]: b for b in json.load(open(path))}
        assert sorted(base) == seeds, "baselines.json: seeds differ"
        for s in seeds:
            assert base[s]["fold"] == by[CHOSEN][s]["fold"], "baselines.json: test runs differ"
        random_c = [base[s]["random"]["C"] for s in seeds]
        rules = sorted(base[seeds[0]]["rules"])
        best_rule = max(rules, key=lambda n: st.fmean(base[s]["rules"][n] for s in seeds))
        print(f"\nBASELINES on the same test runs (descriptive): random search with the same budget "
              f"(mean C {st.fmean(random_c):.4f}, training C {st.fmean(base[s]['random']['C_train'] for s in seeds):.4f}); "
              f"hand-written rules: "
              + ", ".join(f"{n} {st.fmean(base[s]['rules'][n] for s in seeds):.4f}" for n in rules)
              + f"; upper bound {st.fmean(base[s]['bound'] for s in seeds):.4f}")
        for name in ARMS:
            diffs, text = compare(value(name, "C"), random_c)
            print(f"  {name:14s} minus random search: {text}; Wilcoxon p = {wilcoxon_exact_p(diffs):.4f}")
        for name in ARMS:
            diffs, text = compare(value(name, "C"), [base[s]["rules"][best_rule] for s in seeds])
            print(f"  {name:14s} minus '{best_rule}': {text}; Wilcoxon p = {wilcoxon_exact_p(diffs):.4f}")
    else:
        print("\n(baselines.json not found: run random_search.py)")

    print("\nMean test C per test run (4 seeds each, descriptive)")
    print(f"{'config':14s} " + " ".join(f"{'run ' + str(f):>8s}" for f in folds))
    for name in ARMS:
        print(f"{name:14s} " + " ".join(
            f"{st.fmean(by[name][s]['C'] for s in seeds if by[name][s]['fold'] == f):8.4f}" for f in folds))

    # ── Added AFTER seeing the results (not part of the plan) ────────────────
    print("\nPOST HOC (added after the run, not planned)")
    for name, diffs, _ in lines:
        print(f"  sd of the 20 per-seed differences of C, {CHOSEN} minus {name}: {st.stdev(diffs):.4f}")
    print("  Selected rules per arm: single terminals, the most frequent rule, diversity of the final population")
    for name in ARMS:
        trees = [by[name][s]["tree"] for s in seeds]
        common = max(sorted(set(trees)), key=trees.count)
        print(f"    {name:14s} one node in {sum(by[name][s]['size'] == 1 for s in seeds):2d} of {len(seeds)} seeds; "
              f"most frequent rule: {common[:50]} ({trees.count(common)} seeds); "
              f"structural diversity {st.fmean(value(name, 'diversity')):.2f}")
    if os.path.exists(path):
        sizes = [base[s]["random"]["size"] for s in seeds]
        print(f"    random search  one node in {sum(x == 1 for x in sizes):2d} of {len(seeds)} seeds; mean size {st.fmean(sizes):.1f}; "
              f"{len({base[s]['random']['tree'] for s in seeds})} distinct rules")
        energy = [base[s]["rules"]["Most energy left"] for s in seeds]
        for name in ARMS:
            same = sum(abs(by[name][s]["C"] - e) < 1e-12 for s, e in zip(seeds, energy))
            print(f"    {name:14s} test C equal to that of the hand-written rule 'Most energy left' in {same} of {len(seeds)} seeds")

    # ── Added after the review of the experiment (post hoc as well) ──────────
    print("  Leaving one test run out (16 seeds): Holm-adjusted p of the three planned tests")
    for f in folds:
        keep = [k for k, s in enumerate(seeds) if by[CHOSEN][s]["fold"] != f]
        ps_f = [wilcoxon_exact_p([diffs[k] for k in keep]) for _, diffs, _ in lines]
        print(f"    without run {f}: " + ", ".join(f"vs {n} {a:.4f}" for n, a in zip(FAMILY, holm(ps_f))))
    did = [(by[CHOSEN][s]["C"] - by["online+c"][s]["C"]) - (by[CHOSEN][s]["C_all"] - by["online+c"][s]["C_all"])
           for s in seeds]
    lo, hi = bootstrap_mean_ci(did)
    print(f"  Part of the difference {CHOSEN} minus online+c that arises in the final selection (difference with "
          f"the planned selection minus difference with the whole-population selection, per seed): mean "
          f"{st.fmean(did):+.4f} (95% CI {lo:+.4f}, {hi:+.4f}), Wilcoxon p = {wilcoxon_exact_p(did):.4f}")
    print("  online+c, per test run: selected rule, its training C and its test C")
    for f in folds:
        rows = sorted({(by["online+c"][s]["tree"], by["online+c"][s]["C_train"], by["online+c"][s]["C"])
                       for s in seeds if by["online+c"][s]["fold"] == f})
        print(f"    run {f}: " + "; ".join(f"{t} training {a:.6f} test {c:.4f}" for t, a, c in rows))
    nz = [sum(d != 0 for d in diffs) for _, diffs, _ in lines]
    print(f"  Non-zero differences entering the three planned tests: {nz[0]}, {nz[1]}, {nz[2]} of {len(seeds)}")
    if os.path.exists(path):
        print("  Seeds in which an arm is above 'Most energy left' / above random search on the test run:")
        for name in ARMS:
            print(f"    {name:14s} {sum(by[name][s]['C'] > e + 1e-12 for s, e in zip(seeds, energy))} / "
                  f"{sum(by[name][s]['C'] > r + 1e-12 for s, r in zip(seeds, random_c))} of {len(seeds)}")


if __name__ == "__main__":
    main()
