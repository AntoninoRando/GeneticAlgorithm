# Confirmatory rerun with new GP seeds (generated data)

Follow-up to `../results_runfolds_confirm/` and
`../results_runfolds_confirm_noprofile/`. Generated worlds only: never pool
these results with `data/worlds` or with `data/realistic`.

**Status: run on 2026-12-11 (UTC); see "Results".** The plan below was written
on 2026-12-11, after the results of both earlier reruns were known, and
committed in 9e7eaf9 before the run. Draft 1 was reviewed by the `referee`
subagent; drafts 2 and 3 answer its two reviews. After the run, only this
status line, "Results", "Run log" and "Deviations" were written. Everything
after the plan commit goes under "Deviations", with its date and reason.

## Plan

### Why

On the same 20 datasets, test runs and training runs, the first rerun (`noleak`
terminal set) passed the equivalence check narrowly: its exact 90% interval was
[-0.0098, +0.0076], inside ±0.01 by 0.0002. The `noprofile` rerun gave
[-0.0106, +0.0069], not inside, so its reading was "inconclusive". Those two
runs differ in the terminal set and in the GP's random history. With the same
seed numbers their random streams stay largely in step: each terminal draw
takes one number from the stream whatever the size of the terminal set, so
the initial populations of `noleak` and `noprofile` at the same seed have the
same tree shapes and differ only in some leaves (`populations.py`, output in
`populations_output.txt`: for every one of the seeds 100 to 199, all 100 trees have the same shape and 11 on average are identical, while seeds s and s + 1000 share a shape in 5.8 of 100 on average). How far that coupling lasts through 300
generations is not known; item 3 below measures it on the results. Either way, the change of
reading cannot be put down to the terminal set or to the seeds. This rerun
measures the seeds alone: it repeats the first rerun exactly, with new GP seeds.

### The one change

Everything is the plan of `../results_runfolds_confirm/README.md` (sections
"Question, estimand and hypotheses" to "What each outcome will mean"), except
the GP seeds:

| | First rerun | This rerun |
|---|---|---|
| GP seeds of dataset b, test run f | 100 + 5b + f | 1100 + 5b + f |
| Arms | `noleak`, `noleak_onerun_rotated` | the same |

**The new seeds keep every split.** Arm A tests on run f = s mod 5 and trains
on the other four. Arm B trains on run (f + o) mod 5 with
o = 1 + ((f + floor(s / 5)) mod 4). Adding 1000 to s leaves s mod 5 unchanged
and adds 200 to floor(s / 5); 200 is a multiple of 4, so o is unchanged too.
Seed s + 1000 therefore has the same dataset, test run and training worlds as
seed s in the first rerun (`tests/test_confirm_reseed.py` checks all 200
pairs). Only the GP's random stream differs: initial population, selection,
crossover and mutation draws.

### Kept identical

- **Data:** the same 20 datasets, `data/realistic_confirm/b00`..`b19`, not
  regenerated. `datasets.json` and `checks.json` here are byte-identical copies
  of the first rerun's; the driver refuses to train if they differ. Every row
  records the hash of the world files its worker loaded; the analysis checks it.
- **Terminal set:** `noleak` (`job.numberOfHops` and `job.transferTime` left
  out, and `pair.transferEstimate`; 3 excluded terminals per row). The driver
  refuses to run if `run_ablation.py`'s `noleak` is anything else.
- **GP settings, decoder and fitness:** POP, DEPTH, GENS, HOIST, SWITCH = 100, 4,
  300, 0.05, 10; TOP_K = 20, ROW_LIMIT = 100; default loader, batch decoder,
  weights [0.60, 0.25, 0.15]. The driver refuses other values and records them
  in every row; the analysis checks them.
- **Analysis:** `../results_runfolds_confirm/analysis.py` itself, pointed at
  this folder and these seeds (`analysis_reseed.py`): the exact two-sided
  Wilcoxon signed-rank test over the 20 block differences D_b of C, alpha 0.05
  (`wilcoxon1945individual`, metadata only); the median of the Walsh averages
  with its exact 95% interval (our implementation; `hodges1963estimates` for its
  subject only, metadata only); the mean D_b with a bootstrap interval; the
  exact 90% interval against ±0.01 (our own margin); the same five-row decision
  table; R and E descriptive only.
- **Failure rule, provenance:** as in the earlier reruns. `provenance.json` also
  holds the seed start and the hashes of the two analysis files; the analysis
  refuses to run if they changed after `train`.

### Code: the same as the earlier reruns' on the default path

This run uses a commit on top of 3b62380 holding **only** this folder and
`tests/test_confirm_reseed.py` (and the pointer in `literature_notes.md`
section 16). Other sessions' uncommitted edits are not in it. Between 2dcd789
(the first rerun's code) and 3b62380, these imported files changed:
- `include/scheduler/fitness_evaluator.h`, `include/scheduler/registry.h`,
  `data_processing/data_factory.py`: comments only;
- `thesis/experiments/run_ablation.py`, `run_experiments.py`: a new
  configuration `noprofile_nodec` (not used here), the opt-in satellite set
  `dome` of the real-units loader (`GA_SATELLITES`, removed from the
  workers' environment here), and the loader's cache key; real units are off
  in this run;
- `data_processing/real_units.py`: real units only;
- also inert here: `run_experiments.provenance()` (new, not called on this
  path), a `satellites` field in every row (`None` without real units), and
  `run_ablation.main`'s check of an earlier `ablation.json` (real units only);
- `../results_runfolds_confirm/analysis.py`: the one-line generalisation of
  its Deviation 9.

**Enforced:** `provenance.json` stores the plan-time file hashes as the first
rerun's did. The analysis stops if any of them differs from the first rerun's,
except `run_ablation.py`, `run_experiments.py`, `data_factory.py`,
`fitness_evaluator.h` and `registry.h`, which must then have exactly their
3b62380 contents (their LF-normalised sha256 are written in
`analysis_reseed.py`). Another session's later edits to those files, if
committed before the plan commit, would stop the analysis. The module is built
from this commit as `RelWithDebInfo`, in a separate checkout. The first
rerun's driver, used by `reproduce`, does not remove `GA_SATELLITES` from its
workers' environment; it acts only with real units on, which that driver
turns off.

**Reproduction check (pre-registered).** Before training,
`run_reseed.py reproduce` reruns the first rerun's two arms with its seeds on
blocks b00 and b01 (fixed now), with the first rerun's own driver, at this
commit and module, and compares C and the selected tree of all 20 runs with the
stored rows. The analysis counts it only if `reproduce/result.json` names
this run's commit and module.
- All 20 identical: the comparisons with the earlier reruns below are
  comparisons of GP seeds (and, for item 5, terminal sets) only.
- Otherwise: every line comparing with an earlier rerun is labelled
  "confounded with the code change". The primary analysis is not affected,
  since both of its arms come from this run.

### Checks that stop the analysis before any result

- the analysis files are not the ones hashed at `train`;
- plan-time files differ from the first rerun's other than as listed above;
- a row does not hold the planned GP settings;
- a row's test run, training runs or number of test worlds differ from those of
  the first rerun's row of the same dataset and arm with seed s - 1000 (also
  guaranteed by `analysis.py`'s split-rule checks; kept as a direct check);
- a winning rule reads an excluded input (a bug, not a result);
- any of `analysis.py`'s own row checks (dataset files, module, commit, seed
  range 1100 + 5b .. 1104 + 5b, terminal set, decoder, weights). The seed range
  is what refuses a row of the first rerun, whose arms and terminal set are
  the same. These are `assert` statements: `analysis_reseed.py` refuses to
  run under `python -O`.

The rows of the first and second reruns are loaded, with all their own checks,
before the primary result is printed.

### Added, descriptive only (no test)

Notation: D_b(X) is the block value of run X, the mean over the five test runs
of C(Arm A) - C(Arm B). NL1 = `noleak`, seeds 100.. (first rerun); NL2 =
`noleak`, seeds 1100.. (this run); NP1 = `noprofile`, seeds 100.. (second
rerun). NL1 and NP1 are coupled (above); NL2 is independent of both.

1. **Seed noise of the block values:** S_b = D_b(NL2) - D_b(NL1), its mean with
   a bootstrap interval (`analysis.py`'s procedure) and its sd; the correlation
   rho of the D_b of NL1 and NL2. Under a model of our own (D_b = mu_b + e_b,
   with mu_b the dataset's value and e_b an independent seed error of the same
   variance in both runs), 1 - rho estimates the share of the block variance
   due to the GP seed; it can exceed 1 when rho < 0. No interval for it.
2. **Per-run seed noise,** per arm: the sd over the 100 runs of
   C(seed s + 1000) - C(seed s), divided by sqrt 2. The two arms share initial
   populations at each seed, so the arms are not independent. Purely
   descriptive.
3. **Coupling check,** on the quantity the analysis uses: the 100 D_{b,f} of
   each run, minus their dataset's mean (so that dataset difficulty does not
   count as coupling). Reported: their correlations NL1-NP1, NL1-NL2 and NL2-NP1,
   and corr(NL1, NP1) - corr(NL1, NL2) with a 95% percentile bootstrap interval
   over the 20 datasets (10000 resamples, `Random(20261215)`).
4. **The three exact 90% intervals** side by side, and the absolute move of each
   end: NL1 to NL2 (seeds only), NL2 to NP1 (terminal set and independent
   seeds), and NL1 to NP1 (coupled, variant only). One replicate each.
5. **Terminal set against seed noise:** T'_b = D_b(NP1) - D_b(NL2), its mean with
   a bootstrap interval and its sd, and the ratio sd(T') / sd(S) with a 95%
   percentile bootstrap interval over blocks (the same blocks drawn for both;
   10000 resamples, `Random(20261214)`). T' and S each compare two independent
   runs; T' also changes the terminal set. T' and S share D_b(NL2) with opposite
   signs, so they are negatively correlated; the joint bootstrap keeps that.
   The coupled T_b = D_b(NP1) - D_b(NL1) is printed as a labelled variant only:
   its sd is biased low by the shared stream.
6. **Recombinations of the two observed seed sets:** for each (b, f), take
   D_{b,f} from NL1 or NL2 with probability 1/2, form the D_b and apply the
   primary procedures; 10000 draws, `Random(20261213)`. Reported: the fraction
   of recombinations whose 90% interval lies inside ±0.01 and whose test
   rejects. It interpolates between the two observed outcomes; it is **not** a
   probability over GP seeds.
7. **Ten seeds per block (secondary):** D_b as the mean over NL1 and NL2, with
   the test and the exact intervals, printed without an "inside" verdict.
   Decided now, after the first result was known: it is **not a reading** and
   enters no decision.

### What each outcome will mean (decided now)

- **The primary reading** is a third reading of the `noleak` question on the
  same datasets, not an independent replication: the data, the splits and the
  first result are shared and known. It is reported next to the first rerun's,
  with no pooling (except the secondary item 7) and no vote between them.
- **Same reading as the first rerun ("no difference larger than 0.01"):** the
  narrow pass held for one other set of seeds. This does **not** attribute the
  `noprofile` rerun's change of reading to the terminal set.
- **Another reading:** the reading is not stable under reseeding; the first
  rerun's thesis paragraph then says so. This does **not** show that the
  terminal set had no effect. A significant result in either direction is
  reported as the table says ("one run completes more" is put to the user, as
  in the first plan).
- Either way, with the first pass at 0.0002 and an equivalence pass rate of
  about one in three at no true difference (below), one more reading carries
  little information on its own; items 1 to 6 are what the run is for.
- **Item 4, location:** for each end, the absolute move NL1 to NL2 (seeds only)
  is set against the absolute move NL2 to NP1 (terminal set and independent
  seeds). If the seeds-only move is at least as large at both ends, reseeding
  alone moved the interval as much as changing the terminal set (with new
  seeds) did. One replicate each: an illustration, not an estimate of either
  effect. Item 5's means of S and T' are read the same way, with their
  intervals.
- **Item 5, ratio:** it measures only a terminal-set effect that differs between
  datasets; a uniform shift leaves it at 1. An interval covering 1: no such
  effect beyond seed noise is detectable. Above 1: a dataset-specific
  terminal-set effect, **or** a larger seed noise under `noprofile` than under
  `noleak`; this run cannot tell the two apart. Below 1: T' varies less than
  reseeding alone predicts; reported as such. Its power is low (below).
- **Item 3:** if the bootstrap interval of corr(NL1, NP1) - corr(NL1, NL2) lies
  above 0, the coupling survived training, and the second rerun's terminal-set
  description (same seed numbers) is corrected to say its spread was narrowed by
  it. Otherwise the correction says no coupling was detected in the results.
  The caveat that the initial populations are coupled is added to that
  description now, whatever item 3 gives.
- **Decision.** Whatever the outcome, the default split `runfolds` stays, on
  its validity grounds (`literature_notes.md` section 16). No other decision
  rests on this run.

### Power

For the primary reading, the second rerun's simulation
(`../results_runfolds_confirm_noprofile/power_output.txt`), at the block sd
**observed** in the first rerun (0.0207): with no true difference the test
rejects about 5% of the time and the 90% interval lies inside ±0.01 about 33%
of the time, if the 20 D_b were independent draws. Here they share datasets
with the first rerun; how strongly is what item 1 measures.

For item 5's ratio, our own simulation (`ratio_power.py`, output in
`ratio_power_output.txt`; the model of item 5 with normal errors, 20 blocks,
1000 simulated experiments per row, 2000 resamples each; Monte Carlo standard
error at most 0.016):

| True ratio | P(lower end > 1) | P(upper end < 1) | Coverage of the true ratio |
|---|---|---|---|
| 1.00 | 0.035 | 0.047 | 0.918 |
| 1.25 | 0.204 | 0.002 | 0.933 |
| 1.50 | 0.496 | 0.000 | 0.922 |
| 2.00 | 0.879 | 0.000 | 0.929 |

So a dataset-specific effect that makes T' spread 1.5 times as much as S is
detected about half the time, and the interval covers the true ratio about 92%
of the time, not 95%. The percentile bootstrap of an sd ratio is our own
choice, from no source: its interval is approximate.

### Cost

About 40 minutes of GP runs (the two earlier reruns took 41 and 40 min), plus
about 4 minutes for the reproduction check. No data generation.

### Threats and not covered

All those of the first rerun's plan, plus:
- the data and splits were used twice before and both results are known;
- only two seed sets: items 1, 2, 4 and 6 rest on one replicate per run;
- item 1's share rests on our model (independent seed errors of equal
  variance);
- item 5 assumes NP1 and NL2 are independently seeded (different seed numbers;
  their initial shape overlap is at the level of two unrelated seeds,
  `populations_output.txt`) and that the seed noise is the same under both
  terminal sets (not measured for `noprofile`);
- the code differs from the first rerun's on paths this run does not use
  (above); the reproduction check covers 2 of 20 datasets and the `noleak`
  path only. NP1 was run at 34bd557: that its code matches rests on the second
  rerun's own reproduction check (20 of 20) and on C++ changes since then
  being comments only;
- one GP setting, one margin chosen by us.

## Code

- `run_reseed.py`: `reproduce` and `train`. It reuses
  `../results_runfolds_confirm/run_confirm.py` and changes only: the seed start
  (1100), the output folder, the commit check's list and exempt outputs,
  provenance (seed start and analysis hashes), the per-dataset subprocess (this
  driver, which also checks and records the GP settings), and `GA_SATELLITES`
  in the removed environment variables.
- `analysis_reseed.py`: the checks that stop it, the first rerun's
  `analysis.py` pointed here, then items 1 to 7.
- `populations.py` (output in `populations_output.txt`): the initial
  populations of the three runs compared; no training.
- `ratio_power.py` (output in `ratio_power_output.txt`).
- `smoke_test.py` (output in `smoke_output.txt`): 2 generations, population
  10, dataset b00's new seeds and both arms. Every row must have the first
  rerun's test and training runs for seed - 1000, 3 excluded terminals and the
  dataset's own world files; its numbers mean nothing. It was run before the
  plan commit, on an export of the staged files, with the second rerun's
  module (ebac258c…; C++ sources equal to this commit's apart from comments).
- `tests/test_confirm_reseed.py`.

## Results (run 2026-12-11, generated data)

Printed by `analysis_reseed.py`, stored in `analysis_output.txt` and
`analysis.json`. Generated data only (`data/realistic_confirm`): never pool it
with results on `data/worlds`.

- **Checks before the results:** all passed (analysis code as hashed at
  `train`; planned GP settings in every row; the first rerun's test and
  training runs in every row; no winning rule reads an excluded input; plan
  files as listed under "Code").
- **Complete:** 20 of 20 blocks, 200 of 200 GP runs; none rerun, none failed.
- **Reproduction check:** the first rerun's 20 runs on b00 and b01 gave the same
  C and selected tree at this commit and module (`reproduce/result.json`). So
  items 1 to 7 compare GP seeds (and, in items 4 and 5, terminal sets) only.

**Primary, C (block = dataset), noleak with seeds 1100..**
- exact two-sided Wilcoxon signed-rank test: p = 0.898 (W+ = 109, W- = 101,
  n = 20, no zero); D_b > 0 in 12 of 20;
- Hodges–Lehmann estimate +0.0012, exact 95% interval [-0.0099, +0.0135];
- mean D_b +0.0000, 95% bootstrap interval [-0.0099, +0.0093];
- exact 90% interval [-0.0091, +0.0116]: **not inside** ±0.01;
- **reading, from the table fixed before the run: inconclusive, no evidence
  either way.**
- Secondary, descriptive: R -0.218 [-0.430, +0.014]; E +0.729 [-0.230, +1.663].
- Both arms are below shortest job first in all 20 datasets (that rule reads
  `job.transferTime`, which the arms may not; no baseline reading only allowed
  inputs was run on these datasets).

**Descriptive items (not tested).** NL1 = noleak, seeds 100.. (first rerun);
NL2 = noleak, seeds 1100.. (this run); NP1 = noprofile, seeds 100.. (second
rerun).

1. **Seed noise of the block values:** S_b = D_b(NL2) - D_b(NL1) has mean
   +0.0007 [-0.0096, +0.0108] and sd 0.0237. The D_b of NL1 and NL2 correlate
   at +0.40. Under the plan's model (independent seed errors of equal
   variance), 1 - 0.40 = 0.60 estimates the share of the block variance due to
   the GP seed: a point estimate from 20 blocks and one replicate, with no
   planned interval; with 20 blocks its uncertainty is large (a review computed
   post hoc a range of roughly 0.3 to 1 and a lower estimate by another route;
   neither is planned or stored here, so neither is a result).
2. **Per-run seed noise:** sd 0.022 (folds over runs) and 0.023 (one run) of C
   per GP run.
3. **Coupling check:** on the centred D_{b,f}, corr(NL1, NP1) = +0.25,
   corr(NL1, NL2) = +0.39, corr(NL2, NP1) = +0.10; the difference
   corr(NL1, NP1) - corr(NL1, NL2) is -0.14, 95% interval [-0.48, +0.23]. It
   does not lie above 0: **no coupling was detected in the results**, although
   the initial populations are coupled.
4. **The three exact 90% intervals:** NL1 [-0.0098, +0.0076] (inside),
   NL2 [-0.0091, +0.0116] (not inside), NP1 [-0.0106, +0.0069] (not inside).
   Absolute moves of the lower and upper ends: seeds only (NL1 to NL2) 0.0007
   and 0.0040; terminal set with new seeds (NL2 to NP1) 0.0016 and 0.0047;
   coupled variant (NL1 to NP1) 0.0009 and 0.0007. **The plan's condition is
   not met:** the terminal-set move (with independent seeds) is larger than the
   seeds-only move at both ends. One replicate each: an illustration, not an
   estimate of either effect.
5. **Terminal set against seed noise:** T'_b = D_b(NP1) - D_b(NL2) has mean
   -0.0020 [-0.0116, +0.0077] and sd 0.0228; sd(T') / sd(S) = 0.97, 95%
   interval [0.72, 1.30], which covers 1: no dataset-specific terminal-set
   effect beyond seed noise is detectable (the plan's power: a ratio of 1.5 is
   detected about half the time). Read like item 4, the means fail the same
   way: |mean T'| = 0.0020 is larger than |mean S| = 0.0007. The ratio does not
   address a uniform shift, and the interval of mean T' does not exclude one of
   up to about 0.01. Coupled variant T: mean -0.0013, ratio 1.06 [0.73, 1.46].
6. **Recombinations of the two observed seed sets:** the 90% interval lies
   inside ±0.01 in 49% of 10000 recombinations; the test rejects in none. Not a
   probability over seeds.
7. **Ten seeds per block (secondary, not a reading):** p = 0.870,
   Hodges–Lehmann +0.0010, exact 95% interval [-0.0097, +0.0091], exact 90%
   interval [-0.0074, +0.0074].

**What this means.** The first rerun's reading, "no difference larger than
0.01", does not hold under new GP seeds on the same datasets and splits: this
run's reading is "inconclusive", and the first rerun's pass is not stable
under reseeding. As fixed in the plan, this does **not** show that the
terminal set had no effect. What the run does show:
- Whether the ±0.01 check passes depends on the GP seeds at this design: the
  first rerun passed, the same design with new seeds did not. One GP run's C
  has a seed-to-seed sd of about 0.022, twice the margin. The share of the
  block variance due to the seeds is uncertain (item 1: a point estimate of
  0.60 under our model).
- On the terminal set, only item 5's ratio speaks, and it detects no
  dataset-specific terminal-set effect beyond seed noise (low power). The
  location comparisons of items 4 and 5 did **not** meet the plan's condition:
  the terminal-set change moved the interval ends and the mean more than
  reseeding did, in one replicate each. So this run neither attributes the
  `noprofile` rerun's change of reading to the seeds nor excludes a
  terminal-set effect.
- The coupling of the initial populations was not detected in the results
  (item 3, interval [-0.48, +0.23]), which cannot exclude it.

None of the three readings found a difference, and none passed robustly. The
split `runfolds` stays, on its validity grounds. Scope: generated data, data
and splits used twice before with the results known, one GP setting, a margin
chosen by us, two seed sets.

## Run log

Run on 2026-12-11 (UTC) from commit 9e7eaf9, in a separate checkout
(`~/.cache/ga-scheduler-env/reseed-wt`, `data/orbits` and
`data/realistic_confirm` linked in), with a module built from a clean copy of
9e7eaf9 as `RelWithDebInfo` into `~/.cache/ga-scheduler-env/run-reseed/`
(sha256 db7e53dc…) and `PYTHONPATH` set to it.
- `reproduce`: about 3 minutes, before `train`; log `reproduce_output.txt`.
- `train`: `provenance.json` records the start (23:06:44 UTC); the first
  dataset call is stamped 23:06:45 and the last 23:38:14 (it took 107 s), in
  `bNN/_call/run_output.txt`; about 33 minutes; log `train_output.txt`.
- `analysis_reseed.py`: output in `analysis_output.txt`.

The logs were written to a scratch folder and copied here with
`provenance.json`, `reproduce/`, `bNN/` and the analysis output.

The steps as planned, for comparison. In WSL, each step after the previous one:

    # 1. Commit and push the plan and code (only these files), then check out
    #    that commit in a separate worktree, outside the repository:
    git worktree add --detach ~/.cache/ga-scheduler-env/reseed-wt <commit>
    ln -s <repo>/data/orbits ~/.cache/ga-scheduler-env/reseed-wt/data/orbits
    ln -s <repo>/data/realistic_confirm ~/.cache/ga-scheduler-env/reseed-wt/data/realistic_confirm
    # 2. Build the module from a clean copy of <commit> (git archive), RelWithDebInfo,
    #    into ~/.cache/ga-scheduler-env/run-reseed/, and set PYTHONPATH to it.
    # 3. From the worktree root:
    python3 thesis/experiments/results_runfolds_confirm_reseed/run_reseed.py reproduce
    python3 thesis/experiments/results_runfolds_confirm_reseed/run_reseed.py train
    python3 thesis/experiments/results_runfolds_confirm_reseed/analysis_reseed.py | tee \
        thesis/experiments/results_runfolds_confirm_reseed/analysis_output.txt
    # 4. Copy provenance.json, reproduce/, bNN/, analysis.json, analysis_output.txt
    #    and the logs back into this folder.

## Deviations

1. (2026-12-12, after the run) The plan's "Code" section says the plan commit
   holds only this folder, the test file and the pointer in
   `literature_notes.md`. Commit 9e7eaf9 also changed
   `thesis/chapters/experiments.tex` and
   `../results_runfolds_confirm_noprofile/README.md` (the caveat on coupled
   initial populations that the plan adds). Neither file is on the run path.
   Otherwise the run followed the plan.
