import argparse
import random
from datetime import datetime
from typing import TypedDict

from scheduler import (SchedulerGP, FitnessEvaluator, SimulationSnapshot, buildTerminalRegistry,
                       ExprNode)
from formula_io import FormulaLog, from_node as formula_from_node, log_path as formula_log_path
from data_processing.data_factory import create_jobs_from_csv, create_satellites_from_csv
from data_processing.csv_preprocessing import load_world_paths
from metrics_tracker import GenerationMetrics, MetricsCollector
from snapshot_inspector import print_simulation_snapshot_summary, save_simulation_snapshot


class GAConfig(TypedDict):
    # GA parameters
    generations: int
    population_size: int
    max_depth: int
    hoist_rate: float
    convergence_threshold: int
    csv_row_limit: int
    # Opt-in refinements from the GP-for-scheduling literature (see the
    # LITERATURE NOTES in include/scheduler/*.h).  All default to the earlier
    # behaviour, so existing runs and the thesis experiments are unchanged.
    tournament_size: int
    initial_max_depth: int
    internal_crossover_bias: float
    clone_retries: int
    depth_aware_mutation: bool
    depth_aware_crossover: bool
    terminal_weighting: bool
    track_busy_until: bool
    fixed_bounds: bool
    # Weights of the fitness terms (completion ratio, response time, energy).
    weight_jobs: float
    weight_time: float
    weight_energy: float
    earliest_free_tie_break: bool
    prune_constant_terminals: bool
    hop_count_input: bool
    transfer_time_input: bool
    profile_inputs: bool
    estimated_transfer: bool
    real_units: bool
    dome_satellites: bool
    online_decoder: bool
    worlds_per_eval: int
    # Reproducibility: -1 = fresh randomness every run; >= 0 = deterministic
    # run (seeds both the C++ GP evolution and the Python world sampling).
    seed: int
    # Metrics
    metrics_dir: str
    metrics_prefix: str
    metrics_flush_every: int
    collect_metrics: bool
    # Snapshots
    inspect_snapshots: bool
    save_snapshots: bool
    snapshots_dir: str
    snapshots_prefix: str
    # Miscellaneous
    print_every: int
    # Synthetic demo data instead of data/worlds (data_processing/demo_data.py).
    # For demonstrations only: the numbers it produces mean nothing.
    demo: bool
    # Directory of pre-split worlds to train on.  The default is the real
    # simulator log; data_processing/realistic_trace writes its own worlds to
    # data/realistic/worlds (see runConfigurations/realistic.json).
    worlds_dir: str


# Where --demo writes its synthetic trace and worlds.  A module constant so the
# tests can point it at a temporary directory.
DEMO_DIR = "data/demo"

# Where data_processing/realistic_trace writes its worlds.  Never used unless
# --worlds-dir (or runConfigurations/realistic.json) names it; main.py only
# mentions it when the original data is missing.  A module constant so the
# tests can point it at a temporary directory.
REALISTIC_WORLDS_DIR = "data/realistic/worlds"


def default_config() -> GAConfig:
    return GAConfig(
        generations=200,
        population_size=100,
        max_depth=7,
        hoist_rate=0.05,
        convergence_threshold=10,
        csv_row_limit=100,
        tournament_size=5,
        initial_max_depth=-1,
        internal_crossover_bias=0.0,
        clone_retries=0,
        depth_aware_mutation=False,
        depth_aware_crossover=False,
        terminal_weighting=False,
        track_busy_until=False,
        fixed_bounds=False,
        weight_jobs=0.60,
        weight_time=0.25,
        weight_energy=0.15,
        earliest_free_tie_break=False,
        prune_constant_terminals=False,
        hop_count_input=False,
        transfer_time_input=False,
        profile_inputs=False,
        estimated_transfer=False,
        real_units=False,
        dome_satellites=False,
        online_decoder=False,
        worlds_per_eval=1,
        seed=-1,
        metrics_dir="metrics",
        metrics_prefix="",
        metrics_flush_every=1,
        collect_metrics=True,
        inspect_snapshots=False,
        save_snapshots=False,
        snapshots_dir="snapshots",
        snapshots_prefix="",
        print_every=50,
        demo=False,
        worlds_dir="data/worlds",
    )



#region ARGS
# No option carries an argparse default (argument_default=SUPPRESS): the parsed
# namespace then contains ONLY the options that were typed on the command line.
# That is what lets resolve_config() tell "--generations 200 was typed" from
# "--generations was left out", so a typed flag always beats the JSON file,
# even when its value equals the built-in default.  The built-in defaults live
# in one place, default_config().  Every option's dest is its GAConfig key.
parser = argparse.ArgumentParser(
    description="Run GP Scheduler",
    argument_default=argparse.SUPPRESS,
    epilog="Built-in defaults (overridden by -c FILE, then by the flags you type): "
           + ", ".join(f"{key}={value!r}" for key, value in default_config().items()),
)


#region GA parameters
parser.add_argument("--population", type=int, dest="population_size", help="Population size")
parser.add_argument("--generations", type=int, help="Number of generations")
parser.add_argument("--max-depth", type=int,
                    help="Maximum expression tree depth. Shallower trees are faster and simpler "
                         "(e.g. --max-depth 4). Max nodes ≈ 2^(depth+1), so depth 7 → ≤256 nodes.")
parser.add_argument("--hoist-rate", type=float,
                    help="Probability [0..1] that each new offspring undergoes a hoist mutation, "
                         "which replaces the whole tree with one of its own subtrees to fight bloat "
                         "(e.g. --hoist-rate 0.20 for aggressive pruning).")
parser.add_argument("--convergence-threshold", type=int, 
                    help="Number of generations without fitness improvement before regenerating satellites and jobs (G).")
parser.add_argument("--csv-row-limit", type=int,
                    help="Maximum number of rows to load from the CSV file for satellites and jobs. "
                         "Set to 0 or a negative number to load all rows (e.g. --csv-row-limit 50).")
parser.add_argument("--tournament-size", type=int,
                    help="Candidates per selection tournament (selection pressure). The papers use "
                         "7 (Sun 2024, Yang 2025) or 2 (Zhang & Yang 2025).")
parser.add_argument("--initial-max-depth", type=int,
                    help="Maximum depth of the initial random trees; -1 = same as --max-depth. "
                         "The papers start below the cap (e.g. 2-6 with a cap of 8 in Yang 2025) so "
                         "that crossover has room to grow trees.")
parser.add_argument("--internal-crossover-bias", type=float,
                    help="Probability [0..1] that a crossover point is an operator node rather than "
                         "a leaf. 0 = uniform over all nodes; Koza (1994) uses 0.9.")
parser.add_argument("--clone-retries", type=int,
                    help="Re-mutation attempts for an offspring identical to a parent or an elite "
                         "(structural proxy of the repetition test in Zhang & Yang 2025). 0 = off.")
parser.add_argument("--depth-aware-mutation", action=argparse.BooleanOptionalAction,
                    help="Subtree mutation grows the replacement within the depth left below the cap "
                         "instead of always at depth 3, so a mutation is never discarded for exceeding "
                         "--max-depth (Poli, Langdon & McPhee 2008, Sec. 11.3.2).")
parser.add_argument("--depth-aware-crossover", action=argparse.BooleanOptionalAction,
                    help="Draw the second crossover point among the nodes for which both children "
                         "respect --max-depth, so crossover never falls back to a copy of a parent "
                         "(Poli, Langdon & McPhee 2008, Sec. 11.3.2; Langdon 2000).")
parser.add_argument("--terminal-weighting", action=argparse.BooleanOptionalAction,
                    help="Adaptive terminal weighting for mutation: terminal probabilities follow the "
                         "maximum-likelihood fit to the best individuals (Yang et al. 2025, Sec. IV-D).")
parser.add_argument("--track-busy-until", action=argparse.BooleanOptionalAction,
                    help="Make the sat.cpuBusyUntil terminal live: the decoder writes each satellite's "
                         "next free minute into it (availability/queue-load feature of Zhang & Yang "
                         "2025 and Sun et al. 2024).")
parser.add_argument("--fixed-bounds", action=argparse.BooleanOptionalAction,
                    help="Fixed-bound fitness: divide response time and energy by per-world bounds "
                         "instead of the population's min and max, and charge every unscheduled job "
                         "the worst response (Marler & Arora 2004; Shabtay et al. 2013). The fitness "
                         "becomes absolute, so it is comparable across generations.")
parser.add_argument("--weight-jobs", type=float,
                    help="Fitness weight of the completion ratio (default 0.60).")
parser.add_argument("--weight-time", type=float,
                    help="Fitness weight of the response-time term (default 0.25); 0 removes the term.")
parser.add_argument("--weight-energy", type=float,
                    help="Fitness weight of the energy term (default 0.15); 0 removes the term. With "
                         "--online-decoder the fitness chosen is --fixed-bounds --weight-energy 0 "
                         "(thesis/literature_notes.md section 19).")
parser.add_argument("--earliest-free-tie-break", action=argparse.BooleanOptionalAction,
                    help="Decoder tie-break: among equally scored (job, satellite) pairs prefer the "
                         "satellite that is free earliest, instead of the lowest index. A rule that "
                         "ignores the satellite then spreads its jobs like list scheduling (Graham "
                         "1966) rather than queueing them on the first satellite.")
parser.add_argument("--prune-constant-terminals", action=argparse.BooleanOptionalAction,
                    help="Never draw terminals that are constant over every loaded world and not "
                         "updated by the decoder (e.g. sat.energyReserved, sat.loadRatio).")
parser.add_argument("--hop-count-input", action=argparse.BooleanOptionalAction,
                    help="Let formulas read job.numberOfHops. Off by default: the value is logged "
                         "only after a task has run, so a real scheduler could not know it "
                         "(information leakage, Kaufman et al. 2011).")
parser.add_argument("--transfer-time-input", action=argparse.BooleanOptionalAction,
                    help="Let formulas read job.transferTime. Off by default: the log records it "
                         "for the satellite another scheduler chose, and as 0 for a task that "
                         "scheduler rejected, so it gives away the outcome of that run (Kaufman et "
                         "al. 2011). The decoder still uses it as part of the job's duration.")
parser.add_argument("--profile-inputs", action=argparse.BooleanOptionalAction,
                    help="Let formulas read job.ram, sat.elevationAngle, sat.latency, sat.bandwidth, "
                         "sat.networkCapacity and sat.cpuCapacity, which the default loader builds "
                         "from logged outcomes, and sat.loadRatio (always 0). Off by default: the six "
                         "tell apart tasks the original run rejected and satellites it never used "
                         "(Kaufman et al. 2011). The decoder uses none of them. With --real-units "
                         "they always stay in (there five of them are constants).")
parser.add_argument("--estimated-transfer", action=argparse.BooleanOptionalAction,
                    help="Replace the logged transfer time by an estimate per (job, satellite) "
                         "pair, payload / link rate + propagation delay, from inputs known at "
                         "decision time (apart from the time conversion, taken from the world's "
                         "logged execution times): the decoder uses it in the duration, and formulas get "
                         "the input pair.transferEstimate. Off by default (logged model). "
                         "Modelling choice of this project (link rates drawn, not observed); "
                         "on the generated worlds it is in practice close to d = e, because the "
                         "time conversion (the slope of the execution-time rescaling) makes the "
                         "estimate far smaller than the execution time; see "
                         "thesis/literature_notes.md section 15.")
parser.add_argument("--real-units", action=argparse.BooleanOptionalAction,
                    help="Load each world with the values the trace contains instead of rescaled "
                         "ones: times in milliseconds, batteries and job energy in joules, the "
                         "sunset from visibility.csv next to the worlds directory, a deadline per "
                         "job, five parallel slots per satellite. Needs the energy columns of the "
                         "simulator's log (the generated worlds have them, the demo data does "
                         "not). Off by default. Use it with --online-decoder and "
                         "--estimated-transfer. See thesis/literature_notes.md section 17.")
parser.add_argument("--dome-satellites", action=argparse.BooleanOptionalAction,
                    help="With --real-units: a world's satellites are every satellite in view "
                         "during its window (visibility.csv), not only those the log names in "
                         "the window. Without it the candidates are selected by what the original "
                         "run did (a leak of its outcome into the problem instance). Off by "
                         "default. Another problem than without it: never pool the two. "
                         "Heuristic choice; see thesis/literature_notes.md section 22.")
parser.add_argument("--online-decoder", action=argparse.BooleanOptionalAction,
                    help="Dispatch jobs one by one in order of arrival instead of all at once at "
                         "the end of the window: the formula chooses the satellite, a satellite "
                         "runs several jobs at once, and a job that would miss its deadline, the "
                         "sunset or the battery everywhere is rejected. The share of scheduled "
                         "jobs is then the task success rate. Off by default (batch decoder). "
                         "See thesis/literature_notes.md section 17.")
parser.add_argument("--worlds-per-eval", type=int,
                    help="Number of worlds each individual is scored on per generation (pooled). "
                         "The papers score every individual on several instances (5 in Yang 2025, "
                         "100 simulations in Zhang & Yang 2025). 1 = a single world, as before.")
parser.add_argument("--seed", type=int,
                    help="Random seed for reproducible runs (seeds both the C++ evolution and the "
                         "Python world sampling). -1 (default) uses fresh randomness every run.")
#endregion



#region Metrics
parser.add_argument("--metrics-dir", type=str,
                    help="Directory where metrics artifacts are written.")
parser.add_argument("--metrics-prefix", type=str,
                    help="Output prefix for metrics files. Defaults to a timestamp.")
parser.add_argument("--metrics-flush-every", type=int,
                    help="How often (in generations) to refresh the NumPy metrics dump.")
parser.add_argument("--disable-metrics", action="store_false", dest="collect_metrics",
                    help="Disable metrics collection and graph generation.")
parser.add_argument("--enable-metrics", action="store_true", dest="collect_metrics",
                    help="Enable metrics collection even if the run configuration turns it off "
                         "(runConfigurations/default.json does).")
#endregion



#region Snapshots
parser.add_argument("--inspect-snapshots", action=argparse.BooleanOptionalAction,
                    help="Print readable summaries for initial/reset/final simulation snapshots.")
parser.add_argument("--save-snapshots", action=argparse.BooleanOptionalAction,
                    help="Persist inspected snapshots as JSON files.")
parser.add_argument("--snapshots-dir", type=str,
                    help="Directory where snapshot JSON files are written.")
parser.add_argument("--snapshots-prefix", type=str,
                    help="Output prefix for snapshot JSON files. Defaults to a timestamp.")
#endregion


#region Miscellaneous
parser.add_argument("--no-start-prompt", action="store_true",
                    help="Start immediately without waiting for Enter.")
parser.add_argument("--print-every", type=int, help="Print progress every N generations")
parser.add_argument("--demo", action=argparse.BooleanOptionalAction,
                    help="Train on SYNTHETIC demo worlds written to data/demo/ instead of "
                         "data/worlds/, so the program runs without the real simulation log. "
                         "For demonstrations only: the results mean nothing "
                         "(see data_processing/demo_data.py). './run demo' uses it.")
parser.add_argument("--worlds-dir", type=str,
                    help="Directory of pre-split worlds to train on (world_*.csv + manifest.json). "
                         "Default data/worlds, the real simulator log. Use data/realistic/worlds "
                         "for the worlds written by 'python3 -m data_processing.realistic_trace' "
                         "('./run realistic' does).")
#endregion


#region Config file
parser.add_argument("-c", "--config", type=str,
                    help="Name of a run configuration (without extension) in the runConfigurations/ "
                         "directory, e.g. '--config default' loads runConfigurations/default.json. "
                         "Known keys override the built-in defaults; unrecognized keys are ignored. "
                         "Explicit CLI flags always take precedence over the JSON values.")
#endregion
#endregion



#region Configuration layering
def resolve_config(argv=None, config_dir: str = "runConfigurations"):
    """Builds the run configuration: built-in defaults, then the JSON file
    named by -c/--config, then the flags typed on the command line.

    Returns ``(config, start_prompt)``; ``start_prompt`` is False when
    --no-start-prompt was given.

    A flag overrides the file whenever it was TYPED, whatever its value.
    (The previous version compared each value with its argparse default and so
    ignored a typed flag that happened to equal the default: with
    ``-c default --generations 200`` the file's 5000 won.)  Boolean options
    come in pairs (``--fixed-bounds`` / ``--no-fixed-bounds``,
    ``--enable-metrics`` / ``--disable-metrics``) so that a value the file sets
    to true can also be switched off from the command line.

    ``argv`` and ``config_dir`` exist for the tests; main() uses sys.argv and
    the runConfigurations/ directory.
    """
    import json
    import os

    typed = vars(parser.parse_args(argv))      # only what was typed, see the parser
    known_keys = set(GAConfig.__annotations__)

    config = default_config()

    config_name = typed.get("config")
    if config_name is not None:
        config_path = os.path.join(config_dir, f"{config_name}.json")
        with open(config_path) as f:
            json_data = json.load(f)
        for key, value in json_data.items():
            if key in known_keys:
                config[key] = value   # type: ignore[literal-required]
        print(f"Loaded run configuration: {config_path}")

    for key, value in typed.items():
        if key in known_keys:
            config[key] = value       # type: ignore[literal-required]

    return config, not typed.get("no_start_prompt", False)
#endregion



#region Main loop
# Six inputs the default loader builds from the log's outcomes (queue length,
# transfer and execution times of the original run), plus sat.loadRatio, which
# is always 0; see excluded_terminal_indices.
PROFILE_INPUTS = ("job.ram", "sat.elevationAngle", "sat.latency", "sat.bandwidth",
                  "sat.networkCapacity", "sat.cpuCapacity", "sat.loadRatio")


def excluded_terminal_indices(hop_count_input: bool = False, constant=(),
                              transfer_time_input: bool = False,
                              estimated_transfer: bool = False,
                              profile_inputs: bool = False,
                              real_units: bool = False) -> list:
    """Registry indices the GP must never draw.

    Two inputs are left out unless asked for, because they are outcomes of the
    run that produced the log, not facts known when the formula decides
    [kaufman2011leakage]:

    * job.numberOfHops counts the route of a task's result after another
      scheduler has run it.
    * job.transferTime is the time to send the payload to the satellite that
      scheduler chose, and 0 for a task it rejected (thesis/literature_notes.md
      section 14).  The decoder still adds it to the job's duration: only the
      formula's view of it is removed.  Heuristic choice (the leakage
      principle transferred from supervised learning), see
      thesis/literature_notes.md section 14; on generated data it lowered
      mean completion (0.259 to 0.244, 20 seeds).

    pair.transferEstimate, the per-pair estimate of --estimated-transfer, is
    left out unless that model is on: formulas see it only when the decoder
    uses the same quantity (literature_notes.md section 15).  It is the last
    registry entry, so leaving it out draws terminals exactly as before it
    existed.

    The seven PROFILE_INPUTS are left out unless --profile-inputs is given.
    The default loader (data_factory.py) builds six of them from logged
    outcomes, so they tell apart the tasks the original run rejected and the
    satellites it never used (audit: thesis/experiments/results_noprofile_realistic/);
    sat.loadRatio is always 0 (nothing fills Satellite::tasks) and divides by
    sat.cpuCapacity.  The decoder uses none of them.  With --real-units they
    stay in: real_units.py draws bandwidth, takes the elevation from the
    geometry and sets the other five to constants.
    Heuristic choice, see thesis/literature_notes.md section 20
    [kaufman2011leakage].

    The flags default to False, i.e. "left out", as in default_config().
    Every input stays in the registry, so the indices of the other terminals
    do not move.  ``constant`` are further indices to leave out
    (--prune-constant-terminals).
    """
    excluded = set(constant)
    names = [t.name for t in buildTerminalRegistry()]
    if not hop_count_input:
        excluded.add(names.index("job.numberOfHops"))
    if not transfer_time_input:
        excluded.add(names.index("job.transferTime"))
    if not profile_inputs and not real_units:
        excluded.update(names.index(n) for n in PROFILE_INPUTS)
    if not estimated_transfer:
        excluded.add(names.index("pair.transferEstimate"))
    return sorted(excluded)


# The three helpers below are what run_genetic_algorithm uses to build the
# worlds and the evaluator.  They are module level so that formula_test.py
# rebuilds a world of a run, and scores a formula, exactly as training did.
def real_units_context(world_paths, worlds_dir: str, demo: bool, pair_delay: bool = True,
                       dome_satellites: bool = False) -> dict:
    """What --real-units reads once for the whole data set (literature_notes.md
    sections 17 and 18): the CPU power, the visibility file, the battery
    timeline and, with ``pair_delay``, the geometry for a propagation delay
    per (job, satellite) pair (None when the data set has no positions.csv and
    entry_points.csv: every pair then gets the constant delay).
    ``dome_satellites``: the satellites of a world are those in view during
    its window (section 22), which needs the visibility file.
    Raises data_processing.real_units.RealUnitsError or FileNotFoundError."""
    from data_processing import real_units as real_units_loader
    cpu_power = real_units_loader.estimate_cpu_power_w(world_paths)
    visibility = None if demo else real_units_loader.Visibility.for_worlds_dir(worlds_dir)
    batteries = real_units_loader.BatteryTimeline.from_worlds(
        world_paths, visibility.run_starts if visibility is not None else None)
    geometry = (real_units_loader.Geometry.for_worlds_dir(worlds_dir)
                if pair_delay and not demo else None)
    if dome_satellites and visibility is None:
        raise real_units_loader.RealUnitsError(
            "--dome-satellites takes the satellites from visibility.csv, and there is none "
            "next to the worlds directory (data_processing.realistic_trace writes it).")
    return {"cpu_power_w": cpu_power, "visibility": visibility, "batteries": batteries,
            "geometry": geometry, "satellites": "dome" if dome_satellites else "named"}


def load_world(world_path: str, job_limit: int, world_seed: int, real: dict = None):
    """(satellites, jobs, minute, energy rate) of one world file.

    ``world_seed`` draws the satellites (and samples rows); ``real`` is the
    real_units_context() of --real-units, None for the rescaled loader.
    """
    # A non-positive limit means "load the whole world" (matches the
    # --csv-row-limit help text); pre-split worlds are small by design.
    effective_limit = job_limit if (job_limit and job_limit > 0) else None
    if real is not None:
        from data_processing import real_units as real_units_loader
        try:
            world = real_units_loader.load_real_world(
                world_path, limit=effective_limit, cpu_power_w=real["cpu_power_w"],
                visibility=real["visibility"], seed=world_seed, batteries=real["batteries"],
                geometry=real.get("geometry"), satellites=real.get("satellites", "named"))
        except real_units_loader.RealUnitsError as error:
            raise SystemExit(f"--real-units: {error}")
        return world.satellites, world.jobs, world.minute, world.energy_rate
    # Jobs first: arrivals are relative (earliest task at minute 0), so the
    # snapshot's "now" is derived from them rather than fixed in advance.
    jobs_local = create_jobs_from_csv(
        world_path,
        limit=effective_limit,
        random_sample=False,
        sample_seed=world_seed,
    )
    # Evaluate at the end of the arrival window so every task has already
    # arrived (the evaluator drops jobs whose arrivalTime exceeds the
    # snapshot minute).  Response time stays = completion - arrivalTime.
    minute = float(max((job.arrivalTime for job in jobs_local), default=0))
    satellites_local = create_satellites_from_csv(
        world_path,
        limit=effective_limit,
        seed=world_seed,
        random_sample=False,
        sample_seed=world_seed,
        snapshot_minute=minute,
    )
    # Energy rate 1 per time unit: the rescaled worlds have no physical unit.
    return satellites_local, jobs_local, minute, 1.0


DEFAULT_FITNESS_WEIGHTS = (0.60, 0.25, 0.15)      # FitnessEvaluator's own defaults


def check_fitness_weights(weights) -> tuple:
    """The three fitness weights (jobs, time, energy) as floats; SystemExit if
    one is negative or not finite, or if all are 0."""
    try:
        weights = tuple(float(w) for w in weights)
    except (TypeError, ValueError):
        raise SystemExit("--weight-jobs, --weight-time, --weight-energy: each weight must be a "
                         f"number (got {tuple(weights)}).") from None
    if len(weights) != 3 or not all(0.0 <= w < float("inf") for w in weights) or sum(weights) == 0.0:
        raise SystemExit("--weight-jobs, --weight-time, --weight-energy: each weight must be a "
                         f"number >= 0 and not all three may be 0 (got {weights}).")
    return weights


def online_fitness_is_the_chosen_one(fixed_bounds: bool, weights) -> bool:
    """Whether a run's fitness is the one chosen for the online decoder: fixed
    bounds, completion ratio AND response time, no energy term (heuristic
    choice, thesis/literature_notes.md section 19).  The completion ratio alone
    (weights 1/0/0) is the comparison arm, not the chosen fitness."""
    return bool(fixed_bounds) and weights[0] > 0 and weights[1] > 0 and weights[2] == 0


def make_fitness_evaluator(track_busy_until: bool = False, fixed_bounds: bool = False,
                           earliest_free_tie_break: bool = False,
                           estimated_transfer: bool = False,
                           online_decoder: bool = False,
                           fitness_weights=None) -> FitnessEvaluator:
    """The evaluator with the decoder options of a run.

    Each option is set only when requested, so a `scheduler` binary built
    before the option existed still runs the default mode (it raises
    AttributeError only if the option is asked for).
    """
    fitness_evaluator = FitnessEvaluator(buildTerminalRegistry())
    if track_busy_until:
        fitness_evaluator.trackBusyUntil = True
    if fixed_bounds:
        # Opt-in, see the "Fixed-bound normalisation" note in
        # include/scheduler/fitness_evaluator.h.
        fitness_evaluator.fixedBounds = True
    if earliest_free_tie_break:
        # Opt-in decoder tie-break, see FitnessEvaluator::earliestFreeTieBreak.
        fitness_evaluator.earliestFreeTieBreak = True
    if estimated_transfer:
        # Opt-in per-pair transfer-time estimate, see
        # FitnessEvaluator::estimatedTransfer.
        fitness_evaluator.estimatedTransfer = True
    if online_decoder:
        # Opt-in online decoder, see FitnessEvaluator::onlineDecoder and
        # thesis/literature_notes.md section 17.
        fitness_evaluator.onlineDecoder = True
    if fitness_weights is not None and tuple(fitness_weights) != DEFAULT_FITNESS_WEIGHTS:
        (fitness_evaluator.weightJobs, fitness_evaluator.weightTime,
         fitness_evaluator.weightEnergy) = check_fitness_weights(fitness_weights)
    return fitness_evaluator


def run_genetic_algorithm(config: GAConfig):
    generations        = config["generations"]
    population_size    = config["population_size"]
    max_depth          = config["max_depth"]
    hoist_rate         = config["hoist_rate"]
    convergence_threshold = config["convergence_threshold"]
    csv_row_limit      = config["csv_row_limit"]
    tournament_size    = config["tournament_size"]
    initial_max_depth  = config["initial_max_depth"]
    internal_crossover_bias = config["internal_crossover_bias"]
    clone_retries      = config["clone_retries"]
    depth_aware_mutation  = config["depth_aware_mutation"]
    depth_aware_crossover = config["depth_aware_crossover"]
    terminal_weighting = config["terminal_weighting"]
    track_busy_until   = config["track_busy_until"]
    fixed_bounds       = config["fixed_bounds"]
    fitness_weights    = check_fitness_weights(
        (config["weight_jobs"], config["weight_time"], config["weight_energy"]))
    earliest_free_tie_break = config["earliest_free_tie_break"]
    estimated_transfer = config["estimated_transfer"]
    real_units         = config["real_units"]
    dome_satellites    = config["dome_satellites"]
    online_decoder     = config["online_decoder"]
    prune_constant_terminals = config["prune_constant_terminals"]
    worlds_per_eval    = max(1, config["worlds_per_eval"])
    seed               = config["seed"]
    metrics_dir        = config["metrics_dir"]
    metrics_prefix     = config["metrics_prefix"]
    metrics_flush_every = config["metrics_flush_every"]
    collect_metrics    = config["collect_metrics"]
    inspect_snapshots  = config["inspect_snapshots"]
    save_snapshots     = config["save_snapshots"]
    snapshots_dir      = config["snapshots_dir"]
    snapshots_prefix   = config["snapshots_prefix"]
    print_every        = config["print_every"]

    if generations <= 0:
        print("No generations requested; nothing to optimize.")
        return



    #region > Initialization
    # Pre-processed worlds: one CSV per simulation time window, with arrival
    # times already normalized relatively (see data_processing.csv_preprocessing).
    # Each GA "world reset" advances to the next world so the population faces a
    # genuinely different scenario rather than a re-sample of a single CSV.
    if config["demo"]:
        from data_processing.demo_data import prepare_demo_worlds
        world_paths = [str(path) for path in prepare_demo_worlds(DEMO_DIR)]
        print("=" * 72)
        print(f"DEMO MODE: {len(world_paths)} SYNTHETIC world(s) written to {DEMO_DIR}/.")
        print("The pipeline is the real one, the data is a toy: do not report or")
        print("compare these numbers (see data_processing/demo_data.py).")
        print("=" * 72)
    elif world_paths := [str(path) for path in load_world_paths(config["worlds_dir"])]:
        print(f"Loaded {len(world_paths)} pre-processed world(s) from {config['worlds_dir']}/.")
    elif config["worlds_dir"] != default_config()["worlds_dir"]:
        # A worlds directory was asked for by name: do not fall back silently
        # to another data set.
        raise SystemExit(
            f"No worlds found in {config['worlds_dir']}/ (no manifest.json or world_*.csv).\n"
            "To generate realistic worlds from real Starlink orbits run\n"
            "    python3 -m data_processing.realistic_trace --download\n"
            "(see 'Realistic data' in readme.md).")
    else:
        world_paths = ["data/example.csv"]
        # data/ is not in the repository (.gitignore), so on a fresh clone
        # neither exists.  Say so, instead of failing later with a bare
        # FileNotFoundError from the CSV loader.
        from pathlib import Path
        if not (Path(__file__).resolve().parent / world_paths[0]).is_file():
            # Generated worlds are never used unless asked for (they are not
            # the original data), but say that they are there, or how to get
            # them, instead of leaving the reader with no way forward.
            generated = load_world_paths(REALISTIC_WORLDS_DIR)
            if generated:
                alternative = (
                    f"\n\nWithout the original trace: {len(generated)} GENERATED world(s) are in "
                    f"{REALISTIC_WORLDS_DIR}/.\nTrain on them by adding\n"
                    f"    --worlds-dir {REALISTIC_WORLDS_DIR}\n"
                    "to your command, or with  ./run realistic --no-start-prompt\n"
                    "They are generated data, not the original log: say so with any result.")
            else:
                alternative = (
                    "\n\nWithout the original trace, generate realistic worlds from real "
                    "Starlink orbits:\n"
                    "    python3 -m data_processing.realistic_trace --download\n"
                    f"then add  --worlds-dir {REALISTIC_WORLDS_DIR}  to your command "
                    "(see 'Realistic data' in readme.md).")
            raise SystemExit(
                "No data found: neither data/worlds/ nor data/example.csv exists.\n"
                "The simulation trace is not stored in the repository. Copy it to "
                "data/example.csv, then run\n"
                "    python3 -m data_processing.csv_preprocessing.world_splitter\n"
                "to create data/worlds/ (see the Data section of readme.md)." + alternative)
        print("No pre-processed worlds in data/worlds/; falling back to "
              "data/example.csv. Run "
              "`python -m data_processing.csv_preprocessing.world_splitter` "
              "to generate worlds.")

    def select_world_path(world_index: int) -> str:
        return world_paths[world_index % len(world_paths)]

    # Real units (thesis/literature_notes.md section 17): one CPU power and one
    # visibility file for the whole data set, read once.
    real_context = None
    if dome_satellites and not real_units:
        raise SystemExit("--dome-satellites needs --real-units: the rescaled loader has no "
                         "visibility file to take the satellites from.")
    if real_units:
        from data_processing import real_units as real_units_loader
        try:
            # Batteries at the start of each window come from the whole run.
            # The per-pair delay belongs to the estimated transfer model: without
            # it the decoder never reads Job.linkDelays, so the geometry is not loaded.
            real_context = real_units_context(world_paths, config["worlds_dir"], config["demo"],
                                              pair_delay=bool(estimated_transfer),
                                              dome_satellites=bool(dome_satellites))
        except (real_units_loader.RealUnitsError, FileNotFoundError) as error:
            raise SystemExit(f"--real-units: {error}")
        print(f"REAL UNITS: times in milliseconds, energy in joules; CPU power "
              f"{real_context['cpu_power_w']:.0f} J/s estimated from the log; sunset "
              + ("from visibility.csv." if real_context["visibility"] is not None
                 else "NOT modelled (no visibility.csv next to the worlds directory)."))
        print("  Satellites of a world: "
              + ("every satellite in view during its window (visibility.csv), whether the log "
                 "names it or not (--dome-satellites; another problem than without it, never "
                 "pool the two; thesis/literature_notes.md section 22)."
                 if dome_satellites else
                 "those the log names in the window, so the candidates depend on what the "
                 "original run did there; --dome-satellites takes every satellite in view "
                 "instead (thesis/literature_notes.md section 22)."))
        if estimated_transfer:
            print("  Propagation delay: "
                  + ("per (job, satellite) pair, the distance from the job's access point "
                     "over c (positions.csv, entry_points.csv); only satellites within 659 km "
                     "of the access point are offered the job, and never the access point "
                     "itself (link rule 'neighbours', thesis/literature_notes.md section 18)."
                     if real_context["geometry"] is not None
                     else "one constant, 2.2 ms (659 km), for every pair: an upper value. The "
                          "data set has no positions.csv / entry_points.csv; generate it again "
                          "to get them."))
        if not estimated_transfer:
            print("  Note: without --estimated-transfer the duration uses the logged transfer "
                  "time, an outcome of the original run.")
        if not online_decoder:
            print("  Note: without --online-decoder every job waits for the end of the 10 s "
                  "window, and deadlines are ignored.")
    elif online_decoder:
        print("ONLINE DECODER on rescaled data: jobs have no deadline and satellites one slot. "
              "Use --real-units for the trace's values.")

    initial_job_limit = csv_row_limit
    current_minute = 0.0
    world_rng = random.Random(seed if seed >= 0 else None)
    snapshot_prefix_value = snapshots_prefix.strip() or datetime.now().strftime("snapshot_%Y%m%d_%H%M%S")

    def inspect_snapshot(active_snapshot: SimulationSnapshot, generation: int, reset_count: int, label: str):
        if not (inspect_snapshots or save_snapshots):
            return

        print(f"\n[{label}]")
        if inspect_snapshots:
            print_simulation_snapshot_summary(active_snapshot)

        if save_snapshots:
            snapshot_path = save_simulation_snapshot(
                active_snapshot,
                output_dir=snapshots_dir,
                prefix=snapshot_prefix_value,
                generation=generation,
                reset_count=reset_count,
            )
            print(f"Snapshot JSON: {snapshot_path}")

    def build_world(world_path: str, job_limit: int):
        world_seed = world_rng.randrange(0, 2_147_483_647)
        satellites_local, jobs_local, minute, rate = load_world(
            world_path, job_limit, world_seed, real_context)
        return satellites_local, jobs_local, minute, world_seed, rate

    # (world file index, path, seed) of the worlds of the last build_snapshots
    # call, for the formula log.
    built_worlds = []

    def build_snapshots(first_world_index: int):
        """Builds the `worlds_per_eval` snapshots that the population is scored on.

        Papers never score an individual on a single instance: Yang et al. 2025
        draw 5 training instances per individual per generation (Sec. V-A,
        thesis Sec. 3.3.1) and Zhang & Yang 2025 average 100 simulations per
        individual (Sec. 4.1).  With one world the GP can overfit that world's
        quirks (the convergence-triggered rotation below only limits this
        across time); several worlds at once do it within a generation.
        Consecutive worlds are used so that a reset moves to fresh ones.
        """
        built = []
        built_worlds.clear()
        for k in range(worlds_per_eval):
            path_k = select_world_path(first_world_index + k)
            sats_k, jobs_k, minute_k, seed_k, rate_k = build_world(path_k, initial_job_limit)
            built.append((sats_k, jobs_k, minute_k,
                          SimulationSnapshot(minute_k, sats_k, jobs_k, rate_k)))
            built_worlds.append(((first_world_index + k) % len(world_paths), path_k, seed_k))
        return built

    world_pool = build_snapshots(0)
    satellites, jobs, current_minute, snapshot = world_pool[0]
    snapshots = [entry[3] for entry in world_pool]

    # The evaluator is built first because it also tells the GP which terminals
    # are dead (constant in every world), see include/scheduler/registry.h.
    fitness_evaluator = make_fitness_evaluator(
        track_busy_until=track_busy_until, fixed_bounds=fixed_bounds,
        earliest_free_tie_break=earliest_free_tie_break,
        estimated_transfer=estimated_transfer, online_decoder=online_decoder,
        fitness_weights=fitness_weights)
    if fitness_weights != DEFAULT_FITNESS_WEIGHTS:
        print("  Fitness weights (jobs/time/energy): "
              + "/".join(f"{w:g}" for w in fitness_weights) + ".")
    if online_decoder:
        if online_fitness_is_the_chosen_one(fixed_bounds, fitness_weights):
            print("  Fitness: success rate and response time with fixed bounds, no energy term. "
                  "This is the fitness chosen for the online decoder, a heuristic choice. In "
                  "one experiment on five folds of generated data the success rate alone "
                  "(--weight-jobs 1 --weight-time 0) tended to reach a higher test success rate; "
                  "weak evidence (thesis/literature_notes.md section 19).")
        else:
            print("  Note: this is NOT the fitness chosen for the online decoder. An energy term "
                  "falls whenever one more job is accepted, and on generated data the "
                  "population-relative default often ranked first a random formula that accepts "
                  "fewer jobs than the best one available. Chosen: --fixed-bounds "
                  "--weight-energy 0, as in the configuration realistic-online "
                  "(thesis/literature_notes.md section 19).")
        print("  Note: the online decoder is NOT a validated training setup yet. In the one GP "
              "experiment with it no fitness gave a rule better on average than the hand-written 'most "
              "energy left', and the success rate depends on a modelling decision: a job "
              "goes only to the neighbours of its access point (thesis/literature_notes.md "
              "sections 17 and 18). Use it to explore, not for results.")

    constant_terminals = []
    if prune_constant_terminals:
        # A terminal is excluded only if it is constant in *all* loaded worlds
        # (intersection): one that varies somewhere may still carry signal.
        per_world = [set(fitness_evaluator.constant_terminals(sn)) for sn in snapshots]
        constant_terminals = sorted(set.intersection(*per_world))
        names = [t.name for t in buildTerminalRegistry()]
        print("Excluding constant terminals: "
              + (", ".join(names[i] for i in constant_terminals) or "none"))
    excluded_terminals = excluded_terminal_indices(config["hop_count_input"], constant_terminals,
                                                   transfer_time_input=config["transfer_time_input"],
                                                   estimated_transfer=estimated_transfer,
                                                   profile_inputs=config["profile_inputs"],
                                                   real_units=real_units)

    # Only options that differ from the C++ defaults are passed on.  With the
    # hop count and transfer time left out (the default here) excludedTerminals is always one of
    # them, so a `scheduler` binary built before that argument existed must be
    # rebuilt.
    gp_options = {}
    if tournament_size != 5:           gp_options["tournamentSize"] = tournament_size
    if initial_max_depth >= 0:         gp_options["initialMaxDepth"] = initial_max_depth
    if internal_crossover_bias > 0:    gp_options["internalCrossoverBias"] = internal_crossover_bias
    if clone_retries > 0:              gp_options["cloneRetries"] = clone_retries
    if depth_aware_mutation:           gp_options["depthAwareMutation"] = True
    if depth_aware_crossover:          gp_options["depthAwareCrossover"] = True
    if terminal_weighting:             gp_options["terminalWeighting"] = True
    if excluded_terminals:             gp_options["excludedTerminals"] = excluded_terminals

    genetic_algorithm = SchedulerGP(satellites, jobs, seed=seed)
    genetic_algorithm.initialize(populationSize=population_size, maxDepth=max_depth,
                                 hoistRate=hoist_rate, **gp_options)
    inspect_snapshot(snapshot, generation=0, reset_count=0, label="Initial simulation snapshot")
    last_evaluation_snapshot = None
    metrics_collector = None
    if collect_metrics:
        run_prefix = metrics_prefix.strip() or datetime.now().strftime("ga_%Y%m%d_%H%M%S")
        metrics_collector = MetricsCollector(metrics_dir, run_prefix, metrics_flush_every)
    # The formula log (formula_io.FormulaLog) goes with the metrics: the best
    # formula whenever it changes and at every world change, and the worlds
    # with their seeds, so formula_test.py can score those formulas again.
    formula_log = None
    terminal_names = [t.name for t in buildTerminalRegistry()]
    if metrics_collector is not None:
        if hasattr(ExprNode(), "constValue"):
            formula_log = FormulaLog(
                formula_log_path(metrics_collector.csv_path),
                {"worlds_dir": config["worlds_dir"], "demo": bool(config["demo"]),
                 "world_files": len(world_paths), "worlds_per_eval": worlds_per_eval,
                 "csv_row_limit": csv_row_limit, "seed": seed,
                 "real_units": bool(real_units), "online_decoder": bool(online_decoder),
                 "dome_satellites": bool(dome_satellites),
                 "pair_delay": bool(real_context and real_context.get("geometry") is not None),
                 "estimated_transfer": bool(estimated_transfer),
                 "fixed_bounds": bool(fixed_bounds), "track_busy_until": bool(track_busy_until),
                 "fitness_weights": list(fitness_weights),
                 "earliest_free_tie_break": bool(earliest_free_tie_break),
                 "terminals": terminal_names,
                 # The inputs this run's GP could not draw (leakage, constants):
                 # formula_test.py flags a typed formula or baseline that uses one.
                 "excluded_terminals": [terminal_names[i] for i in excluded_terminals]})
            for slot, (file_index, path, world_seed) in enumerate(built_worlds):
                formula_log.world(0, slot, file_index, path, world_seed)
        else:
            print("Formula log: not written, the `scheduler` module predates "
                  "ExprNode.constValue. Rebuild it to record the formulas.")

    best_overall_fitness = float('-inf')
    best_world_fitness = float('-inf')
    generations_without_improvement = 0
    total_resets = 0
    #endregion



    #region > Evolution loop
    for generation in range(generations):
        


        #region >> Evaluation
        # Evaluare fitness of population by scheduling tasks
        population = genetic_algorithm.getPopulation()
        if len(snapshots) == 1:
            fitness_evaluator.evaluate(population, snapshot)
        else:
            fitness_evaluator.evaluate_many(population, snapshots)
        # Raw per-generation metrics below are reported on the first world only.
        evaluation_snapshot = snapshot
        last_evaluation_snapshot = evaluation_snapshot
        #endregion



        #region >> Convergence
        # NOTE: fitness is population-relative (penalties are normalised across
        # the current population) and world-dependent, so best_overall_fitness
        # is only an informational indicator across world resets; the actual
        # convergence decision uses best_world_fitness, which resets per world.
        # With --fixed-bounds the fitness is absolute within a world set, so
        # "no new best for G generations" is then an exact stagnation test.
        current_best = max(population, key=lambda ind: ind.fitness)
        if current_best.fitness > best_overall_fitness:
            print(f"New best overall fitness: {current_best.fitness:.4f} (previous: {best_overall_fitness:.4f})")
            best_overall_fitness = current_best.fitness
        
        if current_best.fitness > best_world_fitness:
            print(f"New best fitness in world: {current_best.fitness:.4f} (previous: {best_world_fitness:.4f})")
            best_world_fitness = current_best.fitness
            generations_without_improvement = 0
        else:
            generations_without_improvement += 1

        world_reset = 0
        if generations_without_improvement >= convergence_threshold:
            # Regenerate the world.  Stagnation-triggered rotation is this
            # project's version of the "rotation" instance-sampling strategy
            # that Yang (2025, thesis Sec. 3.6) calls the default in GPHH; the
            # thesis devotes Chapter 4 to comparing it with other strategies.
            print(f"Convergence detected after {generations_without_improvement} generations without improvement. Regenerating satellites and jobs...")
            first_next = (total_resets + 1) * worlds_per_eval
            world_pool = build_snapshots(first_next)
            satellites, jobs, current_minute, snapshot = world_pool[0]
            snapshots = [entry[3] for entry in world_pool]
            print(f"Loaded {len(world_pool)} world(s) starting at "
                  f"'{select_world_path(first_next)}' for reset.")
            total_resets += 1
            inspect_snapshot(
                snapshot,
                generation=generation + 1,
                reset_count=total_resets,
                label=f"World reset #{total_resets} at generation {generation + 1}",
            )
            best_world_fitness = float('-inf')
            generations_without_improvement = 0
            world_reset = 1
            if formula_log is not None:
                for slot, (file_index, path, world_seed) in enumerate(built_worlds):
                    formula_log.world(total_resets, slot, file_index, path, world_seed)
        #endregion



        #region >> Metrics 
        if metrics_collector is not None:
            fitness_values = [individual.fitness for individual in population]
            mean_fitness = sum(fitness_values) / len(fitness_values)
            variance = sum((value - mean_fitness) ** 2 for value in fitness_values) / len(fitness_values)
            ratio, resp, energy = fitness_evaluator.evaluate_single(current_best, evaluation_snapshot)

            metrics_collector.record(
                GenerationMetrics(
                    generation=generation + 1,
                    best_fitness=current_best.fitness,
                    mean_fitness=mean_fitness,
                    fitness_std=variance ** 0.5,
                    best_completion_ratio=ratio,
                    best_mean_response=resp,
                    best_energy=energy,
                    jobs_in_snapshot=len(evaluation_snapshot.jobs),
                    satellites_in_snapshot=len(evaluation_snapshot.satellites),
                    stagnation_generations=generations_without_improvement,
                    world_reset=world_reset,
                )
            )
            if formula_log is not None:
                # Before solveNextGeneration(): current_best refers into the
                # population, which that call replaces.  At a world change the
                # formula is also measured on the new world (`snapshot` is
                # already the new one), before the population adapts to it.
                next_metrics = (fitness_evaluator.evaluate_single(current_best, snapshot)
                                if world_reset else None)
                formula_log.best(generation + 1, total_resets - world_reset,
                                 current_best.fitness,
                                 formula_from_node(current_best.tree, terminal_names),
                                 (ratio, resp, energy), bool(world_reset), next_metrics)
        #endregion



        #region >> Logs
        if print_every > 0 and ((generation + 1) % print_every == 0 or generation == generations - 1):
            print("SCHEDULE SNAPSHOT " + "-" * 50)
            genetic_algorithm.printSchedule()
            if hasattr(genetic_algorithm, "structuralDiversity"):
                print(f"Structural diversity: {genetic_algorithm.structuralDiversity():.2f}")
            print("\n")
        #endregion



        #region >> Evolution
        # Evolve the population
        if generation < generations - 1:
            genetic_algorithm.solveNextGeneration()
        #endregion
    #endregion



    #region > Post-evolution analysis
    # After evolution: inspect the winner
    best = max(genetic_algorithm.getPopulation(), key=lambda ind: ind.fitness)
    ratio, resp, energy = fitness_evaluator.evaluate_single(best, last_evaluation_snapshot)
    if real_units:
        print(f"Jobs scheduled: {ratio:.0%}  |  Mean response: {resp:.1f} ms  |  Energy: {energy:.1f} J")
    else:
        print(f"Jobs scheduled: {ratio:.0%}  |  Mean response: {resp:.1f} min  |  Energy: {energy:.1f} Wmin")
    if config["demo"]:
        print("(DEMO MODE: synthetic data. These numbers show that the pipeline works, "
              "nothing more.)")
    inspect_snapshot(
        last_evaluation_snapshot,
        generation=generations,
        reset_count=total_resets,
        label="Final evaluation snapshot",
    )

    if formula_log is not None:
        formula_log.close()
        print(f"Formula log: {formula_log.path}")
    if metrics_collector is not None:
        metrics_collector.close()
        print(f"Metrics CSV: {metrics_collector.csv_path}")
        print(f"Metrics NumPy: {metrics_collector.npz_path}")
        print(f"Metrics graph: {metrics_collector.plot_path}")
    #endregion
#endregion



#region Entry point
if __name__ == "__main__":
    import os
    print(f"PID: {os.getpid()} — attach GDB now if you want to debug the C++ code.")

    # defaults → JSON file (if -c given) → flags typed on the command line
    config, start_prompt = resolve_config()

    if start_prompt:
        print("Press Enter to start the genetic algorithm...")
        input()

    run_genetic_algorithm(config)
#endregion