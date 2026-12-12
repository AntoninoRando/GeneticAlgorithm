# Project

This repository implements a genetic-programming-based scheduler: a C++ core library (`scheduler`) built as a Python extension, plus Python tooling that runs simulations, evaluates scheduling formulas, and iterates the genetic algorithm.

Purpose of this `AGENT.md`:
- Give an AI assistant clear, safe instructions for working on the project.
- Describe build/run commands, key files, project goals, and constraints.

Quick summary
- The C++ code builds into a Python extension named `scheduler` used by the Python scripts.
- Goal: evolve scheduling formulas that minimize average response time and energy while maximizing completed jobs.

What the scheduler does
- A scheduling formula gives every (job, satellite) pair a score (any real number; only the order matters): the decoder repeatedly assigns the feasible pair with the highest score.
- For each simulation snapshot, formulas are used to select satellites for jobs; formulas are scored by a fitness combining completed jobs, average completion time, and energy.

How to work on this repo (recommended workflow for an AI)
- Inspect key files: [bindings.cpp](bindings.cpp#L1), [include/scheduler](include/scheduler), [main.py](main.py#L1), and [data_processing/data_factory.py](data_processing/data_factory.py#L1).
- Run the CMake build to compile the extension before running Python scripts.
- Prefer small, focused changes and run a local simulation to validate behavior.

Build & run commands
- Build the Python extension (from repo root). CMake writes `scheduler*.so` straight into the repo root, so there is nothing to copy:
```
cmake -S . -B build -DCMAKE_BUILD_TYPE=RelWithDebInfo -DPYTHON_EXECUTABLE=$(which python3)
cmake --build build --target scheduler
```
  `RelWithDebInfo` (optimised, with symbols) is the build for every experiment and the default when no type is given. `Debug` is a real unoptimised build for gdb, many times slower: never benchmark or run experiments with it. `import scheduler` raises a `RuntimeWarning` for an unoptimised module, and `scheduler.build_type` / `scheduler.optimized` report which one is loaded. Always pass the build type explicitly: `build/` remembers the last one.
- The compiled module is **not** in the repository (`.gitignore`): it must be built on each machine and rebuilt after every change to `bindings.cpp` or `include/scheduler`.
- There is no CLI target; the only CMake target is `scheduler`.
- Short helper: the VS Code tasks `Build scheduler module` and `Run tests`, or `scripts/build.sh`. For a debugger build: the task `Build scheduler module (Debug, unoptimised)` or `scripts/build-debug.sh`, then rebuild the optimised module afterwards.
- Run a Python simulation example:
```
python3 main.py --no-start-prompt --generations 5
```
or `scripts/run.sh` (build, then run), or `./run <config>` for a named file in `runConfigurations/`.
- The input data (`data/`) is not in the repository either; without it `main.py` stops with a message and the data-dependent tests are skipped. See "Data" in `readme.md`.
- Without the original log, generate realistic data and train on it: `python3 -m data_processing.realistic_trace --download`, then `./run realistic --no-start-prompt` (or `python3 main.py --worlds-dir data/realistic/worlds`). It is generated data: label it as such and never mix its results with results on `data/worlds/`. See "Realistic data" in `readme.md`.

Key files & directories
- `bindings.cpp`: Python bindings / glue.
- `include/scheduler`: public headers and core types.
- `data_processing/data_factory.py`: dataset / snapshot helpers.
- `data_processing/real_units.py`: the opt-in loader of `--real-units` (the log's own values: milliseconds, joules, deadlines, sunset from `visibility.csv`, and the propagation delay of each (job, satellite) pair from `positions.csv` and `entry_points.csv`, stored in `Job.linkDelays` with a negative entry for "no link"), meant for the online decoder (`--online-decoder`, `detail::onlineDecode`). Its satellites are by default those the rows of a world name; `--dome-satellites` (`satellites="dome"`) takes every satellite in view during the window instead, which is again another problem (never pool the two). The loader, the online decoder and `--dome-satellites` are all off by default; their results are another problem than those of the default loader and decoder and must never be mixed with them. Every number quoted for this setting comes from `thesis/experiments/online_posthoc.py`. `tests/test_real_units.py` and `tests/test_online_decoder.py` cover them.
- `data_processing/realistic_trace/`: generator of a realistic task log (real Starlink orbits + a re-implementation of the original simulator) for working without `data/example.csv`. Writes `data/realistic/`; needs the `sgp4` package. Not imported by `main.py`.
- `SIMULATOR/`: a simulator of the family that produced the original log (README: SECMotionModel; GPL-3.0; whether it is the exact code behind `data/example.csv` is unverified, so do not call it "the original simulator"; its own code, keep changes there minimal and disclosed). Its saved topologies `SIMULATOR/data/configurations_AP_*.json` (80 MB each) and its `result/` folder are gitignored.
- `data_processing/simulator_runs/`: runs `SIMULATOR/main.py` once per run in a subprocess (temporary config via `SIM_CONFIG`; `config.json5` is never modified), merges the logs and splits them into worlds under `data/simulated/` (`python3 -m data_processing.simulator_runs`, `./run simulated`). Needs `simpy json5 skyfield pulp requests`. All runs replay one saved topology, and there are no visibility/position files, so `--real-units` does not apply. A third data source: never pool it with `data/worlds/` or `data/realistic/`. `tests/test_simulator_runs.py` covers it (the real-simulator class skips without the packages or topology files).
- `main.py`, `run` (launcher script), and `scripts/`: runners and helper scripts.
- `formula_io.py`: formulas as text (the notation `main.py` prints, with a parser) and as lossless JSON trees, and `FormulaLog`: with metrics on, `main.py` writes `<prefix>_formulas.jsonl` next to the metrics CSV (best formula whenever it changes and at each world change, every world with its seed). Reading trees needs `ExprNode.constValue` (bindings.cpp). Pure Python apart from `to_node`/`from_node`.
- `formula_test.py`: scores formulas (a run's, typed ones, baselines) on unseen worlds (from held-out simulation runs, `thesis/experiments/world_split.world_runs`, when the data has them) or visited ones with the run's settings, re-checks every logged measurement and flags formulas using excluded (leakage) inputs, with `--target-worlds-dir` scores them on another data source (the run's settings kept, refused when the target cannot rebuild them, the baselines always scored and compared world by world; `thesis/literature_notes.md` section 24; never pool its results with either source), reusing `main.load_world` and `main.make_fitness_evaluator`; writes JSON to `metrics/formula_tests/` for the app. Descriptive only (one run, no test). `tests/test_formula_io.py` and `tests/test_formula_test.py` cover both.
- `menu.py`: interactive menu (`./menu.py`, `--plain`, `--dry-run`) over all commands. It only builds, shows and runs commands. Its `SETTINGS` table must list every option of `main.py`: when you add, rename or change the default of a `main.py` option, update that table (`tests/test_menu.py` checks it).
- `app/`: desktop app (`python3 -m app`, `scripts/app.sh`, `app.cmd` on Windows): a local web server (standard library only, 127.0.0.1) serving the onboarding guide, a run configurator, live monitoring and analysis. It builds every command with the builders of `menu.py` and checks every value against `menu.SETTINGS`, so it never needs its own list of options. Jobs it starts are recorded in `metrics/app/`. `tests/test_app.py` covers it. When you add a job kind, add its builder to `menu.py`, its checks to `App.build` in `app/server.py`, and a test.
- `tests/`: unit tests.
- `scripts/check_bib.py`: checks `thesis/references.bib` and every citation of it (LaTeX `\cite`, `[key]` in code comments); `--online` compares DOIs with Crossref, `--doi` prints one record. Standard library only. `tests/test_check_bib.py` covers it.
- `.claude/`: Claude Code skills (`cite-verify`, `experiment-protocol`, `formalize`, `design-decision`), the `referee` subagent, and a Stop hook (`scripts/check_bib_hook.sh`) that runs the offline bibliography check.
- `metrics/` and `snapshots/`: run outputs (not tracked).

Coding conventions & constraints for AI changes
- Keep C++ ABI/API stable: avoid renaming public functions in `include/scheduler` without updating bindings.
- Limit changes in `bindings.cpp` to small, well-tested additions.
- Follow existing code style and minimal impact edits.
- Run the build after C++ changes and verify Python scripts still import `scheduler` successfully.

Testing & validation
- Unit tests live in `tests/`. Run them from the repo root after building: `python3 -m unittest discover -s tests -v`. Tests that need `data/worlds` are skipped when the data is absent.
- CI (`.github/workflows/ci.yml`) builds the extension and runs the same command on every push and pull request.
- Also validate behaviour changes by running small simulations and checking output in `metrics/` or console logs.
- When adding tests, prefer lightweight Python tests that import `scheduler` and run deterministic small snapshots built in code, so they also run without `data/`.

Reporting changes
- For every PR or patch, include:
	- a concise description of the change and rationale,
	- how it was tested locally (build commands + example run),
	- any backward-compatibility impacts.

If you are unsure
- Ask before making large API or algorithmic changes.
- When editing configuration files (CMakeLists, scripts), prefer minimal changes and explain the reason.

Contact points in the code (good start points)
- `data_processing/data_factory.py` — dataset generation and snapshots.
- `metrics_tracker.py` — metrics aggregation and saving.
- `bindings.cpp` — Python/C++ interface.

Safety and limits
- Do not upload data or metrics to external services from automated changes.
- Avoid long-running experiments without confirmation (they may be expensive).

Done: if you want, I can now run a build and a quick sample run to verify the environment.