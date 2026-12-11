# Which fitness to train with under the online decoder (generated data)

Generated worlds (`data/realistic/worlds`, 5 simulation runs x 30 windows), loaded with
`--real-units` and decoded with the online decoder and the estimated transfer time. This is
another problem than every result with the default loader or the batch decoder: never pool
these results with those, nor with `data/worlds`. Decision record:
`thesis/literature_notes.md`, section 19.

## Plan, written 2026-12-11 before the run

**Question.** With the online decoder, does the fitness used for training change the
completion ratio C that the evolved rule reaches on an unseen simulation run?

**Background.** On 2026-12-11 the user chose, for this decoder, the fixed-bound fitness of C and
response time without the energy term (`online+cr`), on evidence from random trees only
(section 19, `results_online_realistic/posthoc.txt` section 11). That evidence says which
fitness can rank a tree with fewer accepted jobs first; it says nothing about what a search
finds. This experiment is the first GP run in this setting.

**Hypotheses.** (H1) `online+cr` reaches a higher test C than the old default fitness
(`online`). (H2) `online+cr` reaches a higher test C than C alone (`online+c`), because within
one world most trees tie on C. (H3) Given fixed bounds, dropping the energy term changes test C
(`online+cr` against `online+fixed`).

**Decided before the run.** The choice of `online+cr` stands unless a planned test below shows
`online+cr` *lower* than another arm at the corrected 5% level; in that case the note will say
so and recommend revisiting the choice. "No significant difference" will be reported as no
evidence that the fitness matters for test C here, with the power given below, never as
"equivalent".

**Configurations** (`run_ablation.py`; terminal set without `job.numberOfHops` and
`job.transferTime`, estimated transfer, online decoder, population 100, depth 4, 300
generations, one training world per generation, all as in the earlier ablations). The one thing
that differs is the fitness:

| Config | Normalisation | Weights (jobs / response / energy) |
|---|---|---|
| `online` | over the population | 0.60 / 0.25 / 0.15 (old default) |
| `online+fixed` | fixed bounds | 0.60 / 0.25 / 0.15 |
| `online+cr` | fixed bounds | 0.60 / 0.25 / 0 (the choice) |
| `online+c` | none needed | 1 / 0 / 0 (C alone) |

**Data and split.** `data/realistic/worlds`, split `runfolds` (folds over runs,
`world_split.py`): seed s is tested on the 30 worlds of run s mod 5 and trained on 20 worlds, 5
from each other run. All 150 worlds were used to design the setting (sections 17 to 19), so
this experiment is not a confirmation on fresh data.

**Runs.** Seeds 0 to 19 in every configuration: four seeds per test run. 20 is the project
convention (section 13), a floor and not a justification; the power is given below.

**Design.** Paired by seed: seed s has the same initial population, the same 20 training
worlds in the same order and the same 30 test worlds in every configuration; only the fitness
differs. The four seeds of one test run share their training set and test set, so the 20 seeds
are replicates of the search's randomness *given* the five (training set, test run) pairs, not
20 independent data sets. Two views are therefore reported, and only the first is used for the
decision rule:

1. *Seeds as units, given the five folds* (planned, confirmatory): two-sided exact Wilcoxon
   signed-rank test on the 20 per-seed differences of test C [wilcoxon1945individual]; zeros
   dropped, tied |d| given mid-ranks (this script's convention). It answers "does the fitness
   change what the search finds on these five training/test pairs".
2. *Test runs as units* (descriptive): the five per-run mean differences, their signs, and the
   same test over the five (its p cannot be below 0.0625). It shows whether the direction holds
   across data.

**Primary metric:** completion ratio C of the selected rule on the test run. **Family of
confirmatory tests** (three, Holm's step-down correction [holm1979simple], family-wise 5%):
`online+cr` against `online` (H1, primary), against `online+c` (H2), against `online+fixed`
(H3).

**Effect size.** Mean and median of the per-seed differences, wins/ties/losses, Vargha-Delaney
A12 on the per-seed values [vargha2000a12], and a percentile bootstrap 95% interval of the mean
paired difference (resampling the 20 differences, 10000 resamples, bootstrap seed 0).

**Smallest effect of interest:** 0.005 of C, a quarter of the spread between the five
hand-written rules (0.861 to 0.881) and about 14 requests of the roughly 2870 of a test run.
The best hand-written rule is 0.049 below the upper bound. **Power** (`power.py`,
`power_output.txt`, written before the run): the spread of the per-seed differences is not
known before the first run, so the simulation gives the power for three assumed standard
deviations.

**Power, computed before the run** (`power_output.txt`; 20 paired differences, a true mean
difference of 0.005, normal differences, 2000 replicates, exact Wilcoxon signed-rank):

| assumed sd of the per-seed differences | power at 0.05 | power at 0.05/3 (first Holm step) |
|---|---|---|
| 0.0025 | 1.00 | 1.00 |
| 0.005 | 0.98 | 0.95 |
| 0.01 | 0.53 | 0.34 |
| 0.02 | 0.18 | 0.09 |

So the experiment can detect 0.005 reliably only if the per-seed differences have a standard
deviation of about 0.005 or less. The observed standard deviation will be reported next to the
result, and a non-significant result with a larger spread will be reported as inconclusive.
(Rejection rate with no effect: 0.055.)

**Cost, from a timed pilot** (seed 1000, outside the experiment; three runs in parallel on a
16-core machine, optimised build `RelWithDebInfo`): 164 to 170 s per run, so 80 runs take
roughly 15 to 30 minutes with 15 processes. The pilot printed its three values of C; they were
not used for any choice in this plan, which was written before it.

**Secondary, reported without correction and not used for claims on their own:**

- R and E of the selected rule, same paired tests (under this decoder they mostly reflect which
  jobs are accepted, section 17).
- The same three comparisons on the rule selected from the *whole* final population by mean
  training C, then R (fields `C_all`, ...). The planned selection takes the 20 best by fitness
  first, with ties broken by index, which matters most for `online+c`, where most trees tie.
- Every arm against a **random-search baseline with the same budget** (`random_search.py`):
  1500 random trees per seed from the same initialisation and terminal set, each scored on the
  seed's 20 training worlds (30000 world evaluations, as 100 trees x 300 generations), the tree
  with the highest mean training C (then lowest R) tested on the same test run.
- Every arm against the five hand-written rules and the upper bound on the same test run.
- The two-sided Mann-Whitney U test [mann1947test] for the three comparisons, for continuity
  with earlier sections (it ignores the pairing).
- Tree size, distinct rules and distinct outcomes per arm; training C of the selected rule.

**Not covered:** one data seed, half the constellation, generated data; worlds also used to
design the setting; one set of GP parameters; the terminal set has no input for the deadline,
the slack or the job's energy.

## Command

```
python3 thesis/experiments/results_online_fitness_realistic/power.py
python3 thesis/experiments/run_ablation.py --worlds-dir data/realistic/worlds --real-units \
    --configs online,online+fixed,online+cr,online+c --reference online --seeds 20 \
    --out thesis/experiments/results_online_fitness_realistic
python3 thesis/experiments/results_online_fitness_realistic/random_search.py
python3 thesis/experiments/results_online_fitness_realistic/posthoc.py
```

Outputs: `power_output.txt`, `run_output.txt` and `ablation.json` (the runs),
`baselines.json` and `random_search_output.txt`, `posthoc_output.txt`, `commit.txt`.
