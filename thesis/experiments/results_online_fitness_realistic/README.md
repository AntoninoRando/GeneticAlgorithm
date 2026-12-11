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
Added after the run (post hoc): `headroom.py` and `headroom_output.txt`, and the last section of
`posthoc.py`.

## Results (run on 2026-12-11)

Build `RelWithDebInfo` (optimised). 80 runs in 913 s with 15 processes (45 to 259 s per run). No
run, seed or world was dropped. Every number below is printed by `posthoc.py`
(`posthoc_output.txt`) or `headroom.py` (`headroom_output.txt`).

**Can the date of the plan be proven? No.** The plan, the power calculation and the analysis
code were written before the run, but they were not committed before it. The run started at
18:16:04 UTC (`commit.txt`, which lists the files that were uncommitted then, without their
content); the first commit holding this folder (`ebc7ff5`, 18:26:50 UTC, made by another session
working in the same checkout) already contains 45 lines of `run_output.txt`, none of them from
`online+c`. So git shows that the plan and the planned analysis existed before any result of
`online+c` and before the analysis could be run, not that they preceded the first runs. The
planned part of `posthoc.py` has not changed since that commit; what was added later is appended
under "POST HOC".

| Config | Fitness | test C, mean | median [IQR] | training C | mean size | distinct rules |
|---|---|---|---|---|---|---|
| `online` | population-relative, with energy (old default) | 0.8754 | 0.8712 [0.8547, 0.8739] | 0.8867 | 4.8 | 12 |
| `online+fixed` | fixed bounds, with energy | 0.8709 | 0.8637 [0.8542, 0.8727] | 0.8830 | 8.6 | 17 |
| `online+cr` | fixed bounds, no energy (the choice) | 0.8734 | 0.8715 [0.8635, 0.8739] | 0.8837 | 9.0 | 17 |
| `online+c` | C alone | 0.8794 | 0.8737 [0.8712, 0.8739] | 0.8898 | 1.0 | 2 |
| random search, same budget | | 0.8793 | | 0.8908 | 11.6 | 20 |
| best hand-written rule (most energy left) | | 0.8809 | | | 1 | |
| upper bound | | 0.9295 | | | | |

**Planned, confirmatory** (test C, `online+cr` minus the arm, 20 seed pairs, exact Wilcoxon
signed-rank, Holm over the three):

| Against | mean difference (bootstrap 95% CI) | median | higher / equal / lower | A12 | p | Holm-adjusted p |
|---|---|---|---|---|---|---|
| `online` (H1, primary) | -0.0020 (-0.0058, +0.0012) | +0.0000 | 7 / 6 / 7 | 0.51 | 0.50 | 0.65 |
| `online+c` (H2) | -0.0060 (-0.0106, -0.0019) | -0.0007 | 3 / 6 / 11 | 0.40 | 0.0067 | 0.020 |
| `online+fixed` (H3) | +0.0025 (-0.0022, +0.0071) | +0.0001 | 10 / 4 / 6 | 0.56 | 0.32 | 0.65 |

Test runs as units (descriptive, planned): the difference against `online+c` is negative in 4
of the 5 test runs (-0.0068, -0.0154, -0.0060, +0.0002, -0.0019; p = 0.125 over five units,
where it cannot be below 0.0625); against `online` positive in 2 of 5 (p = 0.63), against
`online+fixed` in 2 of 5 (p = 0.81).

**Reading of the planned tests.**

- **H2 is rejected in the opposite direction, with a narrow scope.** *Given these five
  training/test pairs*, and over the search's randomness, the chosen fitness tends to reach a
  lower test C than C alone (adjusted p = 0.020). The mean difference is -0.006, beyond the
  smallest effect of interest, but the interval reaches -0.0019 and the median difference is
  -0.0007: the mean is carried by a minority of seeds. With the test runs as units, the
  independent units of this design, the same comparison has p = 0.125. Post hoc, leaving one
  test run out gives an adjusted p of 0.097 without run 0 and 0.126 without run 2 (0.021 to
  0.048 without each of the other three). This is the outcome the plan named as the reason to
  revisit the choice; it is weak evidence, not an established difference.
- **H1 and H3: no significant difference at the 5% level, and inconclusive.** The per-seed
  differences have a standard deviation of 0.008 and 0.011 (post hoc); for 0.01 the planned
  power to detect 0.005 was 0.53 (0.34 at the first Holm step). The power was computed for
  continuous differences; 6 and 4 of the 20 differences are exactly zero and are dropped by the
  test, so the real power is lower.
- A12 is computed on the 20 values of each arm, pooled over the five test runs, whose levels
  differ (0.84 to 0.93): it is close to 0.5 for that reason alone, and the paired differences
  are the better measure here.
- These are statements about the distributions of test C over the search's randomness on five
  folds of one generated data set, whose worlds were also used to design the setting.

**Secondary (uncorrected, descriptive).**

- *No arm is higher on average than random search with the same budget or than the best
  hand-written rule.* Random search: 0.8793. `online+cr` is 0.0058 below it on average (above
  it in 5 seeds, equal in 2, below in 13; p = 0.011), `online+fixed` 0.0083 below (p = 0.004),
  `online` 0.0038 below (p = 0.083), `online+c` level with it (+0.0002, above it in 11 seeds,
  p = 0.44). Against "most energy left" (0.8809): `online+c` -0.0014 (above in 0 seeds, equal in
  18), the other three -0.005 to -0.010 on average (p from 0.0004 to 0.002); `online+fixed` is
  above the rule in 3 seeds and `online+cr` in 2, `online` in none. The comparison with random
  search favours random search: it selects its rule by the mean training C over all 20 training
  worlds, which the GP arms do only among their 20 best by fitness; and it is paired with the
  GP runs only through the fold, not through the initial population.
- *Selection from the whole final population* (mean training C, then R) brings the arms
  together: 0.8771, 0.8768, 0.8772, 0.8787; `online+cr` minus `online+c` is then -0.0015
  (p = 0.24). The two selections differ in 16 of 20 seeds for the two fixed-bound arms and in 1
  for `online+c`.
- R and E: no difference at 0.05 except E against `online+c` (+163 J, p = 0.025), which
  follows from accepting other jobs.

**Post hoc** (added after seeing the results and after an independent review of this
write-up; last section of `posthoc_output.txt`, and `headroom_output.txt`). None of this was
planned, so none of it is a test of a hypothesis.

- *How much of H2 arises in the final selection.* Per seed, the difference with the planned
  selection minus the difference with the whole-population selection is -0.0045 on average
  (95% CI -0.0083 to -0.0013; p = 0.008): about three quarters of the -0.0060. The planned
  selection takes the 20 best by a fitness measured on the last training world only.
- *What C alone finds, and why.* The selected rule has one node in 20 of 20 seeds:
  `sat.remainingEnergy` in 18 and `pair.transferEstimate` in 2; its test C equals that of the
  hand-written rule "most energy left" in 18 seeds; the final populations have a structural
  diversity of 0.11 (0.42 to 0.68 in the other arms). Two readings fit, and the experiment does
  not separate them: (a) the search finds the best simple rule; (b) drift: with C alone most
  trees of a world tie, a tournament keeps the first tree drawn on a tie
  (`scheduler_gp.h`, `tournamentSelectRng`), and hoist mutation only ever shrinks a tree, so a
  population under mostly tied fitness is expected to shrink to single terminals whatever they
  are worth. In favour of a part of chance: on test run 1 the two terminals have the same
  training C to five decimals (0.914965 and 0.914964), the two seeds that kept
  `pair.transferEstimate` score 0.8419 on the test run and the two that kept
  `sat.remainingEnergy` 0.8560. A control (hoist rate 0, or a constant fitness) was not run.
- *The other arms* select `sat.remainingEnergy` in 9 (`online`), 3 (`online+fixed`) and 4
  (`online+cr`) seeds and other rules elsewhere, some of one node (`sat.bandwidth`, twice under
  `online+fixed`), some above the hand-written rule (5 runs in all), most below it.
- *There is almost no room to show a gain.* For each seed, the best of the 1500 random trees
  **chosen on the test run itself** (an oracle, not an obtainable rule) is above "most energy
  left" by 0.0000 to 0.0021 (mean 0.0008), in no seed by the 0.005 of interest; a median of 5 of
  the 1500 trees are above the rule at all (0 to 44). The upper bound is 0.049 above the rule,
  but nothing in this sample of the search space comes near it. So no fitness could have shown
  an improvement of the size of interest over the hand-written rule here; the experiment could
  only show which fitness loses less.

**What this does and does not show.** With this terminal set, decoder and data, GP with any of
the four fitnesses did not on average produce a rule better than "send the job to the satellite
with most energy left", and the sampled search space holds almost nothing better. The chosen
fitness did worse than C alone on test C on these five folds, mostly through the final selection
step. It does not show that C alone searches better (it shrinks to one terminal, which may be
drift), nor that the fitness is what limits the result: the terminal set (no input for the
deadline, the slack or the job's energy) and the selection step were not varied. One generated
data set, five folds, worlds used to design the setting: a confirmation needs freshly generated
worlds.

**Threats to validity.** Internal: the plan's date is not provable from git (above); the
selection of the final rule uses the fitness of the last training world only and breaks ties by
index; the random-search baseline selects by training C over all 20 training worlds. External:
generated data, half the constellation, one data seed, five test runs. Construct: C here is the
success rate by construction (the deadline is a filter), and the rule chooses where, not
whether.

**Refinement (2026-12-11, later the same day).** "No input for the deadline, the slack or the
job's energy" (plan and results above): the deadline and the energy of a job are determined by
`job.executionTime` and `job.imageSize`, so such inputs would add no information; but a tree has
no constants and cannot build them. The "upper bound" of the tables is the pooled-battery
ceiling, not Proposition 4; a tighter one (0.9145) leaves at most 0.034 on average to any rule.
See `../results_online_inputs_realistic/README.md`.
