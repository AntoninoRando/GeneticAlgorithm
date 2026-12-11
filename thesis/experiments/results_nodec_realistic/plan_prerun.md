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

## Results

Not run yet.
