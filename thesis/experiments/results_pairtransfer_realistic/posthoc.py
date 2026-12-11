"""Analysis of README.md (literature_notes.md section 15), generated data only.

Run from the project root, with the compiled `scheduler` module importable,
after the ablation of README.md:

    python3 thesis/experiments/results_pairtransfer_realistic/posthoc.py

Prints:
  1. the size of the estimate on the loaded rows (tau against e);
  2. fixed rules on the 130 test worlds under both transfer models;
  3. the comparisons of the plan: Mann-Whitney U (two-sided), A12, bootstrap
     95% interval of the difference of means (10000 resamples, seed 0);
  4. how many pairtransfer rules read pair.transferEstimate, and per-seed C.
"""
import json
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("GA_WORLDS_DIR", "data/realistic/worlds")
# Every run of this folder used the first-20 split (worlds 0-19 train, the
# other 130 test), the default before world_split.py existed.
os.environ.setdefault("GA_SPLIT", "first20")

import run_experiments as rx                      # noqa: E402
from run_ablation import a12, mann_whitney_p      # noqa: E402
from scheduler import FitnessEvaluator, NodeType, SchedulerGP  # noqa: E402


def evaluator(estimated):
    fe = FitnessEvaluator(rx.REG)
    fe.estimatedTransfer = estimated
    return fe


def compare(label, a, b, name_a, name_b):
    rng = random.Random(0)
    d = sorted(st.fmean(rng.choices(a, k=len(a))) - st.fmean(rng.choices(b, k=len(b)))
               for _ in range(10000))
    qa = st.quantiles(a, n=4, method="inclusive")
    qb = st.quantiles(b, n=4, method="inclusive")
    print(f"  {label}: {name_b} {st.median(b):.4f} [{qb[0]:.4f}, {qb[2]:.4f}]  "
          f"{name_a} {st.median(a):.4f} [{qa[0]:.4f}, {qa[2]:.4f}]  "
          f"p {mann_whitney_p(a, b):.3f}  A12 {a12(a, b):.2f}  "
          f"diff {st.fmean(a) - st.fmean(b):+.4f} [{d[249]:+.4f}, {d[9749]:+.4f}]")


train, test = rx.load_worlds(split="first20")      # the split these results were run with

print("1. Estimate on the loaded rows of the test worlds (decoder time units)")
tau, ratio = [], []
for s in test:
    for j in s.jobs:
        for sat in s.satellites:
            t = j.payload / sat.linkRate + j.linkDelay
            tau.append(t)
            ratio.append(t / j.executionTime)
qt = st.quantiles(tau, n=100, method="inclusive")
print(f"  tau: mean {st.fmean(tau):.4f}  median {st.median(tau):.4f}  p99 {qt[98]:.3f}  "
      f"max {max(tau):.3f};  tau / e: mean {st.fmean(ratio):.4f}  max {max(ratio):.3f}")
logged = [j.transferTime for s in test for j in s.jobs]
print(f"  logged t (for comparison): mean {st.fmean(logged):.3f}  max {max(logged)}")

ga = SchedulerGP([], [], seed=0)
ga.initialize(populationSize=2, maxDepth=3, hoistRate=0.0)
P = ga.getPopulation()
e, t, p = rx.term("job.executionTime"), rx.term("job.transferTime"), rx.term("pair.transferEstimate")
rules = {
    "FCFS                    -a":       rx.op(NodeType.NEG, rx.term("job.arrivalTime")),
    "shortest exec first     -e":       rx.op(NodeType.NEG, e),
    "shortest logged total   -(e+t)":   rx.op(NodeType.NEG, rx.op(NodeType.ADD, e, t)),
    "shortest estimated tot. -(e+tau)": rx.op(NodeType.NEG, rx.op(NodeType.ADD, e, p)),
}
print(f"\n2. Fixed rules on {len(test)} test worlds, C R E: logged model | estimated model")
for name, tree in rules.items():
    P[0].tree = tree
    lo = rx.mean_metrics(evaluator(False), P[0], test)
    es = rx.mean_metrics(evaluator(True), P[0], test)
    print(f"  {name:34s} {lo[0]:.4f} {lo[1]:6.2f} {lo[2]:6.1f} | "
          f"{es[0]:.4f} {es[1]:6.2f} {es[2]:6.1f}")

runs = json.load(open(os.path.join(HERE, "ablation.json")))
by = {c: sorted([x for x in runs if x["config"] == c], key=lambda r: r["seed"])
      for c in ("noleak", "pairtransfer")}
assert all(not r["estimated"] for r in by["noleak"]) and all(r["estimated"] for r in by["pairtransfer"])


def under(config, estimated, m):
    """Metric m of every rule of `config`, scored with the given model."""
    own = by[config][0]["estimated"] == estimated
    return [r[m] if own else r[m + "_other"] for r in by[config]]


print("\n3a. PRIMARY: under the estimated model (pairtransfer rules against noleak rules)")
for m in ("C", "R", "E"):
    compare(m, under("pairtransfer", True, m), under("noleak", True, m), "pairtransfer", "noleak")
print("3b. Under the logged model")
for m in ("C", "R", "E"):
    compare(m, under("pairtransfer", False, m), under("noleak", False, m), "pairtransfer", "noleak")
print("3c. Each with its own model (different problems: description only)")
for m in ("C", "R", "E"):
    a, b = under("pairtransfer", True, m), under("noleak", False, m)
    print(f"  {m}: noleak (logged) mean {st.fmean(b):.4f}   pairtransfer (estimated) mean {st.fmean(a):.4f}")

print("\n4. Rules")
uses = [r["seed"] for r in by["pairtransfer"] if "pair.transferEstimate" in r["tree"]]
print(f"  pairtransfer rules reading pair.transferEstimate: {len(uses)} of 20 (seeds {uses})")
for c in ("noleak", "pairtransfer"):
    print(f"  {c:12s} C (own model) by seed: " + " ".join(f"{r['C']:.3f}" for r in by[c]))
for r in sorted(by["pairtransfer"], key=lambda r: -r["C"])[:3]:
    print(f"  pairtransfer seed {r['seed']:2d}  C {r['C']:.4f}  {r['tree'][:90]}")

# ── 5. Added AFTER seeing the results above (not in the plan of README.md) ──
# pairtransfer_noinput: the estimated decoder with the noleak terminal set
# (noinput/ablation.json).  It separates the two changes of pairtransfer.
NOINPUT = os.path.join(HERE, "noinput", "ablation.json")
if os.path.exists(NOINPUT):
    by["noinput"] = sorted(json.load(open(NOINPUT)), key=lambda r: r["seed"])
    print("\n5. Post hoc: pairtransfer_noinput (estimated decoder, no pair.transferEstimate)")
    print(" 5a. The input alone (same decoder): pairtransfer against noinput, estimated model")
    for m in ("C", "R", "E"):
        compare(m, under("pairtransfer", True, m), under("noinput", True, m), "pairtransfer", "noinput")
    print(" 5b. The decoder used in training alone (same inputs): noinput against noleak, estimated model")
    for m in ("C", "R", "E"):
        compare(m, under("noinput", True, m), under("noleak", True, m), "noinput", "noleak")
    print(" 5c. Same, scored with the logged model")
    for m in ("C", "R", "E"):
        compare(m, under("noinput", False, m), under("noleak", False, m), "noinput", "noleak")
    low = lambda c, est: sum(x < 0.24 for x in under(c, est, "C"))
    print(f"  runs below C = 0.24 under the logged model: noleak {low('noleak', False)}, "
          f"noinput {low('noinput', False)}, pairtransfer {low('pairtransfer', False)}")


# ── 6. Controls added after the referee's review (post hoc, not in the plan) ──
# transfer_controls.py: the estimated decoder with tau = 0 (d = e), and with the
# LOGGED transfer converted by the same factor k_w as the estimate.
import transfer_controls as tc                                         # noqa: E402
info = rx.split_for()
paths = tc.world_paths()
test_paths = [paths[i] for i in info["test"]]
print("\n6. Post hoc controls (after the referee's review)")
print(" 6a. Fixed rules, C R E, estimated decoder on rewritten test worlds")
worlds = {m: tc.override(test, test_paths, m, rx.ROW_LIMIT) for m in tc.MODES}
for name, tree in rules.items():
    P[0].tree = tree
    row = []
    for m in tc.MODES:
        c, r, en = rx.mean_metrics(evaluator(True), P[0], worlds[m])
        row.append(f"{m}: {c:.4f} {r:6.2f} {en:6.1f}")
    print(f"  {name:34s} " + " | ".join(row))
scaled = [j.linkDelay for s in worlds["logged_scaled"] for j in s.jobs]
print(f"  logged transfer converted by k_w: mean {st.fmean(scaled):.4f}  "
      f"median {st.median(scaled):.4f}  max {max(scaled):.3f}")

# The ratio tau / e in seconds against decoder units (referee finding 1).
raw_ratio, unit_ratio = [], []
from utils import _load_csv_rows, _parse_csv_number                   # noqa: E402
for snap, path in zip(test, test_paths):
    rows = _load_csv_rows(path, rx.ROW_LIMIT, random_sample=False)
    for j, row in zip(snap.jobs, rows):
        e_s = _parse_csv_number(row.get("Execution time"))
        k = j.linkDelay / tc._LINK_DELAY_S
        if not e_s or not k:
            continue
        for sat in snap.satellites:
            tau_u = j.payload / sat.linkRate + j.linkDelay
            raw_ratio.append((tau_u / k) / e_s)
            unit_ratio.append(tau_u / j.executionTime)
print(f"  tau / e in seconds: median {st.median(raw_ratio):.4f} mean {st.fmean(raw_ratio):.3f}; "
      f"in decoder units: median {st.median(unit_ratio):.4f} mean {st.fmean(unit_ratio):.4f}")

CONTROLS = os.path.join(HERE, "controls", "ablation.json")
if os.path.exists(CONTROLS):
    ctl = json.load(open(CONTROLS))
    for c in ("transfer_zero", "transfer_logged_scaled"):
        by[c] = sorted([r for r in ctl if r["config"] == c], key=lambda r: r["seed"])
    print(" 6b. GP runs, C on each configuration's own test worlds (different problems)")
    for c in ("noleak", "noinput", "pairtransfer", "transfer_zero", "transfer_logged_scaled"):
        own = [r["C"] for r in by[c]]
        print(f"  {c:24s} mean {st.fmean(own):.4f}  median {st.median(own):.4f}")
    print(" 6c. Every rule scored with the real logged model, against noleak")
    for c in ("transfer_zero", "transfer_logged_scaled", "noinput", "pairtransfer"):
        compare("C", under(c, False, "C"), under("noleak", False, "C"), c, "noleak")
    print(" 6d. Same, against noinput (estimated decoder, same inputs)")
    for c in ("transfer_zero", "transfer_logged_scaled"):
        compare("C", under(c, False, "C"), under("noinput", False, "C"), c, "noinput")
    low = lambda c: sum(x < 0.24 for x in under(c, False, "C"))
    print("  runs below C = 0.24 under the logged model: "
          + ", ".join(f"{c} {low(c)}" for c in ("noleak", "noinput", "transfer_zero",
                                                 "transfer_logged_scaled")))


# ── 7. Multiple comparisons and a paired test (after the referee's review) ──
def signed_rank_p(a, b):
    """Two-sided Wilcoxon signed-rank p-value for paired samples (normal
    approximation with tie correction, zero differences dropped)."""
    d = [x - y for x, y in zip(a, b) if x != y]
    n = len(d)
    if n == 0:
        return 1.0
    order = sorted(range(n), key=lambda i: abs(d[i]))
    ranks, i = [0.0] * n, 0
    while i < n:
        j = i
        while j + 1 < n and abs(d[order[j + 1]]) == abs(d[order[i]]):
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    w = sum(r for r, x in zip(ranks, d) if x > 0)
    mu = n * (n + 1) / 4
    counts = {}
    for x in d:
        counts[abs(x)] = counts.get(abs(x), 0) + 1
    var = n * (n + 1) * (2 * n + 1) / 24 - sum(c ** 3 - c for c in counts.values()) / 48
    if var <= 0:
        return 1.0
    z = (abs(w - mu) - 0.5) / math.sqrt(var)
    return math.erfc(z / math.sqrt(2))


import math                                                            # noqa: E402
print("\n7a. Holm over the six planned tests (pairtransfer against noleak)")
planned = []
for est in (True, False):
    for m in ("C", "R", "E"):
        planned.append((("estimated" if est else "logged") + " " + m,
                        mann_whitney_p(under("pairtransfer", est, m), under("noleak", est, m))))
running = 0.0
for rank, (name, p) in enumerate(sorted(planned, key=lambda x: x[1])):
    adj = min(1.0, max(running, (len(planned) - rank) * p))
    running = adj
    print(f"  {name:12s} p {p:.2e}  Holm-adjusted {adj:.2e}  {'holds' if adj <= 0.05 else 'does not hold'} at 0.05")
if "noinput" in by:
    print("7b. Paired by seed (same seeds and initial populations): Wilcoxon signed-rank, C")
    for est in (True, False):
        a, b = under("noinput", est, "C"), under("noleak", est, "C")
        wins = sum(x > y for x, y in zip(a, b))
        print(f"  noinput vs noleak, {'estimated' if est else 'logged'} model: p {signed_rank_p(a, b):.4f}, "
              f"noinput higher on {wins} of {len(a)} seeds")


# ── 8. Added after the second review (post hoc): every remaining number of the
# texts, the comparisons that were missing, and a correction over the post-hoc
# family.  Nothing here was planned before the runs.
def exact_signed_rank_p(a, b):
    """Exact two-sided Wilcoxon signed-rank p-value [wilcoxon1945individual]
    for paired samples without ties among |differences| (zeros dropped);
    falls back to signed_rank_p (normal approximation) when there are ties."""
    d = [x - y for x, y in zip(a, b) if x != y]
    if len(set(abs(x) for x in d)) < len(d):
        print("  (ties among |differences|: normal approximation used, not the exact test)")
        return signed_rank_p(a, b)
    n = len(d)
    ranks = {i: r + 1 for r, i in enumerate(sorted(range(n), key=lambda i: abs(d[i])))}
    w = sum(ranks[i] for i in range(n) if d[i] > 0)
    counts = [1] + [0] * (n * (n + 1) // 2)          # number of sign patterns per rank sum
    for r in range(1, n + 1):
        for s in range(len(counts) - 1, r - 1, -1):
            counts[s] += counts[s - r]
    total = 2 ** n
    lo = sum(counts[: w + 1]) / total
    hi = sum(counts[w:]) / total
    return min(1.0, 2 * min(lo, hi))


def fisher_p(k1, n1, k2, n2):
    """Two-sided Fisher exact test for k1/n1 against k2/n2 (sum of the
    hypergeometric probabilities not above that of the observed table)."""
    k, n = k1 + k2, n1 + n2
    pr = lambda x: math.comb(n1, x) * math.comb(n2, k - x) / math.comb(n, k)
    obs = pr(k1)
    return min(1.0, sum(pr(x) for x in range(max(0, k - n2), min(k, n1) + 1) if pr(x) <= obs * (1 + 1e-9)))


def holm(named):
    out, running = [], 0.0
    for rank, (name, p) in enumerate(sorted(named, key=lambda x: x[1])):
        running = max(running, min(1.0, (len(named) - rank) * p))
        out.append((name, p, running))
    return out


if "noinput" in by and CONTROLS and os.path.exists(CONTROLS):
    print("\n8. After the second review (post hoc)")
    print(" 8a. The comparisons that test 'the estimated model is in practice d = e', logged model")
    compare("C", under("pairtransfer", False, "C"), under("transfer_zero", False, "C"), "pairtransfer", "transfer_zero")
    compare("C", under("noinput", False, "C"), under("transfer_zero", False, "C"), "noinput", "transfer_zero")
    compare("C", under("transfer_logged_scaled", False, "C"), under("transfer_zero", False, "C"),
            "transfer_logged_scaled", "transfer_zero")
    lows = {c: sum(x < 0.24 for x in under(c, False, "C"))
            for c in ("noleak", "noinput", "pairtransfer", "transfer_zero", "transfer_logged_scaled")}
    print(f"  runs below 0.24 (threshold chosen after seeing earlier results): {lows}")
    print(f"  Fisher exact, transfer_logged_scaled {lows['transfer_logged_scaled']}/20 against transfer_zero "
          f"{lows['transfer_zero']}/20: p {fisher_p(lows['transfer_logged_scaled'], 20, lows['transfer_zero'], 20):.3f}; "
          f"against noleak {lows['noleak']}/20: p {fisher_p(lows['transfer_logged_scaled'], 20, lows['noleak'], 20):.3f}")

    print(" 8b. noinput against noleak: exact signed-rank, and without noleak's collapsed seeds")
    for est in (True, False):
        a, b = under("noinput", est, "C"), under("noleak", est, "C")
        print(f"  {'estimated' if est else 'logged'} model: exact signed-rank p {exact_signed_rank_p(a, b):.4f}")
    a, b = under("noinput", False, "C"), under("noleak", False, "C")
    keep = [i for i, x in enumerate(b) if x >= 0.24]
    a15, b15 = [a[i] for i in keep], [b[i] for i in keep]
    print(f"  DESCRIPTIVE (seeds kept by one arm's own outcome, post-hoc threshold): "
          f"logged model, the {len(keep)} seeds where noleak >= 0.24: noinput higher on "
          f"{sum(x > y for x, y in zip(a15, b15))}; exact signed-rank p {exact_signed_rank_p(a15, b15):.4f}; "
          f"Mann-Whitney p {mann_whitney_p(a15, b15):.3f}")

    print(" 8c. Holm over the post-hoc family: distinct hypotheses of sections 5, 6c, 6d, 8a, each once"
          " (6c noinput/noleak = 5c C; 6c pairtransfer/noleak = planned 3b; the paired tests of 8b"
          " test the hypotheses of 5b C and 5c C and are not counted again)")
    fam = []
    for m in ("C", "R", "E"):
        fam.append((f"5a {m} pairtransfer/noinput est", mann_whitney_p(under("pairtransfer", True, m), under("noinput", True, m))))
        fam.append((f"5b {m} noinput/noleak est", mann_whitney_p(under("noinput", True, m), under("noleak", True, m))))
        fam.append((f"5c {m} noinput/noleak log", mann_whitney_p(under("noinput", False, m), under("noleak", False, m))))
    for c in ("transfer_zero", "transfer_logged_scaled"):
        fam.append((f"6c C {c}/noleak log", mann_whitney_p(under(c, False, "C"), under("noleak", False, "C"))))
    for c in ("transfer_zero", "transfer_logged_scaled"):
        fam.append((f"6d C {c}/noinput log", mann_whitney_p(under(c, False, "C"), under("noinput", False, "C"))))
    fam.append(("8a C pairtransfer/transfer_zero log", mann_whitney_p(under("pairtransfer", False, "C"), under("transfer_zero", False, "C"))))
    fam.append(("8a C logged_scaled/transfer_zero log", mann_whitney_p(under("transfer_logged_scaled", False, "C"), under("transfer_zero", False, "C"))))
    fam.append(("8a collapse logged_scaled/transfer_zero", fisher_p(lows["transfer_logged_scaled"], 20, lows["transfer_zero"], 20)))
    for name, p, adj in holm(fam):
        print(f"  {name:42s} p {p:.4f}  Holm {adj:.4f}  {'holds' if adj <= 0.05 else '-'}")
    print(f"  {len(fam)} distinct tests in the family")

    print(" 8d. Fixed rules: C gained by removing the logged transfer (logged model -> d = e)")
    for name, tree in rules.items():
        P[0].tree = tree
        c_log = rx.mean_metrics(evaluator(False), P[0], test)[0]
        c_zero = rx.mean_metrics(evaluator(True), P[0], worlds["zero"])[0]
        print(f"  {name:34s} {c_log:.4f} -> {c_zero:.4f}  ({c_zero - c_log:+.4f})")

    print(" 8e. Size of the estimate, test worlds")
    spread, share, mb, opt_ii = [], [], [], []
    for snap, path in zip(test, test_paths):
        rows = _load_csv_rows(path, rx.ROW_LIMIT, random_sample=False)
        for j, row in zip(snap.jobs, rows):
            taus = [j.payload / s.linkRate + j.linkDelay for s in snap.satellites]
            spread.append(max(taus) - min(taus))
            share.append(j.linkDelay / st.fmean(taus))
            z = _parse_csv_number(row.get("Image_Size_MB"))
            if z is not None:
                mb.append(z)
            e_s = _parse_csv_number(row.get("Execution time"))
            k = j.linkDelay / tc._LINK_DELAY_S
            if e_s and k:
                # option (ii): keep each task's own ratio, tau_u = (tau_s / e_s) e_u
                opt_ii.extend((t / k) / e_s * j.executionTime for t in taus)
    qs = st.quantiles(spread, n=100, method="inclusive")
    print(f"  spread of tau^ across satellites, per task: median {st.median(spread):.6f}  "
          f"p90 {qs[89]:.4f}  p99 {qs[98]:.3f}  max {max(spread):.3f}; "
          f"tasks above 0.5 units (the rounding of e): {sum(x > 0.5 for x in spread) / len(spread):.4f} "
          f"of {len(spread)}")
    print(f"  delay share of the mean tau^ of a task: median {st.median(share):.4f}")
    print(f"  raw Image_Size_MB: median {st.median(mb):.4f}  mean {st.fmean(mb):.3f}")
    qo = st.quantiles(opt_ii, n=100, method="inclusive")
    print(f"  option (ii), per-task ratio kept: mean {st.fmean(opt_ii):.2f}  median {st.median(opt_ii):.3f}  "
          f"p99 {qo[98]:.1f}  max {max(opt_ii):.0f}")
