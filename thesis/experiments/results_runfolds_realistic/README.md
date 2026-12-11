# Training on all simulation runs: folds over runs (generated data)

Generated worlds (`data/realistic/worlds`, 5 simulation runs x 30 windows):
never pool these results with `data/worlds`. Decision record:
`thesis/literature_notes.md`, section 16. Split code:
`thesis/experiments/world_split.py`.

## Plan, written 2026-12-11 before the run

**Question.** Does a rule trained on 20 worlds taken from 4 simulation runs
complete more tasks on an unseen run than a rule trained on 20 worlds of a
single run?

**Hypothesis.** Yes: more varied training worlds (other orbit passes, other
random workloads) give rules that generalise better to a new run.

**Decided before the run.** The new default split (folds over runs) is adopted
on validity grounds: every run is trained on across the folds, and no rule is
tested on a run that gave it a training world. A result where the one-run arms
do as well or better would be reported as such and would *not* reverse the
split; it would only mean that this experiment gives no evidence that training
on several runs helps.

**Configurations** (`run_ablation.py`, terminal set of `noleak` = today's
`main.py` default, all other settings as in every earlier ablation). The one
thing that differs is the set of 20 training worlds:

| Config | Training worlds (seed s, test run f = s mod 5) |
|---|---|
| `noleak` (split `runfolds`) | 5 evenly spaced worlds (windows 3, 9, 15, 21, 27) of each of the 4 runs other than f, interleaved by run |
| `noleak_onerun_spaced` | 20 evenly spaced worlds of the single run (f + 1) mod 5 |
| `noleak_onerun` | the first 20 worlds of run (f + 1) mod 5: the old protocol, moved to another run |

All three are tested on the 30 worlds of run f, so seed s has the same test
set in every configuration.

**Runs.** Seeds 0 to 19 for each configuration: 4 seeds per test run. 20 is the
project convention (`literature_notes.md` section 13).

**Primary metric and comparison.** Completion ratio C on the test run.
`noleak` against `noleak_onerun_spaced` (only the number of runs differs; both
take evenly spaced windows). Because seed s has the same test run in both
configurations, and the test runs differ a lot from each other (shortest job
first: C from 0.233 to 0.321 across runs), the primary test is **paired**: the
two-sided Wilcoxon signed-rank test on the 20 per-seed differences
[wilcoxon1945individual], exact null distribution, alpha = 0.05. Effect size:
Vargha-Delaney A12 [vargha2000a12] on the per-seed values, the share of seeds
where `noleak` is higher, and a bootstrap 95% interval of the mean paired
difference (10000 resamples, seed 0).

**Secondary** (reported without a multiple-comparison correction, and so not
used for claims on their own):

- `noleak` against `noleak_onerun` (contiguous windows of one run), same tests.
- R and E for both comparisons, same tests.
- The two-sided Mann-Whitney U test [mann1947test] for every comparison, for
  continuity with sections 12 to 15 (it ignores the pairing).
- Mean C per test run and configuration (descriptive).

## Command

    python3 thesis/experiments/run_ablation.py --seeds 20 \
        --configs noleak,noleak_onerun_spaced,noleak_onerun --reference noleak \
        --worlds-dir data/realistic/worlds \
        --out thesis/experiments/results_runfolds_realistic

Then the analysis of this plan:

    python3 thesis/experiments/results_runfolds_realistic/posthoc.py

## Results (2026-12-11, uncommitted working tree on top of commit 9d27d00)

Run time 844 s (15 worker processes on 16 cores). Full output: `run_output.txt`, `posthoc_output.txt`.
Medians [IQR] over 20 seeds; diff = mean of the paired per-seed differences
`noleak` minus arm, bootstrap 95% interval; p two-sided exact Wilcoxon
signed-rank (paired) and Mann-Whitney U (unpaired); A12 of `noleak` over the arm.

| Metric | `noleak` (4 runs) | `onerun_spaced` | `onerun` |
|---|---|---|---|
| C | 0.2287 [0.2142, 0.2450] | 0.2386 [0.2250, 0.2500] | 0.2406 [0.2282, 0.2684] |
| R | 14.07 [13.92, 14.48] | 14.21 [14.03, 15.00] | 14.40 [14.03, 15.37] |
| E | 157.6 [149.1, 174.0] | 156.9 [146.6, 173.8] | 157.1 [147.6, 174.8] |

| Comparison | Metric | diff [95% CI] | Wilcoxon p | A12 | `noleak` higher | MW p |
|---|---|---|---|---|---|---|
| **vs onerun_spaced (primary)** | **C** | **−0.0122 [−0.0229, −0.0014]** | **0.033** | **0.36** | 6/20 | 0.13 |
| vs onerun_spaced | R | −0.313 [−0.573, −0.073] | 0.012 | 0.33 | 5/20 | 0.060 |
| vs onerun_spaced | E | +0.60 [−0.34, +1.58] | 0.32 | 0.53 | 12/20 | 0.80 |
| vs onerun | C | −0.0174 [−0.0273, −0.0073] | 0.006 | 0.34 | 5/20 | 0.086 |
| vs onerun | R | −0.490 [−0.836, −0.170] | 0.030 | 0.32 | 6/20 | 0.053 |
| vs onerun | E | +1.02 [+0.03, +2.03] | 0.070 | 0.52 | 12/20 | 0.83 |

Mean C per test run (4 seeds each): `noleak` 0.209, 0.232, 0.261, 0.207,
0.239; `onerun_spaced` 0.208, 0.233, 0.285, 0.247, 0.236; `onerun` 0.194,
0.238, 0.297, 0.234, 0.272. Hand-written "shortest job first" on the same runs:
0.233, 0.244, 0.321, 0.253, 0.287 (`run_experiments.py --baselines-only`).

The bootstrap interval treats the 20 seeds as independent, which they are not
(see below), so it is too narrow. A12 is the unpaired effect size;
`run_output.txt` prints the same comparison the other way round (arm over
`noleak`, 0.64). On average over its 4 seeds, every configuration stays below
shortest job first on every test run.

**Reading of the planned analysis.** The hypothesis is **not supported**. The
planned paired test points the other way (p = 0.033): fewer completed tasks for
the rules trained on four runs. R is a secondary metric, so its lower value is
reported only as a description; it is a mean over scheduled tasks, so fewer
completions can lower it by themselves.

**Post-hoc analysis, added after the referee review** (`posthoc.py`, second
part). The planned pairing is weaker than the plan assumed. Within one test run
the 4 seeds of an arm share **one** training set, and seed s of two arms trains
on different worlds, so pairing seed s with seed s inside a test run is
arbitrary. The independent units are the 5 (training set, test run) pairs.

| C, `noleak` minus arm | per test run 0..4 | Wilcoxon over the 5 test runs | planned p over 2000 random pairings inside each run (5%, median, 95%) | within-run permutation, seeds as units |
|---|---|---|---|---|
| `onerun_spaced` | +0.0013, −0.0012, −0.0240, −0.0399, +0.0027 | p = 0.625 (cannot be below 0.0625) | 0.026, 0.045, 0.066 (27.5% above 0.05) | p = 0.025 |
| `onerun` | +0.0154, −0.0066, −0.0359, −0.0266, −0.0334 | p = 0.188 | 0.003, 0.007, 0.017 | p = 0.0015 |

The primary difference comes from **two** test runs (2 and 3, for which the
one-run arm trained on runs 3 and 4). It is not significant when the five
training sets are the units (and with five it cannot be), and whether the
planned seed-level test falls below 0.05 depends on the arbitrary pairing. The
permutation test treats seeds as units and so ignores the shared training sets.
**Conclusion:** this experiment gives no evidence that training on several runs
raises C on an unseen run, and it does not establish that it lowers C. Every
configuration has 19 or 20 distinct outcomes out of 20, so repeated rules do
not explain the result. The one-run arms always train on run (f + 1) mod 5, so
"one run" is confounded with that particular run, and the arms also differ in
which worlds the loop visits twice. The plan's "only the number of runs
differs" was too strong.

**Post-hoc overlap check** (written after the run, `satellite_overlap.py`,
`satellite_overlap_output.txt`): the five runs share **no** satellite, so the
one-run arms gain nothing from satellites in common with the test run. Inside
one run, consecutive worlds share 71% of their satellites (Jaccard), any two
worlds 19%, worlds of different runs 0%. Under the old split the test worlds 20
to 29 had 100, 92, 91, 83, 75, 57, 25, 33, 38 and 22% of their satellites in
the training worlds, and worlds 30 to 149 none: about 10 of the 130 old test
worlds overlapped with training. Whether that overlap makes a test score
optimistic has **not** been measured. The loader rescales every satellite
attribute per world (`data_factory.py`), so shared satellite names need not
mean shared inputs.

**Decision.** As planned before the run, the fold split stays the default on
multi-run data. Its grounds before the run: every run is used for training, and
no rule is tested on a run that gave it a training world. The overlap check
came afterwards. It only shows that part of the old split's test set was not
independent of training; it does not show that the old scores were too high.

**Provenance.** `commit.txt` names 9d27d00, but the split code
(`world_split.py`) was not committed, and `run_ablation.py` and
`run_experiments.py` were modified in a working tree that other sessions were
also editing. Git cannot show that the plan came first. The only evidence is
that `posthoc.py` (the planned analysis) was last written at 14:51:13, before
the run started (about 14:51:40: `ablation.json` at 15:05:44 after an 844 s
run). Commit the split code and re-run before citing this result as
confirmatory.

**Reproducing earlier results.** `--split first20` was checked to reproduce GP
runs, not only the baselines: `run_ablation.py --seeds 3 --configs
baseline,nohops --split first20` gives the same C, R, E and tree as
`results_nohops_realistic/ablation.json` for all 6 runs.

**Not covered.** Generated data only, one generator seed, half the
constellation; 4 seeds and one training set per test run and arm; the one-run
arm's training run was not varied; one training-set size (20); the stratified
option B and the leave-runs-out option D were not run; no repetition on fresh
seeds. A confirmatory follow-up would vary the one-run arm's training run and
take the test run as a block in an analysis planned before that run.
