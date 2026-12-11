"""Post-hoc check (written AFTER the run, not part of the plan): how many
satellites (Server Name) do the simulation runs share?  The one-run arms train
on run (f + 1) mod 5, which starts 600 s after run f in real time (for f = 4
it is run 0, 2400 s earlier), so a training run close in time to the test run
could share satellites with it.

    python3 thesis/experiments/results_runfolds_realistic/satellite_overlap.py

Standard library only; reads data/realistic/worlds with the same row limit as
the experiments (first 100 rows of each world).
"""
import csv
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "thesis", "experiments"))
sys.path.insert(0, ROOT)
from world_split import world_runs                                   # noqa: E402
from data_processing.csv_preprocessing import load_world_paths      # noqa: E402

ROW_LIMIT = 100
paths = [str(p) for p in load_world_paths(os.path.join(ROOT, "data", "realistic", "worlds"))]
runs = world_runs(paths)
names = {}
for path, run in zip(paths, runs):
    with open(path, newline="") as f:
        for k, row in enumerate(csv.DictReader(f)):
            if k >= ROW_LIMIT:
                break
            name = (row.get("Server Name") or "").strip()
            if name and name != "N/A":
                names.setdefault(run, set()).add(name)

order = sorted(names)
print("satellites per run:", {r: len(names[r]) for r in order})
print("Jaccard overlap of the satellite sets (rows: test run f, * = the one-run arm's training run)")
print("      " + " ".join(f"run {r:>2d}" for r in order))
for f in order:
    cells = []
    for r in order:
        j = len(names[f] & names[r]) / len(names[f] | names[r])
        mark = "*" if r == order[(order.index(f) + 1) % len(order)] else " "
        cells.append(f"{j:5.2f}{mark}")
    print(f"run {f:>2d} " + " ".join(cells))

# Worlds of the same run against worlds of different runs: mean Jaccard overlap
# of the satellite sets of two worlds (the dependence the split argument uses).
world_sets = []
for path, run in zip(paths, runs):
    s = set()
    with open(path, newline="") as f:
        for k, row in enumerate(csv.DictReader(f)):
            if k >= ROW_LIMIT:
                break
            name = (row.get("Server Name") or "").strip()
            if name and name != "N/A":
                s.add(name)
    world_sets.append((run, s))


def jac(a, b):
    return len(a & b) / len(a | b) if a | b else 0.0


same = [jac(a, b) for i, (ra, a) in enumerate(world_sets) for rb, b in world_sets[i + 1:] if ra == rb]
diff = [jac(a, b) for i, (ra, a) in enumerate(world_sets) for rb, b in world_sets[i + 1:] if ra != rb]
nxt = [jac(world_sets[i][1], world_sets[i + 1][1]) for i in range(len(world_sets) - 1)
       if world_sets[i][0] == world_sets[i + 1][0]]
print(f"\nmean Jaccard overlap of two worlds: consecutive, same run {sum(nxt) / len(nxt):.2f}; "
      f"any two, same run {sum(same) / len(same):.2f}; different runs {sum(diff) / len(diff):.2f}")


# Old split (first20): share of each test world's satellites that also serve in
# a training world (0..19).  Added after the referee review.
train_union = set().union(*(s for _, s in world_sets[:20]))
shares = [len(s & train_union) / len(s) if s else 0.0 for _, s in world_sets[20:]]
print("first20: share of a test world's satellites seen in training, worlds 20-29: "
      + ', '.join(f'{x:.2f}' for x in shares[:10])
      + f'; worlds 30-149: max {max(shares[10:]):.2f}')
