"""Run the simulator in ``SIMULATOR/`` and turn its logs into worlds.

The folder's README names it SECMotionModel; its result file has the 27
columns of the original log and its config.json5 nearly matches the one in the
repository root, but whether this exact code produced data/example.csv is not
recorded.  Do not call its runs "the original simulator" without checking.

Command line (from the repository root)::

    python3 -m data_processing.simulator_runs                        # 5 runs, seeds 2026..2030
    python3 -m data_processing.simulator_runs --runs 10 --seed 7 --arrival-mean 0.1
    python3 -m data_processing.simulator_runs --set initial_energy=80000 --set C_sen.max=5e9
    ./run simulated --no-start-prompt                                # train on the result

What is written, under ``data/simulated/`` (never under ``data/worlds/`` or
``data/realistic/``, so the three data sources cannot be mixed up):

``trace.csv``     the task logs of all runs, one after the other, with the 27
                  columns of the simulator's result file.
``worlds/``       the log split into 10-second windows by the usual splitter
                  (``world_000.csv``, ..., ``manifest.json``).
``report.json``   the settings, the saved topology used, and the statistics of
                  every run.  ``thesis/experiments/world_split.world_runs``
                  reads ``runs``, ``window_s`` and ``scenario.duration_s`` from
                  it, so the tools that keep runs apart (``formula_test.py``'s
                  unseen worlds, the folds over runs) work on this data too.
``runs/run_K/``   what run K used and produced: ``config.json`` (the full
                  simulator configuration), ``results.csv`` (the simulator's
                  own result file, unchanged) and ``simulator.log``.

How a run is made
-----------------
The simulator reads its configuration and seeds its random generators when
its module ``globals`` is imported, so every run is a separate process:
``python main.py`` in ``SIMULATOR/`` with ``SIM_CONFIG`` pointing at a
temporary configuration (``SIMULATOR/config.json5`` is never modified).  The
configuration is ``SIMULATOR/config.json5`` (or ``--config FILE``) with these
changes: ``seed`` = seed + K for run K, ``simulation_duration``, the mode
(``--mode``), and every ``--set KEY=VALUE``.  The simulator writes its result
into ``SIMULATOR/result/...`` (gitignored); its path is read from the line
"Simulation results saved to:" of its output and the file is copied.

Run K's times are shifted by K * duration and its Task IDs are renumbered so
that they stay unique, exactly as the realistic trace generator does.  Batch
requests are background traffic; their rows (if the simulator writes any) are
left out unless ``--log-batch`` is given.

What "arbitrary data" can and cannot change
-------------------------------------------
Every setting of the simulator's configuration can be changed (seed, arrival
rate, energy budget, CPU frequency range, bandwidth, image sizes through
``--set``, the scheduling mode through ``--mode``).  The orbits cannot: the
simulator replays a saved topology (``SIMULATOR/data/configurations_AP_*.json``,
165 snapshots 2 s apart starting 2026-11-02 17:20:13 UTC over Rome), so a run
lasts at most 328 s and **all runs see the same satellites in the same
places**.  Runs differ only in what is drawn from the seed (requests, CPU
frequencies, bandwidths, batch load).  Worlds of different runs are therefore
less independent than those of ``data/realistic`` (whose runs are 10 minutes
apart in orbit).  A new topology needs the simulator's ``Build_Configurations``
mode and a fresh download of orbital elements; that is not automated here.

The simulator writes no ``visibility.csv``, ``positions.csv`` or
``entry_points.csv``, so ``--real-units`` (and the online decoder's deadlines
from those files) do not work on this data.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from data_processing.csv_preprocessing import split_into_worlds  # noqa: E402

SIMULATOR_DIR = REPO_ROOT / "SIMULATOR"
SIMULATED_DIR = "data/simulated"
DEFAULT_SEED = 2026
DEFAULT_RUNS = 5
WINDOW_S = 10.0

# Packages the simulator imports on the path of its main.py (numpy as well,
# which the project needs anyway).
REQUIRED_PACKAGES = ("simpy", "json5", "skyfield", "pulp", "requests", "numpy")

# The 27 columns of the simulator's result file (SIMULATOR/main.py, step 7);
# the same as data_processing.realistic_trace.simulator.COLUMNS.
COLUMNS = [
    "Task ID", "Task Type", "Status", "Arrival Time (System)",
    "Arrival Time (Queue)", "Start Time", "End Time", "Execution time",
    "Service Time", "Time in system", "Time in queue", "Server Name", "Num Hops",
    "Num Hops Routing", "Queue length", "transfer_time", "Image_Size_MB", "Exec_after_set",
    "Energy_CPU [J]", "Energy_NET [J]", "Energy_TOTAL [J]", "Remaining_energy [J]",
    "Remaining_energy [%]", "Rejection Reason",
    "Routing Init Time", "Routing End Time", "Routing Duration",
]
TIME_COLUMNS = ("Arrival Time (System)", "Arrival Time (Queue)", "Start Time", "End Time",
                "Routing Init Time", "Routing End Time")
BATCH = "Batch"

# The four simulation modes SIMULATOR/main.py accepts, as the configuration
# keys it checks: (request_distribution, AP_selection, SearchNode).
MODES: Dict[str, Tuple[str, str, str]] = {
    "OrbitAware": ("OrbitAware", "optimal", "ERT"),
    "DTS-base": ("DTS-base", "base", "ERT"),
    "DTS-APopt": ("DTS-base", "optimal", "ERT"),
    "ILP": ("DTS-base", "optimal", "ILP"),
}

_RESULTS_LINE = re.compile(r"Simulation results saved to:\s*(.+?)\s*$", re.MULTILINE)


class SimulatorError(RuntimeError):
    """The simulator could not be run, or its output is not what is expected."""


def _resolve(path_like) -> Path:
    path = Path(path_like)
    return path if path.is_absolute() else REPO_ROOT / path


def missing_packages(packages: Sequence[str] = REQUIRED_PACKAGES) -> List[str]:
    """The packages the simulator needs that this interpreter cannot import."""
    return [name for name in packages if importlib.util.find_spec(name) is None]


def mode_of(config: dict) -> Optional[str]:
    """Name of the mode a simulator configuration selects, None if it is not one
    of the four that SIMULATOR/main.py accepts."""
    key = (str(config.get("request_distribution", {}).get("distribution")),
           str(config.get("AP_selection")), str(config.get("SearchNode")))
    for name, keys in MODES.items():
        if keys == key:
            return name
    return None


def topology_window(simulator_dir=SIMULATOR_DIR, ap_selection: str = "optimal") -> dict:
    """Start, step and length of the saved topology a run replays.

    Read from the head of ``data/configurations_AP_<ap_selection>.json``
    (the file is 80 MB; its first fields are enough)."""
    path = Path(simulator_dir) / "data" / f"configurations_AP_{ap_selection}.json"
    if not path.is_file():
        raise SimulatorError(
            f"No saved topology at {path}.\n"
            "  The simulator's data files are not in git (they are 80 MB each): copy\n"
            "  SIMULATOR/data/configurations_AP_base.json and configurations_AP_optimal.json\n"
            "  from the simulator's distribution.")
    with path.open("r", encoding="utf-8") as handle:
        head = handle.read(4096)
    fields = {}
    for key, pattern in (("t0", r'"t0"\s*:\s*"([^"]+)"'), ("interval_s", r'"interval"\s*:\s*([0-9.]+)'),
                         ("total_s", r'"total_seconds"\s*:\s*([0-9.]+)')):
        match = re.search(pattern, head)
        if not match:
            raise SimulatorError(f"{path}: no '{key}' field at the start of the file")
        fields[key] = match.group(1) if key == "t0" else float(match.group(1))
    fields["file"] = str(path)
    # The simulator moves to the next snapshot every interval_s seconds from
    # t = 0, so a run may last until the last snapshot is in use.
    fields["max_duration_s"] = fields["total_s"] - fields["interval_s"]
    return fields


def parse_assignment(text: str) -> Tuple[str, object]:
    """``"C_sen.max=5e9"`` -> ``("C_sen.max", 5e9)``.  The value is read as
    JSON (numbers, true/false, null, quoted strings, lists, objects); anything
    else is taken as a plain string."""
    key, sep, raw = text.partition("=")
    key = key.strip()
    if not sep or not key:
        raise ValueError(f"expected KEY=VALUE, got {text!r}")
    raw = raw.strip()
    try:
        value = json.loads(raw)
    except ValueError:
        value = raw
    return key, value


def _set_path(config: dict, dotted: str, value) -> bool:
    """Set ``config[a][b] = value`` for ``dotted == "a.b"``; True if the key
    already existed."""
    parts = dotted.split(".")
    node = config
    for part in parts[:-1]:
        if not isinstance(node.get(part), dict):
            if part in node:
                raise ValueError(f"{dotted}: {part!r} is not a group of settings")
            node[part] = {}
        node = node[part]
    existed = parts[-1] in node
    node[parts[-1]] = value
    return existed


def build_config(base: dict, *, seed: int, duration_s: Optional[float] = None,
                 mode: Optional[str] = None,
                 overrides: Iterable[Tuple[str, object]] = ()) -> Tuple[dict, List[str]]:
    """The simulator configuration of one run, and the overridden keys that
    were not in ``base`` (the simulator may read them with a default, or not
    at all: they are reported, not refused).

    Order: ``base``, then ``mode``, then ``overrides``, then ``seed`` and
    ``duration_s``.  The run always replays the saved topology."""
    config = deepcopy(base)
    if mode is not None:
        if mode not in MODES:
            raise ValueError(f"mode must be one of {sorted(MODES)}, got {mode!r}")
        distribution, ap_selection, search = MODES[mode]
        config.setdefault("request_distribution", {})["distribution"] = distribution
        config["AP_selection"] = ap_selection
        config["SearchNode"] = search
    new_keys = []
    for key, value in overrides:
        if key in ("seed", "simulation_duration"):
            raise ValueError(f"set {key} with its own option, not with --set")
        if not _set_path(config, key, value):
            new_keys.append(key)
    config["seed"] = int(seed)
    if duration_s is not None:
        config["simulation_duration"] = duration_s
    if float(config.get("simulation_duration", 0)) <= 0:
        raise ValueError("simulation_duration must be > 0")
    if mode_of(config) is None:
        raise ValueError(
            "request_distribution / AP_selection / SearchNode select no mode the simulator "
            f"accepts; use --mode {{{','.join(MODES)}}}")
    config["Build_Configurations"] = False
    config["Load_Configuration"] = True
    return config, new_keys


def run_simulator(config: dict, work_dir, *, simulator_dir=SIMULATOR_DIR,
                  python: str = sys.executable, timeout: Optional[float] = None) -> Path:
    """Run the simulator once with ``config``; return the path of its result CSV.

    ``work_dir`` receives ``config.json`` and ``simulator.log``.  The result
    file itself is written by the simulator under ``<simulator_dir>/result/``."""
    simulator_dir = Path(simulator_dir).resolve()
    work = Path(work_dir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    config_path = work / "config.json"            # JSON is valid JSON5
    config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    env = dict(os.environ, SIM_CONFIG=str(config_path),
               SIM_IMG=str(simulator_dir / "img_resolution.json5"),
               PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    completed = subprocess.run([python, "main.py"], cwd=str(simulator_dir), env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               timeout=timeout)
    log = completed.stdout.decode("utf-8", errors="replace")
    (work / "simulator.log").write_text(log, encoding="utf-8")
    tail = "\n".join(log.splitlines()[-15:])
    if completed.returncode != 0:
        raise SimulatorError(f"the simulator exited with code {completed.returncode} "
                             f"(full output in {work / 'simulator.log'}):\n{tail}")
    found = _RESULTS_LINE.findall(log)
    if not found:
        raise SimulatorError(f"the simulator did not report a result file "
                             f"(output in {work / 'simulator.log'}):\n{tail}")
    result = Path(found[-1])
    if not result.is_absolute():
        result = simulator_dir / result
    if not result.is_file():
        raise SimulatorError(f"the simulator reported {result}, which does not exist")
    return result


def _shift(text: str, offset: float) -> str:
    if offset == 0:
        return text
    try:
        return repr(float(text) + offset)
    except ValueError:
        return text                               # "N/A" and the like stay as they are


def merge_runs(run_csvs: Sequence, output_csv, duration_s: float,
               log_batch: bool = False) -> List[dict]:
    """Write the result files of several runs as one log; return per-run stats.

    Run K's time columns are shifted by K * ``duration_s``; Task IDs are
    renumbered 1, 2, ... in order of first appearance so that they stay unique
    across runs (a task that has several rows keeps one ID).  Run 0's values are
    written unchanged."""
    next_id = 1
    stats = []
    out = Path(output_csv)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(COLUMNS)
        for k, path in enumerate(run_csvs):
            offset = k * float(duration_s)
            new_ids: Dict[str, int] = {}
            status = Counter()
            reasons = Counter()
            servers = set()
            dropped = 0
            with Path(path).open("r", newline="", encoding="utf-8") as source:
                reader = csv.DictReader(source)
                header = [name.strip() for name in (reader.fieldnames or [])]
                if header != COLUMNS:
                    raise SimulatorError(f"{path}: unexpected columns; expected the 27 columns "
                                         f"of the simulator's result file, got {header}")
                for raw in reader:
                    row = {name.strip(): value for name, value in raw.items()}
                    if row["Task Type"] == BATCH and not log_batch:
                        dropped += 1
                        continue
                    original = row["Task ID"]
                    if original not in new_ids:
                        new_ids[original] = next_id
                        next_id += 1
                    row["Task ID"] = str(new_ids[original])
                    for column in TIME_COLUMNS:
                        row[column] = _shift(row[column], offset)
                    writer.writerow([row[c] for c in COLUMNS])
                    status[row["Status"]] += 1
                    if row["Status"] == "Rejected":
                        reasons[row["Rejection Reason"]] += 1
                    if row["Status"] == "Completed":
                        servers.add(row["Server Name"])
            ended = status["Completed"] + status["Rejected"] + status["In Queue"]
            stats.append({
                "run": k,
                "rows": sum(status.values()),
                "tasks": len(new_ids),
                "completed": status["Completed"],
                "rejected": status["Rejected"],
                "in_queue_at_end": status["In Queue"],
                "batch_rows_left_out": dropped,
                "success_rate": status["Completed"] / ended if ended else 0.0,
                "rejection_reasons": dict(reasons),
                "executing_servers": len(servers),
            })
    return stats


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_base_config(path) -> dict:
    """The simulator's own JSON5 configuration.  Needs the json5 package,
    unless the file is plain JSON."""
    text = Path(path).read_text(encoding="utf-8")
    try:
        import json5
    except ImportError:
        try:
            return json.loads(text)
        except ValueError as exc:
            raise SimulatorError(f"{path} is JSON5: reading it needs the json5 package "
                                 "(pip install json5)") from exc
    return json5.loads(text)


def _clean_runs(runs_dir: Path) -> None:
    """Remove the run_K folders a previous generation left (nothing else)."""
    if runs_dir.is_dir():
        for child in runs_dir.iterdir():
            if child.is_dir() and re.fullmatch(r"run_\d+", child.name):
                shutil.rmtree(child)


def generate_trace(output_dir=SIMULATED_DIR, *, runs: int = DEFAULT_RUNS,
                   seed: int = DEFAULT_SEED, duration_s: Optional[float] = None,
                   mode: Optional[str] = None,
                   overrides: Iterable[Tuple[str, object]] = (),
                   log_batch: bool = False, base_config=None,
                   simulator_dir=SIMULATOR_DIR, window_s: float = WINDOW_S,
                   python: str = sys.executable, timeout: Optional[float] = None,
                   required_packages: Sequence[str] = REQUIRED_PACKAGES,
                   progress=print) -> dict:
    """Run the simulator ``runs`` times (seeds ``seed``, ``seed + 1``, ...),
    write the files listed in the module docstring, and return the report
    (also written to ``report.json``).

    The packages in ``required_packages`` are checked first when the simulator
    runs with this interpreter."""
    if runs < 1:
        raise ValueError("runs must be >= 1")
    simulator_dir = _resolve(simulator_dir)
    if not (simulator_dir / "main.py").is_file():
        raise SimulatorError(f"no simulator at {simulator_dir} (expected main.py there)")
    if python == sys.executable:
        missing = missing_packages(required_packages)
        if missing:
            raise SimulatorError(
                "the simulator needs these packages, missing here: " + ", ".join(missing)
                + f"\n  pip install {' '.join(missing)}")
    base_path = _resolve(base_config) if base_config else simulator_dir / "config.json5"
    base = load_base_config(base_path)
    overrides = list(overrides)

    configs = []
    new_keys: List[str] = []
    for k in range(runs):
        config, unknown = build_config(base, seed=seed + k, duration_s=duration_s, mode=mode,
                                       overrides=overrides)
        configs.append(config)
        new_keys = unknown
    duration = float(configs[0]["simulation_duration"])
    per_run = duration / window_s
    if abs(per_run - round(per_run)) > 1e-9:
        raise ValueError(f"a run of {duration} s is not a whole number of {window_s} s windows")
    topology = topology_window(simulator_dir, configs[0]["AP_selection"])
    if duration > topology["max_duration_s"] + 1e-9:
        raise ValueError(
            f"a run of {duration} s is longer than the saved topology allows "
            f"({topology['max_duration_s']:g} s: {topology['total_s']:g} s of snapshots "
            f"{topology['interval_s']:g} s apart)")
    for key in new_keys:
        progress(f"note: {key!r} is not in {base_path.name}; it is passed on, but the "
                 "simulator may not read it")

    out = _resolve(output_dir)
    runs_dir = out / "runs"
    out.mkdir(parents=True, exist_ok=True)
    _clean_runs(runs_dir)
    run_csvs = []
    for k, config in enumerate(configs):
        progress(f"run {k + 1}/{runs}: seed {config['seed']}, {duration:g} s, "
                 f"mode {mode_of(config)} ...")
        work = runs_dir / f"run_{k}"
        produced = run_simulator(config, work, simulator_dir=simulator_dir, python=python,
                                 timeout=timeout)
        shutil.copyfile(produced, work / "results.csv")
        run_csvs.append(work / "results.csv")

    trace_path = out / "trace.csv"
    per_run_stats = merge_runs(run_csvs, trace_path, duration, log_batch=log_batch)
    manifest = split_into_worlds(csv_path=str(trace_path), output_dir=str(out / "worlds"),
                                 window_minutes=window_s)

    first = configs[0]
    report = {
        "what": "Task logs of the simulator in SIMULATOR/ (SIMULATOR/main.py), run by "
                "data_processing/simulator_runs. Not data/example.csv, and not the "
                "re-implementation in data/realistic.",
        "simulator_dir": str(simulator_dir),
        "base_config": str(base_path),
        "topology": {
            "file": Path(topology["file"]).name,
            "file_sha256": _sha256(Path(topology["file"])),
            "t0_utc": topology["t0"],
            "interval_s": topology["interval_s"],
            "total_s": topology["total_s"],
            "note": "Every run replays this same topology: runs differ only in what is "
                    "drawn from the seed.",
        },
        "seed": seed,
        "seeds": [c["seed"] for c in configs],
        "runs": runs,
        "window_s": window_s,
        "mode": mode_of(first),
        "overrides": {key: value for key, value in overrides},
        "overrides_not_in_base_config": new_keys,
        "log_batch_rows": log_batch,
        "scenario": {
            "duration_s": duration,
            "arrival_time_exponential": first.get("arrival_time_exponential"),
            "initial_energy": first.get("initial_energy"),
            "deadline": first.get("deadline"),
            "C_sen": first.get("C_sen"),
            "request_distribution": first.get("request_distribution", {}).get("distribution"),
            "AP_selection": first.get("AP_selection"),
            "SearchNode": first.get("SearchNode"),
        },
        "worlds": manifest.num_worlds,
        "rows": manifest.total_tasks + manifest.skipped_rows,
        "rows_without_arrival_time": manifest.skipped_rows,
        "mean_success_rate": sum(s["success_rate"] for s in per_run_stats) / runs,
        "per_run": per_run_stats,
    }
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def format_report(report: dict) -> str:
    lines = [
        f"Simulated {report['runs']} run(s) of {report['scenario']['duration_s']:g} s "
        f"(mode {report['mode']}, seeds {report['seeds'][0]}..{report['seeds'][-1]}), "
        f"topology from {report['topology']['t0_utc']}.",
        f"{report['rows']} rows, {report['worlds']} worlds of {report['window_s']:g} s "
        f"({report['rows_without_arrival_time']} rows without an arrival time, "
        "e.g. still queued at the end, are in trace.csv but in no world).",
        f"Mean success rate of the simulated system: {report['mean_success_rate']:.3f}",
    ]
    for s in report["per_run"]:
        lines.append(f"  run {s['run']}: {s['completed']} completed, {s['rejected']} rejected, "
                     f"{s['in_queue_at_end']} queued at the end; success {s['success_rate']:.3f}")
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m data_processing.simulator_runs",
        description="Run the simulator in SIMULATOR/ and split its logs into worlds.",
        epilog="Any setting of SIMULATOR/config.json5 can be changed with --set, "
               "e.g. --set initial_energy=80000 --set C_sen.max=5e9 "
               "--set CPU_timeout.gen.mean=0.1. The orbits cannot: every run replays "
               "the saved topology.")
    parser.add_argument("--output-dir", default=SIMULATED_DIR)
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS,
                        help="Independent runs; run K uses seed + K.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--duration", type=float, default=None,
                        help="Simulated seconds per run (default: simulation_duration of the "
                             "configuration, 300). At most the saved topology's length "
                             "minus one step (328 s), and a multiple of 10 s.")
    parser.add_argument("--mode", choices=sorted(MODES), default=None,
                        help="Scheduling mode of the simulated system (default: the "
                             "configuration's, OrbitAware).")
    parser.add_argument("--arrival-mean", type=float, default=None,
                        help="Mean time between requests in seconds "
                             "(arrival_time_exponential; 0.5 means 2 requests per second).")
    parser.add_argument("--energy-budget", type=float, default=None,
                        help="Initial battery of every satellite in joules (initial_energy).")
    parser.add_argument("--set", dest="assignments", action="append", default=[],
                        metavar="KEY=VALUE",
                        help="Change any configuration setting; dots reach into groups "
                             "(C_sen.max=5e9). Repeatable.")
    parser.add_argument("--config", default=None,
                        help="Base configuration (default: SIMULATOR/config.json5).")
    parser.add_argument("--simulator-dir", default=str(SIMULATOR_DIR))
    parser.add_argument("--log-batch", action="store_true",
                        help="Also keep the rows of background batch requests.")
    return parser


def main(argv: Optional[List[str]] = None) -> None:
    args = _build_parser().parse_args(argv)
    try:
        overrides = [parse_assignment(text) for text in args.assignments]
    except ValueError as exc:
        raise SystemExit(f"--set: {exc}")
    if args.arrival_mean is not None:
        overrides.append(("arrival_time_exponential", args.arrival_mean))
    if args.energy_budget is not None:
        overrides.append(("initial_energy", args.energy_budget))
    try:
        report = generate_trace(args.output_dir, runs=args.runs, seed=args.seed,
                                duration_s=args.duration, mode=args.mode, overrides=overrides,
                                log_batch=args.log_batch, base_config=args.config,
                                simulator_dir=args.simulator_dir)
    except (SimulatorError, ValueError) as exc:
        raise SystemExit(f"error: {exc}")
    print(format_report(report))
    run_line = ("    ./run simulated --no-start-prompt\nor  "
                if args.output_dir == SIMULATED_DIR else "    ")
    print(f"\nFiles are in {_resolve(args.output_dir)}. Train on them with:\n"
          f"{run_line}python3 main.py --worlds-dir {args.output_dir}/worlds --no-start-prompt")


if __name__ == "__main__":
    main()
