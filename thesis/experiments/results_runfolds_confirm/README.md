# Confirmatory rerun: four training runs vs one (generated data)

Follow-up to `../results_runfolds_realistic/` (exploratory, `literature_notes.md`
section 16). Generated worlds only: never pool these results with `data/worlds`
or with `data/realistic`.

**Status: run on 2026-12-11; see "Results".** The plan below is the one
committed in 701ab6b; it has two edits since, this status line and one pointer to "Deviations", 2. Draft 1 was reviewed by the `referee` subagent
on 2026-12-11, and this draft 2 answers that review (see "Review of the plan").
Every change after the plan commit is under "Deviations", with its date and
reason.

## Plan, written 2026-12-11 before the run

### Why a new experiment, and why not on `data/realistic`

The exploratory run gave a planned paired p = 0.033 *against* training on four
runs (seed s paired with seed s). The independent unit, though, is the pair
(training set, test run). `data/realistic` has 5 runs, so it has 5 such units.
Their differences were +0.001, -0.001, -0.024, -0.040 and +0.003, and a
signed-rank test over the 5 gave p = 0.625.

Rerunning on those 5 runs cannot settle the question, even with the one-run
arm's training run varied:

1. An exact two-sided Wilcoxon signed-rank test over 5 blocks cannot go below
   2/32 = 0.0625.
2. Those runs produced the hypothesis.

The rerun therefore uses **fresh generated data**: 20 datasets of 5 runs each.
The dataset is the block.

### Question, estimand and hypotheses

**Question.** On an unseen simulation run, does a rule trained on 20 worlds from
4 runs complete a different share of tasks than a rule trained on 20 worlds of
**one** of those 4 runs? The comparison averages over which of the 4 runs the
one-run arm gets.

This is the general question, **not a replication** of the exploratory estimate
(-0.012). That estimate used one choice of run only (the run after the test
run) and came mostly from 2 of the 5 test runs. So a null result here would not
refute it, and a significant one would not replicate it.

- **H0:** the distribution of the block differences D_b (defined below) is
  symmetric about 0. This is what the signed-rank test tests.
- **H1:** it is not, two-sided.
- **Direction and size:** both come from the Hodges–Lehmann estimate, the median
  of the Walsh averages (D_i + D_j)/2 for i <= j. It is reported with the exact
  95% interval that belongs to the signed-rank test.
  - The source of that estimator and interval must be verified with
    `cite-verify` before `analysis.py` is committed (outcome: see "Deviations", 2). If it cannot be verified,
    it is reported as our implementation, with no citation.

### Data (generated after the plan commit)

There are B = 20 datasets, `data/realistic_confirm/b00` to `b19` (untracked,
like all of `data/`). Dataset b is made by:

    python3 -m data_processing.realistic_trace \
        --orbits data/orbits/starlink_partial_2026-11-19.csv \
        --output-dir data/realistic_confirm/bNN --runs 5 \
        --seed <3000 + 10 b> --start <start_b> --energy-cpu-hz 4641588833.612779

- **Scenario:** the generator's defaults (Rome, 40 degree dome, 10 requests/s,
  300 s runs of 30 windows of 10 s, 600 s between run starts).
- **Orbit file:** the same half-constellation file as `data/realistic`
  (sha256 50968a..., the same hash as in its `report.json`).
- **Data seeds:** run k of dataset b uses seed 3000 + 10 b + k. None repeats
  2026 to 2030, the seeds of `data/realistic`.
- **Energy:** the CPU frequency is pinned to the value fitted for
  `data/realistic`. Every dataset then has the same energy model, and none is
  re-calibrated.
- **Start times (UTC, 2026-11-19):**
  - b even starts at 11:00:44 + (b/2) x 3000 s.
  - b odd starts at 10:10:44 - ((b+1)/2) x 3000 s.
  - Each dataset is 2700 s of runs in a 3000 s slot, and the slots cover
    01:50:44 to 19:20:44. Runs never overlap one another, nor the runs of
    `data/realistic` (10:10:44 to 11:00:44).
  - The generator's 900 s visibility horizon after a run reaches into the next
    slot. That is the generator's normal behaviour.

  | b | start | b | start |
  |---|---|---|---|
  | 0 | 11:00:44 | 1 | 09:20:44 |
  | 2 | 11:50:44 | 3 | 08:30:44 |
  | 4 | 12:40:44 | 5 | 07:40:44 |
  | 6 | 13:30:44 | 7 | 06:50:44 |
  | 8 | 14:20:44 | 9 | 06:00:44 |
  | 10 | 15:10:44 | 11 | 05:10:44 |
  | 12 | 16:00:44 | 13 | 04:20:44 |
  | 14 | 16:50:44 | 15 | 03:30:44 |
  | 16 | 17:40:44 | 17 | 02:40:44 |
  | 18 | 18:30:44 | 19 | 01:50:44 |

  The driver computes the starts from the rule and writes them into "Run log".

### What the 20 blocks share (and so what a result is about)

The blocks are not independent samples from "any scenario". They share:

- **The orbit file.** Its element epochs range from 11-16 to 11-20. The slots
  lie 0 to 8 h from the file's median epoch, so SGP4 errors grow somewhat
  toward the extreme slots. The plan review measured how far: the median
  per-satellite gap to the epoch rises from about 7 h to about 9 h.
- **The pinned energy model and the scenario.**
- **The loader's random draws.** `run_experiments.load_all_worlds` gives world i
  the loader seed 1000 + i in every dataset. `data_factory.py` draws from that
  seed, by satellite index, each satellite's availability window
  (`operationalUntil`), its ±2% perturbations and its link rates. World i of
  every dataset therefore has the same draws, applied to other satellites. This
  is kept, because changing it would mean editing the shared loader.

Every reading below is therefore **conditional**: on these 20 time slots of
19 November, this orbit file, this scenario and this loader. Satellite overlap
matters less, because the simulator redraws each satellite's CPU frequency from
the run seed. A satellite that comes back brings only its name and its orbit.

### Checks before any GP run (blind to the outcome)

1. Every dataset has 150 worlds and a `report.json` with 5 runs. **This is the
   only check that can exclude a dataset.** A failing dataset is regenerated
   once with seed 3000 + 10 b + 5. If that fails too, the driver stops and the
   plan is revised under "Deviations" before any GP run. Geometry does not
   depend on the seed, so a second failure means a design problem.
2. Satellite overlap (Jaccard) between the runs of each dataset, and between
   datasets. **Descriptive**: never a reason to exclude.
3. `run_experiments.py --baselines-only` per dataset: the hand-written rules and
   the completion ceiling. **Descriptive**: never a reason to exclude, and never
   used to tune.

### Configurations

The runner is `run_ablation.py`, with the GP settings of every earlier
ablation (POP, DEPTH, GENS, HOIST, SWITCH = 100, 4, 300, 0.05, 10). Both arms
use:

- the `noleak` terminal set (today's `main.py` default);
- the default loader and the batch decoder, not `--real-units` or the online
  decoder.

| Config | Training worlds for seed s; test run f = s mod 5 |
|---|---|
| `noleak` (split `runfolds`) | 5 evenly spaced worlds (windows 3, 9, 15, 21, 27) of each of the 4 runs other than f, interleaved by run |
| `noleak_onerun_rotated` (new split `onerun_rotated`) | 20 evenly spaced worlds of the single run (f + o) mod 5, with o = 1 + ((f + floor(s / 5)) mod 4) |

**The arms differ in three linked ways, not one:**

1. the number of runs (4 or 1);
2. the windows taken from each run (5 fixed windows, or 20 spread over the whole
   run);
3. the visit order. With 300 generations and a switch every 10, the first 10
   list entries are visited twice. In the one-run arm these are the first half
   of the run, in time order. In the four-run arm they are 2 or 3 worlds of each
   run.

The test asks whether the training set *as a whole* matters. It does not say
which of the three differences caused an effect.

**Seeds.** Dataset b uses seeds 100 + 5 b to 104 + 5 b
(`--seed-start 100+5b --seeds 5`).

- These seeds are fresh: the exploratory run used 0 to 19.
- s mod 5 = f, so each fold is tested once per arm.
- floor(s/5) = 20 + b, and 20 is a multiple of 4. So o = 1 + ((f + b) mod 4):
  within a dataset the folds get o = 1, 2, 3, 4, 1, shifted by b.
- Over the 20 datasets, each (fold, o) pair occurs 5 times.
- o names *which* other run trains, not a distance in time.
- The driver asserts the seed start for each b, and the split tests cover the
  rotation and the rule that a training run is never the test run.

Both arms use the same seeds, so seed s has the same test run in both. In total:
20 x 5 x 2 = 200 GP runs.

**Failed runs.** A GP run that crashes or gives a non-finite C is rerun once
with the same seed and reported. If it fails again, its block is reported as
missing, and the test runs on the blocks that are left.

### Primary metric and test

The primary metric is completion C on the 30 worlds of the test run.

- **Difference per seed:** D_{b,f} = C(`noleak`, s) - C(`noleak_onerun_rotated`, s),
  with s = 100 + 5 b + f.
- **Block value:** D_b = (1/5) sum_f D_{b,f}. The seeds inside a block are never
  used as separate units.
- **Primary test:** exact two-sided Wilcoxon signed-rank test on D_0..D_19
  [`wilcoxon1945individual`, metadata only], alpha = 0.05.
  - A D_b of exactly 0 is dropped. That is **our convention**, as in
    `../results_runfolds_realistic/posthoc.py`.
- **Reported:**
  - the Hodges–Lehmann estimate with its exact 95% interval;
  - the mean D_b with a 95% percentile bootstrap interval over blocks
    (10000 resamples, `random.Random(20261211)`);
  - the number of blocks with D_b > 0.
- **Secondary, pre-registered:** an equivalence check at margin delta = 0.01 of C.
  It uses the exact **90%** Walsh-average interval, the same family as the
  primary test (two one-sided tests at 5% each). "No difference larger than
  0.01" is claimed only if that interval lies inside (-0.01, 0.01).
  - The margin is **our own, arbitrary choice**, from no source. For scale, the
    hand-written rules on `data/realistic` (C 0.197, 0.210, 0.218, 0.272) differ by 0.008 to 0.075 of C, so
    0.01 is smaller than most differences between two simple rules.
  - With the planned spread, the check can pass only if the estimate is within
    about ±0.006.
- **Secondary metrics:** R and E, as block means with bootstrap intervals.
  **Descriptive only, no test.**
- **Descriptive, not tested:**
  - D by o;
  - D by start time (confounded with the distance to the orbit epoch);
  - both GP arms against shortest job first, per dataset.

  Each `run_ablation` call also prints its own Mann–Whitney p-values per
  dataset. **Those are not used.**

### What each outcome will mean (decided now)

| Primary test | Equivalence check | Reading (conditional, see above) |
|---|---|---|
| p < 0.05, HL > 0 | interval outside ±0.01 | Training on four runs completes more tasks on an unseen run than training on one of them. |
| p < 0.05, HL < 0 | interval outside ±0.01 | Training on one run completes more. Both arms meet the validity argument (never tested on a run they saw), so the training-set choice is put to the user. The split is **not** changed automatically. |
| p < 0.05 | inside ±0.01 | A difference exists, but it is smaller than 0.01 of C. |
| p >= 0.05 | inside ±0.01 | No difference larger than 0.01 of C. |
| p >= 0.05 | not inside | Inconclusive: no evidence either way. |

In every case the default split (`runfolds`) stays, unless the user decides
otherwise. Its reason was validity, not performance (section 16).

### Power (rough, our own simulation)

`power.py` here computes the power and writes `power_output.txt`. It uses the
exploratory data (seed sd within a test run 0.015, spread of the true
difference between runs 0.016), one seed per fold and arm, and normal draws.
Power of the primary test with B = 20:

| Assumption about the 5 folds of a dataset | Power at the exploratory -0.012 | Power at -0.006 |
|---|---|---|
| independent | 0.99 | 0.56 |
| block sd x 1.5 | 0.82 | 0.30 |
| fold effects fully correlated | 0.79 | 0.27 |

Treat these as optimistic:

1. They rest on 5 units. The plan review's chi-square interval for that spread
   reaches a block sd at which the power at -0.012 is about 0.5.
2. The effect may be overestimated, because it comes from the data that
   suggested it.
3. The estimand here averages over 4 choices of run (see above).
4. Normal draws ignore the skewed "collapse" values of the one-run arm.

B = 20 is a compromise with cost. It does not guarantee the power above.

### Cost

- **Data:** about 4 s and 11 MB per dataset, timed on a throwaway dataset (seed
  9000, since deleted). All 20 take about 1.5 min and 220 MB.
- **GP:** 200 runs of about 240 s each. That is **one pool per dataset** (20
  calls of 10 runs on 15 processes), about 80 min.
  - A shared pool is not allowed: the workers load their worlds once from the
    inherited `GA_WORLDS_DIR`. A shared pool would run every job on one dataset,
    and no result row would show it.
- **The user's go-ahead is needed** before the GP runs (AGENT.md).

### Code needed, all committed before any data is generated

- `world_split.py`: split `onerun_rotated`, with tests in
  `tests/test_world_split.py` (rotation, never the test run, each (fold, o)
  pair 5 times over b = 0..19).
- `results_runfolds_confirm/run_confirm.py`, the driver. It:
  - generates the datasets by the rule;
  - runs the checks;
  - registers `noleak_onerun_rotated` at import time, so the shared
    `run_ablation.py` is not edited;
  - runs one `run_ablation` call per dataset, with `--out
    results_runfolds_confirm/bNN`;
  - adds `dataset`, `worlds_dir` and the sha256 of that dataset's `report.json`
    and `trace.csv` to every result row.
- `results_runfolds_confirm/analysis.py`: the analysis above, exactly. It
  asserts that every row's dataset matches its folder and that each block has
  its 10 runs. Anything added after the results are seen goes into a section
  marked post hoc.

### Provenance (a precondition, not an option)

The run depends on uncommitted work in shared files:

- the C++ core (`include/scheduler/*.h`, `bindings.cpp`);
- the loader (`data_factory.py`);
- the generator (`realistic_trace/generate.py`, `simulator.py`);
- the runners (`run_ablation.py`, `run_experiments.py`);
- the untracked `transfer_controls.py`, which `run_ablation.py` imports.

The run therefore **starts only from a commit that contains all of it**. Either
the user commits the working tree, or the run is made from a branch cut from it.
Then:

1. **Plan commit:** this README with `power.py` and `power_output.txt`, alone,
   **pushed** (or tagged and pushed) before the code commit. A local commit on
   `tmp/refactor` can be rewritten.
2. **Code commit:** the split, the driver and the analysis, committed (and
   pushed) before any data is generated.
3. **At run start** the driver writes:
   - `commit.txt`;
   - `git status --porcelain` (it must be empty for the files the run imports);
   - the sha256 of the built `scheduler*.so`;
   - `scheduler.build_type` and `scheduler.optimized`;
   - the dataset hashes.

The sha256 of the shared files on 2026-12-11 at plan time, uncommitted, at HEAD
f61991b (for comparing with the commit the run starts from):

    97844a74c8e6b559635359e424bf37a508ada31de75fc8d8a8ffff26f45c3f28  thesis/experiments/run_ablation.py
    0cde258b7a9ed404a1af8f7453ee6ad23515eb0f7da979e30d0360a831b04725  thesis/experiments/run_experiments.py
    d667e9abc1f316cf3967a7d277dc1b17bcb91e070ce2a0617b165b4eeaa57251  thesis/experiments/world_split.py
    4379f928c5e614e9ab7989e974e750d9d9832684e120a6e3d0da28ab04c6a520  thesis/experiments/transfer_controls.py
    91dd5bdfca80811fc1e056897645d4576f69d28e171a4fa625a45ead3bc3d9e2  data_processing/data_factory.py
    12307f501e6a1a1fe7e425acb1df516cf6a037a9fcfdc6998b28fa1d19fec38e  data_processing/realistic_trace/generate.py
    fb3ba54382d73b12b049aac9761c3618a13c90755804d3d133390471bf580c81  data_processing/realistic_trace/simulator.py
    78b75d84091d6b05ebcdfec024f5baa1f2b67eaf8e6205dd815984a87ba3e0b7  include/scheduler/fitness_evaluator.h
    cfc275b120354b3d422b7197c385b77b9d6975442fc86478ddc3bfa81b1da3db  include/scheduler/types.h
    d3537bcddc028c50fe363182ba0828fe6733ae672790bd5c32bd47ff0b9f21e0  include/scheduler/registry.h
    5a04aad91d13e1290a43d2cb80d04325e227cc15e4b52e857c691a1937ca478f  bindings.cpp
    50968adefe3c25dc0656b132291856c3ffdf151b040119788c38d9d617e91039  data/orbits/starlink_partial_2026-11-19.csv

Any difference between these and the run's commit is listed under "Deviations".
Other sessions are still editing some of these files.

### Threats and not covered

- **Scope:** generated data only, one scenario (Rome, 10 requests/s), half the
  constellation, a pinned energy model, shared loader draws (see "What the 20
  blocks share").
- **Loader:** it rescales satellite attributes per world, so the same satellite
  does not mean the same inputs.
- **Confound:** the arms differ in runs, in windows per run and in visit order.
- **Inputs:** the `noleak` terminal set still contains satellite inputs built
  from logged rows, including later ones (section 15, "Not covered"). Both arms
  share them, but they bear on what "generalises to an unseen run" means.
- **Settings:** one GP parameter setting, and one training budget (20 worlds,
  300 generations).
- **Not answered:** whether more than four runs helps, or what happens on the
  original log, which is a single run.

## Review of the plan

On 2026-12-11 the `referee` subagent reviewed draft 1 (16 findings). Draft 2
changes:

- **Provenance:** the commit is a precondition, the C++ code and untracked
  imports are included, and the plan commit is pushed.
- **Pools:** one pool per dataset, and the dataset id in every row.
- **Hypotheses:** H0 restated as symmetry; the direction comes from the
  Hodges–Lehmann estimate; the missing decision row is added.
- **Shared inputs:** the loader seeds, orbit file and energy model shared by the
  blocks are listed, and the readings are conditional.
- **Seeds:** fresh, from 100.
- **Power:** given as a range, with the script stored.
- **Confound:** three differences named instead of "one thing differs".
- **Equivalence:** exact 90% interval, margin labelled arbitrary, bootstrap seed
  named.
- **Estimand:** not a replication of the exploratory estimate.
- **Rules:** exclusion and failure rules added; zero handling called our
  convention.
- **SGP4:** framed as external validity.
- **Slots:** 2700 s in 3000 s.
- **Offset:** o described as which run; its rotation asserted.
- **Threats:** the leakage threat added, a descriptive comparison with shortest
  job first added, and the per-call p-values set aside.

Not taken: offsetting the loader seed per dataset. It needs an edit to the
shared loader, and the plan discloses the dependence instead.

## Deviations

All recorded on 2026-12-11, after the plan commit (701ab6b). Deviations 1–5
were written **before any data was generated or any GP run was made**;
Deviation 6 after the first data and before training; Deviations 7 and 8, and
the corrections to 1 and 4 marked "after the run", after the run, following
the referee's review of the results. None of them changes the design, the test
or the decision table.

1. **Shared files changed between the plan and the run's base commit.** The
   whole working tree was committed as 3621e89 (with 23120a3 on top: only the
   bibliography checker, its tests and two one-line edits). Compared with the
   plan-time hashes above, three imported files changed in content, edited by
   other sessions in between:
   - `thesis/experiments/run_ablation.py`;
   - `thesis/experiments/transfer_controls.py`;
   - `include/scheduler/fitness_evaluator.h`.

   The others match (`run_experiments.py`, `world_split.py` before this
   task's edit, `data_factory.py`, `generate.py`, `simulator.py`,
   `types.h`, `registry.h`, `bindings.cpp`, the orbit file), apart from line
   endings. The run uses whatever its own commit holds, recorded in
   `provenance.json`. The GP settings in `run_ablation.py` are still
   POP, DEPTH, GENS, HOIST, SWITCH = 100, 4, 300, 0.05, 10.

   **Correction, after the run.** The comparison above was against 23120a3,
   but the run's commit is 2dcd789, which also holds b639155, e8d60ce and
   ebc7ff5. Between 23120a3 and 2dcd789 (`git diff 23120a3 2dcd789`) the
   run's imported files changed as follows:
   - `bindings.cpp`, `data_factory.py`, `fitness_evaluator.h`,
     `registry.h`, `types.h`: comments only (the time factor k_w);
   - `run_ablation.py`: a new configuration `noprofile`, and extra
     output fields computed only for online configurations;
   - `world_split.py`: this task's split `onerun_rotated`.

   None of these is reached by the two arms. So, against the plan-time
   hashes, 8 of the 11 listed files differ at 2dcd789 beyond line endings.
   Only `run_experiments.py`, `generate.py` and `simulator.py` still
   match.
2. **Hodges–Lehmann source.** `hodges1963estimates` was found on Crossref and
   added at the level **metadata only, not read**: the Project Euclid page gave
   no text to an automated fetch. The plan said an unverifiable source gets no
   citation, so it is listed for its **subject only** (location estimates
   derived from rank tests, whose authors give the estimate its name) and
   nothing is attributed to it. The formula (median of the Walsh averages) and
   the exact interval (order statistics of the Walsh averages, from the no-tie
   null of T+) are our implementation, with no source read. A source for the
   interval is **not yet verified**.
3. **Implementation details the plan left open**, fixed in code before the run:
   - D_{b,f} and D_b are **rounded to 12 decimals** before ranking. C is a mean
     of job fractions, so an exact zero or tie would otherwise survive as
     floating-point residue (about 1e-17), and the zero and tie rules would
     never apply.
   - Tied |D_b| get mid-ranks, and the exact null of the test is enumerated
     over the observed mid-ranks.
   - The interval uses all D_b (zeros included) and the no-tie null, while the
     test drops zeros and uses mid-ranks. With zeros or ties the two can
     disagree; `analysis.py` prints a warning then.
   - "Outside ±0.01" in the decision table means the 90% interval is not
     entirely inside (-0.01, 0.01). A significant test with a Hodges–Lehmann
     estimate of exactly 0 reads as "no direction".
   - The failure rule tests a non-finite **C** only, as planned (a draft
     tested R and E too).
4. **Provenance and records, changed after the referee's review of the code**
   (2026-12-11, before any data):
   - `generate`, `check` and `train` all refuse to run while a file the
     run imports is uncommitted. The checked files are `utils.py`,
     `data_processing/`, `include/scheduler/`, `bindings.cpp`,
     `CMakeLists.txt`, the four imported experiment scripts and this folder.
     Only this folder's output files are exempt (`datasets.json`,
     `checks.json`, `provenance.json`, `analysis.json`,
     `analysis_output.txt`, `bNN/`).
   - The plan's `commit.txt`, hashes and `git status` record became one
     `provenance.json`. It holds:
     - the commit;
     - the module's file, sha256 and build type (which must be
       `RelWithDebInfo`);
     - LF-normalised hashes of the plan's listed files. **Correction, after
       the run:** the plan-time hashes were taken of the CRLF working copies,
       so these LF hashes cannot match them even for an unchanged file; the
       comparison is the `git diff` of Deviation 1;
     - `git status` at every `train` call.

     A later call from another commit or module is refused.
   - Every result row records, **from the worker that trained it**:
     - the worlds directory it loaded;
     - one hash of those world files (and the `report.json` next to them);
     - the hash of the compiled module it imported.

     `analysis.py` refuses a row whose worlds or module differ from
     `datasets.json` and `provenance.json`, a row from another commit, and
     a row of another problem. "Another problem" means real units, the
     estimated or online decoder, fixed bounds, other weights, or another
     excluded-terminal count.
   - **Starts and dataset records** go to `datasets.json`, not to "Run log".
     It is written after every dataset and also holds the commit and the hash
     of each dataset's world files. A dataset that already exists is kept only
     if its report matches the rules: seed, runs, start, energy, orbit file.
   - **Check 3** is `run_experiments.py --baselines-only`'s computation, done
     inside `run_confirm.py check` per test run.
   - **The rotated arm** is registered when each `_one` call starts, not at
     import.
   - **Failure rule:**
     - a finished block is never retrained (`--force` retrains one with
       `failures.json`, as a recorded deviation);
     - one dataset call times out after 2 h;
     - `reruns.json` and `failures.json` record what happened, and
       `analysis.py` prints both.
   - **Environment:** `GA_REAL_UNITS`, `GA_LINK_DELAY_S`, `GA_REACH` and
     `GA_SPLIT` are removed before the workers start.
   - **Shortest job first comparison:** it is labelled as a rule that reads
     `job.transferTime`, which the arms may not.
5. **Deviation 1 in detail: not checked.** Whether the changes to the three
   files touch the `noleak` path (batch decoder, logged transfer model) was
   **not checked** before the run. The run uses its commit as it is. (After
   the run: `../results_noprofile_realistic`, run at b639155 from a tree
   with uncommitted edits, reports that `noleak` gives the same C and tree
   as `../results_runfolds_realistic` for 20 of 20 seeds. That is indirect
   evidence that the `noleak` path did not change, on other data and another
   commit.)
6. **First `generate` stopped at b02** (written after that first data and
   before any GP run, but not committed then; the fix commit's message,
   2dcd789, made before training began, describes it).
   - The generator stores the start as a Julian-day float and prints it cut to
     whole seconds. b02's report said `11:50:43Z` where the rule gives
     `11:50:44Z`, and the exact string comparison refused it.
   - The fix compares within 1 s; it is commit 2dcd789.
   - All 20 datasets were then generated again from scratch, with their
     planned seeds. No replacement seed (+5) was used.
   - That first `generate` ran in the separate checkout of Deviation 7, at
     ebc7ff5. Before the fix, a `check` call ran over b00–b02 and printed
     their descriptive checks. Those values were seen, but nothing was
     trained. The output of both calls was overwritten and is not kept.
7. **Where the run happened.** Other sessions had uncommitted edits in the
   shared checkout, and the driver refuses an uncommitted tree. So the run used
   a separate checkout of 2dcd789 (`git worktree`, outside the repository),
   with `data/orbits` linked in, and a module built from a clean copy of
   2dcd789 (`RelWithDebInfo`). The outputs were copied into this folder
   afterwards, and the datasets into `data/realistic_confirm/`.
   - **Which module ran `check`.** `check` records no module. It ran
     with a module built the same way from ebc7ff5, whose C++ sources equal
     2dcd789's. A check script run after `check` and before the rebuild
     printed that module's sha256 as a1b9b988…, which is the module of
     `provenance.json` (the build is reproducible). After the run,
     `check` was run again with the recorded module: `checks.json` came
     out byte-identical.
8. **The terminal set is no longer the default** (found after the run, by the
   referee). The plan says both arms use "the `noleak` terminal set (today's
   `main.py` default)". Commit ebc7ff5, made before the run, changed
   `main.py`'s default: it now also leaves out seven inputs the loader builds
   from logged outcomes (`PROFILE_INPUTS`, `literature_notes.md`
   section 20). The run kept `noleak`, as the plan said, so the result is
   about the terminal set **with** those inputs.
   - Post hoc count of the stored winning rules (`posthoc_inputs.py`, output in
     `posthoc_inputs_output.txt`): 68 of 100 in each arm read
     at least one of the seven inputs. 81 and 79 of 100 read one of them, or
     `job.executionTime` or `sat.remainingEnergy`.
   - In the test worlds these inputs come from the test run's own logged
     rows. So "an unseen run" is unseen in its worlds, not in every input a
     rule reads.
   - The result does not speak for today's default (`noprofile`). That
     would need the same design with `noprofile` in both arms, not run.
9. **`analysis.py` generalised for a second experiment** (2026-12-11, after
   these results). One line now names the folds-over-runs arm as `ARMS[0]`
   instead of the literal `noleak`, and the docstring says so, so that
   `../results_runfolds_confirm_noprofile/` can reuse the module. With this
   experiment's `ARMS` the line is equivalent: rerun on a copy of these
   results, the output was byte-identical to `analysis_output.txt` (checked
   by the referee).

## Results (run 2026-12-11, generated data)

Everything below is printed by `analysis.py` and stored in
`analysis_output.txt` and `analysis.json`. Generated data only
(`data/realistic_confirm`): never pool it with results on `data/worlds`.

- **Complete:** 20 of 20 blocks, 200 of 200 GP runs. No run was rerun and none
  failed.
- **Primary, C (block = dataset):** exact two-sided Wilcoxon signed-rank test,
  p = 0.674 (W+ = 93, W- = 117, n = 20, no zero). D_b > 0 in 9 of 20 blocks.
- **Hodges–Lehmann estimate:** -0.0013, exact 95% interval [-0.0111, +0.0086]
  (achieved coverage 0.952).
- **Mean D_b:** -0.0006, 95% bootstrap interval [-0.0091, +0.0086].
- **Equivalence at ±0.01:** the exact 90% interval is [-0.0098, +0.0076]
  (achieved coverage 0.903), which lies inside.
- **Reading, from the table fixed before the run:** row 4, "no difference
  larger than 0.01 of C".
- **Secondary, descriptive only (no test):**
  - R: +0.171 (four runs minus one run), 95% bootstrap interval [-0.125, +0.503];
  - E: -0.051, 95% bootstrap interval [-0.630, +0.476].
- **Descriptive, not tested:**
  - D by offset o (which other run trains the one-run arm): +0.0023, -0.0026,
    -0.0018 and -0.0004 for o = 1 to 4, 25 seeds each.
  - Both arms are below shortest job first in all 20 datasets: by 0.005 to
    0.063 of C for `noleak`, and by 0.014 to 0.058 for the rotated arm.
    That rule reads `job.transferTime`, which the arms may not.

**What this means.** The pre-registered reading is **no difference larger
than 0.01 of C** (two one-sided tests at 5% each), for training on 20 worlds
from four runs against 20 worlds of one of those runs, averaged over which run
the one-run arm gets. It passed narrowly:
- the lower 90% bound, -0.0098, is 0.0002 inside the margin;
- the 95% interval reaches -0.0111;
- the spread of the D_b (sd 0.0207) was larger than in every scenario of
  `power_output.txt`, so the estimate had to lie within about ±0.0013 for
  the check to pass, not the ±0.006 the plan expected. The exploratory -0.012 of `../results_runfolds_realistic` is not
reproduced, though this design was not built to replicate it (see "Question").
As decided before the run, the default split `runfolds` stays, on its
validity grounds. The scope is that of "Threats and not covered": generated
data, one scenario, half the constellation, one orbit file, 20 slots of one
day, loader draws shared across datasets, one GP setting, a margin chosen by
us. It also holds only for the `noleak` terminal set, which still contains
the seven outcome-built inputs that today's default leaves out (Deviation 8).

**Later (same day):** the same design with the `noprofile` terminal set, on
the same datasets, test runs and training runs
(`../results_runfolds_confirm_noprofile/`), gave a 90% interval whose lower end
is -0.0106, outside the margin: "inconclusive". So this rerun's narrow pass is
not robust to a near-identical rerun. Whether the terminal set or the GP's
randomness moved it was not measured here. **Later (2026-12-12):** the same
rerun with new GP seeds (`../results_runfolds_confirm_reseed/`) gave the 90%
interval [-0.0091, +0.0116], "inconclusive": this pass does not survive
reseeding. One GP run's C varies from seed to seed with an sd of about 0.022
there, twice the margin.

## Run log

Run on 2026-12-11 from commit 2dcd789, in a separate checkout (Deviation 7).
What was actually run, in WSL:

    git worktree add --detach ~/.cache/ga-scheduler-env/confirm-wt 2dcd789   # first at ebc7ff5, see Deviation 6
    ln -s <repo>/data/orbits ~/.cache/ga-scheduler-env/confirm-wt/data/orbits
    git archive 2dcd789 | tar -x -C <clean copy>; cmake -S <copy> -B <copy>/build \
        -DCMAKE_BUILD_TYPE=RelWithDebInfo -Dpybind11_DIR=...; cmake --build <copy>/build --target scheduler
    # the module was copied to ~/.cache/ga-scheduler-env/run-confirm/
    cd ~/.cache/ga-scheduler-env/confirm-wt
    export PYTHONPATH=~/.cache/ga-scheduler-env/run-confirm
    python3 thesis/experiments/results_runfolds_confirm/run_confirm.py generate > generate_output.txt 2>&1
    python3 thesis/experiments/results_runfolds_confirm/run_confirm.py check    > check_output.txt 2>&1
    python3 thesis/experiments/results_runfolds_confirm/run_confirm.py train    > train_output.txt 2>&1
    python3 thesis/experiments/results_runfolds_confirm/analysis.py > thesis/experiments/results_runfolds_confirm/analysis_output.txt

The three logs were written to a scratch folder outside both checkouts (so the
commit check would not see them) and copied here afterwards.

Wall-clock times: `generate` about 1.5 min; `train` 41 min (18:48:45 to
19:30:13 UTC), half the estimate, 93 to 257 s per dataset. The logs are
`generate_output.txt`, `check_output.txt` and `train_output.txt`;
`provenance.json` holds the commit, the module hash and `git status`.
The steps as planned (from the repository root in WSL), for comparison:

    # 1. Commit AND push everything the run imports (generate refuses otherwise),
    #    then build the scheduler module from that commit as RelWithDebInfo
    #    (AGENT.md); train refuses any other build.
    # 2. Data and blind checks:
    python3 thesis/experiments/results_runfolds_confirm/run_confirm.py generate   # about 1.5 min
    python3 thesis/experiments/results_runfolds_confirm/run_confirm.py check      # descriptive checks 2 and 3
    # 3. The GP runs (about 80 min; needs the user's go-ahead):
    python3 thesis/experiments/results_runfolds_confirm/run_confirm.py train
    # 4. The planned analysis:
    python3 thesis/experiments/results_runfolds_confirm/analysis.py | tee thesis/experiments/results_runfolds_confirm/analysis_output.txt

**Code checks before the run.** `run_confirm.py`, `analysis.py`, the split
`onerun_rotated` in `world_split.py` and `tests/test_confirm_analysis.py`
were tested on made-up results. `smoke_test.py` (output in
`smoke_output.txt`) sends dataset 3's seeds and both arms through
`run_ablation`. It uses `data/realistic`, 2 generations and a population of
10, so its numbers mean nothing and are not kept. Every row had the planned test
run, the planned training runs and the worker-side records.
