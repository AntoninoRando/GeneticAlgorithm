"""Leakage audit of every terminal under the default loader (read-only).

For each input a rule may read, how well does its value, as the loader builds
it, reveal the ORIGINAL run's outcome?
  * job inputs: completed vs rejected task (Status of the row);
  * satellite inputs: satellite with at least one completed row in the
    world's first ROW_LIMIT rows vs a satellite with none.
Two measures per input, pooled over the 150 generated worlds:
  AUC   P(value of a positive > value of a negative) + 0.5 P(=); 0.5 = no
        information, 0 or 1 = perfect separation.
  sep   share of all items whose value lies strictly outside the range of the
        other class in the same world (one threshold of that world tells them
        apart with no error); "shuffled" is the same with the labels permuted
        within each world, the level expected by chance.
The AUC pools worlds that the loader rescales one by one, while a rule ranks
within one world; a per-world AUC was not computed.  The satellite with no
completed row is, in the code, one with no row that logs a queue length; on
the first ROW_LIMIT rows the two coincide.
Dynamic state (completedTasks, busy-until, energyReserved, loadRatio) starts
at the same value for every satellite in a snapshot, so it carries nothing
(loadRatio is 0 everywhere: nothing fills Satellite::tasks).
"""
import csv
import random
import collections
import os
import sys

REPO = sys.argv[1] if len(sys.argv) > 1 else os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "thesis", "experiments"))
os.chdir(REPO)
from data_processing.csv_preprocessing import load_world_paths
from data_processing.data_factory import create_jobs_from_csv, create_satellites_from_csv
import run_experiments as rx

JOB = ["arrivalTime", "ram", "disk", "imageSize", "executionTime", "transferTime", "numberOfHops"]
SAT = ["elevationAngle", "latency", "bandwidth", "cpuCapacity", "networkCapacity", "remainingEnergy"]


def auc(pos, neg):
    allv = sorted([(v, 1) for v in pos] + [(v, 0) for v in neg])
    n1, n0 = len(pos), len(neg)
    r1, i = 0.0, 0
    while i < len(allv):
        j = i
        while j + 1 < len(allv) and allv[j + 1][0] == allv[i][0]:
            j += 1
        avg = (i + j) / 2 + 1
        r1 += avg * sum(1 for k in range(i, j + 1) if allv[k][1] == 1)
        i = j + 1
    return (r1 - n1 * (n1 + 1) / 2) / (n1 * n0) if n1 and n0 else float("nan")


def tails(vals, labels):
    """Items whose value lies strictly outside the other class's range in the
    same world, i.e. that one threshold of this world tells apart with no
    error.  Ties with the other class do not count."""
    n = 0
    for c in (0, 1):
        other = [v for v, l in zip(vals, labels) if l != c]
        if not other:
            continue
        lo, hi = min(other), max(other)
        n += sum(1 for v, l in zip(vals, labels) if l == c and (v < lo or v > hi))
    return n


def run():
    paths = load_world_paths("data/realistic/worlds")
    L = rx.ROW_LIMIT
    jv = {f: {1: [], 0: []} for f in JOB}
    sv = {f: {1: [], 0: []} for f in SAT}
    jex = collections.Counter()
    jperm = collections.Counter()
    sperm = collections.Counter()
    rng = random.Random(0)
    sex = collections.Counter()
    nj = ns = 0
    for wi, p in enumerate(paths):
        rows = list(csv.DictReader(open(p, newline="", encoding="utf-8-sig")))[:L]
        jobs = create_jobs_from_csv(str(p), limit=L, random_sample=False)
        labels = [1 if r["Status"] == "Completed" else 0 for r in rows]
        for f in JOB:
            vals = [round(float(getattr(j, f)), 9) for j in jobs]
            for v, l in zip(vals, labels):
                jv[f][l].append(v)
            jex[f] += tails(vals, labels)
            sh = labels[:]; rng.shuffle(sh); jperm[f] += tails(vals, sh)
        nj += len(jobs)
        comp = collections.Counter(r["Server Name"].strip() for r in rows if r["Status"] == "Completed")
        sats = create_satellites_from_csv(str(p), limit=L, seed=wi)
        slab = [1 if comp[s.name] > 0 else 0 for s in sats]
        for f in SAT:
            vals = [round(float(getattr(s, f)), 9) for s in sats]
            for v, l in zip(vals, slab):
                sv[f][l].append(v)
            sex[f] += tails(vals, slab)
            sh = slab[:]; rng.shuffle(sh); sperm[f] += tails(vals, sh)
        ns += len(sats)
    print(f"{len(paths)} worlds, first {L} rows each: {nj} tasks "
          f"({len(jv['ram'][1])} completed, {len(jv['ram'][0])} rejected), "
          f"{ns} satellites ({len(sv['latency'][1])} with a completed row, {len(sv['latency'][0])} without)")
    print("input                 AUC    sep    shuffled (sep = share of items outside the other class's range in their world; shuffled = same with the labels permuted within each world)")
    for f in JOB:
        print(f"job.{f:18s} {auc(jv[f][1], jv[f][0]):.3f}  {jex[f] / nj:.3f}  {jperm[f] / nj:.3f}")
    for f in SAT:
        print(f"sat.{f:18s} {auc(sv[f][1], sv[f][0]):.3f}  {sex[f] / ns:.3f}  {sperm[f] / ns:.3f}")
    # The two reported markers, exactly.
    mids = {3.5, 8.0, 12.0}
    rej_mid = sum(1 for v in jv["ram"][0] if v in mids)
    comp_mid = sum(1 for v in jv["ram"][1] if v in mids)
    print(f"job.ram at its type's midpoint: {rej_mid}/{len(jv['ram'][0])} rejected, "
          f"{comp_mid}/{len(jv['ram'][1])} completed")
    e45 = [l for l in (1, 0) for v in sv["elevationAngle"][l] if v == 45.0]
    print(f"sat.elevationAngle = 45.0: {len(e45)} satellites, of which with a completed row: {sum(e45)}")


run()
