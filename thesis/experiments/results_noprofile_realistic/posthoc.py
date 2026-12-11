"""Planned analysis of the noprofile experiment (README.md, plan of 2026-12-11).

Reads ablation.json in this folder and prints:
  * per configuration: median and IQR of C, R, E over the 20 seeds;
  * primary: exact two-sided Wilcoxon signed-rank test [wilcoxon1945individual]
    over the 20 per-seed differences C(noprofile) - C(noleak), paired by seed
    (same training worlds, test run and random-number start; NOT the same
    initial population, the input sets differ);
  * the median difference, the median of the Walsh averages (our
    implementation; nothing attributed to hodges1963estimates, metadata only)
    and a percentile bootstrap 95% interval of the mean difference (10000
    resamples, seed 0);
  * secondary R and E: the same test, p uncorrected and with Holm's step-down
    correction [holm1979simple] over the three metrics (see
    thesis/literature_notes.md section 13);
  * per test run (the independent unit under folds over runs): the mean
    difference, descriptive only (an exact signed-rank test over 5 units cannot
    go below p = 0.0625);
  * the reproducibility check against ../results_runfolds_realistic/ablation.json;
  * how many noleak winners read one of the seven inputs.
Standard library only.  Run from the repository root:
    python3 thesis/experiments/results_noprofile_realistic/posthoc.py
"""
import json
import os
import random
import statistics as st


HERE = os.path.dirname(os.path.abspath(__file__))


def wilcoxon_exact_p(diffs):
    """Two-sided exact p-value of the Wilcoxon signed-rank test
    [wilcoxon1945individual] (the test only; the handling of zeros and ties is
    this script's own convention).  Copied from
    ../results_runfolds_realistic/posthoc.py, which runs its analysis on import.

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

PROFILE = ("job.ram", "sat.elevationAngle", "sat.latency", "sat.bandwidth",
           "sat.networkCapacity", "sat.cpuCapacity", "sat.loadRatio")
METRICS = ("C", "R", "E")


def quartiles(v):
    q = st.quantiles(v, n=4, method="inclusive")
    return q[0], st.median(v), q[2]


def walsh_median(d):
    w = [(d[i] + d[j]) / 2 for i in range(len(d)) for j in range(i, len(d))]
    return st.median(w)


def bootstrap_mean_ci(d, reps=10000, seed=0):
    rng = random.Random(seed)
    means = sorted(st.mean(rng.choices(d, k=len(d))) for _ in range(reps))
    return means[int(0.025 * reps)], means[int(0.975 * reps) - 1]


def holm(ps):
    """Holm's step-down adjusted p-values [holm1979simple]."""
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj, running = [0.0] * len(ps), 0.0
    for k, i in enumerate(order):
        running = max(running, (len(ps) - k) * ps[i])
        adj[i] = min(1.0, running)
    return adj


def main():
    runs = json.load(open(os.path.join(HERE, "ablation.json"), encoding="utf-8"))
    by = {c: {r["seed"]: r for r in runs if r["config"] == c} for c in ("noleak", "noprofile")}
    seeds = sorted(set(by["noleak"]) & set(by["noprofile"]))
    print(f"seeds paired: {len(seeds)} ({seeds[0]}..{seeds[-1]}); split "
          f"{sorted({r['split'] for r in runs})}; test worlds per seed "
          f"{sorted({r['n_test'] for r in runs})}")
    for c in ("noleak", "noprofile"):
        line = [f"{c:10s}"]
        for m in METRICS:
            q1, med, q3 = quartiles([by[c][s][m] for s in seeds])
            line.append(f"{m} median {med:.4f} [IQR {q1:.4f}, {q3:.4f}]")
        print("  ".join(line))

    print("\nPaired by seed: noprofile - noleak")
    ps = []
    for m in METRICS:
        d = [by["noprofile"][s][m] - by["noleak"][s][m] for s in seeds]
        p = wilcoxon_exact_p(d)
        ps.append(p)
        lo, hi = bootstrap_mean_ci(d)
        neg = sum(1 for x in d if x < 0)
        pos = sum(1 for x in d if x > 0)
        print(f"  {m}: median diff {st.median(d):+.4f}, Walsh median {walsh_median(d):+.4f}, "
              f"mean {st.mean(d):+.4f} [bootstrap 95% {lo:+.4f}, {hi:+.4f}], "
              f"{neg} lower / {pos} higher / {len(d) - neg - pos} equal, "
              f"signed-rank p = {p:.4f}")
    adj = holm(ps)
    print("  Holm over C, R, E [holm1979simple]: "
          + ", ".join(f"{m} {a:.4f}" for m, a in zip(METRICS, adj)))

    print("\nPer test run (independent units; descriptive, no test):")
    folds = sorted({by["noleak"][s]["fold"] for s in seeds})
    for f in folds:
        ss = [s for s in seeds if by["noleak"][s]["fold"] == f]
        d = [by["noprofile"][s]["C"] - by["noleak"][s]["C"] for s in ss]
        print(f"  test run {f}: seeds {ss}, mean C difference {st.mean(d):+.4f}")

    # ADDED AFTER THE RUN, after the referee review of 2026-12-11 (not in the
    # plan): intervals at the level of the independent unit (the test run, whose
    # four seeds share one training set), and the power of the planned test.
    print("\nPOST HOC (after review): the test run as the unit")
    fold_means = []
    for f in folds:
        ss = [s for s in seeds if by["noleak"][s]["fold"] == f]
        fold_means.append(st.mean(by["noprofile"][s]["C"] - by["noleak"][s]["C"] for s in ss))
    m, sd, k = st.mean(fold_means), st.stdev(fold_means), len(fold_means)
    t975 = {4: 2.7764}[k - 1]                     # Student t, 4 degrees of freedom
    half = t975 * sd / k ** 0.5
    print(f"  mean of the {k} run means {m:+.4f}; t interval 95% [{m - half:+.4f}, {m + half:+.4f}]")
    rng = random.Random(0)
    boot = sorted(st.mean(rng.choices(fold_means, k=k)) for _ in range(10000))
    print(f"  bootstrap over the {k} runs (10000 resamples, seed 0): "
          f"[{boot[250]:+.4f}, {boot[9749]:+.4f}]  (only {k} units: a rough guide)")
    d = [by["noprofile"][s]["C"] - by["noleak"][s]["C"] for s in seeds]
    sd_d = st.stdev(d)
    for delta in (0.005, 0.01):
        rng = random.Random(1)
        reps, hits = 2000, 0
        for _ in range(reps):
            sim = [rng.gauss(-delta, sd_d) for _ in seeds]
            hits += wilcoxon_exact_p(sim) < 0.05
        print(f"  power of the planned test for a mean loss of {delta}: {hits / reps:.2f} "
              f"(normal differences with the observed sd {sd_d:.4f}, seeds treated as "
              f"independent, {reps} simulations, seed 1)")

    old_path = os.path.join(HERE, "..", "results_runfolds_realistic", "ablation.json")
    old = {r["seed"]: r for r in json.load(open(old_path, encoding="utf-8"))
           if r["config"] == "noleak"}
    common = [s for s in seeds if s in old]
    same = sum(1 for s in common if old[s]["C"] == by["noleak"][s]["C"]
               and old[s]["tree"] == by["noleak"][s]["tree"])
    print(f"\nReproducibility: noleak C and tree identical to results_runfolds_realistic "
          f"for {same} of {len(common)} seeds")

    # The two inputs that fail the criterion but stay (the decoder reads them).
    kept = ("job.executionTime", "sat.remainingEnergy")
    for c in ("noleak", "noprofile"):
        n = sum(1 for s in seeds if any(x in by[c][s]["tree"] for x in kept))
        print(f"{c} winners reading job.executionTime or sat.remainingEnergy: {n} of {len(seeds)}")
    reading = [s for s in seeds if any(n in by["noleak"][s]["tree"] for n in PROFILE)]
    print(f"noleak winners reading one of the seven inputs: {len(reading)} of {len(seeds)}")
    used = {n: sum(1 for s in seeds if n in by["noleak"][s]["tree"]) for n in PROFILE}
    print("  by input: " + ", ".join(f"{n} {k}" for n, k in used.items()))
    leaked = [s for s in seeds if any(n in by["noprofile"][s]["tree"] for n in PROFILE)]
    print(f"noprofile winners reading one of them (must be 0): {len(leaked)}")


if __name__ == "__main__":
    main()
