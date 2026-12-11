---
name: experiment-protocol
description: Use before planning, running, comparing or reporting any GP experiment, ablation or baseline comparison (thesis/experiments/, run_ablation.py, run_experiments.py, main.py runs), and before writing that one setting is better, worse or equivalent to another.
---

# Experiment protocol

The rule: **no claim that one setting is better without a plan written before
the run, independent seeded runs, a test that matches the design, and an
effect size.** A single run, or a mean ± sd without a test, supports "we
observed", never "X is better".

A model to copy: `thesis/experiments/results_runfolds_realistic/README.md`
(plan written before the run, command, commit, planned and post-hoc analysis
kept apart) and `results_runfolds_confirm/README.md` (a plan registered before
its run).

## 1. Before running: write the plan down

Write it in a `README.md` in the results folder **before** the run (a reply to
the user is not enough: it cannot be dated later), and refer to it from the
decision note:

- **Question and hypothesis.** One sentence each. Say what result would make
  you reject the change, decided now.
- **Primary metric**, decided in advance (usually completion C on the test
  worlds), plus the secondary metrics (R, E). Changing the primary metric
  after seeing results is not allowed; report it if it happens.
- **Configurations** compared, and the one thing that differs between them.
- **Data and settings.** Which worlds directory and which train/test split
  (name it: `first20` or `runfolds`, never "the default", which has changed).
  Results on generated worlds (`data/realistic/worlds`) are labelled
  "generated data" and **never** pooled with results on `data/worlds`.
  Results with `--real-units` or `--online-decoder` are another problem and
  are never pooled with default-loader results either (AGENT.md).
- **Design and unit of replication** (section 2 below): which runs are
  independent, which are paired, and therefore which test.
- **Smallest effect of interest and power.** Name the smallest difference that
  would matter, and why (for C, e.g. 0.01 of completion; or an $A_{12}$
  value). Do not attribute "small/medium/large" thresholds of $A_{12}$ to
  `vargha2000a12`: that paper is recorded as metadata only. Estimate the power
  of the planned test for that effect by simulation (below) before choosing
  the number of runs.
- **Runs.** At least 20 independent seeded runs per configuration for any
  claim. This is a **project convention**, not a number from a source, and it
  is a floor, not a justification: with 20 against 20 a two-sided rank test at
  0.05 rejects in about 33% of simulated studies for $A_{12} = 0.64$ and 64%
  for $A_{12} = 0.71$ (normal shifts, 2000 replicates, referee review of
  2026-12-11), less after a multiple-comparison correction. State the number
  and the power it gives. Earlier ablations used
  10, and the app and `menu.py` default to 10, which is fine for trying
  things out, not for a claim.
- **Cost.** Estimate the wall-clock time from a short timed run, with the
  optimised build (`scheduler.optimized` is True; record `scheduler.build_type`).
  Long runs need the user's go-ahead (AGENT.md); ask with the estimate.

**Power by simulation** (no extra package): draw two samples of the planned
size from distributions that differ by the smallest effect of interest (e.g.
normal with the shift that gives that $A_{12}$, or resampled per-seed values of
an earlier run with the shift added), apply exactly the planned test and
correction, repeat 2000 times, and report the share of rejections. Example:
`thesis/experiments/results_runfolds_confirm/power.py`.

## 2. Design decides the test

In this project a seed fixes the initial population, and with the `runfolds`
split it also fixes the test run. So:

- **Same seed list in every configuration → paired design.** Seed $s$ of
  configuration A and seed $s$ of B share an initial population (and test
  run), so their results are not independent. Test the per-seed differences
  with the Wilcoxon signed-rank test [`wilcoxon1945individual`], and say how
  zeros and ties were handled.
- **Disjoint seed lists → independent samples.** Use the two-sided
  Mann–Whitney U test [`mann1947test`]. Use it on a shared seed list only if
  you say why the pairing carries no information, and report both.
- **Name the independent unit.** When several runs share a training set or a
  test run (e.g. the 4 seeds of one test run under `runfolds`), the
  independent units are the (training set, test run) pairs, not the seeds;
  the test must be done over those units (see section 16 of the notes and
  `results_runfolds_realistic/posthoc.py`). Testing seeds as if independent
  inflates the evidence.
- **Exact or approximate.** `run_ablation.py` and `app/analysis.py` use the
  normal approximation of the rank-sum test with a continuity correction.
  With 10 to 20 runs and no ties an exact p-value differs (it is usually
  smaller); say which one you report.

## 3. Analysis

For two configurations, per metric, over the per-run (or per-unit) values:

- The test chosen in section 2.
- Effect size: Vargha–Delaney
  $A_{12} = P(X > Y) + \tfrac12 P(X = Y)$ [`vargha2000a12`], estimated as
  $\hat A_{12} = (R_1/m - (m+1)/2)/n$ with $R_1$ the rank sum of the first
  sample, $m, n$ the sample sizes. $A_{12} = 0.5$ means stochastic equality
  (neither tends to be larger), not identical distributions. For a paired
  design also report the median of the per-seed differences.
- A bootstrap 95% interval when the size of the effect matters. Fix in the
  plan the statistic (difference of means or of medians), the method
  (percentile bootstrap, resampling runs within each configuration, or
  differences for a paired design), the number of resamples (e.g. 10000) and
  the bootstrap seed, and store the script and its output with the results.
- More than two configurations, or several metrics tested as separate claims:
  correct for multiple comparisons, and list the family of tests in the plan.
  Holm's step-down procedure (implemented in `thesis/experiments/
  online_posthoc.py`; **not** in `run_ablation.py` or the app, whose
  p-values are uncorrected) is the usual choice, but **its source is not
  verified for this thesis**: it is not in Crossref and the automated fetch of
  its JSTOR page was refused (2026-12-11). Until the user or the paper itself
  confirms the reference and it is added with the `cite-verify` skill, write
  "Holm's step-down correction (reference not yet verified)" and cite nothing.
  The same holds for any other method without a bib entry (Spearman's ρ,
  rank-biserial correlation, the bootstrap).
- Methodological background: non-parametric tests for evolutionary algorithms
  [`derrac2011tutorial`], statistical tests for randomised algorithms in
  software engineering [`arcuri2014hitchhiker`]. Both are **metadata only, not
  read**: cite them only for their stated subject, and attribute no specific
  recommendation to them until the relevant section is read (see
  `thesis/literature_notes.md` section 13).

## 4. Reporting

Report, per configuration and metric: number of runs and independent units,
the design (paired or not), median and IQR as a description (or mean and sd,
then say so), the p-value with the test name and whether it is corrected,
$\hat A_{12}$, and the data set and split. Then:

- **The rank tests compare distributions, not medians.** Do not write "the
  median is significantly higher"; write "C tends to be higher (Wilcoxon
  signed-rank, p = …, $\hat A_{12}$ = …)".
- **Not significant is not "equivalent".** Write "no significant difference
  at the 5% level" and give the power for the smallest effect of interest,
  never "the same" or "do as well", unless an equivalence test was run.
- **Say what was not covered**: one data set, half the constellation, only
  generated worlds, a single train/test split, etc.
- **Threats to validity**: internal (bugs, leakage between train and test or
  from the log into the inputs, tuning on the test set), external (generated
  data, one constellation), construct (does the metric measure what we care
  about?).
- Results go under `thesis/experiments/results_<name>/` with a README holding
  the plan, the exact command line, the seeds, the split, the build type and
  the git commit, plus every post-hoc script and its output, so that every
  number quoted elsewhere can be traced to a stored file.

## 5. Never

- Call one setting better from one run or one seed.
- Tune parameters while looking at the test worlds.
- Drop runs, seeds or worlds after seeing results without reporting it.
- Treat runs that share an initial population, a training set or a test run
  as independent.
- Mix generated-data and original-data results, or real-units/online-decoder
  and default results, in one table or claim.
- Cite a method's source that is not in `thesis/references.bib`.
