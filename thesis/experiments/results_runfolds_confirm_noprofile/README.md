# Confirmatory rerun with the noprofile terminal set (generated data)

Follow-up to `../results_runfolds_confirm/` (its Deviation 8). Generated worlds
only: never pool these results with `data/worlds` or with `data/realistic`.

**Status: run on 2026-12-11; see "Results".** The plan below was committed in
34bd557 before the run. After the run, only this status line, "Results", "Run
log" and "Deviations" were written. The plan was written after the first
rerun's results were known. Draft 1 was reviewed by the `referee` subagent;
draft 2 answers that review. Everything after the plan commit goes under
"Deviations", with its date and reason.

## Plan

### Why

The first rerun compared training on four runs against training on one run,
with both arms on the `noleak` terminal set. Before that run, commit ebc7ff5
had made `noprofile` the default of `main.py`. It also leaves out seven inputs
(`literature_notes.md` section 20): six that the loader builds from logged
outcomes, and `sat.loadRatio`, which is always 0. In the first rerun, 68 of
100 winning rules in each arm read at least one of them. So its answer, "no
difference larger than 0.01 of C", is about a terminal set the project no
longer uses by default. This rerun asks the same question for the default.

`noprofile` still lets rules read `job.executionTime` and
`sat.remainingEnergy`, which section 20 records as an open inconsistency
(18 of 20 `noprofile` winners on `data/realistic` read one of them). If the
default changes again, this result will again be about a non-default set.

### The one change

Everything is the plan of `../results_runfolds_confirm/README.md` (sections
"Question, estimand and hypotheses" to "What each outcome will mean"), except
the terminal set of both arms:

| | First rerun | This rerun |
|---|---|---|
| Arm A (folds over runs) | `noleak` | `noprofile` |
| Arm B (one other run, rotating) | `noleak_onerun_rotated` | `noprofile_onerun_rotated` |
| Inputs left out | `job.numberOfHops`, `job.transferTime` (+ `pair.transferEstimate`) | those, and `job.ram`, `sat.elevationAngle`, `sat.latency`, `sat.bandwidth`, `sat.networkCapacity`, `sat.cpuCapacity`, `sat.loadRatio` |
| Excluded terminals recorded per row | 3 | 10 |

`noprofile` is `run_ablation.py`'s configuration of that name (committed in
ebc7ff5). The driver refuses to run if it is not exactly the nine dropped
inputs above.

### Kept identical

- **Data:** the same 20 datasets, `data/realistic_confirm/b00`..`b19`. They are
  not regenerated. `datasets.json` and `checks.json` in this folder are
  byte-identical copies of the first rerun's, and the driver refuses to train
  if they differ. Every result row records the hash of the world files its
  worker loaded; the analysis checks it.
- **Seed numbers and splits:** GP seeds 100 + 5b + f. Arm A trains on the four
  runs other than test run f = s mod 5. Arm B trains on run (f + o) mod 5,
  with o = 1 + ((f + b) mod 4). So seed s has the same dataset, test run and
  training runs as in the first rerun. It does **not** have the same initial
  population: the GP draws from another set of inputs.
- **GP settings, decoder and fitness:** `run_ablation.py`'s POP, DEPTH, GENS,
  HOIST, SWITCH = 100, 4, 300, 0.05, 10, and `run_experiments.py`'s TOP_K = 20,
  ROW_LIMIT = 100. The driver refuses other values and records them in every
  row; the analysis checks them. Default loader, batch decoder, weights
  [0.60, 0.25, 0.15].
- **Analysis:** `../results_runfolds_confirm/analysis.py` itself, pointed at
  this folder and these arm names (`analysis_noprofile.py`):
  - primary: the exact two-sided Wilcoxon signed-rank test over the 20 block
    differences D_b of C (Arm A minus Arm B), alpha = 0.05
    (`wilcoxon1945individual`, metadata only);
  - the median of the Walsh averages with its exact 95% interval: our
    implementation, no source read (`hodges1963estimates` is listed for its
    subject only, metadata only, not read);
  - the mean D_b with a bootstrap interval (`random.Random(20261211)`);
  - equivalence at ±0.01 (our own margin) with the exact 90% interval;
  - the same five-row decision table;
  - R and E descriptive only.
- **Failure rule, provenance:** as in the first rerun (one rerun with the same
  seed, `provenance.json`, a committed tree, a `RelWithDebInfo` module, worker
  records). In addition, `provenance.json` holds hashes of the two analysis
  files, and the analysis refuses to run if they changed after `train`.

### Code: the same as the first rerun's

This run uses a commit holding the first rerun's code (2dcd789 and 6e84510)
plus **only** this folder, the one-line change to `analysis.py` (Deviation 9
of the first rerun) and the new test file. Other sessions' uncommitted edits
are not in it, so `run_ablation.py`, `run_experiments.py`, `data_processing/`
and the C++ sources are those of 2dcd789. The module is built from that
commit, in a separate checkout (below).

**Reproduction check (pre-registered).** Before training,
`run_noprofile.py reproduce` reruns the first rerun's two `noleak` arms on
blocks b00 and b01 (fixed now) with the first rerun's own driver, at this
commit and module. It compares C and the selected tree of all 20 runs with the
stored rows.
- All 20 identical: the code and module behave as in the first rerun.
- Any difference: the terminal-set comparison below is labelled "confounded
  with the code change". The primary analysis is not affected, since both of
  its arms come from this run.

### Added, descriptive only (no test)

- **Terminal sets, same datasets, test runs and training runs:** per arm, the
  block mean of C(noprofile arm) - C(noleak arm), with a bootstrap interval.
  The first rerun's rows are read through `analysis.load` with that rerun's
  own settings and checks. It is not a test: the question of this plan is the
  primary one, and this comparison has not been designed as a confirmatory
  test. Section 20's own exploratory comparison of the two sets left a loss of
  0.01 open, which this describes on 20 datasets.
- **Inputs still open:** per arm, how many winning rules read
  `job.executionTime` or `sat.remainingEnergy`.

**Checks that stop the analysis before any result is printed:**
- the analysis files are not the ones hashed at `train`;
- a row does not hold the planned GP settings;
- a winning rule reads one of the ten excluded inputs (a bug, not a result).

### How this combines with the first rerun (decided now)

- This rerun speaks for `noprofile` only, the first for `noleak` only. They are
  **not pooled**, and neither is a replication of the other: same datasets and
  seeds, so not independent. Two estimands (one per terminal set), each with
  its own table, so no multiplicity adjustment across the two.
- "Inconclusive" here is **not** evidence that the first rerun's answer fails
  to carry over; with this design and spread it is the most likely reading
  even with no difference (see "Power").
- **Decision.** Whatever the reading, the default split `runfolds` stays, on
  its validity grounds (section 16), as for the first rerun. If the reading is
  "one run completes more", the training-set choice is put to the user, as the
  first plan's table says. No other decision rests on this run.

### What we already know

- **This data is not fresh.** The first rerun's results on these 20 datasets
  are known: its block values and how each dataset compares with shortest job
  first. Nothing in this plan is chosen from them, except the spread used for
  the power estimate. The datasets were made by fixed rules before any result.

### Power (rough, our own simulation, `power.py`)

Assumption: the 20 D_b are independent normal draws with the first rerun's
spread (sd 0.0207), or 1.25 or 1.5 times it. The `noprofile` arms may spread
more: the exploratory `noprofile` arm on `data/realistic` had a wider spread
of C than `noleak` (section 20). 2000 simulated experiments per row; Monte
Carlo standard error at most 0.011 (about 0.005 near 0.05).

| Block sd | True mean D | P(test rejects) | P(90% interval inside ±0.01) |
|---|---|---|---|
| 0.0207 | 0.000 | 0.053 | 0.329 |
| 0.0207 | 0.005 | 0.166 | 0.194 |
| 0.0207 | 0.010 | 0.521 | 0.045 |
| 0.0207 | 0.015 | 0.860 | 0.004 |
| 0.0207 | 0.020 | 0.983 | 0.000 |
| 0.0259 | 0.000 | 0.051 | 0.091 |
| 0.0259 | 0.010 | 0.352 | 0.019 |
| 0.0259 | 0.020 | 0.895 | 0.001 |
| 0.0311 | 0.000 | 0.044 | 0.020 |
| 0.0311 | 0.010 | 0.280 | 0.007 |
| 0.0311 | 0.020 | 0.759 | 0.000 |

So, if there is no difference, the most likely reading is "inconclusive":
about 2 times in 3 at the first rerun's spread, and about 9 times in 10 at 1.25
times it. A true difference of 0.01 is detected about half the time at most.
The design is kept anyway, because the user asked for the same design; a
larger one (more datasets) would be a separate plan.

### Cost

About 40 minutes of GP runs (the first rerun took 41 min), plus about 4 minutes
for the reproduction check. No data generation.

### Threats and not covered

All those of the first rerun's plan, except its `noleak` input caveat, plus:
- the data and seeds were used before, and the first result is known;
- `job.executionTime` and `sat.remainingEnergy` remain readable (above);
- one GP setting, one margin chosen by us, low power (above).

## Code

- `run_noprofile.py`: `reproduce` and `train`. It reuses
  `../results_runfolds_confirm/run_confirm.py` and changes only:
  - the arms and terminal set;
  - the output folder;
  - the commit check's list (this folder is added) and its exempt outputs;
  - provenance (adds the analysis hashes);
  - the per-dataset subprocess (this driver), which also checks and records
    the GP settings;
  - `GA_SATELLITES` is removed from the workers' environment too.
- `analysis_noprofile.py`: the checks that stop it, the first rerun's
  `analysis.py` pointed here, then the descriptive parts.
- `smoke_test.py` (output in `smoke_output.txt`): 2 generations, population
  10, dataset b00's seeds and both arms, from the committed code. Every row
  must have the planned test and training runs, 10 excluded terminals and the
  dataset's own world files; its numbers mean nothing.
- `power.py` (output in `power_output.txt`).
- `tests/test_confirm_noprofile.py`.

## Results (run 2026-12-11, generated data)

Printed by `analysis_noprofile.py`, stored in `analysis_output.txt` and
`analysis.json`. Generated data only (`data/realistic_confirm`): never pool it
with results on `data/worlds`, and not with the first rerun either (see
"How this combines with the first rerun").

- **Checks before the results:** the analysis code matched the hashes taken at
  `train`; every row held the planned GP settings; no winning rule read an
  excluded input.
- **Complete:** 20 of 20 blocks, 200 of 200 GP runs. No run was rerun and none
  failed.
- **Primary, C (block = dataset):** exact two-sided Wilcoxon signed-rank test,
  p = 0.841 (W+ = 99, W- = 111, n = 20, no zero). D_b > 0 in 9 of 20 blocks.
- **Hodges–Lehmann estimate:** -0.0008, exact 95% interval [-0.0121, +0.0086]
  (achieved coverage 0.952).
- **Mean D_b:** -0.0019, 95% bootstrap interval [-0.0114, +0.0070].
- **Equivalence at ±0.01:** the exact 90% interval is [-0.0106, +0.0069]
  (achieved coverage 0.903). It is **not inside**.
- **Reading, from the table fixed before the run:** row 5, **inconclusive: no
  evidence either way**.
- **Spread** (computed from `analysis.json` after the run, not printed by the
  analysis): sd of the D_b 0.0214, close to the first rerun's 0.0207.
- **Secondary, descriptive only (no test):**
  - R: +0.034 (four runs minus one run), 95% bootstrap interval [-0.189, +0.261];
  - E: +0.380, 95% bootstrap interval [-0.524, +1.182].
- **Descriptive, not tested:**
  - D by offset o: +0.0039, -0.0106, -0.0052 and +0.0042 for o = 1 to 4,
    25 seeds each.
  - Both arms are below shortest job first in all 20 datasets: by 0.005 to
    0.064 of C for `noprofile` and by 0.006 to 0.064 for the rotated arm. That
    rule reads `job.transferTime`, which the arms may not; but no baseline
    that reads only allowed inputs (such as shortest execution time first) was
    run on these datasets, so the gap is not attributed to that information.
- **Reproduction check:** the first rerun's two `noleak` arms on b00 and b01
  gave the same C and the same selected tree in 20 of 20 runs at this commit
  and module (`reproduce/result.json`). So, as planned, the comparison below is
  read as a comparison of terminal sets.
- **Terminal sets, descriptive (same datasets, test runs and training runs;
  not the same initial populations; but see the note of 2026-12-12 below):**
  - folds over runs: C(`noprofile`) - C(`noleak`), block mean +0.0000, 95%
    bootstrap interval [-0.0085, +0.0083], > 0 in 11 of 20;
  - one other run: +0.0013, [-0.0052, +0.0077], > 0 in 12 of 20.
- **Inputs still open:** 73 and 74 of 100 winning rules read
  `job.executionTime` or `sat.remainingEnergy`.

**What this means.** With the default terminal set, this design cannot tell
training on four runs from training on one: the test detects no difference,
and the equivalence check does not pass. The result carries almost no evidence
either way. By the plan's power table (sd 0.0207), "inconclusive" has
probability about 0.62 if there is no difference and about 0.43 if the true
difference is 0.01. As fixed in advance, it is not evidence that the first
rerun's answer (no difference larger than 0.01, for `noleak`) fails to carry
over, and the two reruns are not pooled.

One thing it does show about the first rerun: on the same datasets, test runs
and training runs, a near-identical rerun moved the lower end of the 90%
interval from -0.0098 (inside the margin) to -0.0106 (outside). The first
rerun's pass was narrow and is not robust to such a change. How much of this
is the terminal set and how much the GP's own randomness cannot be told here;
measuring it would need the `noleak` arms rerun with new GP seeds, a new plan.

The split `runfolds` stays, on its validity grounds.

Terminal sets, descriptive and not tested: C(`noprofile`) - C(`noleak`) on the
same datasets is +0.0000 [-0.0085, +0.0083] and +0.0013 [-0.0052, +0.0077];
no difference detected. This is not evidence that the seven inputs carry
nothing: the two arms start from different populations (but see the note of
2026-12-12 below), and 73 and 74 of 100
`noprofile` winners read `job.executionTime` or `sat.remainingEnergy`, which
may have taken their place (section 20 says the same of its own comparison).

Scope as in the plan: generated data, data and seeds used before with the
first result known, one scenario, one GP setting, a margin chosen by us, low
power.

**Note (2026-12-12, after the results).** "Not the same initial populations"
understates how alike they are. Each terminal draw takes one number from the
random stream whatever the size of the terminal set, so at the same seed the
initial populations of `noleak` and `noprofile` have the same tree shapes and
differ only in leaves (for every one of the seeds 100 to 199, all 100 trees have the same shape and 11 on average are identical, while seeds s and s + 1000 share a shape in 5.8 of 100 on average: `../results_runfolds_confirm_reseed/populations_output.txt`). The terminal-set comparison above is
therefore between coupled runs, which can narrow its spread. How much of the
coupling survives training is measured in `../results_runfolds_confirm_reseed/`
(item 3 of its plan): no coupling was detected in the results there
(correlation difference -0.14, 95% interval [-0.48, +0.23]).

## Run log

Run on 2026-12-11 from commit 34bd557, in a separate checkout
(`~/.cache/ga-scheduler-env/noprofile-wt`, with `data/orbits` and
`data/realistic_confirm` linked in), with a module built from a clean copy of
34bd557 as `RelWithDebInfo` into `~/.cache/ga-scheduler-env/run-noprofile/`
and `PYTHONPATH` set to it. Its sha256 (ebac258c…) differs from the first
rerun's module (a1b9b988…), though the C++ sources are the same; it was built
in another directory, which a build with debug information records. The
reproduction check shows the same behaviour.
- `reproduce`: about 4 min, ending when `reproduce/result.json` was written
  (21:18:01 UTC, file time); log `reproduce_output.txt`. Rows in
  `reproduce/` carry no commit of their own; `reproduce/result.json` records
  it.
- `train`: about 40 min. `provenance.json` records the start (21:18:02 UTC);
  the first dataset call is stamped 21:18:03 and the last 21:56:14 (it took
  119 s), in `bNN/_call/run_output.txt`; log `train_output.txt`.
- `analysis_noprofile.py`: output in `analysis_output.txt`.
- `provenance.json`'s note says the module was built "by the Run log's step
  1"; here that is step 2 (the note is inherited from `run_confirm.py`).
- The plan's "Code" section says `smoke_test.py` ran "from the committed
  code". It ran on an export of the staged files, before the commit, with the
  first rerun's module (a1b9b988…), as the commit message says. The plan's
  "Code: the same as the first rerun's" also leaves out that 34bd557 added
  Deviation 9 to `../results_runfolds_confirm/README.md` and edited
  `analysis.py`'s docstring (documentation only).

The logs were written to a scratch folder and copied here with
`provenance.json`, `reproduce/`, `bNN/` and the analysis output.

The steps as planned, for comparison. In WSL, each step after the previous one:

    # 1. Commit and push the plan and code (only these files), then check out
    #    that commit in a separate worktree, outside the repository:
    git worktree add --detach ~/.cache/ga-scheduler-env/noprofile-wt <commit>
    ln -s <repo>/data/orbits ~/.cache/ga-scheduler-env/noprofile-wt/data/orbits
    ln -s <repo>/data/realistic_confirm ~/.cache/ga-scheduler-env/noprofile-wt/data/realistic_confirm
    # 2. Build the module from a clean copy of <commit> (git archive), RelWithDebInfo,
    #    into ~/.cache/ga-scheduler-env/run-noprofile/, and set PYTHONPATH to it.
    # 3. From the worktree root:
    python3 thesis/experiments/results_runfolds_confirm_noprofile/run_noprofile.py reproduce
    python3 thesis/experiments/results_runfolds_confirm_noprofile/run_noprofile.py train
    python3 thesis/experiments/results_runfolds_confirm_noprofile/analysis_noprofile.py | tee \
        thesis/experiments/results_runfolds_confirm_noprofile/analysis_output.txt
    # 4. Copy provenance.json, reproduce/, bNN/, analysis.json and analysis_output.txt
    #    and the logs back into this folder.

## Deviations

None (2026-12-11, after the run): the run followed the plan. The corrections
to the plan's wording are under "Run log".
