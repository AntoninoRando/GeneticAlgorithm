"""Rough power of the planned primary test (README.md, "Power").

Variance components come from the EXPLORATORY run (../results_runfolds_realistic/
ablation.json, arms noleak and noleak_onerun_spaced, offset o = 1 only):
s2 = pooled seed variance of C within a test run, tau2 = variance of the true
difference between test runs.  A block (dataset) has one seed per fold and arm.
Three assumptions about the 5 folds of one dataset are simulated:
independent folds, block sd x 1.5, and fully correlated fold effects.
Normal draws: ignores the skewed collapse values seen in the one-run arm.
Our own simulation, from no source; seed 1, 4000 simulated experiments each.
"""
import json, math, os, random, statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
rows = json.load(open(os.path.join(HERE, "..", "results_runfolds_realistic", "ablation.json")))
arm = {"noleak": "A", "noleak_onerun_spaced": "B"}
C = {}
for r in rows:
    if r["config"] in arm:
        C.setdefault((arm[r["config"]], r["fold"]), []).append(r["C"])
folds = sorted({f for _, f in C})
s2 = st.mean(st.variance(C[(a, f)]) for a in "AB" for f in folds)
d = [st.mean(C[("A", f)]) - st.mean(C[("B", f)]) for f in folds]
tau2 = max(st.variance(d) - 2 * s2 / 4, 0.0)
print(f"seed sd {math.sqrt(s2):.4f}, per-run diffs {[round(x, 4) for x in d]}, "
      f"mean {st.mean(d):.4f}, tau {math.sqrt(tau2):.4f}")


def wilcoxon_p(x):
    """Exact two-sided signed-rank p (no zeros or ties in normal draws)."""
    n = len(x)
    order = sorted(range(n), key=lambda i: abs(x[i]))
    w = sum(k + 1 for k, i in enumerate(order) if x[i] > 0)
    tot = n * (n + 1) // 2
    cnt = [1] + [0] * tot
    for k in range(1, n + 1):
        for s in range(tot, k - 1, -1):
            cnt[s] += cnt[s - k]
    return min(1.0, 2 * min(sum(cnt[:w + 1]), sum(cnt[w:])) / 2 ** n)


B, N = 20, 4000
scenarios = {
    "folds independent": math.sqrt((tau2 + 2 * s2) / 5),
    "block sd x 1.5": 1.5 * math.sqrt((tau2 + 2 * s2) / 5),
    "fold effects fully correlated": math.sqrt(tau2 + 2 * s2 / 5),
}
rng = random.Random(1)
for name, sd in scenarios.items():
    for delta in (st.mean(d), st.mean(d) / 2):
        power = sum(wilcoxon_p([rng.gauss(delta, sd) for _ in range(B)]) < 0.05
                    for _ in range(N)) / N
        print(f"B={B}, {name:30s} block sd {sd:.4f}, effect {delta:+.4f}: power {power:.2f}")
