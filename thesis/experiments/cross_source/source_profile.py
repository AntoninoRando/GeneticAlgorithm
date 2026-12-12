"""Profile of the data sources for the cross-source formula test.

Backs the numbers of thesis/literature_notes.md section 24 and of
thesis/chapters/method.tex, Section "Testing on another data source"
(sec:cross-source):

* load: tasks (rows) per world, satellites named per world, share of logged
  tasks rejected, worlds above the default row limit of 100;
* separation of logged outcomes: for the logged "Execution time" and
  "Remaining_energy [J]", the AUC of completed against rejected tasks,
  P(value of a completed task > value of a rejected one) + P(tie)/2 (the
  direction of the audit, thesis/literature_notes.md sections 12 and 22), per world
  on the rows the default loader reads (the first 100), then the median over
  worlds with both kinds of task.  Per-world AUC is unchanged by the loader's
  per-world monotone rescaling; 0.5 means the input says nothing about the
  logged outcome.  Both generators write a rejected row's execution time as
  its CPU demand and its remaining energy as the battery at the end of the run
  (data_processing/realistic_trace/simulator.py, SIMULATOR/main.py), so this
  measures how much the same construction gives away on each source;
* the hand-written rules (thesis/experiments/run_experiments.py BASELINES,
  plus "shortest execution first" of formula_test.py) on the same 20 evenly
  spaced worlds of each source (seed 1000 + index, the default loader and the
  decoder options of main.default_config()): their mean C and their ranking,
  to show whether the reference rule's own C moves with the source.

Descriptive.  Results on two sources are never pooled: each is printed apart.

    python3 thesis/experiments/cross_source/source_profile.py > \
        thesis/experiments/cross_source/source_profile_output.txt
"""
from __future__ import annotations

import csv
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "thesis" / "experiments"))

SOURCES = {"original": "data/worlds", "realistic": "data/realistic/worlds",
           "simulated": "data/simulated/worlds"}
N_WORLDS = 20
ROW_LIMIT = 100


def load_profile(paths):
    tasks, sats, rejected, total = [], [], 0, 0
    for path in paths:
        with open(path, encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        tasks.append(len(rows))
        sats.append(len({r["Server Name"] for r in rows if r.get("Server Name")}))
        rejected += sum(1 for r in rows if r.get("Status") == "Rejected")
        total += len(rows)
    return {"worlds": len(paths), "tasks_median": statistics.median(tasks),
            "tasks_range": (min(tasks), max(tasks)),
            "satellites_median": statistics.median(sats),
            "rejected": (rejected, total), "above_row_limit": sum(t > ROW_LIMIT for t in tasks)}


LEAKY = ("Execution time", "Remaining_energy [J]")


def auc(rejected, completed):
    """P(c > r) + P(c = r) / 2 over all (completed, rejected) pairs."""
    above = ties = 0
    for r in rejected:
        for c in completed:
            above += c > r
            ties += r == c
    return (above + ties / 2) / (len(rejected) * len(completed))


def separation(paths):
    out = {}
    for column in LEAKY:
        values = []
        for path in paths:
            with open(path, encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))[:ROW_LIMIT]
            rej = [float(r[column]) for r in rows if r.get("Status") == "Rejected" and r.get(column)]
            com = [float(r[column]) for r in rows if r.get("Status") == "Completed" and r.get(column)]
            if rej and com:
                values.append(auc(rej, com))  # completed above rejected
        out[column] = (statistics.median(values), len(values)) if values else (None, 0)
    return out


def baseline_scores(paths):
    import scheduler
    import main
    import formula_io
    import formula_test
    import run_experiments as rx
    import world_split
    names = [t.name for t in scheduler.buildTerminalRegistry()]
    rules = {name: formula_io.from_node(node, names) for name, node in rx.BASELINES.items()}
    rules.update(formula_test.FAIR_BASELINES)
    config = main.default_config()
    evaluator = main.make_fitness_evaluator(
        track_busy_until=bool(config.get("track_busy_until")),
        earliest_free_tie_break=bool(config.get("earliest_free_tie_break")),
        estimated_transfer=bool(config.get("estimated_transfer")))
    gp = scheduler.SchedulerGP([], [], seed=1)
    gp.initialize(populationSize=2, maxDepth=2)
    holder = gp.getPopulation()[0]
    indices = sorted(world_split.evenly_spaced(list(range(len(paths))), N_WORLDS))
    snaps = []
    for i in indices:
        sats, jobs, minute, rate = main.load_world(paths[i], ROW_LIMIT, 1000 + i, None)
        snaps.append(scheduler.SimulationSnapshot(minute, sats, jobs, rate))
    out = {}
    for name, tree in rules.items():
        holder.tree = formula_io.to_node(tree, scheduler, names)
        out[name] = statistics.fmean(evaluator.evaluate_single(holder, s)[0] for s in snaps)
    return indices, out


def main_cli():
    from data_processing.csv_preprocessing import load_world_paths
    import scheduler
    print(f"module optimized={getattr(scheduler, 'optimized', None)} "
          f"build_type={getattr(scheduler, 'build_type', None)}")
    for label, folder in SOURCES.items():
        paths = [str(p) for p in load_world_paths(folder)]
        print(f"\n== {label} ({folder})")
        if not paths:
            print("   not on this machine")
            continue
        p = load_profile(paths)
        rej, tot = p["rejected"]
        print(f"   worlds {p['worlds']}; tasks per world median {p['tasks_median']} "
              f"(range {p['tasks_range'][0]}-{p['tasks_range'][1]}); satellites named per world "
              f"median {p['satellites_median']}; rejected {rej}/{tot} = {rej / tot:.3f}; "
              f"worlds above {ROW_LIMIT} rows: {p['above_row_limit']}")
        for column, (value, n) in separation(paths).items():
            shown = "n/a" if value is None else f"{value:.3f}"
            print(f"   AUC completed vs rejected of logged {column!r} (first {ROW_LIMIT} rows): "
                  f"median {shown} over {n} worlds with both kinds of task")
        indices, scores = baseline_scores(paths)
        print(f"   hand-written rules, mean C on {len(indices)} evenly spaced worlds "
              f"(seed 1000 + index), highest first:")
        for name, c in sorted(scores.items(), key=lambda kv: -kv[1]):
            print(f"     {c:.4f}  {name}")


if __name__ == "__main__":
    main_cli()
