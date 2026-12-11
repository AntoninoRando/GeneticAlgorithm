"""Planned (exploratory) analysis of README.md: score the 40 rules stored in
../results_nodec_realistic/ablation.json on the original test worlds (O) and
on worlds rewritten so that the execution time (E), the battery (B) or both
(EB) no longer depend on the row's status.  No GP training.

Run from the repository root with the scheduler module on PYTHONPATH:
    GA_WORLDS_DIR=data/realistic/worlds python3 \
        thesis/experiments/results_nodec_cause_realistic/cause.py
Writes scores.json next to this file and prints the analysis.
"""
import csv
import importlib.util
import json
import os
import random
import re
import statistics as st
import sys
import tempfile

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "thesis", "experiments"))
os.chdir(REPO)
os.environ.setdefault("GA_WORLDS_DIR", "data/realistic/worlds")

import scheduler                                                         # noqa: E402
import formula_io                                                        # noqa: E402
import run_experiments as rx                                             # noqa: E402
from data_processing.csv_preprocessing import load_world_paths          # noqa: E402
from data_processing.data_factory import (create_jobs_from_csv,          # noqa: E402
                                          create_satellites_from_csv)
from data_processing.real_units import BatteryTimeline, Visibility      # noqa: E402
from utils import _parse_csv_number                                     # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "noprofile_posthoc", os.path.join(HERE, "..", "results_noprofile_realistic", "posthoc.py"))
_h = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_h)          # helpers only: exact signed-rank, Holm, bootstrap

REF, ARM = "noprofile", "noprofile_nodec"
VARIANTS = ("O", "E", "B", "EB")
# The generator's CPU energy: eps_cpu = e * c * f^3 (scenario.cpu_energy_j) with
# e = energy_coefficient and f = energy_cpu_hz of data/realistic/report.json.
BUDGET_J = 100000.0
REPORT = json.load(open(os.path.join(REPO, "data", "realistic", "report.json"), encoding="utf-8"))
RHO = REPORT["scenario"]["energy_coefficient"] * REPORT["scenario"]["energy_cpu_hz"] ** 3


def start_time(rows):
    """Trace time of the world's origin, as real_units.load_real_world."""
    for r in rows:
        s = _parse_csv_number(r.get("Arrival Time (System)"))
        n = _parse_csv_number(r.get("Arrival Time (Normalized)"))
        if s is not None and n is not None:
            return s - n
    known = [_parse_csv_number(r.get("Arrival Time (System)")) for r in rows]
    known = [k for k in known if k is not None]
    return min(known) if known else 0.0


def rewrite(path, out_path, execution, battery, batteries, counters):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields, rows = reader.fieldnames, list(reader)
    t0 = start_time(rows)
    cache = {}
    for r in rows:
        status = (r.get("Status") or "").strip()
        if execution:
            if status == "Completed":
                cpu_j = _parse_csv_number(r.get("Energy_CPU [J]"))
                if cpu_j is None:
                    raise RuntimeError(f"{path}: completed row without Energy_CPU")
                r["Execution time"] = repr(cpu_j / RHO)
            elif status != "Rejected":
                raise RuntimeError(f"{path}: row with status {status!r}")
            counters["rows"] += 1
        if battery:
            name = (r.get("Server Name") or "").strip()
            if name not in cache:
                value, how = batteries.at(name, t0)
                counters[how] += 1
                cache[name] = BUDGET_J if value is None else value
            r["Remaining_energy [J]"] = repr(cache[name])
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def load(paths):
    """Snapshots exactly as run_experiments.load_all_worlds builds them."""
    snaps = []
    for i, p in enumerate(paths):
        seed = 1000 + i
        jobs = create_jobs_from_csv(p, limit=rx.ROW_LIMIT, random_sample=False, sample_seed=seed)
        minute = float(max((j.arrivalTime for j in jobs), default=0))
        sats = create_satellites_from_csv(p, limit=rx.ROW_LIMIT, seed=seed, random_sample=False,
                                          sample_seed=seed, snapshot_minute=minute)
        snaps.append(scheduler.SimulationSnapshot(minute, sats, jobs))
    return snaps


def interval_t(values):
    m, sd, k = st.mean(values), st.stdev(values), len(values)
    half = 2.7764 * sd / k ** 0.5            # Student t, 4 degrees of freedom (k = 5)
    return m, m - half, m + half


def main():
    worlds_dir = os.environ["GA_WORLDS_DIR"]
    paths = [str(p) for p in load_world_paths(worlds_dir)]
    vis = Visibility.for_worlds_dir(worlds_dir)
    batteries = BatteryTimeline.from_worlds(paths, vis.run_starts if vis is not None else None)
    print(f"{len(paths)} worlds; rho = {RHO:.1f} J/s; run starts from visibility.csv: "
          f"{vis is not None}")

    snaps = {"O": rx.load_all_worlds()[0]}
    with tempfile.TemporaryDirectory() as tmp:
        for v, (ex, bat) in {"E": (True, False), "B": (False, True), "EB": (True, True)}.items():
            os.makedirs(os.path.join(tmp, v))
            counters = {"rows": 0, "after": 0, "before": 0, "idle": 0, "unknown": 0}
            out = []
            for p in paths:
                q = os.path.join(tmp, v, os.path.basename(p))
                rewrite(p, q, ex, bat, batteries, counters)
                out.append(q)
            print(f"variant {v}: {counters}")
            snaps[v] = load(out)

    runs = json.load(open(os.path.join(HERE, "..", "results_nodec_realistic", "ablation.json"),
                          encoding="utf-8"))
    names = [t.name for t in rx.REG]
    fe = scheduler.FitnessEvaluator(rx.REG)
    gp = scheduler.SchedulerGP([], [], seed=1)
    gp.initialize(populationSize=2, maxDepth=2)
    holder = gp.getPopulation()[0]

    def score(text, test, v):
        # run_experiments.tostr prints a constant as "c" without its value.
        # It occurs once (noprofile seed 7), in MIN(job.executionTime *
        # sat.networkBusyUntil, c): networkBusyUntil is 0 in every world, so
        # the term adds the same constant to every score and cannot change a
        # decision; 0 is substituted.  The sanity check on O verifies it.
        text = re.sub(r"(?<![\w.])c(?![\w.])", "0", text)
        holder.tree = formula_io.to_node(formula_io.parse(text, names), scheduler, names)
        return rx.mean_metrics(fe, holder, [snaps[v][i] for i in test])[0]

    scores, folds = {}, {}
    for r in runs:
        if r["config"] not in (REF, ARM):
            continue
        info = rx.split_for(r["seed"], "runfolds")
        folds[r["seed"]] = info["fold"]
        row = {v: score(r["tree"], info["test"], v) for v in VARIANTS}
        if row["O"] != r["C"]:
            raise SystemExit(f"sanity check failed: {r['config']} seed {r['seed']}: "
                             f"stored C {r['C']} rescored {row['O']}")
        scores[(r["config"], r["seed"])] = row
    print("sanity check: all 40 stored C reproduced exactly on O")
    json.dump([{"config": c, "seed": s, "fold": folds[s], **row}
               for (c, s), row in sorted(scores.items())],
              open(os.path.join(HERE, "scores.json"), "w", encoding="utf-8"), indent=1)

    seeds = sorted(folds)
    print("\nMean C over 20 seeds")
    for c in (REF, ARM):
        print(f"  {c:16s} " + "  ".join(f"{v} {st.mean(scores[(c, s)][v] for s in seeds):.4f}"
                                        for v in VARIANTS))
    D = {v: [scores[(ARM, s)][v] - scores[(REF, s)][v] for s in seeds] for v in VARIANTS}
    print("\nD_v = C(nodec) - C(noprofile), paired by seed")
    dp = []
    for v in VARIANTS:
        lo, hi = _h.bootstrap_mean_ci(D[v])
        p = _h.wilcoxon_exact_p(D[v])
        if v != "O":
            dp.append(p)
        print(f"  {v:2s}: mean {st.mean(D[v]):+.4f} [bootstrap 95% {lo:+.4f}, {hi:+.4f}], "
              f"{sum(x < 0 for x in D[v])} lower / {sum(x > 0 for x in D[v])} higher, "
              f"signed-rank p = {p:.4f}")
    print("  Holm over D_E, D_B, D_EB [holm1979simple]: " + ", ".join(
        f"{v} {a:.4f}" for v, a in zip(("E", "B", "EB"), _h.holm(dp))))

    print("\nDelta_v = D_v - D_O (how much of the cost disappears); PRIMARY: EB")
    dps = []
    for v in ("EB", "E", "B"):
        delta = [a - b for a, b in zip(D[v], D["O"])]
        lo, hi = _h.bootstrap_mean_ci(delta)
        p = _h.wilcoxon_exact_p(delta)
        dps.append(p)
        print(f"  {v:2s}: mean {st.mean(delta):+.4f} [bootstrap 95% {lo:+.4f}, {hi:+.4f}], "
              f"{sum(x > 0 for x in delta)} up / {sum(x < 0 for x in delta)} down, "
              f"signed-rank p = {p:.4f}")
    print("  Holm over Delta_EB, Delta_E, Delta_B [holm1979simple]: " + ", ".join(
        f"{v} {a:.4f}" for v, a in zip(("EB", "E", "B"), _h.holm(dps))))

    print("\nPer test run (independent units; descriptive)")
    for name, series in (("D_O", D["O"]), ("D_EB", D["EB"]),
                         ("Delta_EB", [a - b for a, b in zip(D["EB"], D["O"])])):
        per = [st.mean(x for x, s in zip(series, seeds) if folds[s] == f)
               for f in sorted(set(folds.values()))]
        m, lo, hi = interval_t(per)
        print(f"  {name:8s}: " + ", ".join(f"{x:+.4f}" for x in per)
              + f"; mean {m:+.4f}, t interval 95% [{lo:+.4f}, {hi:+.4f}]")

    print("\nFixed rules, mean C over each test run's 30 worlds, then over the 5 runs")
    for label, text in (("shortest execution first", "(-job.executionTime)"),
                        ("FCFS", "(-job.arrivalTime)")):
        line = []
        for v in ("O", "E", "B", "EB"):
            per = [score(text, rx.split_for(f, "runfolds")["test"], v) for f in range(5)]
            line.append(f"{v} {st.mean(per):.4f}")
        print(f"  {label:26s} " + "  ".join(line))


if __name__ == "__main__":
    main()
