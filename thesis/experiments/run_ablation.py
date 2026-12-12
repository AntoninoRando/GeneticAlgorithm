"""Ablation of the literature-based GP options on held-out worlds.

Every configuration is trained on 20 training worlds and scored on held-out
worlds, exactly like thesis/experiments/run_experiments.py (same split, same
world seeds, same population/depth/generations, same "best of the top-K by
training completion" selection), changing only the options under test.  Seeds
are paired: seed s uses the same random stream start, and the same test worlds,
for every configuration; the training worlds are the same too, except for the
noleak_onerun* arms, which train on other worlds by design.

The split (world_split.py, --split): on worlds from several simulation runs
(data/realistic) seed s is tested on run s mod R and trained on worlds of the
other runs; on one run (data/worlds) worlds 0..19 train and 20.. test.  Results
from before 2026-12-11 on data/realistic used --split first20.

Run from the project root, with the compiled `scheduler` module importable:

    python3 thesis/experiments/run_ablation.py --seeds 10 --out thesis/experiments/results_ablation

The metrics are the thesis metrics on test worlds: completion ratio C (higher is
better), mean response time R in minutes and energy E (lower is better).  The
population-relative fitness is NOT comparable across runs, so it is not used.

Where each option comes from (see include/scheduler/*.h for section numbers):
  tournament7    Sun 2024 / Yang 2025 use tournaments of 7
  init3          initial trees below the depth cap (Sun, Yang, Zhang & Yang, Koza)
  xbias          90% internal crossover points (Koza 1994, Sec. 4)
  clones         repetition test of Zhang & Yang 2025, Sec. 3.2.1 (structural proxy)
  termweight     terminal weighting of Yang et al. 2025, Sec. IV-D
  prune          drop constant terminals (registry.h notes; cf. small hand-picked
                 terminal sets in the papers)
  busy           live availability terminal (Zhang & Yang NT/CL, Sun AAT/IAT)
  worlds3        score each individual on 3 worlds (Yang 5 instances, Zhang & Yang
                 100 simulations)
  fixed          fixed-bound fitness: cost terms divided by per-world bounds and
                 unscheduled jobs charged the worst response (Marler & Arora
                 2004; Shabtay et al. 2013; same normalisation as icdcs_sc)
  depthmut       subtree mutation grows the replacement within the depth left
                 below the cap (Poli, Langdon & McPhee 2008, Sec. 11.3.2)
  depthx         second crossover point drawn among the nodes that keep both
                 children within the cap (same source; Langdon 2000)
  tiebreak       decoder tie-break: equally scored pairs go to the satellite
                 that is free earliest (list scheduling, Graham 1966; earliest
                 finish time, Topcuoglu et al. 2002, Braun et al. 2001).  The
                 rule is trained and scored with this decoder, so compare it
                 with baselines scored the same way.
  nohops         no job.numberOfHops terminal: it is only known after a task
                 has run (Kaufman et al. 2011, information leakage)
  pairtransfer   noleak, with the estimated transfer model: the decoder's duration
                 is e_j + payload_j / linkRate_s + linkDelay_j for each pair, and
                 the rule may read that estimate (pair.transferEstimate).  The rule
                 is trained and scored with this decoder (literature_notes.md
                 section 15); compare it with noleak: --reference noleak
  pairtransfer_noinput  pairtransfer without the pair.transferEstimate input
                 (added after seeing the pairtransfer results)
  noleak         nohops, and no job.transferTime terminal either: it is logged
                 for the satellite the original simulator chose and as 0 for
                 a task it rejected (same source).  Compare it with nohops:
                 --configs nohops,noleak --reference nohops
  noleak_onerun, noleak_onerun_spaced
                 noleak, tested on the same held-out run as noleak under folds
                 over runs, but trained on 20 worlds of one other run (its first
                 20, or 20 evenly spaced).  Only on multi-run worlds; compare
                 with --reference noleak (literature_notes.md section 16)

To measure only the fixed-bound fitness against the baseline, with 30 seeds:

    python3 thesis/experiments/run_ablation.py --seeds 30 \
        --configs baseline,fixed,clones+worlds3,fixed+clones+worlds3 \
        --out thesis/experiments/results_fixed
"""
import argparse
import json
import math
import multiprocessing as mp
import os
import statistics as st
import sys
import time

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import run_experiments as rx  # noqa: E402  (thesis harness: worlds, metrics, helpers)
import transfer_controls as tc  # noqa: E402  (post-hoc controls, literature_notes.md section 15)
from scheduler import FitnessEvaluator, SchedulerGP  # noqa: E402

POP, DEPTH, GENS, HOIST, SWITCH = 100, 4, 300, 0.05, 10

CONFIGS = {
    "baseline":    dict(),
    "tournament7": dict(tournamentSize=7),
    "init3":       dict(initialMaxDepth=3),
    "xbias":       dict(internalCrossoverBias=0.9),
    "clones":      dict(cloneRetries=3),
    "termweight":  dict(terminalWeighting=True),
    "prune":       dict(prune=True),
    "busy":        dict(trackBusyUntil=True),
    "worlds3":     dict(worldsPerEval=3),
    "prune+busy":  dict(prune=True, trackBusyUntil=True),
    "clones+worlds3": dict(cloneRetries=3, worldsPerEval=3),
    "all":         dict(tournamentSize=7, initialMaxDepth=3, internalCrossoverBias=0.9,
                        cloneRetries=3, terminalWeighting=True, prune=True,
                        trackBusyUntil=True, worldsPerEval=3),
    # Fixed-bound fitness (added 2026-11-14, not part of the "all" config so
    # that the earlier ablation files stay comparable).
    "fixed":       dict(fixedBounds=True),
    "fixed+clones+worlds3": dict(fixedBounds=True, cloneRetries=3, worldsPerEval=3),
    # Earliest-free decoder tie-break (added 2026-11-14).  NOTE: this changes
    # the decoder, so the evolved rule is trained AND scored with it; the
    # hand-written baselines of run_experiments.py are scored with the default
    # tie-break unless they are re-run the same way.
    # Depth-aware operators (added 2026-11-14): an offspring that would exceed
    # the depth cap is avoided by construction instead of being replaced by a
    # copy of its parent.  "clones" is the natural comparison: both attack the
    # parent copies, from different sides.
    "depthmut":    dict(depthAwareMutation=True),
    "depthx":      dict(depthAwareCrossover=True),
    "depthops":    dict(depthAwareMutation=True, depthAwareCrossover=True),
    "depthops+clones+worlds3": dict(depthAwareMutation=True, depthAwareCrossover=True,
                                    cloneRetries=3, worldsPerEval=3),
    "tiebreak":    dict(earliestFreeTieBreak=True),
    "tiebreak+fixed+clones+worlds3": dict(earliestFreeTieBreak=True, fixedBounds=True,
                                          cloneRetries=3, worldsPerEval=3),
    # Baseline without the job.numberOfHops terminal (added 2026-12-11).  The
    # value is logged after another scheduler placed and ran the task, so it is
    # not known when the rule decides [kaufman2011leakage].
    "nohops":      dict(dropTerminals=("job.numberOfHops",)),
    # Neither job.numberOfHops nor job.transferTime (added 2026-12-11): the
    # terminal set of main.py's defaults.  The transfer time stays in the
    # decoder's duration; only the rule's view of it is removed.
    "noleak":      dict(dropTerminals=("job.numberOfHops", "job.transferTime")),
    # noleak without main.py PROFILE_INPUTS: six inputs the default loader builds
    # from logged outcomes and sat.loadRatio, always 0 (added 2026-12-11; literature_notes.md
    # section 20): the terminal set of main.py's defaults since then.  The
    # decoder uses none of them.
    "noprofile":   dict(dropTerminals=("job.numberOfHops", "job.transferTime", "job.ram",
                                       "sat.elevationAngle", "sat.latency", "sat.bandwidth",
                                       "sat.networkCapacity", "sat.cpuCapacity",
                                       "sat.loadRatio")),
    # noprofile without job.executionTime and sat.remainingEnergy (added
    # 2026-12-11, literature_notes.md section 20, option (d)): both mark the
    # original run's outcome; the decoder still reads them (duration, energy
    # constraint), as it reads the transfer time, which noleak already hides.
    "noprofile_nodec": dict(dropTerminals=("job.numberOfHops", "job.transferTime", "job.ram",
                                           "sat.elevationAngle", "sat.latency", "sat.bandwidth",
                                           "sat.networkCapacity", "sat.cpuCapacity",
                                           "sat.loadRatio", "job.executionTime",
                                           "sat.remainingEnergy")),
    # noprofile trained with the fixed-bound fitness (added 2026-12-11,
    # results_fixed_confirm/README.md, literature_notes.md section 23; heuristic
    # choice either way): option (b), the default weights, and option (c),
    # without the energy term, as chosen for the online decoder (section 19).
    # Neither is monotone in C (method.tex, eq:ffix-c).  Fixed bounds for time
    # and energy in this setting: [icdcs_sc]; [marler2004survey] surveys
    # weighted-sum methods (metadata only, the passage was not checked).
    "noprofile_fixed": dict(dropTerminals=("job.numberOfHops", "job.transferTime", "job.ram",
                                           "sat.elevationAngle", "sat.latency", "sat.bandwidth",
                                           "sat.networkCapacity", "sat.cpuCapacity",
                                           "sat.loadRatio"),
                            fixedBounds=True),
    "noprofile_fixed_noenergy": dict(dropTerminals=("job.numberOfHops", "job.transferTime",
                                                    "job.ram", "sat.elevationAngle",
                                                    "sat.latency", "sat.bandwidth",
                                                    "sat.networkCapacity", "sat.cpuCapacity",
                                                    "sat.loadRatio"),
                                     fixedBounds=True, weights=(0.60, 0.25, 0.0)),
    # The estimated transfer model (added 2026-12-11): main.py's
    # --estimated-transfer with its default inputs.  It changes the decoder, so
    # C here and C of the logged-model configurations are not the same quantity.
    "pairtransfer": dict(dropTerminals=("job.numberOfHops", "job.transferTime"),
                         estimatedTransfer=True),
    # pairtransfer without the new input (added 2026-12-11, AFTER seeing the
    # pairtransfer results): the estimated decoder, the terminal set of noleak.
    # The new input is the last registry entry, so the initial populations are
    # those of noleak and only the decoder used for selection differs.
    "pairtransfer_noinput": dict(dropTerminals=("job.numberOfHops", "job.transferTime",
                                                "pair.transferEstimate"),
                                 estimatedTransfer=True),
    # Post-hoc controls of section 15 (added 2026-12-11 after the referee's
    # review; transfer_controls.py): the estimated decoder with the transfer
    # set to 0 (d = e), or to the LOGGED transfer converted with the same
    # factor k_w as the estimate.  Terminal set of noleak.
    "transfer_zero":   dict(dropTerminals=("job.numberOfHops", "job.transferTime",
                                           "pair.transferEstimate"),
                            estimatedTransfer=True, transferControl="zero"),
    "transfer_logged_scaled": dict(dropTerminals=("job.numberOfHops", "job.transferTime",
                                                  "pair.transferEstimate"),
                                   estimatedTransfer=True, transferControl="logged_scaled"),
    # Comparison arms for the train/test split (added 2026-12-11,
    # literature_notes.md section 16): noleak, tested on the same held-out run
    # as under folds over runs, but trained on 20 worlds of ONE other run:
    # its first 20 (the old protocol moved to another run) or 20 evenly spaced.
    "noleak_onerun":        dict(dropTerminals=("job.numberOfHops", "job.transferTime"),
                                 split="onerun"),
    "noleak_onerun_spaced": dict(dropTerminals=("job.numberOfHops", "job.transferTime"),
                                 split="onerun_spaced"),
    # The online decoder (added 2026-12-11): main.py's --online-decoder with
    # --estimated-transfer.  Meant for real-unit worlds (--real-units here).  It
    # changes the decoder and the meaning of C (task success rate), so compare
    # it only with rules scored the same way (literature_notes.md section 17).
    "online":      dict(dropTerminals=("job.numberOfHops", "job.transferTime"),
                        estimatedTransfer=True, onlineDecoder=True),
    "online+fixed": dict(dropTerminals=("job.numberOfHops", "job.transferTime"),
                         estimatedTransfer=True, onlineDecoder=True, fixedBounds=True),
    # The fitness CHOSEN for the online decoder (user's decision of 2026-12-11,
    # heuristic choice, literature_notes.md section 19): fixed bounds, completion
    # ratio and response time, no energy term.  "weights" = (jobs, time, energy).
    "online+cr":   dict(dropTerminals=("job.numberOfHops", "job.transferTime"),
                        estimatedTransfer=True, onlineDecoder=True, fixedBounds=True,
                        weights=(0.60, 0.25, 0.0)),
    # The other arm of that decision: the task success rate alone, the objective
    # of [zhang2025mtgper].
    "online+c":    dict(dropTerminals=("job.numberOfHops", "job.transferTime"),
                        estimatedTransfer=True, onlineDecoder=True,
                        weights=(1.0, 0.0, 0.0)),
}

_SNAPS = None


def _init():
    global _SNAPS
    _SNAPS = rx.load_all_worlds()[0]


def train_one(args):
    name, opts, seed = args
    opts = dict(opts)
    # The split of this seed; a configuration may name its own (the arms above).
    split = rx.split_for(seed, opts.pop("split", None))
    _TRAIN = [_SNAPS[i] for i in split["train"]]
    _TEST = [_SNAPS[i] for i in split["test"]]
    control = opts.pop("transferControl", None)
    if control:
        # Worlds whose transfer is rewritten (transfer_controls.py); scored on
        # the same rewritten test worlds.
        paths = tc.world_paths()
        _TRAIN = tc.override(_TRAIN, [paths[i] for i in split["train"]], control, rx.ROW_LIMIT)
        _TEST = tc.override(_TEST, [paths[i] for i in split["test"]], control, rx.ROW_LIMIT)
    prune = opts.pop("prune", False)
    track = opts.pop("trackBusyUntil", False)
    k = opts.pop("worldsPerEval", 1)
    fixed = opts.pop("fixedBounds", False)
    weights = opts.pop("weights", None)
    tiebreak = opts.pop("earliestFreeTieBreak", False)
    drop = opts.pop("dropTerminals", ())
    estimated = opts.pop("estimatedTransfer", False)
    online = opts.pop("onlineDecoder", False)
    # Opt-in, set by a driver (results_fixed_confirm/run_fixed.py): {label:
    # weights} of fixed-bound filters to try on the final population (below).
    picks = opts.pop("counterfactualPicks", None)
    if picks is not None and k != 1:
        raise ValueError("counterfactualPicks needs worldsPerEval = 1")
    if not estimated:
        # The estimate exists only for the estimated model.  Being the last
        # registry entry, leaving it out keeps every earlier run reproducible.
        drop = tuple(drop) + ("pair.transferEstimate",)

    fe = FitnessEvaluator(rx.REG)
    fe.trackBusyUntil = track
    if fixed:
        fe.fixedBounds = True
    if weights:
        fe.weightJobs, fe.weightTime, fe.weightEnergy = weights
    if tiebreak:
        fe.earliestFreeTieBreak = True
    if estimated:
        fe.estimatedTransfer = True
    if online:
        fe.onlineDecoder = True

    excluded = []
    if prune:
        # Constant in every training world (see main.py, --prune-constant-terminals).
        excluded = sorted(set.intersection(*[set(fe.constant_terminals(s)) for s in _TRAIN]))
    excluded = sorted(set(excluded) | {rx.TERM[n] for n in drop})

    t0 = time.time()
    ga = SchedulerGP([], [], seed=seed)
    ga.initialize(populationSize=POP, maxDepth=DEPTH, hoistRate=HOIST,
                  excludedTerminals=excluded, **opts)
    P = ga.getPopulation()
    for g in range(GENS):
        idx = (g // SWITCH) % len(_TRAIN)
        if k == 1:
            fe.evaluate(P, _TRAIN[idx])
        else:
            fe.evaluate_many(P, [_TRAIN[(idx + j) % len(_TRAIN)] for j in range(k)])
        if g < GENS - 1:
            ga.solveNextGeneration()

    # Same selection as run_experiments.train: best of the top-K by fitness,
    # ranked by mean completion (then response) on the TRAINING worlds.
    top = sorted(range(len(P)), key=lambda i: -P[i].fitness)[:rx.TOP_K]
    ranked = []
    for i in top:
        m = rx.mean_metrics(fe, P[i], _TRAIN)
        ranked.append((-m[0], m[1], i))
    i = min(ranked)[2]
    C, R, E = rx.mean_metrics(fe, P[i], _TEST)
    # Extra fields only, online configurations (results_online_fitness_realistic/
    # README.md): the training completion of the selected rule, and the rule the
    # same criterion picks from the WHOLE final population, without the top-K by
    # fitness first, whose ties are broken by index.  C, R, E are unchanged.
    extra = {}
    if online:
        whole = min((-m[0], m[1], j) for j in range(len(P))
                    for m in [rx.mean_metrics(fe, P[j], _TRAIN)])
        C3, R3, E3 = rx.mean_metrics(fe, P[whole[2]], _TEST)
        extra = dict(C_train=-min(ranked)[0], C_all=C3, R_all=R3, E_all=E3,
                     tree_all=rx.tostr(P[whole[2]].tree))
    # The same rule scored with the other transfer-time model (logged <->
    # estimated), so that rules trained under either model can also be
    # compared on one problem (literature_notes.md section 15).  Extra fields
    # only: C, R, E and the training are unchanged.
    other = FitnessEvaluator(rx.REG)
    other.trackBusyUntil = track
    other.earliestFreeTieBreak = tiebreak
    other.estimatedTransfer = not estimated
    if online:
        other.onlineDecoder = True
    C2, R2, E2 = rx.mean_metrics(other, P[i], _TEST)
    seconds = time.time() - t0            # before the opt-in picks below, so it stays comparable
    if picks is not None:
        extra["counterfactual"] = _counterfactual_picks(
            P, i, top, fe, _TRAIN, _TEST, picks,
            last=_TRAIN[((GENS - 1) // SWITCH) % len(_TRAIN)],
            evaluator_options=dict(trackBusyUntil=track, earliestFreeTieBreak=tiebreak,
                                   estimatedTransfer=estimated, onlineDecoder=online))
    return dict(config=name, seed=seed, split=split["split"], fold=split["fold"],
                train_runs=split["train_runs"], n_test=len(_TEST), C=C, R=R, E=E,
                size=P[i].tree.size(),
                excluded=len(excluded), diversity=ga.structuralDiversity(),
                tree=rx.tostr(P[i].tree), seconds=seconds,
                estimated=estimated, online=online, real_units=rx.real_units_on(),
                fixed_bounds=bool(fixed), weights=list(weights) if weights else [0.60, 0.25, 0.15],
                link_delay_s=os.environ.get(rx.LINK_DELAY_ENV),      # None: per pair if the data has geometry
                reach=os.environ.get(rx.REACH_ENV, "neighbours"),
                # which satellites a real-units world has (literature_notes.md section 22)
                satellites=(os.environ.get(rx.SATELLITES_ENV) or "named") if rx.real_units_on() else None,
                C_other=C2, R_other=R2, E_other=E2, **extra)


def _counterfactual_picks(P, i, top, fe, train, test, picks, last, evaluator_options):
    """Which rule other final selections return from the SAME final population
    (results_fixed_confirm/README.md, "Was it the evolution or the final filter?").

    Every pick uses the run's own last step, the best mean training completion
    (then response; ties by index), over a different candidate set:
      whole           all individuals, no top-K filter;
      fixed_<label>   the top-K by the fixed-bound fitness with <label>'s
                      weights on the LAST training world (what a fixed-bound
                      run's filter computes at its last generation).
    Extra fields only, computed after everything the row already holds: the
    fixed-bound evaluations overwrite the individuals' .fitness, which nothing
    reads afterwards.  The trees are also stored losslessly (formula_io JSON),
    so that results_fixed_confirm/score_rules.py can rebuild them; the row's
    "tree" prints a constant as "c".
    """
    import formula_io                                              # noqa: E402
    names = [t.name for t in rx.REG]
    train_m = [rx.mean_metrics(fe, P[j], train) for j in range(len(P))]

    def pick(cands):
        return min((-train_m[j][0], train_m[j][1], j) for j in cands)[2]

    def scored(j):
        c, r, e = rx.mean_metrics(fe, P[j], test)
        return dict(C=c, R=r, E=e, C_train=train_m[j][0], index=j, tree=rx.tostr(P[j].tree),
                    tree_json=formula_io.from_node(P[j].tree, names))

    # The run's own pick, recomputed the same way: a check of this function.
    if pick(top) != i:
        raise AssertionError("counterfactual pick of the run's own top-K differs from its pick")
    # top_k: the candidate set of each pick, so that a fixed-bound arm's filter by its
    # own weights can be checked to be its own filter as a set, not only by the pick.
    out = dict(selected=dict(scored(i), top_k=sorted(top)), whole=scored(pick(range(len(P)))))
    for label, w in picks.items():
        f2 = FitnessEvaluator(rx.REG)
        for key, value in evaluator_options.items():
            setattr(f2, key, value)
        f2.fixedBounds = True
        f2.weightJobs, f2.weightTime, f2.weightEnergy = w
        f2.evaluate(P, last)
        top2 = sorted(range(len(P)), key=lambda j: -P[j].fitness)[:rx.TOP_K]
        out["fixed_" + label] = dict(scored(pick(top2)), weights=list(w), top_k=sorted(top2))
    return out


def mann_whitney_p(a, b):
    """Two-sided Mann-Whitney U p-value (normal approximation, tie-corrected)."""
    n1, n2 = len(a), len(b)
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
    counts = {}
    for v, _ in allv:
        counts[v] = counts.get(v, 0) + 1
    tie = sum(c ** 3 - c for c in counts.values())
    sd = math.sqrt(n1 * n2 / 12 * ((n1 + n2 + 1) - tie / ((n1 + n2) * (n1 + n2 - 1))))
    if sd == 0:
        return 1.0
    z = (abs(u1 - mu) - 0.5) / sd
    return math.erfc(z / math.sqrt(2))


def a12(a, b):
    """Vargha-Delaney effect size P(a > b) + P(a = b) / 2; 0.5 means no
    difference [vargha2000a12]."""
    return sum((x > y) + 0.5 * (x == y) for x in a for y in b) / (len(a) * len(b))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--seed-start", type=int, default=0,
                    help="First seed. Use a fresh range to confirm a result found with seeds 0..n-1.")
    ap.add_argument("--out", default="thesis/experiments/results_ablation")
    ap.add_argument("--configs",
                    default=",".join(n for n, c in CONFIGS.items() if not c.get("onlineDecoder")),
                    help="Comma-separated configurations (default: all that use the batch "
                         "decoder; the online ones must be asked for by name).")
    ap.add_argument("--procs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--reference", default="baseline",
                    help="Configuration the others are tested against (p, A12, wins).")
    ap.add_argument("--worlds-dir", default=None,
                    help="Directory of pre-split worlds (default data/worlds, or $GA_WORLDS_DIR).")
    ap.add_argument("--split", choices=rx.SPLITS, default=None,
                    help="Train/test split (world_split.py; default auto, or $GA_SPLIT). "
                         "'first20' reproduces results from before 2026-12-11.")
    ap.add_argument("--real-units", action="store_true",
                    help="Load the worlds with the trace's real values (data_processing/"
                         "real_units.py). Another problem: keep its results in their own --out.")
    ap.add_argument("--dome-satellites", action="store_true",
                    help="With --real-units: every satellite in view during a world's window, "
                         "not only those the log names (literature_notes.md section 22). "
                         "Another problem again: its own --out.")
    a = ap.parse_args()
    if a.dome_satellites:
        if not a.real_units:
            raise SystemExit("--dome-satellites needs --real-units.")
        os.environ[rx.SATELLITES_ENV] = "dome"           # inherited by the workers
    if a.worlds_dir:
        os.environ[rx.WORLDS_DIR_ENV] = a.worlds_dir     # inherited by the workers
    if a.split:
        os.environ[rx.SPLIT_ENV] = a.split               # inherited by the workers
    if a.real_units:
        os.environ[rx.REAL_UNITS_ENV] = "1"              # inherited by the workers
    names = [n for n in a.configs.split(",") if n]
    # Completion, response and energy mean different things under the two
    # decoders (literature_notes.md section 17): never test one against the other.
    online = [n for n in names if CONFIGS[n].get("onlineDecoder")]
    if online and len(online) != len(names):
        raise SystemExit("--configs mixes online-decoder configurations (%s) with batch ones: "
                         "they are different problems, run them separately." % ", ".join(online))
    if (online or rx.real_units_on()) and a.out == ap.get_default("out"):
        raise SystemExit("--real-units and the online configurations are another problem: give "
                         "their results their own --out, e.g. thesis/experiments/results_online_realistic.")
    if online and not rx.real_units_on():
        print("NOTE: online-decoder configurations on rescaled worlds (no deadlines, one slot "
              "per satellite). They are meant for --real-units.")
    os.makedirs(a.out, exist_ok=True)
    previous = os.path.join(a.out, "ablation.json")
    if rx.real_units_on() and os.path.exists(previous):
        # "named" and "dome" are two problems: one folder holds results of one of them.
        here = os.environ.get(rx.SATELLITES_ENV) or "named"
        there = {r.get("satellites") or "named" for r in json.load(open(previous))}
        if there - {here}:
            raise SystemExit(f"{previous} holds results on the satellite set {sorted(there)}, and this "
                             f"run uses {here!r}: another problem. Give it its own --out.")

    jobs = [(n, CONFIGS[n], s) for n in names
            for s in range(a.seed_start, a.seed_start + a.seeds)]
    t0 = time.time()
    with mp.Pool(a.procs, initializer=_init) as pool:
        runs = []
        for r in pool.imap_unordered(train_one, jobs):
            runs.append(r)
            print(f"  {r['config']:12s} seed {r['seed']:2d}  C={r['C']:.3f} R={r['R']:.2f} "
                  f"E={r['E']:.1f}  ({r['seconds']:.0f}s)", flush=True)
    json.dump(runs, open(os.path.join(a.out, "ablation.json"), "w"), indent=1)

    by = {n: sorted([r for r in runs if r["config"] == n], key=lambda r: r["seed"]) for n in names}
    base = by.get(a.reference)
    tested = sorted({r["n_test"] for r in runs})
    splits = sorted({r["split"] for r in runs})
    print(f"\n{a.seeds} seeds, split {', '.join(splits)}, "
          f"{'/'.join(map(str, tested))} held-out worlds per seed, total {time.time() - t0:.0f}s")
    print(f"{'config':12s} {'C mean':>8s} {'C sd':>7s} {'R mean':>8s} {'E mean':>8s} "
          f"{'size':>6s} {'div':>5s} {'p(C)':>7s} {'A12(C)':>6s} {'wins':>5s}")
    for n in names:
        C = [r["C"] for r in by[n]]
        R = [r["R"] for r in by[n]]
        E = [r["E"] for r in by[n]]
        p = effect = wins = ""
        if base and n != a.reference:
            p = f"{mann_whitney_p(C, [r['C'] for r in base]):.3f}"
            effect = f"{a12(C, [r['C'] for r in base]):.2f}"
            wins = f"{sum(c > b['C'] for c, b in zip(C, base))}/{len(C)}"
        print(f"{n:12s} {st.fmean(C):8.4f} {st.pstdev(C):7.4f} {st.fmean(R):8.2f} {st.fmean(E):8.1f} "
              f"{st.fmean(r['size'] for r in by[n]):6.1f} "
              f"{st.fmean(r['diversity'] for r in by[n]):5.2f} {p:>7s} {effect:>6s} {wins:>5s}")


if __name__ == "__main__":
    main()
