# The noprofile rerun with new GP seeds (generated data)

Follow-up to `../results_runfolds_confirm/` (NL1), `../results_runfolds_confirm_noprofile/`
(NP1) and `../results_runfolds_confirm_reseed/` (NL2). Generated worlds only:
never pool these results with `data/worlds` or with `data/realistic`.

**Status: plan only.** Written on 2026-12-12, after the results of all three
earlier reruns were known and before any run of this one. Draft 1 is reviewed by
the `referee` subagent before the plan commit. Everything after the plan commit
goes under "Deviations", with its date and reason.

## Plan

### Why

On the same 20 datasets, test runs and training runs, three readings of the
question "does training on four simulation runs instead of one change test
completion C?" are known:

| Run | Terminal set | GP seeds | Exact 90% interval | Reading |
|---|---|---|---|---|
| NL1 | `noleak` | 100 + 5b + f | [-0.0098, +0.0076] | no difference larger than 0.01 |
| NP1 | `noprofile` | 100 + 5b + f | [-0.0106, +0.0069] | inconclusive |
| NL2 | `noleak` | 1100 + 5b + f | [-0.0091, +0.0116] | inconclusive |

NL2 showed that the first pass does not survive new GP seeds: one GP run's C
varies from seed to seed with an sd of about 0.022, twice the margin. It could
not say whether the change of terminal set mattered: its location comparison
had one replicate per side and did not meet its own condition, and its ratio
compared a terminal-set difference with a seeds-only one. `noprofile` is
`main.py`'s default terminal set, and its reading rests on one seed set.

This run gives `noprofile` a second seed set (NP2). With it, the four runs form
a balanced 2 x 2 design, terminal set x seed set, in which the terminal-set
effect on the block values can be set against a noise term of the same
variance whatever the coupling between runs that share seed numbers (below).

### The one change

Everything is the plan of `../results_runfolds_confirm_noprofile/README.md`,
which is that of `../results_runfolds_confirm/README.md` with the `noprofile`
terminal set, except the GP seeds:

| | Noprofile rerun (NP1) | This rerun (NP2) |
|---|---|---|
| GP seeds of dataset b, test run f | 100 + 5b + f | 1100 + 5b + f |
| Arms | `noprofile`, `noprofile_onerun_rotated` | the same |

**The new seeds keep every split.** Arm A tests on run f = s mod 5 and trains
on the other four. Arm B trains on run (f + o) mod 5 with
o = 1 + ((f + floor(s / 5)) mod 4). Adding 1000 to s leaves s mod 5 unchanged
and adds 200, a multiple of 4, to floor(s / 5), so o is unchanged too. Seed
s + 1000 therefore has the same dataset, test run and training worlds as seed s
(`tests/test_confirm_np_reseed.py` checks all 200 pairs). The seeds are NL2's,
so NP2 is coupled with NL2 exactly as NP1 is with NL1.

### Kept identical

- **Data:** `data/realistic_confirm/b00`..`b19`, not regenerated.
  `datasets.json` and `checks.json` here are byte-identical copies of the first
  rerun's; the driver refuses to train if they differ. Every row records the
  hash of the world files its worker loaded; the analysis checks it.
- **Terminal set:** `noprofile`: `job.numberOfHops`, `job.transferTime`,
  `job.ram`, `sat.elevationAngle`, `sat.latency`, `sat.bandwidth`,
  `sat.networkCapacity`, `sat.cpuCapacity`, `sat.loadRatio` left out, and
  `pair.transferEstimate` (10 excluded terminals per row). The driver refuses
  to run if `run_ablation.py`'s `noprofile` is anything else.
- **GP settings, decoder and fitness:** POP, DEPTH, GENS, HOIST, SWITCH = 100, 4,
  300, 0.05, 10; TOP_K = 20, ROW_LIMIT = 100; default loader, batch decoder,
  weights [0.60, 0.25, 0.15]. The driver refuses other values and records them
  in every row; the analysis checks them.
- **Primary analysis:** `../results_runfolds_confirm/analysis.py` itself,
  pointed at this folder, these arms and these seeds (`analysis_np_reseed.py`):
  the exact two-sided Wilcoxon signed-rank test over the 20 block differences
  D_b of C, alpha 0.05 (`wilcoxon1945individual`, metadata only); the median of
  the Walsh averages with its exact 95% interval (our implementation;
  `hodges1963estimates` for its subject only, metadata only); the mean D_b with
  a bootstrap interval; the exact 90% interval against ±0.01 (our own margin);
  the same five-row decision table; R and E descriptive only.
- **Failure rule, provenance:** as in the earlier reruns. `provenance.json` also
  holds the seed start and the hashes of the two analysis files; the analysis
  refuses to run if they changed after `train`.

### Code: the same as the earlier reruns' on the path used

This run uses a commit on top of 284a374 holding only this folder,
`tests/test_confirm_np_reseed.py` and a pointer in `literature_notes.md`
section 16. Other sessions' uncommitted edits are not in it. Between 34bd557
(NP1's code) and 284a374, two commits changed imported files:
- **3b62380** (also between NL1 and NL2): `fitness_evaluator.h`, `registry.h`,
  `data_factory.py` comments only; `run_ablation.py` and `run_experiments.py`:
  a configuration `noprofile_nodec` (not used here), the opt-in satellite set
  `dome` of the real-units loader (`GA_SATELLITES`, removed from the workers'
  environment here) and the loader's cache key; `real_units.py`; also inert
  here: `run_experiments.provenance()` (not called on this path), a
  `satellites` field in every row (`None` without real units), and
  `run_ablation.main`'s check of an earlier `ablation.json` (real units only).
- **284a374** (another session's fixed-bound run): `fitness_evaluator.h`
  comments only; `run_ablation.py` new configurations `noprofile_fixed` and
  `noprofile_fixed_noenergy` (not used here), an opt-in `counterfactualPicks`
  path (not set here), and the training time now measured just before that
  opt-in path, which with it off is the same point as before.

**Enforced:** `provenance.json` stores the plan-time file hashes as the earlier
reruns did. The analysis stops if any of them differs from NP1's, except
`run_ablation.py`, `run_experiments.py`, `data_factory.py`,
`fitness_evaluator.h` and `registry.h`, which must then have exactly their
284a374 contents (their LF-normalised sha256 are written in
`analysis_np_reseed.py`). The module is built from the plan commit as
`RelWithDebInfo`, in a separate checkout.

**Reproduction check (pre-registered).** Before training,
`run_np_reseed.py reproduce` reruns, at this commit and module, on blocks b00
and b01 (fixed now), with each run's own driver: NP1's two arms with its seeds
(`run_noprofile.py _one`) and NL2's two arms with its seeds
(`run_reseed.py _one`), and compares C and the selected tree of all 40 runs with
the stored rows. The analysis counts it only if `reproduce/result.json` names
this run's commit and module.
- All 40 identical: the comparisons with NP1 and NL2 are comparisons of GP seeds
  and terminal sets only. NL1 runs the same code path as NL2 and was itself
  reproduced at NL2's commit (20 of 20).
- Otherwise: every line comparing with an earlier run is labelled
  "confounded with the code change". The primary analysis is not affected,
  since both of its arms come from this run.

### Checks that stop the analysis before any result

- the analysis files are not the ones hashed at `train`;
- plan-time files differ from NP1's other than as listed above;
- a row does not hold the planned GP settings;
- a row's test run, training runs or number of test worlds differ from those of
  NP1's row of the same dataset and arm with seed s - 1000;
- a winning rule reads one of the ten excluded inputs (a bug, not a result);
- any of `analysis.py`'s own row checks (dataset files, module, commit, seed
  range 1100 + 5b .. 1104 + 5b, 10 excluded terminals, decoder, weights). The
  seed range refuses NP1's rows, the terminal set NL2's. These are `assert`
  statements: `analysis_np_reseed.py` refuses to run under `python -O`;
- NL1, NP1 or NL2 incomplete, or failing their own row checks: their rows are
  loaded before the primary result is printed.

### The 2 x 2 design and its model

D_b(X) is the block value of run X, the mean over the five test runs of
C(arm A) - C(arm B).

| | seeds 100 + 5b + f | seeds 1100 + 5b + f |
|---|---|---|
| `noleak` | NL1 | NL2 |
| `noprofile` | NP1 | NP2 (this run) |

Runs in one column share their seed numbers and hence the tree shapes of their
initial populations (`../results_runfolds_confirm_reseed/populations_output.txt`);
runs in different columns are independently seeded. Two contrasts per dataset:

    TS_b = (D_b(NP1) + D_b(NP2) - D_b(NL1) - D_b(NL2)) / 2     terminal set
    I_b  = (D_b(NL1) + D_b(NP2) - D_b(NL2) - D_b(NP1)) / 2     terminal set x seed set

**Model (ours, no source).** D_b(X) = mu_b + g_b(t) + e_b(X), where mu_b is the
dataset's value, g_b(t) the effect of terminal set t, and e_b(X) the seed error
of run X, with mean 0 and any variance per run. Errors of runs in different
columns are independent; errors of the two runs in a column may be correlated
(covariance c_1 or c_2: the coupling). Write g_b(noprofile) - g_b(noleak) =
delta + u_b, with delta the average terminal-set effect on the arms' difference
and u_b its dataset-specific part, of variance tau^2. Then mu_b cancels in both
contrasts and

    E[TS_b] = delta + u_b,                      E[I_b] = 0,
    Var(TS_b) = tau^2 + V,   Var(I_b) = V,   V = (sum of the four error variances) / 4 - (c_1 + c_2) / 2.

Each contrast holds every run once with weight ±1/2, and the two runs of a
column with opposite signs in both, so the noise variance V is the same for
TS_b and I_b whatever the coupling and whatever the seed noise of each terminal
set. (This is the usual logic of a two-factor design with a random factor: the
fixed effect is judged against the interaction; we derive it here for our
contrasts and cite no source for it.) The model assumes that the effects add
up, and that the terminal-set effect does not depend on which seed set is
drawn; nothing in the code links a seed set to a terminal set.

### Added, descriptive (no reading of the split question)

Three of the four runs were known when these items were fixed; only NP2 is new.
None is a confirmatory test.

0. **The four primary readings** side by side (p, exact 90% interval, reading
   by the table), recomputed by the same code. No rule.
1. **Seed noise of the noprofile block values:** S'_b = D_b(NP2) - D_b(NP1), its
   mean with `analysis.py`'s bootstrap interval and its sd; the correlation rho
   of the D_b of NP1 and NP2. Under the model with tau = 0 and equal error
   variances, 1 - rho estimates the share of the block variance due to the GP
   seed: a point estimate from 20 blocks and one replicate, printed without an
   interval and not interpreted beyond that.
2. **Per-run seed noise,** per arm: the sd over the 100 runs of
   C(seed s + 1000) - C(seed s), divided by sqrt 2. The two arms share initial
   populations at each seed, so they are not independent.
3. **Coupling check,** on the 100 D_{b,f} of each run minus their dataset's
   mean: all six correlations between runs, and (mean of NL1-NP1 and NL2-NP2)
   minus (mean of NL1-NP2 and NL2-NP1) with a 95% percentile bootstrap interval
   over the 20 datasets (10000 resamples, `Random(20261217)`). Both pairs of
   pairs cross the terminal sets; they differ only in sharing seed numbers.
4. **Average terminal-set effect:** TS_b's mean with `analysis.py`'s bootstrap
   interval, its sd, its Hodges–Lehmann estimate with the exact 95% interval and
   the exact p, as for the primary. **Model check:** the same for I_b.
5. **Dataset-specific terminal-set effect:** sd(TS) / sd(I) with a 95% percentile
   bootstrap interval over blocks, drawn jointly for both (10000 resamples,
   `Random(20261218)`). Under the model its true value is sqrt(1 + tau^2 / V).
   This replaces the reseeded rerun's ratio against a seeds-only difference,
   whose noise variance is V + c_1 + c_2 rather than V (biased low under
   coupling).
6. **Ten seeds per block for `noprofile` (secondary):** D_b as the mean over NP1
   and NP2, with the test and the exact intervals, printed without an "inside"
   verdict. Decided after NP1 was known: **not a reading**, enters no decision.
7. How many winning rules of NP2 read `job.executionTime` or
   `sat.remainingEnergy` (still allowed, open in `literature_notes.md`
   section 20), as in the noprofile rerun.

### What each outcome will mean (decided now)

- **The primary reading** is a second reading of the `noprofile` question on the
  same datasets, not an independent replication. It is reported next to NP1's,
  with no pooling (except the secondary item 6) and no vote.
  - "Inconclusive" again: the `noprofile` reading held for one other seed set.
  - "No difference larger than 0.01": a pass with these seeds; with NP1
    inconclusive, it is reported as not robust to reseeding, as for `noleak`.
  - A significant result in either direction is reported as the table says;
    "one run completes more" is put to the user, as in the first plan.
  - With an equivalence pass rate of about one in three at no true difference
    (below), one more reading carries little information on its own.
- **Item 4:** if the exact 95% interval of TS's Hodges–Lehmann estimate excludes
  0, the terminal set changed the difference between the arms on these
  datasets, by about that estimate; reported as a descriptive finding (three
  runs known, one comparison among several), not as a confirmed effect. If it
  covers 0, no average terminal-set effect is detected and the interval bounds
  its size. Either way it says nothing about the split question itself.
  **Model check:** if the exact 95% interval of I_b excludes 0, the model does
  not hold (or a 1-in-20 chance), and items 4 and 5 are reported as unreliable.
- **Item 5:** a lower end above 1: a dataset-specific terminal-set effect is
  detected. An interval covering 1: none detected beyond seed noise, with the
  power below. An upper end below 1: TS varies less than the noise predicts,
  reported as a failure of the model. Item 5 says nothing about delta.
- **Item 3:** an interval above 0: the coupling survived training, and the
  earlier descriptions of coupled comparisons (NL1-NP1) say so; otherwise "not
  detected", which does not exclude it. Items 4 and 5 do not depend on it.
- **Decision.** Whatever the outcome, the default split `runfolds` stays, on its
  validity grounds (`literature_notes.md` section 16), and the default terminal
  set stays `noprofile` (chosen on validity grounds, section 20). No other
  decision rests on this run.

### Power

For the primary reading, the noprofile rerun's simulation
(`../results_runfolds_confirm_noprofile/power_output.txt`) at a block sd of
0.0207 (observed: NL1 0.0207, NP1 0.0214, NL2 0.0225): with no true difference
the test rejects about 5% of the time and the 90% interval lies inside ±0.01
about 33% of the time, if the 20 D_b were independent draws.

For items 4 and 5, our own simulation of the model above (`effect_power.py`,
output in `effect_power_output.txt`; normal errors, seed-error sd 0.0168 per run
and block value, the reseeded rerun's sd of S_b 0.0237 / sqrt 2; coupling
correlation 0 or 0.25):

**Item 4**, 2000 simulated experiments per row, Monte Carlo standard error at
most 0.011, tau = 0: the probability that the exact 95% interval of TS's
Hodges–Lehmann estimate excludes 0.

| True delta | rho = 0 | rho = 0.25 |
|---|---|---|
| 0 | 0.043 | 0.045 |
| +0.005 | 0.239 | 0.296 |
| +0.010 | 0.696 | 0.808 |
| +0.015 | 0.954 | 0.991 |

The model check (I_b's interval excludes 0) fires 4.4% to 5.3% of the time in
every row, as it should. So an average terminal-set effect the size of the
margin (0.01) is found about 70% to 80% of the time, and one of 0.005 about a
quarter of the time.

**Item 5**, 1000 simulated experiments per row, 2000 resamples each (fewer than
the planned 10000), Monte Carlo standard error at most 0.016, delta = 0:

| True ratio | P(lower end > 1) | P(upper end < 1) | Coverage of the true ratio |
|---|---|---|---|
| 1.00 | 0.056 | 0.033 | 0.911 |
| 1.25 | 0.200 | 0.001 | 0.926 |
| 1.50 | 0.458 | 0.001 | 0.928 |
| 2.00 | 0.843 | 0.000 | 0.918 |

(Coupling rho = 0; with rho = 0.25 every entry is within 0.03 of these, as the
model predicts: the ratio depends only on tau^2 / V.) A dataset-specific effect
that makes TS spread 1.5 times as much as I is detected under half the time,
and the interval covers the true ratio about 91% to 93% of the time, not 95%.
The percentile bootstrap of an sd ratio is our own choice, from no source: its
interval is approximate.

### Cost

About 40 minutes of GP runs (the three earlier reruns took 40 to 41 min), plus
about 8 minutes for the reproduction check (40 runs). No data generation. The
run starts after another session's fixed-bound run, which uses every core now,
has finished, so that neither run's recorded training times are disturbed.

### Threats and not covered

All those of the earlier reruns' plans, plus:
- the data and splits were used three times before, with the results known;
  items 0 to 7 were fixed knowing three of the four runs;
- two seed sets per terminal set: every seed-noise estimate rests on one
  replicate per cell;
- the model (additive effects, independent seed sets, a terminal-set effect that
  does not depend on the seed set); I_b checks its mean only;
- items 4 and 5 compare terminal sets on the training and test setup of these
  reruns only (one GP setting, the default fitness, generated data);
- the code differs from NP1's and NL2's on paths this run does not use (above);
  the reproduction check covers 2 of 20 datasets;
- one margin chosen by us.

## Code

- `run_np_reseed.py`: `reproduce` and `train`. It reuses
  `../results_runfolds_confirm/run_confirm.py` and changes only: the arms
  (`noprofile`, `noprofile_onerun_rotated`), the seed start (1100), the output
  folder, the commit check's list and exempt outputs, provenance (seed start and
  analysis hashes), the per-dataset subprocess (this driver, which also checks
  the terminal set and the GP settings and records the latter), and
  `GA_SATELLITES` in the removed environment variables.
- `analysis_np_reseed.py`: the checks that stop it, `analysis.py` pointed here,
  then items 0 to 7.
- `effect_power.py` (output in `effect_power_output.txt`).
- `smoke_test.py` (output in `smoke_output.txt`): 2 generations, population 10,
  dataset b00's new seeds and both arms. Every row must have NP1's test and
  training runs for seed - 1000, 10 excluded terminals and the dataset's own
  world files; its numbers mean nothing. Run before the plan commit, in the
  working tree, with a module built by another session from 284a374
  (258b8f3c…, `RelWithDebInfo`; its C++ sources equal this commit's).
- `tests/test_confirm_np_reseed.py`: the splits, the driver's guards, the
  reproduction set-up, and the analysis on made-up results: the stop checks, the
  reproduction binding, the plan-file pins, and the 2 x 2 estimators on data
  with no effect, a uniform effect (found by TS, not by I or the ratio) and a
  dataset-specific one (found by the ratio).

## Run log

Not run. In WSL, each step after the previous one:

    # 1. Commit and push the plan and code (only these files), then check out
    #    that commit in a separate worktree, outside the repository:
    git worktree add --detach ~/.cache/ga-scheduler-env/np-reseed-wt <commit>
    ln -s <repo>/data/orbits ~/.cache/ga-scheduler-env/np-reseed-wt/data/orbits
    ln -s <repo>/data/realistic_confirm ~/.cache/ga-scheduler-env/np-reseed-wt/data/realistic_confirm
    # 2. Build the module from a clean copy of <commit> (git archive), RelWithDebInfo,
    #    into ~/.cache/ga-scheduler-env/run-np-reseed/, and set PYTHONPATH to it.
    # 3. From the worktree root:
    python3 thesis/experiments/results_runfolds_confirm_noprofile_reseed/run_np_reseed.py reproduce
    python3 thesis/experiments/results_runfolds_confirm_noprofile_reseed/run_np_reseed.py train
    python3 thesis/experiments/results_runfolds_confirm_noprofile_reseed/analysis_np_reseed.py | tee \
        thesis/experiments/results_runfolds_confirm_noprofile_reseed/analysis_output.txt
    # 4. Copy provenance.json, reproduce/, bNN/, analysis.json, analysis_output.txt
    #    and the logs back into this folder.

## Deviations

None yet.
