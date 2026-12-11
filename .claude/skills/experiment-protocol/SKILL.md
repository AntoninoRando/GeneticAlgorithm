---
name: experiment-protocol
description: Use before planning, running, comparing or reporting any GP experiment, ablation or baseline comparison (thesis/experiments/, run_ablation.py, run_experiments.py, main.py runs), and before writing that one setting is better, worse or equivalent to another.
---

# Experiment protocol

The rule: **no claim that one setting is better without a plan written before
the run, independent seeded runs, a test and an effect size.** A single run, or
a mean ± sd without a test, supports "we observed", never "X is better".

## 1. Before running: write the plan down

Write it in the reply to the user (and later in the reading/decision note):

- **Question and hypothesis.** One sentence each. Say what result would make
  you reject the change (decide this now, as in section 12 of
  `thesis/literature_notes.md`, where removing the hop count was decided on
  validity grounds before the experiment).
- **Primary metric**, decided in advance (usually completion C on the test
  worlds), plus the secondary metrics (R, E). Changing the primary metric
  after seeing results is not allowed; report it if it happens.
- **Configurations** compared, and the one thing that differs between them.
- **Data.** Which worlds directory, which train/test split. Results on
  generated worlds (`data/realistic/worlds`) are labelled "generated data"
  and **never** pooled with results on `data/worlds`.
- **Runs.** Independent runs, each with its own seed, the same seed list for
  every configuration. Use at least 20 for any claim: this is a project
  convention (the hop-count study, `literature_notes.md` section 12, used 20),
  not a number taken from a source. Earlier ablations used 10, and the app and
  `menu.py` default to 10, which is fine for trying things out. Some GP
  scheduling papers in the notes use 30. State the number and why.
- **Cost.** Estimate the wall-clock time from a short timed run. Long runs need
  the user's go-ahead (AGENT.md); ask with the estimate.

## 2. Analysis

For two configurations, per metric, over the per-seed values:

- Two-sided Mann–Whitney U test [`mann1947test`], as implemented in
  `thesis/experiments/run_ablation.py` and `app/analysis.py`.
- Effect size: Vargha–Delaney
  $A_{12} = P(X > Y) + \tfrac12 P(X = Y)$ [`vargha2000a12`], estimated as
  $\hat A_{12} = (R_1/m - (m+1)/2)/n$ with $R_1$ the rank sum of the first
  sample, $m, n$ the sample sizes. 0.5 means no difference.
- A bootstrap 95% interval for the difference of means or medians when the
  size of the effect matters (section 12 uses 10000 resamples).
- More than two configurations, or several metrics tested as separate claims:
  correct for multiple comparisons (Holm's step-down method controls the
  family-wise error rate; it is **not yet in the bib**, verify it with the
  `cite-verify` skill before citing it). Say which correction you used.
- Methodological background: non-parametric tests for evolutionary algorithms
  [`derrac2011tutorial`], tests for randomised algorithms
  [`arcuri2014hitchhiker`]. Both are **metadata only, not read**: do not
  attribute specific recommendations to them until the relevant section is
  read (see `thesis/literature_notes.md` section 13).

## 3. Reporting

Report, per configuration and metric: number of runs, median and IQR (or mean
and sd, then say so), p-value with the test name, $\hat A_{12}$, and the data
set. Then:

- **Not significant is not "equivalent".** Write "no significant difference
  at the 5% level", never "the same", unless an equivalence test was run.
- **Say what was not covered**: one data seed, half the constellation, only
  generated worlds, a single train/test split, etc.
- **Threats to validity**: internal (bugs, leakage between train and test,
  tuning on the test set), external (generated data, one constellation),
  construct (does the metric measure what we care about?).
- Results go under `thesis/experiments/results_<name>/` with the exact
  command line, the seeds and the git commit, so they can be reproduced.

## 4. Never

- Call one setting better from one run or one seed.
- Tune parameters while looking at the test worlds.
- Drop runs, seeds or worlds after seeing results without reporting it.
- Mix generated-data and original-data results in one table or claim.
