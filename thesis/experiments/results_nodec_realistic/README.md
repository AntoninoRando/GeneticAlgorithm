# Also hiding the execution time and the remaining energy (generated data)

Generated worlds only (`data/realistic/worlds`): never pool these results with
`data/worlds`. Default loader and decoder (not `--real-units`, not
`--online-decoder`). Decision record: `thesis/literature_notes.md` section 20,
option (d).

## Plan, written 2026-12-11 before the run

> **Record of precedence.** This plan and `posthoc.py` were written before the
> run. The user's standing rule is that the assistant commits only when asked,
> so they are not committed before the run. Instead, the run script records
> their SHA-256 in `plan_hashes.txt` before training starts. That shows the
> files did not change after the hashes were taken. It does not prove when the
> hashes were taken. Read the precedence as asserted.

### Why

Section 20 left out six inputs that the default loader builds from the
original run's outcome, plus the constant `sat.loadRatio`. Two inputs that
fail the same criterion stayed:
- `job.executionTime`, AUC 0.555: completed rows log wait + CPU + network,
  rejected rows CPU demand only;
- `sat.remainingEnergy`, AUC 0.855: a rejected row logs the battery at the end
  of the run.

They were kept because the decoder reads them. The decoder also reads the
transfer time, which section 14 hid from the rule all the same, so the
treatment is inconsistent (referee review of 2026-12-11). This arm hides both
from the rule. As with the transfer time, the decoder still uses them in the
duration and the energy constraint, so the leak stays in the problem instance.
Only the rule's view is removed.

The user asked for this arm on 2026-12-11. Unlike section 20, **no decision is
made in advance**: the result informs the user's choice.

### Question and hypotheses

On unseen simulation runs, does a rule that may not read `job.executionTime`
and `sat.remainingEnergy` complete a different share of tasks than one that may
(today's default, `noprofile`)?

- H0: the per-seed differences `C(noprofile_nodec) - C(noprofile)` are
  symmetric about 0.
- H1: they are not (two-sided).
- Expected direction: lower C. 20 of 20 `noleak` and 18 of 20 `noprofile`
  winners read one of the two. Without them, a rule has four informative
  inputs (`job.arrivalTime`, `job.disk`, `job.imageSize`,
  `sat.completedTasks`); `cpuBusyUntil`, `networkBusyUntil` and
  `energyReserved` are always 0. Shortest execution first, the strongest
  fixed rule on this data, can no longer be expressed. `job.disk` and
  `job.imageSize` scale with the data size, which may correlate with the
  execution time.

### Configurations

- `noprofile` (reference, today's default): 9 inputs.
- `noprofile_nodec`: `noprofile` without `job.executionTime` and
  `sat.remainingEnergy`, 7 inputs.

Nothing else differs.

### Data, split, runs

`data/realistic/worlds` (150 worlds, 5 simulation runs). Split `runfolds`:
seed s is tested on run s mod 5. Seeds 0 to 19 for both configurations.

    python3 thesis/experiments/run_ablation.py --seeds 20 --seed-start 0 \
        --configs noprofile,noprofile_nodec --reference noprofile \
        --worlds-dir data/realistic/worlds --split runfolds \
        --out thesis/experiments/results_nodec_realistic

Reproducibility check: `noprofile` must reproduce
`../results_noprofile_realistic/ablation.json` (C and tree) seed for seed. A
difference is reported, not hidden.

### Design, unit of replication, analysis (all in `posthoc.py`)

- **Pairing.** Seed s of both arms has the same training worlds, test run and
  random-number start, but not the same initial population, because the input
  sets differ. The four seeds of a test run share one training set, so only
  the 5 runs are independent units.
- **Primary analysis:** an exact two-sided Wilcoxon signed-rank test
  (`wilcoxon1945individual`) over the 20 per-seed differences in C, alpha =
  0.05. It is conditional on the 5 runs.
- **Co-reported at the run level (planned this time):** the 5 run means and a
  Student t 95% interval over them. A bootstrap over the 5 runs is a rough
  guide only. With 5 units no test is run: an exact signed-rank test over 5
  cannot go below p = 0.0625.
- **Effect size:**
  - the median difference;
  - the median of the Walsh averages (our implementation; nothing attributed
    to `hodges1963estimates`);
  - the mean with a percentile bootstrap 95% interval over the 20 differences
    (10000 resamples, seed 0).
- **Secondary metrics R and E:** the same test, uncorrected, and with Holm
  (`holm1979simple`) over C, R and E.
- **Smallest effect of interest:** 0.01 in C.
- **Power:** simulated with the sd of the differences of the previous
  experiment (0.0171), normal differences, seeds as independent, 2000 draws.
  It is 0.67 for a mean change of 0.01 and 0.22 for 0.005. A non-significant
  result is therefore not evidence of no difference.
- **Descriptive:**
  - which inputs the `noprofile_nodec` winners read;
  - how many are a single leaf;
  - the share of winners that are `job.arrivalTime` alone in each arm.

### How the result will be read (fixed now)

- **C lower, with significance in the primary test:** hiding the two costs
  completion. That is the price of the consistent criterion. The default stays
  until the user decides.
- **No significant difference:** it is not shown that the two carry
  information beyond the other inputs. The run-level interval says how large a
  loss is still possible.
- **Either way:** the test worlds carry the same marks as the training worlds,
  so a drop may come from a lost leak, not from lost legitimate information.
  This experiment cannot tell the two apart.

### Cost

The previous experiment took 620 s for 40 runs. This one is expected to take
about the same.

## Results (run 2026-12-11; analysis as planned, corrections after the referee review below)

### Record of the run

- **Hashes.** `plan_hashes.txt` holds the SHA-256 of three files, taken at 19:09:05 UTC before training by `run.sh` (a copy of the script that ran):
  - `plan_prerun.md`: this README as it stood then. It is the text above this section followed by "## Results / Not run yet.", and its hash reproduces the recorded one (19ff4b8b…).
  - `posthoc.py`, which is unchanged.
  - `run_ablation.py`, as it stood then.
- **Not hashed:** the helper file `../results_noprofile_realistic/posthoc.py`, which supplies the test, Holm and the bootstrap. Its content at the time is in `working_tree.patch`; today its SHA-256 is cbb3f2ac….
- **What the hashes show.** The files did not change after the hashes were taken. They do not show when the hashes were taken, and nothing is in version control before the run. **Read the precedence as asserted, not recorded.**
- **Code.** `commit.txt` and `working_tree.patch`: base commit **2dcd789** plus uncommitted changes, other sessions' included. `build.txt` reports `optimized` True; `build_type` reads "unknown", so the RelWithDebInfo build cannot be confirmed from the module.
- **Run.** `ablation.json` and `run_output.txt` hold the 40 runs (669 s). The `p(C) 0.027` and `A12` printed by `run_ablation.py` are its unpaired Mann–Whitney test, not the planned one.
- **Numbers.** `posthoc_output.txt` has the planned analysis. `posthoc_review.py` writes `posthoc_review_output.txt`, the post-hoc checks added after the review.

"Seeds" below are GP runs; "runs" are the 5 simulation runs.

| | C median [IQR] | R median [IQR] | E median |
|---|---|---|---|
| `noprofile` (9 inputs, today's default) | 0.2264 [0.2190, 0.2619] | 14.11 [13.95, 14.31] | 157.2 |
| `noprofile_nodec` (7 inputs) | 0.2095 [0.1998, 0.2380] | 14.18 [14.11, 15.04] | 157.0 |

**Primary: C, paired by seed, noprofile_nodec minus noprofile** (conditional on the 5 runs).
- Mean −0.0196, with a bootstrap 95% interval over seeds of [−0.0323, −0.0058].
- Median −0.0245; Walsh median −0.0219.
- 16 seeds lower, 4 higher.
- Exact signed-rank **p = 0.017**.
- Holm over C, R and E, as planned: 0.033.

**Secondary.**
- **R:** the mean response time of the *scheduled* jobs is higher by 0.30 (p = 0.0005). R includes each job's own duration, and the two arms schedule different jobs, so this does not show that jobs wait longer.
- **E:** p = 0.54.

**By simulation run** (the independent units; descriptive, as planned).
- Mean differences: −0.030, −0.029, −0.018, +0.019, −0.040.
- t interval over the 5: [−0.048, +0.009]. Bootstrap over the 5 (rough): [−0.034, −0.0004].
- Each run mean averages 4 seeds with sd ≈ 0.031, so its standard error (≈ 0.016) is larger than the smallest effect of interest.

**Post hoc** (`posthoc_review_output.txt`; not in the plan).
- The observed sd of the seed differences is 0.0314, not the 0.0171 the plan assumed.
- The planned test therefore had a power of about 0.26 for a loss of 0.01 and 0.74 for 0.02. A significant result from a test this weak tends to overstate the effect, so the point estimate of 0.02 is probably high. This is a general statistical point, and no source is cited for it here.
- An exact signed-rank test over the 5 run means gives p = 0.19.

**Reproducibility.** `noprofile` gives the same C and tree as `../results_noprofile_realistic` for 20 of 20 seeds.

**What the rules read** (substring counts on the tree text, which say nothing about how much an input matters).
- `job.disk` is read in 13 `nodec` winners (4 in `noprofile`) and `job.imageSize` in 10 (2).
- Single-leaf winners: 5 against 2, all `job.arrivalTime` alone.
- `noprofile` winners read `job.executionTime` in 17 and `sat.remainingEnergy` in 10.

**Reading.**
- **On these 5 runs:** mean C is 0.020 lower without the two inputs (seed-level 95% [−0.032, −0.006]; the test had low power, so the true loss may be smaller). **Across runs the loss is not established:** the t interval is [−0.048, +0.009] and p = 0.19 over the 5 runs. If the loss is real, it would be the price of applying the criterion consistently.
- **Not attributable.** The loader ignores `Status`, so a mark can raise C only through values the decoder itself reads. One candidate channel: rejected rows log a CPU-only execution time and a transfer time of 0, so a short logged `job.executionTime` partly reveals the transfer time the rule is denied. The design cannot separate this from legitimate information (job length, battery). **Missing test:** score the 40 stored winners on generated worlds built without outcomes (execution time = CPU demand on every row, a battery not taken from end-of-run values). The generator knows these values.
- **Confound.** 3 of the 7 `nodec` inputs are always 0 (43% of uniform terminal draws, against 33% for `noprofile`). Part of the loss and of the extra single-leaf winners may be a search effect.
- **The test runs are now selection data.** This arm was motivated by the earlier result on the same 5 runs, and its result feeds the choice of the default terminal set. A later held-out C of the chosen set on `runfolds` will be optimistic. A confirmatory claim needs fresh generated runs.
- **No default changed.** The decision is the user's.
