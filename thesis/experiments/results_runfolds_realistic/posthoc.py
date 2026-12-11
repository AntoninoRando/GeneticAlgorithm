"""Analysis planned in README.md (written before the run): folds over runs
against training on one run, paired by seed (same test run).

    python3 thesis/experiments/results_runfolds_realistic/posthoc.py

Reads ablation.json in this folder; standard library only.
"""
import json
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from run_ablation import a12, mann_whitney_p      # noqa: E402

REFERENCE = "noleak"
ARMS = ("noleak_onerun_spaced", "noleak_onerun")    # primary first
METRICS = ("C", "R", "E")


def wilcoxon_exact_p(diffs):
    """Two-sided exact p-value of the Wilcoxon signed-rank test
    [wilcoxon1945individual] (the test only; the handling of zeros and ties
    below is this script's own convention, not taken from the paper).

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


def bootstrap_mean_ci(diffs, reps=10000, seed=0):
    rng = random.Random(seed)
    means = sorted(st.fmean(rng.choice(diffs) for _ in diffs) for _ in range(reps))
    return means[int(0.025 * reps)], means[int(0.975 * reps) - 1]


def quartiles(v):
    q = st.quantiles(v, n=4, method="inclusive")
    return q[0], st.median(v), q[2]


runs = json.load(open(os.path.join(HERE, "ablation.json")))
by = {}
for r in runs:
    by.setdefault(r["config"], {})[r["seed"]] = r
seeds = sorted(by[REFERENCE])
for name in ARMS:
    assert sorted(by[name]) == seeds, f"{name}: seeds differ from {REFERENCE}"
    for s in seeds:
        assert by[name][s]["fold"] == by[REFERENCE][s]["fold"], "test runs differ"
        assert by[name][s]["n_test"] == by[REFERENCE][s]["n_test"]

print(f"{len(seeds)} seeds; test run = seed mod 5; generated data (data/realistic/worlds)\n")
print(f"{'config':22s} {'train runs':>11s}  " + "  ".join(f"{m + ' median [IQR]':>24s}" for m in METRICS))
for name in (REFERENCE,) + ARMS:
    tr = sorted({len(by[name][s]["train_runs"]) for s in seeds})
    cells = []
    for m in METRICS:
        q1, med, q3 = quartiles([by[name][s][m] for s in seeds])
        cells.append(f"{med:8.4f} [{q1:.4f}, {q3:.4f}]")
    print(f"{name:22s} {'/'.join(map(str, tr)):>11s}  " + "  ".join(f"{c:>24s}" for c in cells))

for rank, name in enumerate(ARMS):
    label = "PRIMARY" if rank == 0 else "secondary"
    print(f"\n{REFERENCE} vs {name} ({label}; C primary metric, R and E secondary)")
    for m in METRICS:
        ref = [by[REFERENCE][s][m] for s in seeds]
        arm = [by[name][s][m] for s in seeds]
        diffs = [x - y for x, y in zip(ref, arm)]
        lo, hi = bootstrap_mean_ci(diffs)
        higher = sum(d > 0 for d in diffs)
        print(f"  {m}: mean diff {st.fmean(diffs):+.4f} (95% CI {lo:+.4f}, {hi:+.4f}); "
              f"Wilcoxon p = {wilcoxon_exact_p(diffs):.4f}; A12 = {a12(ref, arm):.2f}; "
              f"{REFERENCE} higher in {higher}/{len(diffs)}; "
              f"Mann-Whitney p = {mann_whitney_p(ref, arm):.4f}")

folds = sorted({by[REFERENCE][s]["fold"] for s in seeds})
print("\nMean C per test run (4 seeds each, descriptive)")
print(f"{'config':22s} " + " ".join(f"{'run ' + str(f):>8s}" for f in folds))
for name in (REFERENCE,) + ARMS:
    cells = [st.fmean(by[name][s]["C"] for s in seeds if by[name][s]["fold"] == f) for f in folds]
    print(f"{name:22s} " + " ".join(f"{c:8.4f}" for c in cells))


# ── Added AFTER the referee review (not part of the plan) ────────────────────
# Within one test run the 4 seeds of an arm share ONE training set, and seed s
# of two arms trains on different worlds, so "seed s against seed s" is an
# arbitrary pairing inside each test run.  The analyses below take the test
# run as the block.
print("\nPOST HOC (after review): test run as the block, C, noleak minus arm")
rng = random.Random(0)
for name in ARMS:
    per_fold = {f: ([by[REFERENCE][s]["C"] for s in seeds if by[REFERENCE][s]["fold"] == f],
                    [by[name][s]["C"] for s in seeds if by[name][s]["fold"] == f]) for f in folds}
    fold_diffs = [st.fmean(a) - st.fmean(b) for a, b in per_fold.values()]
    print(f"  {name}: per test run " + ", ".join(f"{d:+.4f}" for d in fold_diffs)
          + f"; Wilcoxon over the {len(fold_diffs)} test runs (training sets) p = "
          f"{wilcoxon_exact_p(fold_diffs):.3f} (cannot be below {2 / 2 ** len(fold_diffs):.4f})")
    # Re-pairing inside each test run: how much the planned p depends on it.
    ps = []
    for _ in range(2000):
        diffs = []
        for a, b in per_fold.values():
            b = b[:]
            rng.shuffle(b)
            diffs += [x - y for x, y in zip(a, b)]
        ps.append(wilcoxon_exact_p(diffs))
    ps.sort()
    print(f"    planned Wilcoxon p over 2000 random pairings inside each test run: "
          f"5% {ps[100]:.3f}, median {ps[1000]:.3f}, 95% {ps[1899]:.3f}; "
          f"share above 0.05: {sum(p > 0.05 for p in ps) / len(ps):.3f}")
    # Permutation test: labels exchanged within each test run (Monte Carlo).
    observed = st.fmean(x for a, _ in per_fold.values() for x in a) - \
        st.fmean(y for _, b in per_fold.values() for y in b)
    extreme, reps = 0, 20000
    for _ in range(reps):
        sa, sb = [], []
        for a, b in per_fold.values():
            pool = a + b
            rng.shuffle(pool)
            sa += pool[:len(a)]
            sb += pool[len(a):]
        if abs(st.fmean(sa) - st.fmean(sb)) >= abs(observed) - 1e-12:
            extreme += 1
    print(f"    within-run permutation test (seeds as units, {reps} draws): p = {extreme / reps:.4f}")

print("\nDistinct outcomes (C, R, E) and distinct rules per configuration")
for name in (REFERENCE,) + ARMS:
    outcomes = {(round(by[name][s]["C"], 12), round(by[name][s]["R"], 9), round(by[name][s]["E"], 9))
                for s in seeds}
    trees = {by[name][s]["tree"] for s in seeds}
    print(f"  {name:22s} {len(outcomes)} distinct outcomes, {len(trees)} distinct rules, of {len(seeds)}")
