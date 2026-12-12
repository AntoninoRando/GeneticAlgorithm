"""Score formulas on worlds: the formulas a run found, or ones typed by hand.

    python3 formula_test.py --log metrics/run_X_formulas.jsonl
    python3 formula_test.py --log metrics/run_X_formulas.jsonl --worlds visited
    python3 formula_test.py --log metrics/run_X_formulas.jsonl \\
        --formula "(job.arrivalTime - sat.cpuBusyUntil)" --baselines --worlds 20-39

A formula is scored by running the decoder on a world with it (the same C++
code that computes the fitness, FitnessEvaluator.evaluate_single) and reading
the raw metrics: completion ratio C, mean response time R and energy E.  R
and E are measured over the jobs the formula scheduled (the decoder gives 0
if it scheduled none), so they are read together with C; the summary means
of R and E leave out the worlds where it scheduled nothing, and count them.  No evolution happens here, and the
"simulation" is this decoder replay of the logged world: the realistic trace
simulator has no hook for a scheduling policy.

Which formulas (``--which``, applied to the run's formula log):
    champions   the best formula at every world change, and at the end (default)
    all         every formula that was the best at some generation
    last        the best formula at the end
    none        none of the run's
plus every ``--formula`` text and, with ``--baselines``, the hand-written rules
of thesis/experiments/run_experiments.py (and "shortest execution first",
which uses only inputs the GP could also draw; see below).

Which worlds (``--worlds``):
    unseen      world files the run never trained on, --count of them spread
                evenly (default).  Taken from simulation runs the training
                never touched when there are some (generated data has several
                runs, world_split.world_runs), otherwise from the run it
                trained on: neighbouring windows of one simulation, so they
                are correlated with the training worlds.  If there are fewer
                such worlds than --count, all of them are used (and a note
                says so).  If the run visited every file, the visited ones are
                used, spread evenly, marked in-sample.
    visited     the worlds the run trained on, rebuilt with the seed of their
                first visit (from the log), so they are snapshots it saw (a
                file visited twice was drawn with a second seed the second
                time; that one is not scored).
    A-B or A,B  world files by index (the order of load_world_paths).
Every scored world carries its relation to the training: ``trained``,
``same_run`` (not trained on, same simulation run), ``other_run`` or
``other_source`` (below).  The generated runs share one generator seed and one
scenario: other runs of the same generated distribution, not independent data.

Another data source (``--target-worlds-dir``): the formulas are scored on the
worlds of another data source (e.g. a run trained on data/realistic scored on
data/simulated), with every other setting of the run kept, so that only the
distribution of worlds changes.  ``unseen`` then means --count world files of
that source spread evenly, and indices name its files; ``visited`` has no
meaning there.  The hand-written rules are always scored too, and every
formula of the run is compared with each of them world by world (same
worlds): the sources differ in load (data/realistic about 99 jobs per world,
data/simulated about 19), so a raw C there mixes the formula with the source.
The difference to a rule on the same world removes the part of a world's
difficulty that both rules share; it does not remove the source: the rule's own performance moves
with the source too (thesis/chapters/method.tex, sec:cross-source).
Robustness to unseen scenarios is a recognised evaluation criterion of GP
hyper-heuristics [nguyen2017gpsurvey] that a few studies have examined
[branke2016automated], and [mei2016reusability] call theirs the first
systematic study of it; comparing with baselines on the same worlds is our
choice (thesis/literature_notes.md section 24).  Refused: a run whose
settings cannot be rebuilt on the target (real units, the per-pair delay or
the dome satellites need visibility and position files; a real-units run
whose own worlds are not here), own worlds that are here but not the run's,
and a target holding a world file identical to one of the run's.  A target
from the same generator as the run's data is flagged.  The self-check runs on
the run's own worlds; when they are not on this machine it is not run, and
the result says so.  The inputs come from the target's own logged rows:
logged outcomes such as job.executionTime are built the same way by both
generators.  The leakage audit covers data/realistic (literature_notes.md
section 20) and data/simulated as generated on 2026-12-12 (section 25,
thesis/experiments/leak_audit_simulated/), not the original log or other
folders: on both, job.executionTime carries a small mark and
sat.remainingEnergy marks the satellites the logged run only failed at, and
the latter is also the decoder's energy budget for every rule.  Only
byte-identical files are caught as overlap, and only when the run's own
worlds are on this machine.  Results on
two sources are never pooled.

Scoring many formulas on the same unseen worlds and then reporting the one
that did best there turns those worlds into a validation set.  Choose the
formula to report from training information only (e.g. the last champion).

A world that is not in the log is built with seed 1000 + its index, the seed
rule of thesis/experiments/run_experiments.py, so every formula is scored on
the same snapshots.  The settings (data, row limit, decoder options) are those
of the run, read from the log: scoring with other ones would measure another
problem.  With --real-units, the CPU power and the battery timeline are read
from all the world files, the unseen ones included, as in training and in
the thesis scripts (they describe the system, not a rule).

A self-check always runs: the logged worlds of slot 0 (the world the log
measures on when the run evaluated several worlds per generation) are rebuilt
with their seeds, and every logged best formula must give again the C, R, E
the log recorded, on its world and (at a world change) on the next one,
within 1e-9 (relative, absolute below 1).  It shows that the rebuilt worlds
and the decoder are those of training; it cannot check worlds the run never
saw.  If any measurement differs the result is marked invalid and the
command exits with status 1.

A formula that uses an input the run's GP could not draw (the leakage inputs
job.transferTime and job.numberOfHops [kaufman2011leakage], pair.transferEstimate
without the estimated transfer model, or a pruned constant; main.py
excluded_terminal_indices) is flagged: it sees more than the evolved formulas
did.  No flag does not mean no leakage: job.executionTime, which every rule
may use, is itself a logged outcome (it includes queueing on the server the
original run chose; thesis/literature_notes.md section 12, "Not covered").

Results are descriptive.  The per-world values of two formulas are paired
(same worlds), but they come from one training run: to call a setting better
use several seeds and a test (thesis/experiments/run_ablation.py).

Writes JSON (``--out``); ``app/`` shows it on the run's page.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import formula_io  # noqa: E402

UNSEEN_SEED_BASE = 1000          # thesis/experiments/run_experiments.py, load_all_worlds
SCHEDULE_WORLDS = 3              # worlds whose schedules are kept, for the timeline
CHECK_TOLERANCE = 1e-9           # relative, for the self-check
OUTPUT_VERSION = 3               # 3: target data source, comparisons, check["ran"]

# Like "Shortest job first" of run_experiments.py, but without
# job.transferTime, which the evolved formulas cannot see by default: a
# job-only rule on the inputs the GP could also draw.  Not leakage-free:
# job.executionTime is a logged outcome too (literature_notes.md section 12).
# A tool baseline for this comparison, not a thesis result.
FAIR_BASELINES = {"Shortest execution first": {"op": "NEG", "args": [{"term": "job.executionTime"}]}}


def parse_worlds(spec: str, n_files: int) -> Optional[List[int]]:
    """World file indices of "A-B" / "A,B,C"; None for "unseen" or "visited"."""
    if spec in ("unseen", "visited"):
        return None
    out: List[int] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = (int(x) for x in part.split("-", 1))
            if b < a:
                raise ValueError(f"range {part} goes backwards")
            out.extend(range(a, b + 1))
        else:
            out.append(int(part))
    bad = [i for i in out if not 0 <= i < n_files]
    if bad:
        raise ValueError(f"world {bad[0]} does not exist (there are {n_files} files, 0 to "
                         f"{n_files - 1})")
    if not out:
        raise ValueError("no world given")
    return sorted(set(out))


def pick_formulas(log: dict, which: str) -> List[dict]:
    """The run's formulas to score, each {"id", "label", "text", "tree", ...}."""
    best = log["best"]
    if not best or which == "none":
        return []
    ids: Dict[str, str] = {}
    for record in best:
        ids.setdefault(record["text"], f"F{len(ids) + 1}")
    chosen: List[dict] = []
    seen = set()

    def add(record: dict, label: str) -> None:
        if record["text"] in seen:
            for f in chosen:
                if f["text"] == record["text"]:
                    f["label"] += "; " + label
            return
        seen.add(record["text"])
        chosen.append({"id": ids[record["text"]], "origin": "run", "label": label,
                       "text": record["text"], "tree": record["tree"], "size": record["size"],
                       "generation": record["generation"], "world": record["world"]})

    if which == "all":
        for record in best:
            add(record, f"best from generation {record['generation']}")
    elif which == "champions":
        for record in best:
            if record.get("world_change"):
                add(record, f"best when world {record['world']} ended "
                            f"(generation {record['generation']})")
        add(best[-1], f"best at the end (generation {best[-1]['generation']})")
    elif which == "last":
        add(best[-1], f"best at the end (generation {best[-1]['generation']})")
    else:
        raise ValueError(f"unknown --which {which!r}")
    return chosen


def _world_split():
    path = str(ROOT / "thesis" / "experiments")
    if path not in sys.path:
        sys.path.insert(0, path)
    import world_split
    return world_split


def world_plan(log: dict, spec: str, count: int, n_files: int,
               runs: Optional[Sequence[int]] = None) -> dict:
    """The worlds to score on: {"mode", "indices", "seeds", "relation",
    "in_sample", "runs", "note"}.

    ``runs[i]`` is the simulation run of world file i (world_split.world_runs);
    None means one run.  ``relation`` says, per world, ``trained``,
    ``same_run`` or ``other_run`` (see the module docstring).
    """
    runs = list(runs) if runs is not None else [0] * n_files
    logged: Dict[int, int] = {}                  # file index -> seed of its first visit
    for w in log["worlds"]:
        logged.setdefault(int(w["file_index"]), int(w["seed"]))
    visited = sorted(logged)
    trained_runs = {runs[i] for i in visited}

    def relation(i: int) -> str:
        if i in logged:
            return "trained"
        return "same_run" if runs[i] in trained_runs else "other_run"

    note = None
    explicit = parse_worlds(spec, n_files)
    if explicit is not None:
        indices, mode = explicit, "chosen"
    elif spec == "visited":
        indices, mode = visited, "visited"
    else:
        spread = _world_split().evenly_spaced
        other = [i for i in range(n_files) if relation(i) == "other_run"]
        same = [i for i in range(n_files) if relation(i) == "same_run"]
        if other:
            indices, mode = sorted(spread(other, max(1, count))), "unseen"
            note = ("Unseen worlds from simulation runs the training never touched (run "
                    + ", ".join(str(r) for r in sorted({runs[i] for i in indices})) + ").")
        elif same:
            indices, mode = sorted(spread(same, max(1, count))), "unseen"
            note = ("Unseen worlds of the same simulation run as the training worlds "
                    "(the data has one run, or the training touched every run): "
                    "neighbouring windows, correlated with the training, so this is a "
                    "weak test of generalisation.")
        else:
            indices, mode = sorted(spread(visited, max(1, count))), "visited"
            note = "Every world file was visited in training: scoring on visited worlds (in-sample)."
        if len(indices) < count:
            note += f" Only {len(indices)} such world(s) exist, fewer than the {count} asked for."
    # A visited world is rebuilt with its training seed: the same snapshot.
    seeds = [logged.get(i, UNSEEN_SEED_BASE + i) for i in indices]
    rel = [relation(i) for i in indices]
    return {"mode": mode, "indices": indices, "seeds": seeds, "relation": rel,
            "in_sample": [r == "trained" for r in rel], "runs": [runs[i] for i in indices],
            "note": note}


def target_plan(spec: str, count: int, n_files: int,
                runs: Optional[Sequence[int]] = None) -> dict:
    """The worlds of another data source to score on (same keys as world_plan).

    None of them was trained on: ``unseen`` is ``count`` files spread evenly
    over the whole source (every simulation run of it), indices name its
    files, and every world is built with seed UNSEEN_SEED_BASE + its index."""
    runs = list(runs) if runs is not None else [0] * n_files
    if spec == "visited":
        raise ValueError("'visited' means the run's own training worlds: on another data source "
                         "use unseen or file indices")
    explicit = parse_worlds(spec, n_files)
    note = None
    if explicit is not None:
        indices, mode = explicit, "chosen"
    else:
        indices, mode = sorted(_world_split().evenly_spaced(list(range(n_files)), max(1, count))), \
            "unseen"
        note = (f"Worlds of another data source, spread evenly over its {n_files} files "
                f"(simulation run(s) {', '.join(str(r) for r in sorted({runs[i] for i in indices}))}).")
        if len(indices) < count:
            note += f" Only {len(indices)} exist, fewer than the {count} asked for."
    return {"mode": mode, "indices": indices,
            "seeds": [UNSEEN_SEED_BASE + i for i in indices],
            "relation": ["other_source"] * len(indices), "in_sample": [False] * len(indices),
            "runs": [runs[i] for i in indices], "note": note}


def shared_worlds(source: Sequence[str], target: Sequence[str]) -> List[str]:
    """Target world files whose content equals a file of the run's own data."""
    def digest(path):
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    own = {digest(p) for p in source if Path(p).is_file()}
    return [Path(p).name for p in target if digest(p) in own]


def same_generator(header: dict, target_dir: str) -> Optional[str]:
    """The generator both data sets come from, if their report.json (written
    by the realistic trace generator and by data_processing/simulator_runs)
    names the same one; None otherwise or when one has no report."""
    if header.get("demo"):
        return None
    reports = []
    for folder in (header.get("worlds_dir", ""), target_dir):
        path = Path(folder).parent / "report.json"
        if not path.is_absolute():
            path = ROOT / path if not path.is_file() else path
        try:
            reports.append(json.loads(path.read_text(encoding="utf-8")).get("what"))
        except (OSError, ValueError, AttributeError):
            return None
    return reports[0][:80] if reports[0] and reports[0] == reports[1] else None


def same_dir(a: str, b: str) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def compare_with_baselines(results: Sequence[dict]) -> List[dict]:
    """Every non-baseline formula against every baseline, world by world.

    For C: d_i = C(f, w_i) - C(b, w_i) over all scored worlds; for R and E the
    same difference over the worlds where both scheduled at least one job (the
    decoder reports 0 elsewhere).  ``better``/``worse``/``ties`` count worlds
    where the formula did better (higher C, lower R and E).  Descriptive: the
    worlds are not independent units (literature_notes.md section 24)."""
    out = []
    baselines = [r for r in results if r["origin"] == "baseline"]
    for f in (r for r in results if r["origin"] != "baseline"):
        for b in baselines:
            row = {"formula": f["id"], "baseline": b["id"], "baseline_label": b["label"]}
            for m, sign in (("C", 1.0), ("R", -1.0), ("E", -1.0)):
                diffs = []
                for x, y in zip(f["per_world"], b["per_world"]):
                    if x[m] is None or y[m] is None or x[m] != x[m] or y[m] != y[m]:
                        continue
                    if m != "C" and not (x["C"] and y["C"]):
                        continue                  # one of them scheduled nothing there
                    diffs.append(x[m] - y[m])
                row[m] = {"n": len(diffs),
                          "mean": statistics.fmean(diffs) if diffs else None,
                          "median": statistics.median(diffs) if diffs else None,
                          "better": sum(1 for d in diffs if sign * d > 0),
                          "worse": sum(1 for d in diffs if sign * d < 0),
                          "ties": sum(1 for d in diffs if d == 0)}
            out.append(row)
    return out


def world_files(header: dict) -> List[str]:
    """The world files of the run, in the order of main.py (same fallback)."""
    from data_processing.csv_preprocessing import load_world_paths
    import main
    if header.get("demo"):
        paths = [str(p) for p in load_world_paths(str(Path(main.DEMO_DIR) / "worlds"))]
        if not paths:
            from data_processing.demo_data import prepare_demo_worlds
            paths = [str(p) for p in prepare_demo_worlds(main.DEMO_DIR)]
        return paths
    paths = [str(p) for p in load_world_paths(header["worlds_dir"])]
    if not paths and header["worlds_dir"] == main.default_config()["worlds_dir"] \
            and (ROOT / "data" / "example.csv").is_file():
        paths = ["data/example.csv"]             # main.py's own fallback
    return paths


def check_paths(log: dict, header: dict, paths: Sequence[str]) -> None:
    """Stops if this machine's world files are not the run's: a world index
    would then name another file."""
    if header.get("world_files") is not None and int(header["world_files"]) != len(paths):
        raise SystemExit(f"The run had {header['world_files']} world files, this machine has "
                         f"{len(paths)} in {header.get('worlds_dir')}: world indices would not "
                         "name the same files.")
    for w in log["worlds"]:
        i = int(w["file_index"])
        if not 0 <= i < len(paths) or Path(w["path"]).name != Path(paths[i]).name:
            here = Path(paths[i]).name if 0 <= i < len(paths) else "nothing"
            raise SystemExit(f"World file {i} of the run was {Path(w['path']).name}, here it is "
                             f"{here}: the data differs from the run's.")


def excluded_inputs(header: dict, names: Sequence[str]) -> Tuple[List[str], Optional[str]]:
    """Names of the inputs the run's GP could not draw, and a note if they had
    to be assumed (a log written before the header recorded them)."""
    if "excluded_terminals" in header:
        return list(header["excluded_terminals"]), None
    import main
    # Such a log predates the seven profile inputs being left out (2026-12-11,
    # main.PROFILE_INPUTS), so they count as drawable.
    idx = main.excluded_terminal_indices(estimated_transfer=bool(header.get("estimated_transfer")),
                                         profile_inputs=True)
    return ([names[i] for i in idx],
            "This log does not record the inputs the run left out, so they are unknown. "
            "Assumed: hop count and transfer time left out, no constant pruning, and the seven "
            "profile inputs drawable (they were left out only after logs recorded the list).")


def terminals_of(tree: dict) -> set:
    if "term" in tree:
        return {tree["term"]}
    out = set()
    for child in tree.get("args", []):
        out |= terminals_of(child)
    return out


def summarize(per_world: Sequence[dict]) -> dict:
    """Mean and sd of C over every world, of R and E over the worlds where the
    formula scheduled at least one job (elsewhere the decoder reports 0, which
    would pull the mean down).  ``none_scheduled`` counts the worlds left out."""
    some = [w for w in per_world if w["C"] is not None and w["C"] > 0]
    out = {"C": mean_sd([w["C"] for w in per_world])}
    for m in "RE":
        out[m] = mean_sd([w[m] for w in some])
    out["none_scheduled"] = len(per_world) - len(some)
    return out


def mean_sd(values: Sequence[float]) -> dict:
    vals = [v for v in values if v is not None and v == v]          # drop NaN
    if not vals:
        return {"mean": None, "sd": None, "n": 0}
    return {"mean": statistics.fmean(vals),
            "sd": statistics.stdev(vals) if len(vals) > 1 else None, "n": len(vals)}


# The code that decides the numbers: hashed, so uncommitted or untracked
# changes to it are visible in the result.
SOURCES = ("formula_test.py", "formula_io.py", "main.py", "bindings.cpp",
           "data_processing/data_factory.py", "data_processing/real_units.py",
           "data_processing/csv_preprocessing.py")


def _sha256(paths: Sequence[Path]) -> str:
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode())             # name and content, not where it lies
        digest.update(path.read_bytes() if path.is_file() else b"<missing>")
    return digest.hexdigest()[:16]


def provenance(scheduler_module, paths: Sequence[str]) -> dict:
    """The module build, the code and the data the numbers come from.

    ``commit`` is HEAD plus "+changes" if any file differs from it (untracked
    ones included); ``source_sha256`` hashes the sources in SOURCES and
    include/scheduler, so it changes with them whether committed or not;
    ``data_sha256`` hashes the world files' names and contents."""
    commit = None
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                                capture_output=True, text=True, timeout=10).stdout.strip() or None
        if commit:
            dirty = subprocess.run(["git", "status", "--porcelain", "--", *SOURCES,
                                    "include/scheduler"],
                                   cwd=ROOT, capture_output=True, text=True, timeout=10).stdout
            commit += "+changes" if dirty.strip() else ""
    except (OSError, subprocess.SubprocessError):
        pass
    sources = [ROOT / s for s in SOURCES] + sorted((ROOT / "include" / "scheduler").glob("*.h"))
    return {"build_type": getattr(scheduler_module, "build_type", None),
            "optimized": getattr(scheduler_module, "optimized", None), "commit": commit,
            "source_sha256": _sha256(sources),
            "data_sha256": _sha256([Path(p) for p in paths])}


def same_value(got: float, want: Optional[float]) -> Optional[bool]:
    """None if the logged value is missing (it was not finite)."""
    if want is None:
        return None
    return abs(got - want) <= CHECK_TOLERANCE * max(1.0, abs(want))


def self_check(log: dict, build, evaluate, holder, to_node) -> dict:
    """Every logged best formula, on its rebuilt world (and on the next world
    at a world change), must give the C, R, E the log recorded.  The log
    measures on slot 0 of the pool (main.py: evaluation_snapshot = world_pool[0])."""
    slot0 = {int(w["world"]): (int(w["file_index"]), int(w["seed"]))
             for w in log["worlds"] if int(w.get("slot", 0)) == 0}
    check = {"checked": 0, "same": 0, "not_comparable": 0, "skipped": 0,
             "tolerance": CHECK_TOLERANCE, "first_difference": None, "valid": True}
    for record in log["best"]:
        measured = [(int(record["world"]), record, "world")]
        if record.get("next") is not None:
            measured.append((int(record["world"]) + 1, record["next"], "next world"))
        for world, values, what in measured:
            if world not in slot0:
                check["skipped"] += 1
                continue
            holder.tree = to_node(record["tree"])
            got = evaluate(holder, build(*slot0[world]))
            verdicts = [same_value(g, values.get(m)) for g, m in zip(got, "CRE")]
            if any(v is None for v in verdicts):
                check["not_comparable"] += 1
                continue
            check["checked"] += 1
            if all(verdicts):
                check["same"] += 1
            elif check["first_difference"] is None:
                check["valid"] = False
                check["first_difference"] = {
                    "generation": record["generation"], "world": world, "measured_on": what,
                    "file_index": slot0[world][0],
                    "logged": [values.get(m) for m in "CRE"], "recomputed": list(got)}
    return check


def run(args) -> dict:
    import scheduler
    import main

    log = formula_io.read_log(Path(args.log))
    header = log["run"]
    if header is None:
        raise SystemExit(f"{args.log}: no header line; is it a formula log of main.py?")
    warnings: List[str] = []
    if log["complete"] is False:
        warnings.append("The log has no end line: its run is still going or stopped early, so "
                        "its last formulas may be missing.")
    elif log["complete"] is None:
        warnings.append("The log was written before logs had an end line (version 1): whether "
                        "its run finished is unknown.")
    if header.get("seed") is not None and int(header["seed"]) < 0:
        warnings.append("The run was not seeded (seed -1): its evolution cannot be repeated; "
                        "the worlds can, from the logged world seeds.")
    names = [t.name for t in scheduler.buildTerminalRegistry()]
    if header.get("terminals") and header["terminals"] != names:
        warnings.append("The terminal list of this module differs from the run's; terminals "
                        "are matched by name.")
    excluded, excluded_note = excluded_inputs(header, names)
    if excluded_note:
        warnings.append(excluded_note)

    # Another data source: the worlds scored come from there, the self-check
    # still uses the run's own worlds (source_paths).
    target_dir = getattr(args, "target_worlds_dir", None) or None
    own_dir = (str(Path(main.DEMO_DIR) / "worlds") if header.get("demo")
               else header.get("worlds_dir", ""))
    if target_dir is not None and own_dir and same_dir(target_dir, own_dir):
        raise SystemExit(f"--target-worlds-dir {target_dir} is the run's own data: leave it out "
                         "to test on the run's data.")
    cross = target_dir is not None
    if cross and not args.baselines:
        args.baselines = True
        print("Another data source: the hand-written rules are scored too, as the reference on "
              "the same worlds.")

    formulas = pick_formulas(log, args.which)
    for k, text in enumerate(args.formula or []):
        try:
            tree = formula_io.parse(text, names)
        except formula_io.FormulaError as error:
            raise SystemExit(f"--formula {text!r}: {error}")
        formulas.append({"id": f"T{k + 1}", "origin": "typed", "label": "typed by hand",
                         "text": formula_io.to_text(tree), "tree": tree,
                         "size": formula_io.size(tree)})
    online = bool(header.get("online_decoder"))
    if args.baselines:
        _world_split()                           # puts thesis/experiments on sys.path
        import run_experiments as rx
        trees = {name: formula_io.from_node(node, names)
                 for name, node in (rx.ONLINE_BASELINES if online else rx.BASELINES).items()}
        if not online:          # job-only rules reduce to one rule online (run_experiments.py)
            trees.update(FAIR_BASELINES)
        for name, tree in trees.items():
            formulas.append({"id": "B" + str(sum(f["origin"] == "baseline" for f in formulas) + 1),
                             "origin": "baseline", "label": name,
                             "text": formula_io.to_text(tree), "tree": tree,
                             "size": formula_io.size(tree)})
    if not formulas:
        raise SystemExit("No formula to score: the log has no best formula yet, and no "
                         "--formula or --baselines was given.")
    for f in formulas:
        f["excluded_inputs"] = sorted(terminals_of(f["tree"]) & set(excluded))

    source_paths = world_files(header)
    unchecked = None                 # why the self-check cannot run, if it cannot
    generator = None                 # the target's generator, if it is the run's own
    if cross:
        from data_processing.csv_preprocessing import load_world_paths
        paths = [str(p) for p in load_world_paths(target_dir)]
        if not paths:
            raise SystemExit(f"No worlds found in {target_dir}.")
        if not source_paths:
            unchecked = (f"the run's own worlds ({header.get('worlds_dir')}) are not on this "
                         "machine (nor was the target checked for files identical to them)")
            if header.get("real_units"):
                # whether they had a visibility.csv (sunset) like the target cannot be known
                raise SystemExit(f"The run is in real units and its own worlds "
                                 f"({header.get('worlds_dir')}) are not on this machine, so "
                                 "whether they had a visibility.csv like the other source cannot be "
                                 "checked: not tested.")
        else:
            check_paths(log, header, source_paths)     # present but not the run's: stop
        shared = shared_worlds(source_paths, paths)
        if shared:
            raise SystemExit(f"{target_dir} holds {len(shared)} world file(s) identical to the "
                             f"run's own data (e.g. {shared[0]}): not another data source.")
        generator = same_generator(header, target_dir)
        if header.get("real_units"):
            warnings.append("Real units: the battery comes from the battery timeline and the CPU "
                            "demand from logged CPU energy (literature_notes.md section 22, "
                            "audited on data/realistic only); the satellite set and the access "
                            "points still come from the logged run.")
        else:
            warnings.append("Two inputs every rule may read are built from logged outcomes: "
                            "job.executionTime (a small mark) and sat.remainingEnergy (a marker of the "
                            "satellites the logged run only failed at, and also the decoder's energy "
                            "budget for every rule). Comparisons with rules that read them (shortest "
                            "execution first, most energy left), and every comparison through the "
                            "energy budget and the logged transfer time in the duration, are "
                            "conditional on these marks. Audited on data/realistic and on "
                            "data/simulated as generated on 2026-12-12 (literature_notes.md sections "
                            "20 and 25); other folders, the original log included, are not.")
        if generator:
            warnings.append(f"{target_dir} comes from the same generator as the run's data "
                            f"({generator}): another data set of the same source, not another "
                            "source.")
    else:
        paths = source_paths
        if not paths:
            raise SystemExit(f"No worlds found for {header.get('worlds_dir')}.")
        check_paths(log, header, paths)
    try:
        runs = _world_split().world_runs(paths)
    except (ValueError, KeyError) as error:
        warnings.append(f"Simulation runs unknown ({error}); every world counted as one run.")
        runs = None
    try:
        plan = (target_plan(args.worlds, args.count, len(paths), runs) if cross
                else world_plan(log, args.worlds, args.count, len(paths), runs))
    except ValueError as error:
        raise SystemExit(f"--worlds: {error}")
    if plan["note"]:
        print(plan["note"])

    def real_context(world_paths: Sequence[str], worlds_dir: str, demo: bool, what: str):
        """real_units_context() of --real-units for these worlds, None without it.
        CPU power and batteries come from the files of ``world_paths``: on
        another data source, from that source (they describe its system)."""
        if not header.get("real_units"):
            return None
        # pair_delay: as the run had it (a run from before the per-pair delay has
        # no such key and used the constant).
        from data_processing.real_units import RealUnitsError
        try:
            real = main.real_units_context(world_paths, worlds_dir, demo,
                                           pair_delay=bool(header.get("pair_delay")),
                                           dome_satellites=bool(header.get("dome_satellites")))
        except (RealUnitsError, FileNotFoundError, SystemExit) as error:
            raise SystemExit(f"{what} cannot be rebuilt with the run's settings (real units): "
                             f"{error}")
        if header.get("pair_delay") and real["geometry"] is None:
            raise SystemExit(f"{what}: the run used a propagation delay per pair, but "
                             "positions.csv and entry_points.csv are not next to the worlds "
                             "directory.")
        return real

    if cross:
        what = f"The worlds of {target_dir} (another data source)"
        if header.get("real_units") and header.get("demo"):
            raise SystemExit(f"{what}: a run on demo data in real units has no visibility file, "
                             "another source would add one: not the same problem.")
        real = real_context(paths, target_dir, False, what)
        # The loader runs without visibility.csv (no sunset): on the run's own
        # data that is the run's problem, on another source it would be another.
        if real is not None and real["visibility"] is None:
            raise SystemExit(f"{what} cannot be rebuilt with the run's settings (real units): "
                             "there is no visibility.csv next to it, so the satellites' sunset "
                             "would be missing.")
        source_real = None
        if unchecked is None:
            # refused, not merely unchecked: without the own worlds' context
            # nothing says the target is the same problem
            source_real = real_context(source_paths, header.get("worlds_dir", ""),
                                       bool(header.get("demo")), "The run's own worlds")
            if source_real is not None and source_real["visibility"] is None:
                raise SystemExit("The run's own worlds have no visibility.csv but "
                                 f"{target_dir} has one: in real units that is not the same "
                                 "problem.")
    else:
        real = source_real = real_context(paths, header.get("worlds_dir", ""),
                                          bool(header.get("demo")), "The worlds of this run")
    evaluator = main.make_fitness_evaluator(
        track_busy_until=bool(header.get("track_busy_until")),
        earliest_free_tie_break=bool(header.get("earliest_free_tie_break")),
        estimated_transfer=bool(header.get("estimated_transfer")),
        online_decoder=online)

    def builder(world_paths: Sequence[str], real_ctx):
        built: Dict[Tuple[int, int], object] = {}

        def build(index: int, seed: int):
            if (index, seed) not in built:
                sats, jobs, minute, rate = main.load_world(
                    world_paths[index], header.get("csv_row_limit", 100), seed, real_ctx)
                built[(index, seed)] = scheduler.SimulationSnapshot(minute, sats, jobs, rate)
            return built[(index, seed)]
        return build

    build = builder(paths, real)
    source_build = build if not cross else (builder(source_paths, source_real)
                                            if unchecked is None else None)

    snapshots = [build(i, s) for i, s in zip(plan["indices"], plan["seeds"])]
    lanes = [[s.name or f"satellite {s.id}" for s in snap.satellites] for snap in snapshots]

    # One population slot holds each formula in turn (Individual has no
    # constructor in Python); the decoder reads only its tree.
    gp = scheduler.SchedulerGP([], [], seed=1)
    gp.initialize(populationSize=2, maxDepth=2)
    holder = gp.getPopulation()[0]

    results, schedules = [], []
    for f in formulas:
        holder.tree = formula_io.to_node(f["tree"], scheduler, names)
        per_world = []
        for k, snap in enumerate(snapshots):
            c, r, e = evaluator.evaluate_single(holder, snap)
            per_world.append({"world_index": plan["indices"][k], "relation": plan["relation"][k],
                              "C": c, "R": r, "E": e})
            if k < args.schedules:
                bars = []
                for job_index, sat_index, start, end in evaluator.schedule(holder, snap):
                    job = snap.jobs[job_index]
                    execution = float(job.executionTime)
                    bars.append({"id": int(job.id), "lane": int(sat_index),
                                 "arrival": float(job.arrivalTime), "start": float(start),
                                 "end": float(end), "exec": execution,
                                 "transfer": max(0.0, float(end) - float(start) - execution)})
                schedules.append({"formula": f["id"], "world_index": plan["indices"][k],
                                  "jobs": len(snap.jobs), "lanes": lanes[k], "bars": bars})
        results.append(dict(f, per_world=per_world,
                            summary=summarize(per_world)))

    if source_build is not None:
        check = self_check(log, source_build, evaluator.evaluate_single, holder,
                           lambda tree: formula_io.to_node(tree, scheduler, names))
        check["ran"] = True
    else:
        check = {"ran": False, "reason": unchecked, "checked": 0, "same": 0,
                 "not_comparable": 0, "skipped": 0, "tolerance": CHECK_TOLERANCE,
                 "first_difference": None, "valid": None}
        warnings.append(f"Self-check not run: {unchecked}. Nothing confirms that this decoder "
                        "is the run's; the scores on the other data source are computed all the "
                        "same.")

    units = ("ms", "J") if header.get("real_units") else ("min", "Wmin")
    prov = provenance(scheduler, paths)
    if cross:
        prov["training_data_sha256"] = (_sha256([Path(p) for p in source_paths])
                                        if unchecked is None else None)
    settings = {k: header.get(k) for k in (
        "worlds_dir", "demo", "csv_row_limit", "worlds_per_eval", "real_units",
        "dome_satellites",
        "online_decoder", "pair_delay", "estimated_transfer", "track_busy_until",
        "earliest_free_tie_break")}
    settings["target_worlds_dir"] = target_dir
    return {"version": OUTPUT_VERSION, "log": str(args.log), "run": args.run or "",
            "log_complete": log["complete"], "warnings": warnings,
            "provenance": prov, "settings": settings, "cross_source": cross,
            "same_generator": generator,
            "excluded_terminals": excluded,
            "units": {"R": units[0], "E": units[1]},
            "worlds": dict(plan, files=[paths[i] for i in plan["indices"]]),
            "formulas": results, "comparisons": compare_with_baselines(results),
            "schedules": schedules, "check": check}


def print_table(out: dict) -> None:
    w = out["worlds"]
    relations = sorted(set(w["relation"]))
    print(f"\n{len(out['formulas'])} formula(s) on {len(w['indices'])} {w['mode']} world(s) "
          f"({', '.join(relations)}): "
          f"{', '.join(str(i) for i in w['indices'][:12])}{' …' if len(w['indices']) > 12 else ''}")
    print(f"{'id':>4s}  {'C':>13s}  {'R ' + out['units']['R']:>15s}  "
          f"{'E ' + out['units']['E']:>17s}  formula")
    for f in out["formulas"]:
        s = f["summary"]

        def cell(m, d):
            if not s[m]["n"]:
                return "–"
            sd = s[m]["sd"]
            return f"{s[m]['mean']:.{d}f}" + (f" ± {sd:.{d}f}" if sd is not None else "")
        text = f["text"] if len(f["text"]) <= 70 else f["text"][:67] + "..."
        flag = "  [uses " + ", ".join(f["excluded_inputs"]) + "]" if f["excluded_inputs"] else ""
        print(f"{f['id']:>4s}  {cell('C', 3):>13s}  {cell('R', 2):>15s}  {cell('E', 1):>17s}  "
              f"{text}{flag}")
    if out.get("cross_source"):
        print(f"\nAnother data source: trained on {out['settings']['worlds_dir']}, scored on "
              f"{out['settings']['target_worlds_dir']}. Report apart from results on either "
              "source; never pool them.")
    rows = [r for r in out.get("comparisons", []) if r["C"]["n"]]
    if rows:
        print("\nC of each formula minus C of a hand-written rule, world by world "
              "(better / worse / tied worlds):")
        uses = {f["id"]: f["excluded_inputs"] for f in out["formulas"]}
        for r in rows:
            c = r["C"]
            flag = ("  [uses " + ", ".join(uses[r["baseline"]]) + "]") if uses.get(r["baseline"]) else ""
            print(f"  {r['formula']:>4s} - {r['baseline']:<4s} mean {c['mean']:+.3f}  median "
                  f"{c['median']:+.3f}  {c['better']}/{c['worse']}/{c['ties']} of {c['n']}  "
                  f"({r['baseline_label']}){flag}")
    c = out["check"]
    if c.get("ran") is False:
        print(f"\nSelf-check not run: {c['reason']}.")
    elif c["checked"]:
        print(f"\nSelf-check{'' if c['valid'] else ' FAILED'}: {c['same']} of {c['checked']} "
              f"logged measurement(s) recomputed within {c['tolerance']:g} (relative, absolute "
              "below 1) on their rebuilt slot-0 world"
              + (f"; {c['not_comparable']} not comparable (a logged value was not finite)"
                 if c["not_comparable"] else "")
              + (f"; {c['skipped']} skipped (world not in the log)" if c["skipped"] else "")
              + "." + ("" if c["first_difference"] is None else
                       f" First difference: {c['first_difference']}."))
    else:
        print("\nSelf-check could not compare anything: "
              + (f"{c['not_comparable']} measurement(s) had a value that was not finite, "
                 f"{c['skipped']} a world not in the log." if c["not_comparable"] or c["skipped"]
                 else "the log has no best formula yet."))
    for warning in out["warnings"]:
        print("Note: " + warning)
    if any(f["excluded_inputs"] for f in out["formulas"]):
        print("[uses ...]: an input the run's GP could not draw (leakage, option off, or pruned); "
              "not a fair comparison.")
    print("Mean ± sd over the worlds; R and E over the worlds where the formula scheduled a "
          "job, and over the jobs it scheduled: read them with C. Descriptive: one training "
          "run, no test. Pick the formula to report from training, not from this table.")


def main_cli(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--log", required=True, help="formula log of a run (<prefix>_formulas.jsonl)")
    ap.add_argument("--which", default="champions", choices=["champions", "all", "last", "none"],
                    help="which of the run's formulas (default: champions)")
    ap.add_argument("--formula", action="append", help="a formula to score, as text (repeatable)")
    ap.add_argument("--baselines", action="store_true", help="also score the hand-written rules")
    ap.add_argument("--worlds", default="unseen", help="unseen, visited, or indices like 20-39")
    ap.add_argument("--count", type=int, default=20, help="how many unseen worlds (default 20)")
    ap.add_argument("--schedules", type=int, default=SCHEDULE_WORLDS,
                    help=f"worlds whose schedules are written (default {SCHEDULE_WORLDS})")
    ap.add_argument("--target-worlds-dir", default=None,
                    help="score on the worlds of another data source (e.g. data/simulated/worlds) "
                         "with the run's settings; adds the hand-written rules as the reference")
    ap.add_argument("--run", default="", help="the metrics CSV of the run, recorded in the output")
    ap.add_argument("--out", help="JSON file to write")
    args = ap.parse_args(argv)
    out = run(args)
    print_table(out)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(_finite(out), allow_nan=False), encoding="utf-8")
        print(f"Results: {args.out}")
    if out["check"]["valid"] is False:
        print("The self-check failed: these worlds or this decoder are not the run's. The "
              "results are marked invalid.", file=sys.stderr)
        return 1
    return 0


def _finite(value):
    """NaN and infinity become null: JSON has neither."""
    if isinstance(value, float):
        return value if value == value and abs(value) != float("inf") else None
    if isinstance(value, dict):
        return {k: _finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(v) for v in value]
    return value


if __name__ == "__main__":
    os.chdir(ROOT)
    sys.exit(main_cli())
