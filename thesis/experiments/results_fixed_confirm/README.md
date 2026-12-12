# Fixed-bound fitness on the default inputs: confirmatory run (generated data)

Generated data only (`data/realistic_confirm`, 20 datasets). Never pool these
results with `data/worlds`, `data/realistic`, or the results of other folders.
Default loader and batch decoder. The decision record is
`thesis/literature_notes.md` section 23.

**Status: plan, draft 5 (2026-12-12), with its code.** Not run. Draft 1 was
reviewed by the referee; its 13 findings are answered in draft 2 (list at the
end). Draft 3 adds the code (section "Code") and the run steps. Draft 4
answers the review of draft 3: the energy argument is withdrawn and replaced
by a measurement, the user made Fb − P the only test, on C only, and the
guards and smoke test were strengthened. Draft 5 answers the review of draft 4
(list at the end).

**Decisions of the user.** On 2026-12-11: train P, Fb and Fc, 5 seeds per
dataset. On 2026-12-12, after the second review withdrew the energy argument:
**one primary test, Fb against P; Fc against P and Fb against Fc are
descriptive; the test is on C only and says so** (sections "Arms" and
"Analysis"). Before any training:
- the code is reviewed;
- the plan and the code are committed (only these files), as for the earlier
  confirmatory reruns;
- the module is built from that commit (section "Run steps").

After the run, only the status line, "Results", "Run log" and "Deviations" may
change.

## Why

**Earlier paired evidence (2026-11-20, `../results_ablation_realistic`).** The
configuration `fixed` has been trained once before, against `baseline`, with
the same seed in both arms. That run used:
- the full terminal set, leaking inputs included;
- the split `first20`: worlds 0–19 for training, the other 130 for testing, one
  test set;
- `data/realistic`;
- 10 seeds.

Test C(fixed) − C(baseline) was positive in 10 of 10 seeds: mean +0.0154,
sd 0.0058. Mean R̄ was higher under `fixed`, 15.8 against 14.4. That run
compared the two seed samples with a Mann–Whitney test instead of a paired
test. So the expected direction was known before the probes below.

**Exploratory findings on the default inputs (5 runs of `data/realistic`,
which were used three times):**
- **Fixed rules** (`../results_nodec_cause_realistic`). The fixed rule
  "shortest execution first" (SEF, −`job.executionTime`) reads only an input
  that `noprofile` allows. Its test C is 0.266, against 0.235 for the mean
  selected `noprofile` rule, on every test run.
- **Probe** (`../results_sef_probe_realistic`). A rule that behaves like SEF
  was present on its own in the final population of only 7 of 20 seeds.
  Two figures are **post hoc**, and they come from populations into which SEF
  was **inserted**:
  - picking from the whole final population by mean training C, without the
    top-20 filter, returns SEF in 12 of 20 seeds;
  - ranked by mean fixed-bound fitness over the 20 training worlds, SEF comes
    1st to 5th. That is not the one-world filter a fixed-bound arm uses.

No GP has been trained with the fixed-bound fitness on the `noprofile`
inputs.

## The fitness, and what it rewards

The population-relative fitness (default) is
f = 0.60 C − 0.25 R̂ − 0.15 Ê, where R̂ and Ê are min–max normalised over the
population. The fixed-bound fitness (`method.tex`, Section "Fixed-bound
fitness") is f_fix = w_C C − w_R R̃ − w_E Ẽ. Here R̃ = 1 − C(1 − R̄/Rmax) charges
each unscheduled task the largest response, and Ẽ = E/Emax. Both bounds
depend on the world only.

**Neither fixed-bound fitness is monotone in C** (`method.tex`, eq:ffix-c,
corrected after the second review). On one world

  f_fix = −w_R + C (w_C + w_R(1 − R̄/Rmax)) − w_E Ẽ,

so the coefficient of C lies in [w_C, w_C + w_R] (on one world, the plan's
setting; Proposition 1 gives R̄ ≤ Rmax). A schedule that completes more
tasks can still score lower, through a much larger mean response or, with
w_E > 0, through more energy. Draft 2 said instead that the energy term
"rewards leaving long tasks unscheduled", from the change in f_fix when one
task is added as the last task of a satellite. The batch decoder never
produces that pair of schedules: it commits while any feasible pair is left,
so a task it leaves out fits nowhere, and two trees differ in which tasks they
hold, not by one task. That argument and its 36% figure are withdrawn. The
maximality needs every score to be finite: with the strict `>` against −∞ in
`fitness_evaluator.h`, a pair scored NaN or −∞ is never committed. With the
protected operators and the default loader's finite inputs that needs an
overflow; the referee found no non-maximal schedule among 7500 (5 random
initial populations × 15 worlds of `data/realistic`).

**Measured instead** (`energy_term.py`, `energy_term_output.txt`; random
initial `noprofile` populations, seeds 0–4, 15 worlds of `data/realistic`;
exploratory, initial populations only):

| Between rules of one population | min | median | max |
|---|---|---|---|
| sd of 0.60 C | 0.0087 | 0.0218 | 0.0385 |
| sd of 0.15 E/Emax | 0.0024 | 0.0039 | 0.0068 |
| Spearman ρ, Fb against Fc | 0.70 | 0.97 | 1.00 |
| top-20 overlap, Fb and Fc | 12 | 19 | 20 |
| share of pairs with different C that Fb orders against C | 0.003 | 0.026 | 0.178 |
| the same for Fc | 0.000 | 0.003 | 0.116 |

So, **on random initial populations**, Fb and Fc rank most populations
almost alike, and the energy term varies about a fifth as much as the
completion term. Fc orders fewer pairs against C. This does not show that
trained Fb and Fc arms give alike results: arms that share an initial
population diverge as soon as their fitnesses rank one generation differently
(see "Pairing"), and the overlap goes as low as 12 of 20 here.

The fixed-bound fitness changes two things at once:
1. the fitness that drives evolution;
2. the scale of the final top-20 filter.

The counterfactual picks below separate the second, descriptively.

## Arms (option 3 chosen by the user, 2026-12-11)

Every arm uses:
- the `noprofile` terminal set;
- the split `runfolds`: train on the 20 worlds of the four runs other than
  test run f = s mod 5, and test on the 30 worlds of run f;
- POP 100, DEPTH 4, GENS 300, HOIST 0.05, SWITCH 10, TOP_K 20, ROW_LIMIT 100;
- the selection of `run_ablation.train_one`: the top 20 by the arm's own
  fitness on the last training world, then the best mean training C;
- GP seed s = 100 + 5b + f for dataset b and test run f.

| Arm | Fitness | Weights |
|---|---|---|
| P (`noprofile`) | population-relative (default) | 0.60, 0.25, 0.15 |
| Fb (`noprofile_fixed`) | fixed-bound | 0.60, 0.25, 0.15 |
| Fc (`noprofile_fixed_noenergy`) | fixed-bound | 0.60, 0.25, 0 |

Options put to the user:
1. **P against Fb**: 200 runs, about 40 min. This tests the fixed-bound option
   as it exists.
2. **P against Fc**: 200 runs, about 40 min. This tests the version without
   the energy term (draft 2's reason, a reward for dropping long tasks, was
   withdrawn; see above). It also drops energy from the objective, which is a
   modelling change (sections 19 and 23).
3. **P against Fb and against Fc**: 300 runs, about 60 min. Chosen on
   2026-12-11 with two primary contrasts and Holm's correction. Changed on
   2026-12-12, by the user, after the energy argument was withdrawn: **Fb − P
   is the only primary test**, to keep a single test with its full power. The
   initial-population measurement above is not evidence that the trained arms
   are equivalent. Fc − P is reported as a Hodges–Lehmann estimate and
   bootstrap interval, with no p-value and no reading; Fb − Fc as a block mean
   with its bootstrap interval. All three arms are still trained.

**Pairing.** All arms use the same seed, the same terminal set and the same
training worlds. Their initial populations are therefore identical, as they
were within each earlier rerun. That pairing carried little: the two arms
selected the same tree in 1 of 100 and 4 of 100 pairs, because rank-based
selection makes the arms diverge as soon as their fitnesses rank a generation
differently. What is new here is that the arms also share the training worlds.

## Data

The 20 datasets `data/realistic_confirm/b00`..`b19` are not regenerated.
`datasets.json` and `checks.json` here will be byte-identical copies of
`../results_runfolds_confirm/`'s, and the driver refuses to train if they
differ.

**These data are not fresh for Arm P.** They were used twice, for the
folds-versus-one-run question. Arm P has the same configuration and seeds as
the stored `noprofile` rows of the second rerun
(`../results_runfolds_confirm_noprofile`), so its 100 values are expected to
equal those rows. It is also known that the `noprofile` arm lies below
"shortest job first" on all 20 datasets. The fixed-bound arms have never been
run on these data. n, the margin and the decision table are those of the
earlier reruns; none was chosen from the Arm P values.

Arm P is retrained, not reused, so that every arm comes from one commit and
one module. Its rows are compared with the stored rows, C and tree, run by
run. This comparison is descriptive: a mismatch means the code changed between
the two commits. It does not stop the analysis.

Failure rule and provenance follow the earlier reruns:
- a failed run is rerun once with the same seed;
- the tree must be committed, and the module must be `RelWithDebInfo`;
- each row records its worker, the hashes of the world files, the GP settings,
  `fixed_bounds` and the weights;
- `provenance.json` holds the hashes of the analysis files, and the analysis
  refuses to run if they changed after training.

## Analysis (fixed now)

**Primary, C: Fb − P only.** D_b is the mean over the 5 seeds of dataset b of
C(Fb) − C(P). H0: the distribution of D_b is symmetric
about 0; two-sided. The test is the exact Wilcoxon signed-rank test over the
20 D_b (`wilcoxon1945individual`, metadata only), with the shared
implementation of `../results_runfolds_confirm/analysis.py`, at alpha = 0.05.
There is one test, so no correction for multiple comparisons.

Reported with it:
- the Hodges–Lehmann estimate (median of the Walsh averages) with its exact
  95% interval;
- the mean D_b with a 95% bootstrap interval (`random.Random(20261211)`,
  10 000 resamples);
- equivalence at ±0.01, from the exact 90% interval. The margin is our own,
  taken from the earlier reruns.

**Fc − P, descriptive.** The same statistics are printed for Fc − P, under
a heading that says it is not a planned test. They get no reading from the
table below. **Fb − Fc**: block mean of the difference in C with its bootstrap
interval, descriptive.

If a block is still incomplete after the failure rule, the analysis uses the
complete blocks only and prints their number with the result. No block is
replaced.

| Primary test (Fb − P) | 90% interval | Reading |
|---|---|---|
| p < 0.05, HL > 0 | not inside ±0.01 | Training with Fb completes more tasks on an unseen run. This alone does not justify a new default (below); the decision is put to the user with R and E. |
| p < 0.05, HL < 0 | not inside ±0.01 | The population-relative fitness completes more. The default stays. |
| p < 0.05, HL = 0 | any | No direction: reported as inconclusive. |
| p < 0.05 | inside ±0.01 | A difference exists, smaller than 0.01 of C. |
| p ≥ 0.05 | inside ±0.01 | No difference larger than 0.01 of C. |
| p ≥ 0.05 | not inside | Inconclusive: no evidence either way. |

The default fitness is never changed automatically.

**The test is on C only** (the user's decision, 2026-12-12). The fixed-bound
fitness weights C more directly than the default does, so a C win is partly
expected by construction. The project's objective also includes response time
and energy (AGENT.md), and no non-inferiority margin is set for them. So the
experiment answers only "does Fb give rules that complete more tasks on unseen
runs?". It cannot by itself justify a change of the default. R on common
tasks and E are reported, descriptively, for the user's decision.

**Secondary, descriptive, no test.** Paired block means with bootstrap
intervals:
- **R̄**, the mean response over the scheduled tasks. Under weakness (i) it is
  not comparable between rules that schedule different tasks.
- **R on common tasks**: per test world, the mean response over the tasks that
  both selected rules schedule (as in the probe's post hoc check E). This is
  the cost measure that stays comparable.
- **R̃ on the test worlds**: F's own time term, and so favourable to F.
- **E.**

**Was it the evolution or the final filter? (Descriptive, no extra GP runs.)**
For every arm, also record:
- the pick from its whole final population by mean training C, with no top-20
  filter;
- for every arm, the pick after a top-20 filter by f_fix with Fb's and with
  Fc's weights on the last training world. For P these are the
  counterfactuals. For Fb and Fc, the filter with their own weights must
  return their own pick (a check).

The test C of these counterfactual picks is compared with the arms' own
picks. This needs a small extension of `run_ablation.train_one`, which today
records the whole-population pick (`C_all`) only for `online`
configurations. It changes neither the selected rule nor its scores.

**Rules.**
- SEF's C on each dataset's 5 test runs, and each arm's mean C minus SEF's.
- How many winners read `job.executionTime`, and how many read
  `sat.remainingEnergy`. Both are still readable and still associated with
  the outcome (notes section 20): completed rows log `executionTime` as wait
  + CPU + network, rejected rows as CPU demand only (AUC 0.555), and rejected
  rows log the battery at the end of the run (AUC 0.855).
- The mean test C of each arm's winners, split by whether they read
  `job.executionTime` (descriptive: evolution chooses the strata).
- How many winners score exactly like SEF (same C, R̄ and E) on all 30 test
  worlds of their seed.

**Checks before any result is printed.**
- The analysis code is the code hashed at training.
- Every row has the planned GP settings, the `noprofile` terminal set
  (10 excluded terminals), and the arm's `fixed_bounds` and weights.
- No winner reads an excluded input.

**Code.** The statistical functions of `../results_runfolds_confirm/analysis.py`
are imported unchanged: the signed-rank test, the Walsh interval and the
bootstrap. Two parts are new:
- `reading()`: the table above, with the HL = 0 row and "not inside";
- `load()`: that file's version asserts `fixed_bounds` False and a one-run
  second arm.

The SEF scores and the R on common tasks need the module and the worlds. They
are computed by a separate script, `score_rules.py`, which records the module
hash and the hashes of the world files. The analysis refuses scores whose
hashes differ from `provenance.json`.

## Power (our own simulation, `power.py`, `power_output.txt`)

No paired data exist for this comparison. Three scenarios for the sd of the 20
block values:

| Block sd (source) | Power at true D = 0.005 | 0.010 | 0.015 | P(90% interval inside ±0.01) at D = 0 |
|---|---|---|---|---|
| 0.0058 (seed-level sd of the 2026-11 ablation: other terminal set, split and data) | 0.94 | 1.00 | 1.00 | 1.00 |
| 0.0103 (middle) | 0.51 | 0.98 | 1.00 | 0.98 |
| 0.0207 (earlier rerun on these blocks, another comparison) | 0.17 | 0.52 | 0.84 | 0.30 |

The ablation's sd is a seed-level sd on one test set. A block averages 5 seeds,
which would make it smaller. The block also adds the spread between datasets
and test runs, which would make it larger. Neither effect is known. The earlier
rerun's 0.0207 compared different training sets, so it is probably
pessimistic here.

**n stays at 20 datasets × 5 seeds.** At the middle scenario, an effect of
0.01 is detected almost always. At the pessimistic one it is detected half the
time, and a true zero would be declared "no difference larger than 0.01" only
30% of the time. More seeds per (dataset, test run) cell would reduce only
the seed part of that spread, at about 40 min per extra 200 runs. This is
offered to the user with the arm choice; the user kept 5 seeds (2026-12-11).

## What a result will and will not mean

- It is about the default inputs, the batch decoder, these weights, and
  generated data of one scenario. It is not about the online decoder or the
  real-units loader.
- A higher C under F is expected in part by construction: F charges
  unscheduled tasks, and its coefficient of C is at least w_C (eq:ffix-c). The comparison asks which fitness gives rules
  that complete more tasks on unseen runs. Which fitness is "right" is a
  modelling decision (sections 8, 19 and 23).
- If F wins, the counterfactual picks indicate whether its final filter alone
  would have done it. They do not separate the two causally: they are
  descriptive, on the same runs.
- Every arm may read `job.executionTime` and `sat.remainingEnergy`. Both
  are still associated with the outcome (section 20). The rule this plan
  expects a C-heavier fitness to let through, shortest execution first, reads
  `job.executionTime` itself, so SEF's lead may partly come from how the
  loader builds that value per row status. **A C win of Fb cannot separate
  the fitness from a better use of this leak.** The number of winners reading
  each input, and the C of winners that read `job.executionTime` and of those
  that do not, are reported; neither is a test. Both inputs are also part of
  the problem (task duration, energy constraint), so leaving them out of the
  rules alone would not remove the leak.

## Code

- `run_ablation.py`: two configurations, `noprofile_fixed` (= `noprofile` +
  `fixedBounds=True`) and `noprofile_fixed_noenergy` (the same + weights
  (0.60, 0.25, 0)). Earlier configurations are unchanged.
- `run_ablation.train_one`: an opt-in key `counterfactualPicks` ({label:
  weights}). When it is set, the row gains a field `counterfactual` with four
  picks from the same final population, each with its test C, R, E, training
  C, index, printed tree and lossless tree (`formula_io` JSON):
  - `selected`: the run's own pick, recomputed. The function stops if it
    differs from the pick the run made.
  - `whole`: the best mean training C over the whole population, with no
    top-20 filter.
  - `fixed_Fb` and `fixed_Fc`: the top 20 by the fixed-bound fitness with
    Fb's or Fc's weights on the last training world, then the best mean
    training C. A fixed-bound arm's filter by its own weights must return its
    own pick, which the analysis asserts.

  These fields are computed after everything else in the row. They need
  `worldsPerEval = 1`. No other configuration sets the key, so other runs are
  unchanged.
- `run_fixed.py`: the driver. It is that of
  `../results_runfolds_confirm_noprofile`, with the three arms, all on
  `runfolds`. At call time it checks run_ablation's three entries against the
  plan and adds `counterfactualPicks` = {Fb, Fc} to each. `formula_io.py` is
  added to the files that must be committed. `provenance.json` hashes
  `analysis.py`, `analysis_fixed.py` and `score_rules.py`.
- `score_rules.py`: after training, for each complete dataset, it writes
  `scores.json`. It holds:
  - SEF's per-world C, R, E on each test run;
  - each test world's Rmax;
  - the per-world scores of every selected rule, rebuilt from its lossless
    tree. The script stops if their means differ from the row by more than
    1e-9;
  - `like_sef`;
  - the responses on common tasks of Fb and Fc against P.

  It refuses a module whose hash is not `provenance.json`'s, and it prints
  only checks.
- `analysis_fixed.py`: standard library only. Before printing anything, it
  checks the code hashes, the origin of `scores.json` (module, commit, script
  hash), every row's settings, and that no excluded input is read. It then
  prints the primary analysis (Fb − P), the same statistics for Fc − P as
  descriptive, Fb − Fc, the secondary measures, the other
  picks, the rules, and the comparison of Arm P with the stored rows.
- `tests/test_fixed_confirm.py`: 15 tests. They cover the arms, the driver's
  guards, the decision table, and the analysis on made-up rows: a planted
  effect is found, no effect reads as "no difference", pure noise gives no
  "completes more", Fc gets no reading, and wrong weights, an excluded input,
  a changed analysis file, or scores from another module or script are
  refused.
- **Smoke test** (`smoke_test.py`, output `smoke_output.txt`): 2 generations,
  population 40 (larger than TOP_K = 20, so every top-20 filter leaves rules
  out; draft 3 used 10, with which every filter kept the whole population and
  the pick checks passed trivially), dataset b00, its five seeds, all three
  arms (15 runs). It checks every row's fields, prints how many runs pick
  another rule than the selected one under each alternative pick, then
  rebuilds and rescores every selected rule with `score_rules.score_dataset`.
  It prints no C. Draft 2 said two seeds and
  "deleted"; five seeds also exercise the scoring of a whole block, and the
  output is kept because it holds no result. It ran on the working tree before
  the commit, with the shared WSL module (`smoke_output.txt` records its
  hash), which was built before the comment-only change to
  `fitness_evaluator.h`.

## Run steps (in WSL, each after the previous one)

    # 1. Commit the plan and the code (only these files), then check out that
    #    commit in a separate worktree, outside the repository:
    git worktree add --detach ~/.cache/ga-scheduler-env/fixed-wt <commit>
    mkdir -p ~/.cache/ga-scheduler-env/fixed-wt/data     # data/ is not tracked
    ln -s <repo>/data/orbits ~/.cache/ga-scheduler-env/fixed-wt/data/orbits
    ln -s <repo>/data/realistic_confirm ~/.cache/ga-scheduler-env/fixed-wt/data/realistic_confirm
    # 2. Build the module from a clean copy of <commit> (git archive), RelWithDebInfo,
    #    into ~/.cache/ga-scheduler-env/run-fixed/, and set PYTHONPATH to it.
    # 3. From the worktree root:
    python3 thesis/experiments/results_fixed_confirm/run_fixed.py train | tee train_output.txt
    python3 thesis/experiments/results_fixed_confirm/score_rules.py | tee score_output.txt
    python3 thesis/experiments/results_fixed_confirm/analysis_fixed.py | tee analysis_output.txt
    # 4. Copy provenance.json, scores.json, analysis.json, bNN/ and the three logs
    #    into this folder.

`score_rules.py` refuses to run unless the tree is committed at the run's
commit (`provenance.json`), and the analysis checks that `scores.json` records
that commit and the run's module.

Expected time: about 60 min for `train` (300 runs; the counterfactual picks add
roughly 8% per run, our estimate), a few minutes for `score_rules.py`.

## Answers to the review of draft 1

1. The 2026-11 ablation was missing: added to "Why", "Power",
   `experiments.tex` and the comment in `fitness_evaluator.h`.
2. Two changes at once: the counterfactual picks were added, and
   "change only the selection" is an option in section 23.
3. Draft 2 claimed that the energy term rewards dropping long tasks and
   added the energy-free arm Fc for it. The second review showed that the
   comparison behind that claim never occurs under the batch decoder; it was
   replaced by eq:ffix-c and the measurement in `energy_term.py`.
4. The pairing claim was reworded.
5. Section 23 cites the papers at their reading levels.
6. The smoke test settings are fixed.
7. R on common tasks was added as a comparable cost measure.
8. Power was reworked with three scenarios and both columns; the n question
   goes to the user.
9. The data are not fresh for Arm P: said.
10. `sat.remainingEnergy` readers are counted.
11. The probe numbers are labelled post hoc.
12. The new `reading()` and `load()` and the scoring script are named.
13. Section 23 uses the template headings.

## Answers to the reviews of drafts 3 and 4

Draft 3 (answered in draft 4):
1. The energy argument compared schedules the decoder never builds:
   withdrawn, replaced by eq:ffix-c and `energy_term.py`.
2. C was the only outcome, with no rule for R and E: the user chose a C-only
   test, stated as such (section "Analysis").
3. The smoke test was trivial for the filters (POP 10 < TOP_K): now POP 40.
4. Equivalence under Holm: moot, there is one test.
5. Imported folders and `formula_io.py` were not hashed, and the scoring
   commit was copied, not read: both fixed (`run_fixed.configure`,
   `score_rules.main`).
6. `seconds` included the counterfactual picks: now measured before them.
7. `experiments.tex` overstated the 2026-11 ablation: corrected.
8. `marler2004survey` was cited beyond its reading level in `run_ablation.py`:
   corrected.
9. The Rmax division, the asserts and missing blocks: guarded, `need()`,
   stated rule.
10. r_j in `method.tex`: the new text does not need it.
11. The README and notes were stale, and the made-up rows were too regular:
    updated, with noise and refusal tests.

Draft 4 (answered in draft 5):
1. `job.executionTime` still leaks and the expected winner reads it: stated
   under "What a result will and will not mean", with a stratified
   descriptive table in the analysis.
2. Guide pages still said "not measured", and `qa.html` quoted an unpaired
   test: corrected (`docs/onboarding/changelog.html`).
3. `marler2004survey` was still cited for "the standard normalisation":
   reworded in `method.tex`, `fitness_evaluator.h` and `theory.html`.
4. The initial-population similarity was used as the reason for demoting
   Fc: now the reason is a single test, and the similarity is qualified.
5. (a) The guards are now unit-tested (incomplete block, other commit, other
   own top-K set, excluded input in a counterfactual pick, no common tasks,
   `score_rules` at another commit). (b) Each pick records its top-K set, and
   a fixed arm's own set must equal its filter's. (c) Seeds with no common
   task are dropped and counted, not imputed as 0. (d) All stored rules are
   checked for excluded inputs. (e) Fc − P prints no p-value. (f)
   `score_rules.py` clears the foreign environment.
6. to 10. Wording in the guide and the thesis (causal claim, "fresh",
   Property 2's title, finite scores, "more than", one world, the probe's
   qualifiers), the status line, and `mkdir` in the run steps: fixed.
11. Nits: the Rmax comment, the provenance of `energy_term_output.txt`
    (it records its script hash now), and the references in the changelog.

## Results

Not run.

## Run log

Not run.

## Deviations

None yet.
