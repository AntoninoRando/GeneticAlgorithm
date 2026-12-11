"""Pre-registered analysis of the confirmatory rerun (README.md in this folder).

    python3 thesis/experiments/results_runfolds_confirm/analysis.py

Reads ``datasets.json``, ``provenance.json``, ``checks.json`` and ``bNN/ablation.json`` written by
``run_confirm.py`` and prints the analysis the README fixes before the run;
also writes ``analysis.json``.  Standard library only.  Anything added after the
results are seen goes into a separate, clearly marked post-hoc section or file.

Definitions (README.md, "Primary metric and test"):

    D_{b,f} = C(noleak, s) - C(noleak_onerun_rotated, s),   s = 100 + 5 b + f
    D_b     = (1/5) sum_f D_{b,f}                            (the block value)

Both are rounded to 12 decimals before ranking: C is a mean of job fractions,
so a difference that is exactly zero (or an exact tie) in exact arithmetic
would otherwise survive as floating-point residue of about 1e-17, and the zero
and tie rules below would never apply.

* Primary: exact two-sided Wilcoxon signed-rank test on the D_b
  [wilcoxon1945individual].  Zeros are dropped and tied |D_b| get mid-ranks;
  the exact null distribution is enumerated over the 2^n sign patterns of the
  ranks actually observed (with mid-ranks).  Zero and tie handling: our
  convention, not taken from the paper.
* Hodges-Lehmann estimate: the median of the Walsh averages (D_i + D_j)/2,
  i <= j.  Its exact interval: the order statistics W_(k) and W_(M+1-k) of the
  M = n(n+1)/2 sorted Walsh averages, with k the largest integer such that
  P(T+ <= k - 1) <= alpha/2 under the no-tie null of T+ (ranks 1..n), over ALL
  D_b (zeros included, unlike the test).  Our implementation; no source for the formula or
  the interval was read (the estimator's name refers to a paper on location
  estimates derived from rank tests, [hodges1963estimates], metadata only, not
  read).  With zeros or ties among the D_b, the interval (all values, no-tie
  null) and the test (zeros dropped, mid-ranks) can disagree: the script warns.
  The achieved coverage is printed.
* Mean of D_b with a 95% percentile bootstrap interval over blocks, 10000
  resamples, random.Random(20261211); number of blocks with D_b > 0.
* Equivalence (secondary): the exact 90% interval inside (-0.01, 0.01).
* R and E: block means of the paired differences with bootstrap intervals
  (same procedure, its own Random(20261211)); descriptive, no test.
* Descriptive, not tested: D by offset o, D by start time, both arms against
  shortest job first per dataset (that rule reads job.transferTime, which the
  noleak arms may not: it has more information than they do).

load() refuses rows that do not come from the planned problem: the dataset's
own world files and the run's module, as recorded by the WORKER that trained
it; one commit for all rows, equal to provenance.json; the planned terminal set
(EXCLUDED: noleak here; ../results_runfolds_confirm_noprofile/analysis_noprofile.py
points this module at the noprofile arms), the default decoder and weights, no
real units.
"""
import json
import math
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

B, RUNS, SEED_START = 20, 5, 100
ARMS = ("noleak", "noleak_onerun_rotated")
SPLITS = {"noleak": "runfolds", "noleak_onerun_rotated": "onerun_rotated"}
ALPHA, MARGIN, BOOT, BOOT_SEED = 0.05, 0.01, 10000, 20261211
ROUND = 12                                   # decimals kept in D before ranking
WEIGHTS = [0.60, 0.25, 0.15]                 # run_ablation's default fitness weights
EXCLUDED = 3                                 # hops, transferTime, transferEstimate


def _read_json(path, encoding="utf-8"):
    with open(path, encoding=encoding) as f:
        return json.load(f)


def _write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)


# --- Statistics (pure functions, tested in tests/test_confirm_analysis.py) ----

def signed_ranks(x):
    """Mid-ranks of |x| over the non-zero values; returns (ranks, signs)."""
    nz = [v for v in x if v != 0]
    order = sorted(range(len(nz)), key=lambda i: abs(nz[i]))
    ranks = [0.0] * len(nz)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and abs(nz[order[j + 1]]) == abs(nz[order[i]]):
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks, [1 if v > 0 else -1 for v in nz]


def wilcoxon_exact(x):
    """Exact two-sided signed-rank test: (p, W+, W-, n used, zeros dropped).

    The null distribution of W+ is enumerated with the observed (mid-)ranks,
    doubled to integers, by dynamic programming over the 2^n sign patterns.
    """
    ranks, signs = signed_ranks(x)
    n = len(ranks)
    zeros = len(x) - n
    w_plus = sum(r for r, s in zip(ranks, signs) if s > 0)
    w_minus = sum(r for r, s in zip(ranks, signs) if s < 0)
    if n == 0:
        return 1.0, 0.0, 0.0, 0, zeros
    doubled = [int(round(2 * r)) for r in ranks]
    total = sum(doubled)
    counts = [0] * (total + 1)
    counts[0] = 1
    for r in doubled:
        for s in range(total, r - 1, -1):
            counts[s] += counts[s - r]
    w = int(round(2 * w_plus))
    lower = sum(counts[:w + 1]) / 2 ** n
    upper = sum(counts[w:]) / 2 ** n
    return min(1.0, 2 * min(lower, upper)), w_plus, w_minus, n, zeros


def walsh_averages(x):
    return sorted((x[i] + x[j]) / 2 for i in range(len(x)) for j in range(i, len(x)))


def hodges_lehmann(x):
    return st.median(walsh_averages(x))


def _null_cdf(n):
    """P(T+ <= t) for t = 0..n(n+1)/2 under the no-tie null (ranks 1..n)."""
    total = n * (n + 1) // 2
    counts = [0] * (total + 1)
    counts[0] = 1
    for r in range(1, n + 1):
        for s in range(total, r - 1, -1):
            counts[s] += counts[s - r]
    cdf, acc = [], 0
    for c in counts:
        acc += c
        cdf.append(acc / 2 ** n)
    return cdf


def walsh_interval(x, confidence):
    """Exact interval (lo, hi, achieved coverage) from the Walsh averages."""
    n = len(x)
    w = walsh_averages(x)
    m = len(w)
    cdf = _null_cdf(n)
    half = (1 - confidence) / 2
    k = 0
    for c in range(1, m + 1):          # largest k with P(T+ <= k-1) <= half
        if cdf[c - 1] <= half:
            k = c
        else:
            break
    if k == 0:
        return -math.inf, math.inf, 1.0
    return w[k - 1], w[m - k], 1 - 2 * cdf[k - 1]


def bootstrap_mean(x, seed=BOOT_SEED, n_boot=BOOT, confidence=0.95):
    rng = random.Random(seed)
    means = sorted(st.fmean(rng.choice(x) for _ in x) for _ in range(n_boot))
    lo = means[int(math.floor((1 - confidence) / 2 * n_boot))]
    hi = means[int(math.ceil((1 + confidence) / 2 * n_boot)) - 1]
    return st.fmean(x), lo, hi


def reading(p, hl, eq_lo, eq_hi, alpha=ALPHA, margin=MARGIN):
    """The pre-registered decision table (README.md, 'What each outcome will mean')."""
    inside = -margin < eq_lo and eq_hi < margin
    if p < alpha and not inside:
        if hl == 0:
            return "significant, but the estimate is 0: no direction (report as inconclusive)"
        return ("four runs complete more" if hl > 0 else
                "one run completes more: put the training-set choice to the user")
    if p < alpha:
        return "a difference exists, smaller than %.2f of C" % margin
    if inside:
        return "no difference larger than %.2f of C" % margin
    return "inconclusive: no evidence either way"


# --- Loading and checks -----------------------------------------------------

def offset(f, b):
    return 1 + ((f + b) % (RUNS - 1))


def load(here=None):
    """(datasets, rows, missing blocks, notes); asserts every row's origin."""
    here = here or HERE
    datasets = _read_json(os.path.join(here, "datasets.json"))
    prov = _read_json(os.path.join(here, "provenance.json"))
    rows, missing, notes = {}, [], dict(reruns=[], failures=[])
    for b in range(B):
        path = os.path.join(here, f"b{b:02d}", "ablation.json")
        got = _read_json(path) if os.path.isfile(path) else []
        e = datasets[b]
        for name in ("reruns", "failures"):
            extra = os.path.join(here, f"b{b:02d}", f"{name}.json")
            if os.path.isfile(extra):
                notes[name] += [dict(x, dataset=b) for x in _read_json(extra)]
        for r in got:
            # Every row comes from its own dataset, as its WORKER recorded it
            # (README.md, "Code needed"), from one commit and one module.
            assert r["dataset"] == b, (b, r["seed"])
            assert r["worker_worlds_dir"] == e["dir"] + "/worlds", (b, r["seed"])
            assert r["worker_worlds_sha256"] == e["worlds_sha256"], (b, r["seed"])
            assert r["worker_scheduler_sha256"] == prov["scheduler_sha256"], (b, r["seed"])
            assert r["commit"] == prov["commit"], (b, r["seed"])
            assert r["report_sha256"] == e["report_sha256"], (b, r["seed"])
            assert r["trace_sha256"] == e["trace_sha256"], (b, r["seed"])
            # The planned problem: noleak inputs, default decoder and weights.
            assert r["real_units"] is False and r["estimated"] is False, (b, r["seed"])
            assert r["online"] is False and r["fixed_bounds"] is False, (b, r["seed"])
            assert r["weights"] == WEIGHTS and r["excluded"] == EXCLUDED, (b, r["seed"])
            assert r["config"] in ARMS and r["split"] == SPLITS[r["config"]], (b, r["config"])
            s = r["seed"]
            assert SEED_START + 5 * b <= s < SEED_START + 5 * b + 5, (b, s)
            f = s % RUNS
            assert r["fold"] == f and r["n_test"] == 30, (b, s)
            if r["config"] == ARMS[0]:                  # the folds-over-runs arm
                assert r["train_runs"] == [x for x in range(RUNS) if x != f], (b, s)
            else:
                assert r["train_runs"] == [(f + offset(f, b)) % RUNS], (b, s)
            assert math.isfinite(r["C"]), (b, s)
            rows[(b, r["config"], s)] = r
        complete = all((b, a, SEED_START + 5 * b + f) in rows for a in ARMS for f in range(RUNS))
        if not complete:
            missing.append(b)
    return datasets, rows, missing, notes


def block_values(rows, metric, blocks):
    per_seed, block = {}, {}
    for b in blocks:
        d = []
        for f in range(RUNS):
            s = SEED_START + 5 * b + f
            v = rows[(b, ARMS[0], s)][metric] - rows[(b, ARMS[1], s)][metric]
            per_seed[(b, f)] = round(v, ROUND)
            d.append(v)
        block[b] = round(st.fmean(d), ROUND)
    return per_seed, block


def main():
    datasets, rows, missing, notes = load(HERE)
    blocks = [b for b in range(B) if b not in missing]
    print("Confirmatory rerun, generated data (data/realistic_confirm): planned analysis")
    print(f"blocks complete: {len(blocks)} of {B}" + (f"; MISSING {missing}" if missing else ""))
    print(f"runs rerun once under the failure rule: {notes['reruns'] or 'none'}")
    print(f"runs still failed after the rerun: {notes['failures'] or 'none'}")
    per_seed, D = block_values(rows, "C", blocks)
    x = [D[b] for b in blocks]

    p, wp, wm, n, zeros = wilcoxon_exact(x)
    hl = hodges_lehmann(x)
    lo95, hi95, cov95 = walsh_interval(x, 0.95)
    lo90, hi90, cov90 = walsh_interval(x, 0.90)
    mean, blo, bhi = bootstrap_mean(x)
    pos = sum(v > 0 for v in x)
    verdict = reading(p, hl, lo90, hi90)
    nz = [abs(v) for v in x if v != 0]
    ties = len(nz) - len(set(nz))

    print("\nPRIMARY (C, block = dataset)")
    print(f"  exact two-sided Wilcoxon signed-rank: p = {p:.4f} (W+ = {wp:g}, W- = {wm:g}, "
          f"n = {n}, zeros dropped = {zeros})")
    print(f"  Hodges-Lehmann estimate {hl:+.4f}, exact interval [{lo95:+.4f}, {hi95:+.4f}] "
          f"(achieved coverage {cov95:.3f})")
    print(f"  mean D_b {mean:+.4f}, 95% bootstrap [{blo:+.4f}, {bhi:+.4f}]; D_b > 0 in {pos} of {len(x)}")
    print(f"  equivalence at +-{MARGIN}: exact interval [{lo90:+.4f}, {hi90:+.4f}] "
          f"(achieved coverage {cov90:.3f}): {'inside' if -MARGIN < lo90 and hi90 < MARGIN else 'not inside'}")
    if zeros or ties:
        print(f"  WARNING: {zeros} zero and {ties} tied |D_b|: the interval uses the no-tie "
              "null, the test mid-ranks; they can disagree")
    print(f"  READING (pre-registered table): {verdict}")

    print("\nSECONDARY, descriptive (no test): block means of the paired differences")
    secondary = {}
    for metric in ("R", "E"):
        _, Dm = block_values(rows, metric, blocks)
        m, a, z = bootstrap_mean([Dm[b] for b in blocks])
        secondary[metric] = dict(mean=m, lo=a, hi=z)
        print(f"  {metric}: {m:+.3f}, 95% bootstrap [{a:+.3f}, {z:+.3f}]")

    print("\nDESCRIPTIVE, not tested")
    by_o = {}
    for (b, f), v in per_seed.items():
        by_o.setdefault(offset(f, b), []).append(v)
    print("  D_{b,f} by offset o (which other run trains): "
          + ", ".join(f"o={o}: {st.fmean(v):+.4f} (n={len(v)})" for o, v in sorted(by_o.items())))
    checks_path = os.path.join(HERE, "checks.json")
    checks = _read_json(checks_path)["datasets"] if os.path.isfile(checks_path) else None
    vs_sjf = {}
    print("  b   start (UTC)  D_b      arm - shortest job first (mean over the 5 test runs;")
    print("                            that rule reads job.transferTime, the arms may not)")
    for b in blocks:
        line = f"  {b:2d}  {datasets[b]['start_utc'][11:19]}  {D[b]:+.4f}"
        if checks:
            sjf = checks[b]["rules_by_test_run"]["Shortest job first"]
            gaps = {a: st.fmean(rows[(b, a, SEED_START + 5 * b + f)]["C"] - sjf[str(f)][0]
                                for f in range(RUNS)) for a in ARMS}
            vs_sjf[b] = gaps
            line += "  " + "  ".join(f"{a} {g:+.4f}" for a, g in gaps.items())
        print(line)
    print("  (start time is confounded with the distance to the orbit file's epoch)")
    print("  The per-call Mann-Whitney p-values printed by run_ablation are not used.")

    out = dict(blocks=blocks, missing=missing, reruns=notes["reruns"],
               failures=notes["failures"], zeros=zeros, ties=ties,
               D_b={str(b): D[b] for b in blocks},
               D_bf={f"{b},{f}": v for (b, f), v in per_seed.items()},
               primary=dict(p=p, w_plus=wp, w_minus=wm, n=n, zeros=zeros, hl=hl,
                            hl_interval=[lo95, hi95], hl_coverage=cov95,
                            mean=mean, mean_bootstrap=[blo, bhi], positive=pos),
               equivalence=dict(margin=MARGIN, interval=[lo90, hi90], coverage=cov90),
               reading=verdict, secondary=secondary,
               by_offset={str(o): st.fmean(v) for o, v in by_o.items()},
               vs_shortest_job_first={str(b): g for b, g in vs_sjf.items()})
    _write_json(os.path.join(HERE, "analysis.json"), out)


if __name__ == "__main__":
    main()
