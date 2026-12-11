"""Post-hoc checks for literature_notes.md section 14 (generated data only).

Run from the project root, with the compiled `scheduler` module importable,
after the ablation of README.md:

    python3 thesis/experiments/results_noleak_realistic/posthoc.py

Prints:
  1. the leak: job.transferTime as the decoder sees it, by the original
     simulator's Status, on whole worlds and on the first ROW_LIMIT rows that
     the experiments load (rescaling is per loaded row set);
  2. fixed rules on the 130 test worlds;
  3. statistics of the ablation (median, IQR, Mann-Whitney U, A12, bootstrap
     95% interval of the difference of means, 10000 resamples, seed 0);
  4. per-seed completion and the runs below C = 0.24 (threshold chosen after
     looking at the data).
"""
import collections
import csv
import json
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("GA_WORLDS_DIR", "data/realistic/worlds")

import run_experiments as rx                      # noqa: E402
from run_ablation import a12, mann_whitney_p      # noqa: E402
from scheduler import FitnessEvaluator, NodeType, SchedulerGP  # noqa: E402
from data_processing.csv_preprocessing import load_world_paths  # noqa: E402
from data_processing.data_factory import create_jobs_from_csv   # noqa: E402


def leak(limit):
    counts = collections.Counter()
    for p in load_world_paths(os.environ["GA_WORLDS_DIR"]):
        status = [r["Status"] for r in csv.DictReader(open(p, newline="", encoding="utf-8-sig"))]
        jobs = create_jobs_from_csv(str(p), limit=limit, random_sample=False)
        for j, s in zip(jobs, status):
            counts[(s, j.transferTime > 1)] += 1
    for s in ("Completed", "Rejected"):
        n = counts[(s, True)] + counts[(s, False)]
        print(f"  {s:9s} {n:6d} jobs, transferTime >= 2: {counts[(s, True)]:5d} "
              f"({counts[(s, True)] / max(n, 1):.1%})")


print("1. Leak, whole worlds")
leak(None)
print(f"   Leak, first {rx.ROW_LIMIT} rows of each world (what the experiments load)")
leak(rx.ROW_LIMIT)

train, test = rx.load_worlds(split="first20")      # the split these results were run with
ga = SchedulerGP([], [], seed=0)
ga.initialize(populationSize=2, maxDepth=3, hoistRate=0.0)
fe = FitnessEvaluator(rx.REG)
P = ga.getPopulation()
e, t = rx.term("job.executionTime"), rx.term("job.transferTime")
rules = {
    "shortest total first  -(e+t)": rx.op(NodeType.NEG, rx.op(NodeType.ADD, e, t)),
    "shortest exec first   -e":     rx.op(NodeType.NEG, rx.term("job.executionTime")),
    "shortest transfer     -t":     rx.op(NodeType.NEG, rx.term("job.transferTime")),
    "longest transfer      +t":     rx.term("job.transferTime"),
    "FCFS                  -a":     rx.op(NodeType.NEG, rx.term("job.arrivalTime")),
}
print(f"\n2. Fixed rules on {len(test)} test worlds (C, R, E)")
for name, tree in rules.items():
    P[0].tree = tree
    c, r, en = rx.mean_metrics(fe, P[0], test)
    print(f"  {name:30s} {c:.4f} {r:6.2f} {en:6.1f}")

runs = json.load(open(os.path.join(HERE, "ablation.json")))
by = {c: sorted([x for x in runs if x["config"] == c], key=lambda r: r["seed"])
      for c in ("nohops", "noleak")}
print("\n3. Ablation statistics (noleak against nohops, 20 runs each)")
for m in ("C", "R", "E"):
    a, b = [r[m] for r in by["noleak"]], [r[m] for r in by["nohops"]]
    rng = random.Random(0)
    d = sorted(st.fmean(rng.choices(a, k=len(a))) - st.fmean(rng.choices(b, k=len(b)))
               for _ in range(10000))
    qa = st.quantiles(a, n=4, method="inclusive")
    qb = st.quantiles(b, n=4, method="inclusive")
    print(f"  {m}: nohops {st.median(b):.4f} [{qb[0]:.4f}, {qb[2]:.4f}]  "
          f"noleak {st.median(a):.4f} [{qa[0]:.4f}, {qa[2]:.4f}]  "
          f"p {mann_whitney_p(a, b):.3f}  A12 {a12(a, b):.2f}  "
          f"diff {st.fmean(a) - st.fmean(b):+.4f} [{d[249]:+.4f}, {d[9749]:+.4f}]")

print("\n4. Per seed")
for c in ("nohops", "noleak"):
    low = [r["seed"] for r in by[c] if r["C"] < 0.24]
    print(f"  {c}: best C {max(r['C'] for r in by[c]):.4f}, runs below 0.24: {len(low)} (seeds {low})")
for r in sorted(by["noleak"], key=lambda r: r["C"])[:5]:
    print(f"  noleak seed {r['seed']:2d}  C {r['C']:.4f}  {r['tree'][:80]}")
