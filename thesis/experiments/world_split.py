"""Which worlds the GP trains on and which it is tested on.

The thesis experiments (run_experiments.py, run_ablation.py) train a rule on a
list of training worlds and score it on held-out test worlds.  This module
only chooses the two index lists; it needs neither the ``scheduler`` module nor
the world files, so it is tested on its own (tests/test_world_split.py).

Splits
------
``first20``        worlds 0..19 train, the rest test.  The split of every result
                   before 2026-12-11, and the only one possible on a single
                   simulation run (``data/worlds``, the original log).
``runfolds``       folds over simulation runs.  Run f = runs[seed mod R] is the
                   test set; the 20 training worlds are spread evenly over the
                   other R - 1 runs and, inside each run, evenly over its
                   windows.  Over the seeds every run is trained on and every
                   run is tested on, and a rule is never tested on a run it saw.
``onerun``         comparison arm: the same test run f, but the first 20 worlds
                   of ONE other run (the run after f) train, as ``first20``
                   does on run 0.
``onerun_spaced``  comparison arm: the same test run f, 20 evenly spaced worlds
                   of that one other run.
``onerun_rotated`` comparison arm of the confirmatory rerun
                   (results_runfolds_confirm/README.md): 20 evenly spaced worlds
                   of ONE other run, which rotates with the seed over all R - 1
                   candidates: run (f + o) mod R with
                   o = 1 + ((f + floor(s / R)) mod (R - 1)).
``auto``           ``runfolds`` when the worlds come from two or more runs,
                   otherwise ``first20``.  The default.

Formally, with W_r the worlds of run r (in time order), R runs, n = 20:

    f(s)    = s mod R                                (fold of seed s)
    q_r     = floor(n / (R-1)) + [r is among the first n mod (R-1) runs != f]
    pick(W, k) = { W[floor((i + 1/2) |W| / k)] : i = 0..k-1 }   (evenly spaced)
    train(s) = interleave_{r != f} pick(W_r, q_r)
    test(s)  = W_f

Why: with ``first20`` the GP trains on one run only, and some test worlds come
from that run; with folds every run is trained on and a rule is always tested
on a run it has not seen.  Worlds of one run share most of their satellites
(consecutive worlds 71%, different runs 0%; measured after the experiment).
Heuristic choice, our own reasoning (literature_notes.md section 16): the
references named there are verified to exist but not read.  Comparisons between
configurations should take the test run as a block, because the seeds of one
fold share their test set and, within a configuration, their training set.

The list is interleaved by run (one world of each run, then the next of each,
...) because the training loops visit train[(g // switch) % len(train)]: with
300 generations and a switch every 10, the first 10 entries are visited twice,
and interleaving spreads that over all training runs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Sequence

N_TRAIN = 20
SPLITS = ("auto", "first20", "runfolds", "onerun", "onerun_spaced", "onerun_rotated")


def world_runs(paths: Sequence[str]) -> List[int]:
    """Simulation run of every world, in the order of ``paths``.

    Read from ``report.json`` next to the worlds directory, which the realistic
    trace generator writes (runs, window_s, scenario.duration_s), and from the
    window index in the worlds' ``manifest.json``.  Without a report (the
    original log) every world belongs to run 0.
    """
    if not paths:
        return []
    worlds_dir = Path(paths[0]).parent
    report_path = worlds_dir.parent / "report.json"
    if not report_path.is_file():
        return [0] * len(paths)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    runs = int(report.get("runs", 1))
    window = float(report["window_s"])
    duration = float(report["scenario"]["duration_s"])
    per_run = int(round(duration / window))
    if per_run <= 0 or abs(per_run * window - duration) > 1e-6:
        raise ValueError(f"{report_path}: a run of {duration} s is not a whole number of "
                         f"{window} s windows")

    index_of = {}
    manifest_path = worlds_dir / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        index_of = {w["file"]: int(w["window_index"]) for w in manifest.get("worlds", [])}
    result = []
    for position, path in enumerate(paths):
        window_index = index_of.get(Path(path).name, position)
        run = window_index // per_run
        if run >= runs:
            raise ValueError(f"{path}: window {window_index} lies after the last of "
                             f"{runs} runs of {per_run} windows ({report_path})")
        result.append(run)
    return result


def evenly_spaced(members: Sequence[int], k: int) -> List[int]:
    """k members spread evenly over the list: members[floor((i + 1/2) m / k)]."""
    m = len(members)
    k = min(k, m)
    return [members[int((i + 0.5) * m / k)] for i in range(k)]


def split_indices(runs: Sequence[int], split: str = "auto", seed: Optional[int] = None,
                  n_train: int = N_TRAIN) -> Dict:
    """Training and test indices for one seed.

    ``runs[i]`` is the simulation run of world i (see :func:`world_runs`).
    Returns a dict with ``train`` and ``test`` (index lists), ``split`` (the
    split used, ``auto`` resolved), ``fold`` (the test run, or None) and
    ``train_runs`` (the runs the training worlds come from).
    """
    if split not in SPLITS:
        raise ValueError(f"split must be one of {', '.join(SPLITS)}, got {split!r}")
    order = sorted(set(runs))
    if split == "auto":
        split = "runfolds" if len(order) >= 2 else "first20"

    if split == "first20":
        if len(runs) <= n_train:
            raise ValueError(f"{len(runs)} world(s), but more than {n_train} are needed "
                             f"(the first {n_train} train, the rest test)")
        train = list(range(n_train))
        return dict(split=split, fold=None, train=train, test=list(range(n_train, len(runs))),
                    train_runs=sorted({runs[i] for i in train}))

    if len(order) < 2:
        raise ValueError(f"split {split!r} needs worlds from two or more simulation runs; "
                         "these come from one (use first20)")
    if seed is None or seed < 0:
        raise ValueError(f"split {split!r} chooses the test run from the seed: give a seed >= 0")
    members = {r: [i for i, x in enumerate(runs) if x == r] for r in order}
    position = seed % len(order)
    fold = order[position]
    test = members[fold]

    if split == "runfolds":
        others = [r for r in order if r != fold]
        base, extra = divmod(n_train, len(others))
        picks = [evenly_spaced(members[r], base + (1 if j < extra else 0))
                 for j, r in enumerate(others)]
        train = [p[i] for i in range(max(map(len, picks))) for p in picks if i < len(p)]
    elif split == "onerun_rotated":
        # Which other run trains (not a distance in time): o in 1..R-1, so it
        # is never the test run.  Pre-registered in results_runfolds_confirm.
        offset = 1 + ((position + seed // len(order)) % (len(order) - 1))
        train = evenly_spaced(members[order[(position + offset) % len(order)]], n_train)
    else:
        other = order[(position + 1) % len(order)]
        train = (members[other][:n_train] if split == "onerun"
                 else evenly_spaced(members[other], n_train))
    return dict(split=split, fold=fold, train=train, test=test,
                train_runs=sorted({runs[i] for i in train}))
