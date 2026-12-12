"""HTTP server of the app: the pages, the onboarding guide and a JSON API.

Only the standard library.  It listens on 127.0.0.1 only and accepts a
request only if its Host header names that address (so a web page cannot
reach it through DNS rebinding); a POST must also carry the ``X-GA-App``
header, which a page of another origin cannot send without a CORS preflight
that this server never answers.

The browser sends *values* (``{"kind": "train", "values": {...}}``), never a
command line: every command is built by the pure functions of ``menu.py``,
the same ones the terminal menu uses, after each value is checked against the
``SETTINGS`` table.  ``tests/test_menu.py`` keeps that table equal to the
options of ``main.py``, so the form of the app cannot drift from the code.

API (all JSON)
--------------
GET  /api/state                      module, data, configurations, settings, jobs
GET  /api/config?name=N              values of a run configuration on top of the defaults
POST /api/preview  {kind, ...}       the command a job would run, nothing is started
POST /api/jobs     {kind, ...}       start a job
POST /api/configs  {name, values, overwrite}
GET  /api/jobs                       every job (this session and earlier ones)
GET  /api/jobs/<id>                  one job
GET  /api/jobs/<id>/log?offset=N     its output from byte N (-1: the last part)
POST /api/jobs/<id>/stop
GET  /api/runs                       every metrics CSV with its summary
GET  /api/runs/one?name=N             columns, worlds, summary, best formula, formula log
GET  /api/formula_tests/one?path=P   one result of formula_test.py
GET  /api/experiments                every results file under thesis/experiments
GET  /api/experiments/summary?path=P statistics of one of them
GET  /api/snapshots, /api/snapshots/<file>
"""

from __future__ import annotations

import html
import json
import mimetypes
import os
import re
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, quote, unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import formula_io                                        # noqa: E402  (stdlib only)
import menu                                              # noqa: E402  (stdlib only)
from app import analysis                                 # noqa: E402
from app.jobs import JobStore                            # noqa: E402

STATIC = Path(__file__).resolve().parent / "static"
# Files of the repository the guide links to (it links to source files with
# ../../file.py, and to folders with ../../scripts).  Text only; never data/,
# build/ or hidden folders.  A folder is shown as a list of these files.
SOURCE_SUFFIXES = {".py", ".h", ".hpp", ".cpp", ".md", ".json", ".json5", ".txt", ".tex",
                   ".bib", ".sh", ".ps1", ".yml", ".yaml", ".cmake", ".cfg", ".toml"}
SOURCE_NAMES = {"CMakeLists.txt", "run", "main", "readme.md", "AGENT.md", "CLAUDE.md"}
BLOCKED_TOP = {"data", "build", "metrics", "snapshots", "__pycache__", "venv", ".venv"}
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
FORMULA_TESTS = "metrics/formula_tests"           # where formula_test.py jobs write
WORLDS_SPEC = re.compile(r"^(unseen|visited|\d+(-\d+)?(,\d+(-\d+)?)*)$")


class BadRequest(Exception):
    pass


# ═════════════════════════════════════════════════════════════════════════════
# Checking what the browser sent
# ═════════════════════════════════════════════════════════════════════════════
def relative_path(text: object, what: str = "folder") -> str:
    """A path inside the repository, written relative to it."""
    if not isinstance(text, str) or not text.strip():
        raise BadRequest(f"the {what} is empty")
    path = PurePosixPath(text.strip().replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or re.match(r"^[A-Za-z]:", text.strip()):
        raise BadRequest(f"the {what} must be a path inside the repository, without '..'")
    return path.as_posix()


def check_value(setting: "menu.Setting", raw: object):
    """The value of one setting of main.py, checked like the terminal menu does."""
    if setting.kind == "bool":
        if not isinstance(raw, bool):
            raise BadRequest(f"{setting.label}: on or off is needed")
        return raw
    if setting.kind == "str":
        if not isinstance(raw, str):
            raise BadRequest(f"{setting.label}: text is needed")
        if setting.key.endswith("_dir"):
            return relative_path(raw, setting.label)
        if raw and not NAME.match(raw):
            raise BadRequest(f"{setting.label}: use only letters, digits, '.', '-' and '_'")
        return raw
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise BadRequest(f"{setting.label}: a number is needed")
    if setting.kind == "int" and float(raw) != int(raw):
        raise BadRequest(f"{setting.label}: a whole number is needed")
    try:
        return menu.parse_value(setting, str(int(raw) if setting.kind == "int" else float(raw)))
    except ValueError as exc:
        raise BadRequest(f"{setting.label}: {exc}") from None


def check_values(project: "menu.Project", base: Optional[str], values: object) -> Dict[str, object]:
    if base is not None and base not in project.run_configs():
        raise BadRequest(f"there is no configuration '{base}' in runConfigurations/")
    merged = project.base_values(base)
    if not isinstance(values, dict):
        raise BadRequest("values must be an object")
    for key, raw in values.items():
        if key not in menu.SETTING:
            raise BadRequest(f"unknown setting '{key}'")
        merged[key] = check_value(menu.SETTING[key], raw)
    return merged


def _int(body: dict, key: str, default: int, minimum: int) -> int:
    value = body.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or int(value) != value:
        raise BadRequest(f"{key}: a whole number is needed")
    if value < minimum:
        raise BadRequest(f"{key}: must be at least {minimum}")
    return int(value)


# ═════════════════════════════════════════════════════════════════════════════
# The application: what each request does
# ═════════════════════════════════════════════════════════════════════════════
class App:
    def __init__(self, root: Path = ROOT, jobs_folder: Optional[Path] = None,
                 python: str = sys.executable):
        self.root = Path(root)
        self.project = menu.Project(self.root)
        self.jobs = JobStore(self.root, jobs_folder, python=python)
        self._csv_cache: Dict[str, Tuple[float, dict]] = {}
        self._lock = threading.Lock()

    # ── state ───────────────────────────────────────────────────────────────
    def state(self, refresh: bool = False) -> dict:
        p = self.project
        configs = p.run_configs()
        return {
            "module": p.module(refresh=refresh),
            "python": self.jobs.python,
            "data": [{"id": i, "label": l, "hint": h, "reason": r,
                      "worlds": p.count_worlds(menu.SOURCE_WORLDS.get(i, ""))
                      if i != "demo" else 0}
                     for i, l, h, r in p.data_choices()],
            "best_data": p.best_data(),
            "has_original_log": p.has_original_log(),
            "has_sgp4": p.has_sgp4(),
            "orbit_files": [{"path": f, "satellites": p.count_satellites(f)}
                            for f in p.orbit_files()],
            "realistic_report": p.realistic_report(),
            "simulator_report": p.simulator_report(),
            "simulator_problem": p.simulator_problem(),
            "simulator_missing_packages": p.missing_simulator_packages(),
            "simulator_defaults": dict(menu.SIMULATOR_DEFAULTS,
                                       sets=list(menu.SIMULATOR_DEFAULTS["sets"])),
            "simulator_modes": list(menu.SIMULATOR_MODES),
            "configs": [{"name": n, "describe": menu.describe_config(d)} for n, d in configs.items()],
            "settings": [{"key": s.key, "label": s.label, "kind": s.kind, "default": s.default,
                          "flag": s.flag, "help": s.help, "group": s.group,
                          "min": s.minimum, "max": s.maximum} for s in menu.SETTINGS],
            "groups": menu.GROUPS,
            "defaults": menu.default_values(),
            "generator_defaults": menu.GENERATOR_DEFAULTS,
            "test_files": p.test_files(),
            "ablation_configs": p.ablation_configs(),
            "snapshots": p.snapshot_files(),
            "running": [j.to_dict() for j in self.jobs.running()],
        }

    def config(self, name: Optional[str]) -> dict:
        if name and name not in self.project.run_configs():
            raise BadRequest(f"there is no configuration '{name}'")
        values = self.project.base_values(name or None)
        return {"name": name, "values": values,
                "file": (self.project.run_configs().get(name) if name else None)}

    def save_config(self, body: dict) -> dict:
        name = body.get("name", "")
        base = body.get("base") or None
        values = check_values(self.project, base, body.get("values", {}))
        target = self.root / "runConfigurations" / f"{name}.json"
        if target.exists() and not body.get("overwrite"):
            raise BadRequest(f"{name}.json exists already; tick 'replace' to overwrite it")
        try:
            path = self.project.save_run_config(name, values)
        except ValueError as exc:
            raise BadRequest(f"not saved: {exc}") from None
        return {"saved": path.relative_to(self.root).as_posix(), "name": name}

    # ── building commands ──────────────────────────────────────────────────
    def build(self, body: dict, ident: Optional[str]) -> Tuple[str, str, List[str], dict]:
        """(kind, title, command, info) of the job ``body`` describes."""
        kind = body.get("kind")
        p = self.project
        if kind == "train":
            base = body.get("base") or None
            values = check_values(p, base, body.get("values", {}))
            # The app names the metrics after the job, so it can find them and
            # no earlier run is overwritten; metrics are always on.
            values["collect_metrics"] = True
            values["metrics_prefix"] = ident or "<job id>"
            if values["save_snapshots"] and not values["snapshots_prefix"]:
                values["snapshots_prefix"] = ident or "<job id>"
            if not values["demo"] and p.count_worlds(str(values["worlds_dir"])) == 0 and not (
                    values["worlds_dir"] == menu.ORIGINAL_WORLDS and p.has_original_log()):
                raise BadRequest(f"{values['worlds_dir']} has no worlds. Pick other data, or "
                                 "generate it on the Data page.")
            command = menu.train_command(base, p.base_values(base), values)
            source = analysis.data_source(values)
            info = {"base": base, "values": values, "data": source,
                    "metrics_csv": f"{values['metrics_dir']}/{values['metrics_prefix']}_metrics.csv",
                    "worlds_per_eval": values["worlds_per_eval"]}
            title = (f"Train: {values['generations']} generations, population "
                     f"{values['population_size']}, {source}")
            return "train", title, command, info
        if kind == "generate":
            source = body.get("source", "download")
            if source not in ("file", "download", "walker"):
                raise BadRequest("source must be file, download or walker")
            orbit = body.get("orbit_file", "data/orbits/starlink.csv")
            if source == "file" and orbit not in p.orbit_files():
                raise BadRequest(f"no orbit file {orbit}")
            given = body.get("options", {})
            options = dict(menu.GENERATOR_DEFAULTS)
            options["runs"] = _int(given, "runs", options["runs"], 1)
            options["seed"] = _int(given, "seed", options["seed"], 0)
            for key, low in (("rate", 0.1), ("energy_budget", 1.0)):
                value = given.get(key, options[key])
                if isinstance(value, bool) or not isinstance(value, (int, float)) or value < low:
                    raise BadRequest(f"{key}: a number of at least {low:g} is needed")
                options[key] = float(value)
            if given.get("policy", options["policy"]) not in ("OrbitAware", "DTS"):
                raise BadRequest("policy must be OrbitAware or DTS")
            options["policy"] = given.get("policy", options["policy"])
            hz = str(given.get("energy_cpu_hz", options["energy_cpu_hz"]))
            if hz not in ("calibrate", "draw"):
                try:
                    if float(hz) < 1e6:
                        raise ValueError
                except ValueError:
                    raise BadRequest("energy_cpu_hz: calibrate, draw or a frequency of at least "
                                     "1e6 Hz") from None
            options["energy_cpu_hz"] = hz
            options["output_dir"] = relative_path(given.get("output_dir", options["output_dir"]),
                                                  "output folder")
            options["log_batch"] = bool(given.get("log_batch", False))
            command = menu.generator_command(source, orbit, options)
            return "generate", "Generate realistic data", command, {"options": options}
        if kind == "simulate":
            given = body.get("options", {})
            options = dict(menu.SIMULATOR_DEFAULTS)
            options["runs"] = _int(given, "runs", options["runs"], 1)
            options["seed"] = _int(given, "seed", options["seed"], 0)
            for key, low in (("duration", 10.0), ("arrival_mean", 0.001), ("energy_budget", 1.0)):
                value = given.get(key)
                if value is None or value == "":
                    continue                    # the value of SIMULATOR/config.json5
                if isinstance(value, bool) or not isinstance(value, (int, float)) or value < low:
                    raise BadRequest(f"{key}: a number of at least {low:g} is needed")
                options[key] = float(value)
            if options["duration"] is not None and (
                    options["duration"] > 328 or options["duration"] % 10):
                raise BadRequest("duration: a multiple of 10 seconds, at most 328")
            mode = given.get("mode") or None
            if mode is not None and mode not in menu.SIMULATOR_MODES:
                raise BadRequest("mode must be one of " + ", ".join(menu.SIMULATOR_MODES))
            options["mode"] = mode
            sets = given.get("sets") or []
            if isinstance(sets, str):
                sets = [sets]
            try:
                options["sets"] = menu._assignments(" ".join(menu.shlex.quote(str(x))
                                                             for x in sets))
            except ValueError as exc:
                raise BadRequest(f"settings: {exc}") from None
            options["output_dir"] = relative_path(given.get("output_dir", options["output_dir"]),
                                                  "output folder")
            options["log_batch"] = bool(given.get("log_batch", False))
            problem = p.simulator_problem()
            if problem:
                raise BadRequest(problem)
            missing = p.missing_simulator_packages()
            if missing:
                raise BadRequest("the simulator needs these packages: " + " ".join(missing)
                                 + f" (pip install {' '.join(missing)})")
            command = menu.simulator_command(options)
            return "generate", "Run the simulator", command, {"options": options}
        if kind == "demo_data":
            return "data", "Write the demo data", [menu.PY, "-m", "data_processing.demo_data"], {}
        if kind == "split":
            if not p.has_original_log():
                raise BadRequest("data/example.csv is not on this machine")
            window = body.get("window", 10)
            command = [menu.PY, "-m", "data_processing.csv_preprocessing.world_splitter"]
            if window != 10:
                command += ["--window-minutes", f"{float(window):g}"]
            return "data", "Split the original log into worlds", command, {}
        if kind == "build":
            variant = body.get("variant", "build")
            commands = {"build": ["bash", "scripts/build.sh"],
                        "rebuild": ["bash", "scripts/build-py-new.sh"],
                        "debug": ["bash", "scripts/build-debug.sh"],
                        "check": [menu.PY, "-c", "import scheduler; print(scheduler.__file__); "
                                  "print('build type:', getattr(scheduler, 'build_type', '?'), "
                                  "'| optimised:', getattr(scheduler, 'optimized', '?'))"]}
            if variant not in commands:
                raise BadRequest("unknown build")
            return "build", {"build": "Build the C++ module", "rebuild": "Rebuild from scratch",
                             "debug": "Debug build", "check": "Check the module"}[variant], \
                commands[variant], {"variant": variant}
        if kind == "tests":
            name = body.get("file")
            if name is not None and name not in p.test_files():
                raise BadRequest(f"no test file {name}")
            return "tests", "Tests: " + (name or "all"), menu.tests_command(name), {"file": name}
        if kind in ("baselines", "ablation", "experiments"):
            worlds = relative_path(body.get("worlds_dir", menu.ORIGINAL_WORLDS), "worlds folder")
            count = p.count_worlds(worlds)
            if count <= 20:
                raise BadRequest(f"{worlds} has {count} worlds; more than 20 are needed "
                                 "(worlds 0 to 19 train, the others test)")
            source = analysis.data_source({"worlds_dir": worlds})
            if kind == "baselines":
                return "experiment", "Baselines and energy ceiling", \
                    menu.baselines_command(worlds), {"data": source}
            seeds = _int(body, "seeds", 10, 1)
            if kind == "ablation":
                names = p.ablation_configs()
                chosen = body.get("configs") or []
                if not chosen or any(c not in names for c in chosen):
                    raise BadRequest("pick configurations from: " + ", ".join(names))
                out = relative_path(body.get("out") or menu.results_folder("ablation", worlds),
                                    "results folder")
                first = _int(body, "seed_start", 0, 0)
                procs = _int(body, "procs", 0, 0) or None
                return "experiment", f"Ablation: {', '.join(chosen)} x {seeds} seeds", \
                    menu.ablation_command(worlds, chosen, seeds, first, procs, out), \
                    {"data": source, "out": out, "out_exists": (self.root / out).is_dir(),
                     "replaces": [f for f in [f"{out}/ablation.json"] if (self.root / f).is_file()]}
            out = relative_path(body.get("out") or menu.results_folder("experiments", worlds),
                                "results folder")
            return "experiment", f"Full thesis study, {seeds} seeds", \
                menu.experiments_command(worlds, seeds, out), {"data": source, "out": out, "out_exists": (self.root / out).is_dir(),
                 "replaces": [f for f in [f"{out}/results.json"] if (self.root / f).is_file()]}
        if kind == "formula_test":
            run_csv = relative_path(body.get("run", ""), "run")
            log = formula_io.log_path(self.root / run_csv)
            if not run_csv.endswith("_metrics.csv") or not log.is_file():
                raise BadRequest("this run has no formula log: train it again with this version "
                                 "of main.py (metrics on) to record its formulas")
            # A run this app is still training would be tested on the formulas
            # it held so far: wait for it.  (A run started elsewhere is not
            # known here; formula_test.py warns when its log has no end line.)
            def same_file(a) -> bool:
                return bool(a) and os.path.normpath(str(a)) == os.path.normpath(run_csv)
            if any(same_file(j.info.get("metrics_csv")) for j in self.jobs.running()):
                raise BadRequest("this run is still training: test its formulas when it ends")
            header = formula_io.read_log(log)["run"] or {}
            which = body.get("which", "champions")
            if which not in ("champions", "all", "last", "none"):
                raise BadRequest("which must be champions, all, last or none")
            typed = body.get("formulas") or []
            if not isinstance(typed, list) or len(typed) > 10:
                raise BadRequest("at most 10 typed formulas")
            texts = []
            for text in typed:
                try:
                    tree = formula_io.parse(text, header.get("terminals"))
                except formula_io.FormulaError as exc:
                    raise BadRequest(f"formula {str(text)[:60]!r}: {exc}") from None
                texts.append(formula_io.to_text(tree))
            baselines = bool(body.get("baselines", False))
            if which == "none" and not texts and not baselines:
                raise BadRequest("nothing to test: pick the run's formulas, type one or add the "
                                 "hand-written rules")
            worlds = str(body.get("worlds", "unseen")).replace(" ", "")
            if not WORLDS_SPEC.match(worlds):
                raise BadRequest("worlds: unseen, visited, or file indices such as 20-39 or 3,5,8")
            count = _int(body, "count", menu.FORMULA_TEST_COUNT, 1)
            source = analysis.data_source({"worlds_dir": header.get("worlds_dir", ""),
                                           "demo": header.get("demo")})
            # Another data source: only one of the fixed sources, never a typed
            # folder (formula_test.py --target-worlds-dir; literature_notes.md
            # section 24).
            target = str(body.get("target") or "")
            target_dir = None
            if target:
                if target not in menu.SOURCE_WORLDS:
                    raise BadRequest("target must be one of " + ", ".join(menu.SOURCE_WORLDS))
                if target == source:
                    raise BadRequest("the target is the run's own data: test on its worlds "
                                     "without a target")
                if worlds == "visited":
                    raise BadRequest("'visited' means the run's training worlds: on another "
                                     "data source pick unseen worlds or file indices")
                target_dir = menu.SOURCE_WORLDS[target]
                if not self.project.count_worlds(target_dir):
                    raise BadRequest(f"no worlds in {target_dir}: get that data on the Data page")
                baselines = True
            out = f"{FORMULA_TESTS}/{ident or '<job id>'}.json"
            log_rel = log.relative_to(self.root).as_posix()
            command = menu.formula_test_command(log_rel, which, texts, baselines, worlds, count,
                                                run_csv, out, target_dir)
            prefix = Path(run_csv).name[:-len("_metrics.csv")]
            title = (f"Test formulas of {prefix} on {worlds} {target} worlds (another source)"
                     if target else f"Test formulas of {prefix} on {worlds} worlds")
            return "formula_test", title, command, \
                {"run": run_csv, "out": out, "data": source, "target": target or None}
        if kind == "report":
            folder = relative_path(body.get("folder", "thesis/experiments/results"), "folder")
            if not (self.root / folder / "results.json").is_file():
                raise BadRequest(f"{folder}/results.json does not exist")
            return "experiment", "LaTeX tables and plots", \
                [menu.PY, "thesis/experiments/make_report.py", folder], {"out": folder}
        raise BadRequest(f"unknown job kind '{kind}'")

    def preview(self, body: dict) -> dict:
        kind, title, command, info = self.build(body, None)
        return {"kind": kind, "title": title, "command": menu.display(command), "info": info}

    def start(self, body: dict) -> dict:
        prefix = {"train": "run", "generate": "gen", "simulate": "sim",
                  "formula_test": "ftest"}.get(
            body.get("kind"), str(body.get("kind")))
        ident = self.jobs.new_id(re.sub(r"[^a-z_]", "", prefix) or "job")
        kind, title, command, info = self.build(body, ident)
        if kind in ("train", "formula_test") and not self.project.module()["built"]:
            self.project.module(refresh=True)
            if not self.project.module()["built"]:
                raise BadRequest("the C++ module is not built, so nothing can be trained. "
                                 "Build it on the Data & build page.")
        job = self.jobs.start(kind, title, command, info, ident=ident)
        if kind == "build":
            threading.Thread(target=self._refresh_module_after, args=(job,), daemon=True).start()
        return job.to_dict() | {"display": menu.display(command)}

    def _refresh_module_after(self, job) -> None:
        if job.process is not None:
            job.process.wait()
        self.project.module(refresh=True)

    def job(self, ident: str) -> dict:
        job = self.jobs.get(ident)
        if job is None:
            raise LookupError(ident)
        out = job.to_dict()
        out["display"] = menu.display(job.command)
        return out

    # ── runs (metrics CSV files) ───────────────────────────────────────────
    def metrics_dirs(self) -> List[Path]:
        folders = {self.root / "metrics"}
        for job in self.jobs.jobs.values():
            csv_path = job.info.get("metrics_csv")
            if csv_path:
                folders.add((self.root / csv_path).parent)
        return sorted(f for f in folders if f.is_dir())

    def _columns(self, path: Path) -> dict:
        mtime = path.stat().st_mtime
        key = str(path)
        with self._lock:
            cached = self._csv_cache.get(key)
            if cached and cached[0] == mtime:
                return cached[1]
        columns = analysis.read_metrics_csv(path)
        with self._lock:
            self._csv_cache[key] = (mtime, columns)
        return columns

    def _job_for_csv(self, relative: str):
        for job in self.jobs.jobs.values():
            if job.info.get("metrics_csv") == relative:
                return job
        return None

    def runs(self) -> List[dict]:
        out = []
        for folder in self.metrics_dirs():
            for path in folder.glob("*_metrics.csv"):
                relative = path.relative_to(self.root).as_posix()
                prefix = path.name[:-len("_metrics.csv")]
                job = self._job_for_csv(relative)
                try:
                    summary = analysis.summarise_run(self._columns(path))
                except (OSError, ValueError, KeyError):
                    summary = {"generations": 0, "error": "unreadable"}
                values = job.info.get("values") if job else None
                out.append({"name": relative, "prefix": prefix, "modified": path.stat().st_mtime,
                            "job": job.id if job else None,
                            "status": job.status if job else "finished",
                            "data": analysis.data_source(values, prefix),
                            "seed": values.get("seed") if values else None,
                            "worlds_per_eval": values.get("worlds_per_eval") if values else None,
                            "values": values, "summary": summary,
                            "png": (path.with_name(prefix + "_metrics.png")).exists()})
        return sorted(out, key=lambda r: r["modified"], reverse=True)

    def run(self, relative: str) -> dict:
        relative = relative_path(relative, "run")
        path = (self.root / relative).resolve()
        if (not relative.endswith("_metrics.csv") or not path.is_file()
                or path.parent not in [d.resolve() for d in self.metrics_dirs()]):
            raise LookupError(relative)
        columns = self._columns(path)
        prefix = path.name[:-len("_metrics.csv")]
        job = self._job_for_csv(relative)
        values = job.info.get("values") if job else None
        wpe = int(values.get("worlds_per_eval", 1)) if values else 1
        log = job.read_log(-1, 4 * 1024 * 1024)["text"] if job else ""
        formula_log = formula_io.log_path(path)
        formulas = (analysis.formula_history(self._formula_log(formula_log), columns)
                    if formula_log.is_file() else None)
        return {"name": relative, "prefix": prefix, "columns": columns,
                "summary": analysis.summarise_run(columns),
                "worlds": analysis.per_world(columns, wpe),
                "data": analysis.data_source(values, prefix),
                "job": self.job(job.id) if job else None,
                "best_formula": analysis.best_formula(log),
                "formulas": formulas,
                "formula_tests": self.formula_tests(relative),
                "final": analysis.final_line(log),
                "png": relative[:-4] + ".png" if path.with_suffix(".png").exists() else None}

    def _formula_log(self, path: Path) -> dict:
        mtime, key = path.stat().st_mtime, "log:" + str(path)
        with self._lock:
            cached = self._csv_cache.get(key)
            if cached and cached[0] == mtime:
                return cached[1]
        log = formula_io.read_log(path)
        with self._lock:
            self._csv_cache[key] = (mtime, log)
        return log

    # ── formula tests (formula_test.py) ────────────────────────────────────
    def formula_tests(self, run_csv: Optional[str] = None) -> List[dict]:
        """Results of formula_test.py in metrics/formula_tests, newest first;
        with `run_csv` only those of that run."""
        folder = self.root / FORMULA_TESTS
        out = []
        for path in (folder.glob("*.json") if folder.is_dir() else []):
            try:
                summary = self._formula_test_summary(path)
            except (OSError, ValueError):
                continue
            if run_csv is not None and summary["run"] != run_csv:
                continue
            ident = path.stem
            job = self.jobs.get(ident)
            out.append(summary | {"path": path.relative_to(self.root).as_posix(),
                                  "modified": path.stat().st_mtime, "job": job.id if job else None})
        return sorted(out, key=lambda r: r["modified"], reverse=True)

    def _formula_test_summary(self, path: Path) -> dict:
        mtime, key = path.stat().st_mtime, "ftest:" + str(path)
        with self._lock:
            cached = self._csv_cache.get(key)
            if cached and cached[0] == mtime:
                return cached[1]
        summary = analysis.formula_test_summary(json.loads(path.read_text(encoding="utf-8")))
        with self._lock:
            self._csv_cache[key] = (mtime, summary)
        return summary

    def formula_test(self, relative: str) -> dict:
        relative = relative_path(relative, "results file")
        path = self.root / relative
        if (PurePosixPath(relative).parent.as_posix() != FORMULA_TESTS
                or not relative.endswith(".json") or not path.is_file()):
            raise LookupError(relative)
        return json.loads(path.read_text(encoding="utf-8")) | {"path": relative}

    # ── experiments and snapshots ──────────────────────────────────────────
    def experiments(self) -> List[dict]:
        return analysis.experiment_files(self.root)

    def experiment(self, relative: str, reference: Optional[str] = None) -> dict:
        relative = relative_path(relative, "results file")
        if relative not in {e["path"] for e in self.experiments()}:
            raise LookupError(relative)
        try:
            return analysis.load_experiment(self.root, relative, reference) | {"path": relative}
        except ValueError as exc:
            raise BadRequest(str(exc)) from None

    def snapshot(self, name: str) -> dict:
        relative = f"snapshots/{name}"
        if relative not in self.project.snapshot_files():
            raise LookupError(name)
        return json.loads((self.root / relative).read_text(encoding="utf-8"))

    # ── files ──────────────────────────────────────────────────────────────
    def file_for(self, url_path: str) -> Optional[Tuple[Path, str]]:
        """(file, content type) for a GET outside /api, or None (404)."""
        path = unquote(url_path)
        if path in ("", "/"):
            path = "/app/index.html"
        parts = PurePosixPath(path).parts[1:]
        if not parts or ".." in parts or any(p.startswith(".") for p in parts):
            return None
        if parts[0] == "app":
            # /app/ is the app's own pages (app/static).  A path under it that
            # is not one of them falls through to the source files below, so
            # the guide's links to ../../app/server.py work inside the app too.
            target = STATIC.joinpath(*parts[1:]) if len(parts) > 1 else STATIC / "index.html"
            page = self._page(target, STATIC)
            if page is not None:
                return page
        elif parts[0] == "docs":
            return self._page(self.root.joinpath(*parts), self.root / "docs")
        elif parts[0] == "metrics" and parts[-1].endswith(("_metrics.png", "_metrics.csv")):
            return self._page(self.root.joinpath(*parts), self.root / "metrics")
        if self._is_source(parts):
            target = self.root.joinpath(*parts).resolve()
            if target.is_file() and self.root.resolve() in target.parents:
                return target, "text/plain; charset=utf-8"
        return None

    @staticmethod
    def _is_source(parts: tuple) -> bool:
        """Whether the file with these path parts may be shown as source text."""
        return (parts[0] not in BLOCKED_TOP and "__pycache__" not in parts
                and (PurePosixPath(*parts).suffix in SOURCE_SUFFIXES or parts[-1] in SOURCE_NAMES))

    def folder_listing(self, url_path: str) -> Optional[bytes]:
        """An HTML page that lists a folder of the repository, or None (404).

        The guide links to folders too (``../../scripts``).  Read from the
        disk, the browser lists such a folder itself; here the server does,
        under the rules of ``file_for``: source files only, never ``data/``,
        ``build/`` or hidden names.  ``/app/`` is the app itself, so the folder
        ``app/`` has no listing: the guide links to its files one by one.
        """
        parts = PurePosixPath(unquote(url_path)).parts[1:]
        if (not parts or ".." in parts or any(p.startswith(".") for p in parts)
                or parts[0] in BLOCKED_TOP or "__pycache__" in parts):
            return None
        folder = self.root.joinpath(*parts).resolve()
        if not folder.is_dir() or self.root.resolve() not in folder.parents:
            return None
        folders, files = [], []
        for entry in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
            name = entry.name
            if name.startswith(".") or name == "__pycache__":
                continue
            if entry.is_dir():
                folders.append(name)
            elif entry.is_file() and self._is_source(parts + (name,)):
                files.append(name)

        def link(names: tuple, text: str) -> str:
            return f'<a href="/{quote("/".join(names))}"><code>{html.escape(text)}</code></a>'

        rows = [f"<tr><td>{link(parts + (n,), n + '/')}</td><td>folder</td></tr>" for n in folders]
        rows += [f"<tr><td>{link(parts + (n,), n)}</td><td>file</td></tr>" for n in files]
        if not rows:
            rows = ['<tr><td colspan="2" class="muted">No source files here.</td></tr>']
        up = f" · up to {link(parts[:-1], '/'.join(parts[:-1]) + '/')}" if len(parts) > 1 else ""
        title = html.escape("/".join(parts) + "/")
        page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="stylesheet" href="/docs/onboarding/assets/style.css">
</head>
<body>
<main class="content" style="margin:0 auto">
<div class="eyebrow">Folder of the repository</div>
<h1><code>{title}</code></h1>
<p class="lede">The source files of this folder. Data, build output and hidden files are not shown.</p>
<p class="small"><a href="/docs/onboarding/index.html" onclick="if(history.length>1){{history.back();return false}}">&larr; Back to the guide</a>{up}</p>
<div class="table-wrap"><table>
<tr><th>Name</th><th>Kind</th></tr>
{chr(10).join(rows)}
</table></div>
</main>
</body>
</html>
"""
        return page.encode("utf-8")

    @staticmethod
    def _page(target: Path, base: Path) -> Optional[Tuple[Path, str]]:
        """A file under ``base`` with its own content type, or None."""
        target = target.resolve()
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file() or base.resolve() not in target.parents:
            return None
        kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if kind.startswith("text/") or kind in ("application/javascript", "application/json"):
            kind += "; charset=utf-8"
        return target, kind


# ═════════════════════════════════════════════════════════════════════════════
# HTTP
# ═════════════════════════════════════════════════════════════════════════════
def make_handler(app: App, allowed_hosts: Callable[[], set]):
    class Handler(BaseHTTPRequestHandler):
        server_version = "GPSchedulerApp/1"

        def log_message(self, fmt, *args):                # keep the terminal quiet
            if getattr(self.server, "verbose", False):
                super().log_message(fmt, *args)

        # ── helpers ────────────────────────────────────────────────────────
        def _send(self, status: int, body: bytes, kind: str, extra: Optional[dict] = None):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, data, status: int = 200):
            self._send(status, json.dumps(data, allow_nan=False, default=str,
                                          separators=(",", ":")).encode(),
                       "application/json; charset=utf-8")

        def _error(self, status: int, message: str):
            self._json({"error": message}, status)

        def _host_ok(self) -> bool:
            return (self.headers.get("Host") or "").lower() in allowed_hosts()

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length > 1_000_000:
                raise BadRequest("request too large")
            raw = self.rfile.read(length) if length else b"{}"
            try:
                data = json.loads(raw or b"{}")
            except ValueError:
                raise BadRequest("the body is not JSON") from None
            if not isinstance(data, dict):
                raise BadRequest("the body must be a JSON object")
            return data

        def _dispatch(self, handler):
            try:
                result = handler()
            except BadRequest as exc:
                return self._error(400, str(exc))
            except LookupError as exc:
                return self._error(404, f"not found: {exc}")
            except Exception as exc:                       # pragma: no cover - shown to the user
                return self._error(500, f"{type(exc).__name__}: {exc}")
            if isinstance(result, tuple):
                return self._send(*result)
            return self._json(_clean(result))

        # ── verbs ──────────────────────────────────────────────────────────
        def do_GET(self):
            if not self._host_ok():
                return self._error(403, "unknown host")
            url = urlparse(self.path)
            query = {k: v[-1] for k, v in parse_qs(url.query).items()}
            path = url.path
            if path.startswith("/api/"):
                return self._dispatch(lambda: self._get_api(path[5:], query))
            if path == "/":
                return self._send(302, b"", "text/plain", {"Location": "/app/"})
            found = app.file_for(path)
            if found is None:
                listing = app.folder_listing(path)        # the guide links to folders too
                if listing is None:
                    return self._error(404, "not found")
                return self._send(200, listing, "text/html; charset=utf-8")
            target, kind = found
            return self._send(200, target.read_bytes(), kind)

        do_HEAD = do_GET

        def _get_api(self, path: str, query: dict):
            if path == "ping":
                return {"app": "gp-scheduler", "root": str(app.root)}
            if path == "state":
                return app.state(refresh=query.get("refresh") == "1")
            if path == "config":
                return app.config(query.get("name") or None)
            if path == "jobs":
                return app.jobs.list()
            if path == "runs":
                return app.runs()
            if path == "runs/one":
                return app.run(query.get("name", ""))
            if path == "formula_tests/one":
                return app.formula_test(query.get("path", ""))
            if path == "experiments":
                return app.experiments()
            if path == "experiments/summary":
                return app.experiment(query.get("path", ""), query.get("reference") or None)
            if path == "snapshots":
                return app.project.snapshot_files()
            match = re.fullmatch(r"snapshots/([A-Za-z0-9_.-]+\.json)", path)
            if match:
                return app.snapshot(match.group(1))
            match = re.fullmatch(r"jobs/([A-Za-z0-9_-]+)(/log)?", path)
            if match:
                if match.group(2):
                    job = app.jobs.get(match.group(1))
                    if job is None:
                        raise LookupError(match.group(1))
                    return job.read_log(int(query.get("offset", 0) or 0)) | {"status": job.status}
                return app.job(match.group(1))
            raise LookupError(path)

        def do_POST(self):
            if not self._host_ok():
                return self._error(403, "unknown host")
            origin = self.headers.get("Origin")
            if origin and urlparse(origin).netloc.lower() not in allowed_hosts():
                return self._error(403, "requests from other sites are refused")
            if self.headers.get("X-GA-App") != "1":
                return self._error(403, "missing X-GA-App header")
            path = urlparse(self.path).path
            return self._dispatch(lambda: self._post_api(path))

        def _post_api(self, path: str):
            body = self._body()
            if path == "/api/preview":
                return app.preview(body)
            if path == "/api/jobs":
                return app.start(body)
            if path == "/api/configs":
                return app.save_config(body)
            match = re.fullmatch(r"/api/jobs/([A-Za-z0-9_-]+)/stop", path)
            if match:
                job = app.jobs.get(match.group(1))
                if job is None:
                    raise LookupError(match.group(1))
                job.stop()
                return job.to_dict()
            raise LookupError(path)

    return Handler


def _clean(value):
    """JSON has no NaN or infinity: send null instead."""
    if isinstance(value, float):
        return value if value == value and value not in (float("inf"), float("-inf")) else None
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    return value


def make_server(app: App, port: int = 8765, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    holder = {}

    def allowed() -> set:
        actual = holder["server"].server_address[1]
        return {f"127.0.0.1:{actual}", f"localhost:{actual}", f"[::1]:{actual}"}

    server = ThreadingHTTPServer((host, port), make_handler(app, allowed))
    server.daemon_threads = True
    holder["server"] = server
    return server
