"""Reading and summarising what the runs left on disk.

Pure functions over files: no server, no subprocess, no ``scheduler``.  Every
number the app shows comes from here, so ``tests/test_app.py`` tests them.

Three kinds of results exist:

* a training run of ``main.py`` writes ``<metrics_dir>/<prefix>_metrics.csv``,
  one row per generation (see ``metrics_tracker.GenerationMetrics``);
* ``thesis/experiments/run_ablation.py`` writes a list of finished runs, one
  per (configuration, seed), with the test metrics C, R, E;
* ``thesis/experiments/run_experiments.py`` writes ``results.json`` with
  baselines, the main comparison and the parameter sweeps.

What may be compared with what
------------------------------
Fitness is normalised within the current population and depends on the
world, so it is never compared between runs or between worlds; the raw
metrics (completion ratio C, mean response R, energy E) are.  A metric of a
training run is measured on the world the run was on at that generation, so
runs are compared world by world (:func:`per_world`), never across data sets
(:func:`data_source`).  "Better" needs several seeds and a test: Mann-Whitney
U with the Vargha-Delaney A12 effect size, the protocol of
``thesis/experiments/run_ablation.py`` [vargha2000a12].
"""

from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

# Columns of the metrics CSV (metrics_tracker.GenerationMetrics, in order).
METRIC_COLUMNS = [
    "generation", "best_fitness", "mean_fitness", "fitness_std", "best_completion_ratio",
    "best_mean_response", "best_energy", "jobs_in_snapshot", "satellites_in_snapshot",
    "stagnation_generations", "world_reset",
]

# Raw metrics: key in the CSV, key in experiment results, label, unit, which way is better.
RAW_METRICS = [
    ("best_completion_ratio", "C", "Completion ratio", "", "higher"),
    ("best_mean_response", "R", "Mean response", "min", "lower"),
    ("best_energy", "E", "Energy", "Wmin", "lower"),
]

BEST_TREE = re.compile(r"Gen\s+(\d+)\s*\|\s*Best fitness:\s*(-?[\d.]+)\s*\|\s*Best tree:\s*(.*)")
FINAL_LINE = re.compile(r"Jobs scheduled:\s*([\d.]+)%\s*\|\s*Mean response:\s*([\d.]+)\s*min"
                        r"\s*\|\s*Energy:\s*([\d.]+)")


# ═════════════════════════════════════════════════════════════════════════════
# Training runs
# ═════════════════════════════════════════════════════════════════════════════
def read_metrics_csv(path: Path) -> Dict[str, List[float]]:
    """Columns of a metrics CSV as lists of floats.  A row that is cut off
    (the run is still writing it) or unreadable is skipped."""
    columns: Dict[str, List[float]] = {}
    with Path(path).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        names = list(reader.fieldnames or [])
        for name in names:
            columns[name] = []
        for row in reader:
            try:
                values = {name: float(row[name]) for name in names}
            except (TypeError, ValueError):
                continue
            for name in names:
                columns[name].append(values[name])
    return columns


def world_segments(columns: Dict[str, List[float]]) -> List[Dict[str, object]]:
    """Split the generations into the worlds the run visited.

    ``world_reset`` is 1 on the generation at which training moved on; the
    metrics of that generation still belong to the old world (main.py records
    them after the move but measures them on the world it evaluated).
    """
    gens = columns.get("generation", [])
    resets = columns.get("world_reset", [0.0] * len(gens))
    segments, start = [], 0
    for i in range(len(gens)):
        if resets[i] > 0.5 or i == len(gens) - 1:
            segments.append({"world": len(segments), "first": int(gens[start]),
                             "last": int(gens[i]), "rows": list(range(start, i + 1)),
                             "complete": resets[i] > 0.5})
            start = i + 1
    return segments


def _finite(values: Iterable[float]) -> List[float]:
    return [v for v in values if v is not None and math.isfinite(v)]


def summarise_run(columns: Dict[str, List[float]]) -> Dict[str, object]:
    """Headline numbers of one training run."""
    gens = columns.get("generation", [])
    if not gens:
        return {"generations": 0}
    last = len(gens) - 1
    out: Dict[str, object] = {
        "generations": int(gens[last]),
        "worlds": len(world_segments(columns)),
        "final_best_fitness": columns["best_fitness"][last],
        "jobs": int(columns.get("jobs_in_snapshot", [0])[last]),
        "satellites": int(columns.get("satellites_in_snapshot", [0])[last]),
    }
    for key, short, _label, _unit, better in RAW_METRICS:
        series = _finite(columns.get(key, []))
        if not series:
            continue
        out["final_" + short] = series[-1]
        out["best_" + short] = max(series) if better == "higher" else min(series)
        out["mean_" + short] = sum(series) / len(series)
    return out


def per_world(columns: Dict[str, List[float]], worlds_per_eval: int = 1) -> List[Dict[str, object]]:
    """Raw metrics of the best formula at the end of each world.

    World number ``k`` of a run is the file ``world_paths[k * worlds_per_eval]``
    (main.py, ``build_snapshots``), so two runs on the same worlds folder with
    the same worlds-per-evaluation saw the same world files in the same order.
    The satellites drawn for a world also depend on the seed.
    """
    rows = []
    for seg in world_segments(columns):
        i = seg["rows"][-1]
        row = {"world": seg["world"], "world_file_index": seg["world"] * max(1, worlds_per_eval),
               "first": seg["first"], "last": seg["last"], "complete": seg["complete"]}
        for key, short, *_ in RAW_METRICS:
            if key in columns:
                row[short] = columns[key][i]
        rows.append(row)
    return rows


def best_formula(log_text: str) -> Optional[Dict[str, object]]:
    """The last "Best tree" line main.py printed (printSchedule), if any."""
    found = None
    for line in log_text.splitlines():
        match = BEST_TREE.search(line)
        if match:
            found = {"generation": int(match.group(1)), "fitness": float(match.group(2)),
                     "tree": match.group(3).strip()}
    return found


def formula_history(log: Dict[str, object], columns: Dict[str, List[float]]) -> Dict[str, object]:
    """What the formula log of a run (formula_io.FormulaLog) says, for the app.

    * ``changes``: every ``best`` line (the best formula changed, or the world
      did), with an id ``F<n>`` per distinct formula in order of first
      appearance, so a formula that comes back keeps its id.  No trees.
    * ``world_changes``: one row per world change: the formula the run held
      when it moved on, its C, R, E on the world it leaves (``before``) and on
      the next one (``after``, measured before the population adapts).
    * ``per_generation``: id and size of the best formula at each generation
      of the metrics CSV (carried forward between changes).
    """
    ids: Dict[str, str] = {}
    changes = []
    for record in log.get("best", []):
        ident = ids.setdefault(record["text"], f"F{len(ids) + 1}")
        changes.append({"id": ident, "generation": record["generation"], "world": record["world"],
                        "fitness": record.get("fitness"), "size": record.get("size"),
                        "text": record["text"], "world_change": bool(record.get("world_change")),
                        "C": record.get("C"), "R": record.get("R"), "E": record.get("E")})
    first_file = {int(w["world"]): int(w["file_index"]) for w in log.get("worlds", [])
                  if int(w.get("slot", 0)) == 0}
    world_changes = []
    for change, record in zip(changes, log.get("best", [])):
        if change["world_change"]:
            after = record.get("next") or {}
            world_changes.append({
                "generation": change["generation"], "world": change["world"],
                "file_index": first_file.get(change["world"]),
                "next_file_index": first_file.get(change["world"] + 1),
                "id": change["id"], "size": change["size"], "text": change["text"],
                "before": {k: change[k] for k in ("C", "R", "E")},
                "after": {k: after.get(k) for k in ("C", "R", "E")}})
    per_generation, j = [], -1
    for g in columns.get("generation", []):
        while j + 1 < len(changes) and changes[j + 1]["generation"] <= g:
            j += 1
        per_generation.append({"generation": g, "id": changes[j]["id"] if j >= 0 else None,
                               "size": changes[j]["size"] if j >= 0 else None})
    header = log.get("run") or {}
    return {"changes": changes, "world_changes": world_changes, "per_generation": per_generation,
            "distinct": len(ids), "worlds_logged": len(first_file),
            "complete": bool(log.get("complete")),
            "settings": {k: header.get(k) for k in ("worlds_dir", "demo", "world_files",
                                                     "worlds_per_eval", "real_units",
                                                     "online_decoder")}}


def formula_test_summary(result: Dict[str, object]) -> Dict[str, object]:
    """Short description of a formula_test.py result, for the list of tests."""
    worlds = result.get("worlds") or {}
    return {"run": result.get("run", ""), "formulas": len(result.get("formulas") or []),
            "worlds": len(worlds.get("indices") or []), "mode": worlds.get("mode"),
            "in_sample": any(worlds.get("in_sample") or []),
            "relations": sorted(set(worlds.get("relation") or [])),
            "log_complete": result.get("log_complete"),
            "check": result.get("check"),
            # another data source (formula_test.py --target-worlds-dir): never
            # shown or summed with tests on the run's own data
            "target": (data_source({"worlds_dir": (result.get("settings") or {})
                                    .get("target_worlds_dir")})
                       if result.get("cross_source") else None)}


def final_line(log_text: str) -> Optional[Dict[str, float]]:
    """The summary line main.py prints at the end of a run."""
    found = None
    for line in log_text.splitlines():
        match = FINAL_LINE.search(line)
        if match:
            found = {"C": float(match.group(1)) / 100, "R": float(match.group(2)),
                     "E": float(match.group(3))}
    return found


def data_source(values: Optional[dict], prefix: str = "") -> str:
    """"original", "realistic", "simulated", "demo", "folder:<path>" or "unknown".

    Results of different data sources must never be mixed (AGENT.md)."""
    if values:
        if values.get("demo"):
            return "demo"
        folder = str(values.get("worlds_dir", "data/worlds")).replace("\\", "/").rstrip("/")
        if folder.startswith("./"):
            folder = folder[2:]
        return {"data/worlds": "original", "data/realistic/worlds": "realistic",
                "data/simulated/worlds": "simulated"}.get(folder, "folder:" + folder)
    lowered = prefix.lower()
    for name in ("demo", "realistic", "simulated"):
        if lowered.startswith(name):
            return name
    return "unknown"


# ═════════════════════════════════════════════════════════════════════════════
# Statistics (copied from thesis/experiments/run_ablation.py, which needs the
# compiled module and cannot be imported here)
# ═════════════════════════════════════════════════════════════════════════════
def mann_whitney_p(a: Sequence[float], b: Sequence[float]) -> float:
    """Two-sided Mann-Whitney U p-value [mann1947test] (normal approximation with
    continuity and tie correction)."""
    n1, n2 = len(a), len(b)
    if n1 == 0 or n2 == 0:
        return float("nan")
    allv = sorted([(v, 0) for v in a] + [(v, 1) for v in b])
    ranks, i = {}, 0
    while i < len(allv):
        j = i
        while j + 1 < len(allv) and allv[j + 1][0] == allv[i][0]:
            j += 1
        for k in range(i, j + 1):
            ranks[k] = (i + j) / 2 + 1
        i = j + 1
    r1 = sum(ranks[k] for k in range(len(allv)) if allv[k][1] == 0)
    u1 = r1 - n1 * (n1 + 1) / 2
    mu = n1 * n2 / 2
    counts: Dict[float, int] = {}
    for v, _ in allv:
        counts[v] = counts.get(v, 0) + 1
    tie = sum(c ** 3 - c for c in counts.values())
    n = n1 + n2
    if n < 2:
        return 1.0
    sd = math.sqrt(n1 * n2 / 12 * ((n + 1) - tie / (n * (n - 1))))
    if sd == 0:
        return 1.0
    z = (abs(u1 - mu) - 0.5) / sd
    return min(1.0, math.erfc(max(z, 0.0) / math.sqrt(2)))


def a12(a: Sequence[float], b: Sequence[float]) -> float:
    """Vargha-Delaney effect size P(a > b) + P(a = b) / 2; 0.5 means no
    difference [vargha2000a12]."""
    if not a or not b:
        return float("nan")
    return sum((x > y) + 0.5 * (x == y) for x in a for y in b) / (len(a) * len(b))


def a12_label(value: float) -> str:
    """Size labels for |A12 - 0.5|: 0.06 small, 0.14 medium, 0.21 large, i.e.
    A12 = 0.56 / 0.64 / 0.71, the thresholds usually attributed to
    [vargha2000a12].  Only the metadata of that paper has been checked
    (docs/onboarding/references.html), not these values in its text."""
    if not math.isfinite(value):
        return ""
    d = abs(value - 0.5)
    return "negligible" if d < 0.06 else "small" if d < 0.14 else "medium" if d < 0.21 else "large"


def describe(values: Sequence[float]) -> Dict[str, float]:
    values = sorted(_finite(values))
    n = len(values)
    if n == 0:
        return {"n": 0}

    def quantile(q: float) -> float:
        pos = (n - 1) * q
        lo, hi = math.floor(pos), math.ceil(pos)
        return values[lo] + (values[hi] - values[lo]) * (pos - lo)

    mean = sum(values) / n
    sd = math.sqrt(sum((v - mean) ** 2 for v in values) / (n - 1)) if n > 1 else 0.0
    return {"n": n, "mean": mean, "sd": sd, "min": values[0], "q1": quantile(0.25),
            "median": quantile(0.5), "q3": quantile(0.75), "max": values[-1]}


def compare_groups(groups: Dict[str, List[float]], reference: str,
                   better: str = "higher") -> Dict[str, Dict[str, object]]:
    """Each group against ``reference``: descriptive statistics, p-value and
    A12, and a verdict that says "better" only when p < 0.05 with at least 5
    values on each side.

    HEURISTIC (this app's own rule, not from the literature): the minimum of 5
    values per side and the 0.05 level are conventions chosen here so that a
    verdict is never shown for a handful of runs; with n = 5 per side the
    normal approximation of U is rough.  The p-value and A12 are always
    shown, so the reader can judge."""
    ref = groups.get(reference, [])
    out = {}
    for name, values in groups.items():
        row: Dict[str, object] = {"stats": describe(values)}
        if name != reference and ref:
            p, effect = mann_whitney_p(values, ref), a12(values, ref)
            row.update(p=p, a12=effect, effect=a12_label(effect))
            enough = len(values) >= 5 and len(ref) >= 5
            if not enough:
                row["verdict"] = "too few runs to test"
            elif not (p < 0.05):
                row["verdict"] = "no significant difference"
            else:
                higher = effect > 0.5
                row["verdict"] = "better" if (higher == (better == "higher")) else "worse"
        out[name] = row
    return out


# ═════════════════════════════════════════════════════════════════════════════
# Experiment folders
# ═════════════════════════════════════════════════════════════════════════════
def experiment_files(root: Path) -> List[Dict[str, str]]:
    """Every results file under thesis/experiments, with its kind."""
    base = Path(root) / "thesis" / "experiments"
    found = []
    if not base.is_dir():
        return found
    for folder in sorted(p for p in base.iterdir() if p.is_dir() and p.name.startswith("results")):
        for path in sorted(folder.glob("*.json")):
            kind = "study" if path.name == "results.json" else "ablation"
            source = ("realistic" if "realistic" in folder.name else
                      "simulated" if "simulated" in folder.name else "original")
            found.append({"path": path.relative_to(root).as_posix(), "folder": folder.name,
                          "file": path.name, "kind": kind, "data": source})
    return found


def summarise_ablation(runs: List[dict], reference: str = "baseline") -> Dict[str, object]:
    """Per configuration: the test metrics C, R, E, tree size and diversity
    over its seeds, each tested against ``reference``."""
    configs: List[str] = []
    for run in runs:
        if run.get("config") not in configs:
            configs.append(run.get("config"))
    if reference not in configs and configs:
        reference = configs[0]
    metrics = {}
    for _key, short, label, unit, better in RAW_METRICS + [
            ("size", "size", "Tree size", "nodes", "lower"),
            ("diversity", "diversity", "Structural diversity", "", "higher")]:
        groups = {c: [float(r[short]) for r in runs if r.get("config") == c and short in r]
                  for c in configs}
        if any(groups.values()):
            metrics[short] = {"label": label, "unit": unit, "better": better,
                              "groups": groups, "compare": compare_groups(groups, reference, better)}
    seeds = {c: sorted({r.get("seed") for r in runs if r.get("config") == c}) for c in configs}
    trees = {c: [r.get("tree", "") for r in runs if r.get("config") == c] for c in configs}
    seconds = {c: sum(float(r.get("seconds", 0)) for r in runs if r.get("config") == c)
               for c in configs}
    return {"kind": "ablation", "reference": reference, "configs": configs, "seeds": seeds,
            "metrics": metrics, "trees": trees, "seconds": seconds, "runs": len(runs)}


def summarise_study(data: dict) -> Dict[str, object]:
    """results.json of run_experiments.py: baselines, the main comparison,
    the sweeps and the convergence curves (generation, C, R, E)."""
    runs = data.get("runs", [])
    tags: List[str] = []
    for run in runs:
        if run.get("tag") not in tags:
            tags.append(run.get("tag"))
    groups = {}
    for tag in tags:
        values: List[object] = []
        for run in runs:
            if run.get("tag") == tag and run.get("value") not in values:
                values.append(run.get("value"))
        rows = []
        for value in values:
            chosen = [r for r in runs if r.get("tag") == tag and r.get("value") == value]
            row = {"value": value, "seeds": len(chosen)}
            for j, (_k, short, *_rest) in enumerate(RAW_METRICS):
                row[short] = describe([r["test"][j] for r in chosen if "test" in r])
                row["train_" + short] = describe([r["train"][j] for r in chosen if "train" in r])
            row["size"] = describe([r.get("size", 0) for r in chosen])
            row["seconds"] = sum(float(r.get("seconds", 0)) for r in chosen)
            curves = [r.get("curve") for r in chosen if r.get("curve")]
            if curves:
                row["curve"] = mean_curve(curves)
            rows.append(row)
        groups[tag] = rows
    main = [r for r in runs if r.get("tag") == "main"]
    comparison = {}
    if main and "random" in main[0]:
        for j, (_k, short, _l, _u, better) in enumerate(RAW_METRICS):
            evolved = [r["test"][j] for r in main]
            random_trees = [r["random"][j] for r in main]
            comparison[short] = compare_groups({"evolved": evolved, "random": random_trees},
                                               "random", better)
    return {"kind": "study", "baselines": data.get("baselines", {}),
            "defaults": data.get("defaults", {}), "n_train": data.get("n_train"),
            "n_test": data.get("n_test"), "tags": tags, "groups": groups,
            "main_vs_random": comparison, "runs": len(runs),
            "trees": [{"seed": r.get("seed"), "tree": r.get("tree", ""), "size": r.get("size"),
                       "C": r["test"][0] if r.get("test") else None} for r in main]}


def mean_curve(curves: List[List[List[float]]]) -> List[Dict[str, float]]:
    """Point-wise mean and standard deviation of several convergence curves
    ([generation, C, R, E] rows); only generations every curve has."""
    common = None
    for curve in curves:
        gens = {row[0] for row in curve}
        common = gens if common is None else common & gens
    out = []
    for gen in sorted(common or []):
        point = {"generation": gen}
        for j, (_k, short, *_rest) in enumerate(RAW_METRICS, start=1):
            values = [row[j] for curve in curves for row in curve if row[0] == gen]
            d = describe(values)
            point[short] = d.get("mean")
            point[short + "_sd"] = d.get("sd")
        out.append(point)
    return out


def load_experiment(root: Path, relative: str,
                    reference: Optional[str] = None) -> Dict[str, object]:
    path = (Path(root) / relative).resolve()
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return summarise_ablation(data, reference or "baseline")
    if isinstance(data, dict) and "runs" in data:
        return summarise_study(data)
    raise ValueError("not a results file of run_ablation.py or run_experiments.py")
