# Leaving out the inputs built from the log's outcomes (generated data)

Generated worlds only (`data/realistic/worlds`): never pool these results with
`data/worlds`. Default loader and decoder (not `--real-units`, not
`--online-decoder`). Decision record: `thesis/literature_notes.md` section 20.

## Plan, written 2026-12-11 before the run

### Why

An audit of every input (`leak_audit.py` in this folder, output in
`leak_audit_output.txt`) showed that the default loader builds seven formula
inputs from columns whose value depends on the outcome of the run that
produced the log:

| Input | Built from | AUC (completed vs rejected task / satellite with vs without a completed row) |
|---|---|---|
| `job.ram` | the task's logged queue length, missing on every rejected row and imputed as the midpoint | 0.364 |
| `sat.elevationAngle` | mean logged queue length of the satellite; 45.0 when it has no completed row | 0.000 |
| `sat.latency`, `sat.bandwidth`, `sat.networkCapacity` | mean logged transfer time of the satellite (0 on rejected rows) | 0.993, 0.035, 0.054 |
| `sat.cpuCapacity` | mean logged execution time (wait + CPU + network on completed rows, CPU demand only on rejected rows) | 0.337 |
| `sat.loadRatio` | tasks assigned so far divided by `sat.cpuCapacity` | (inherits `cpuCapacity`) |

AUC 0.5 would mean that the value tells nothing about the outcome. The
decoder uses none of these seven values (it uses `job.executionTime`,
`job.transferTime` and `sat.remainingEnergy`), so leaving them out changes what
a rule may read, not the problem. The user chose on 2026-12-11 to leave them
out by default on validity grounds (the legitimacy criterion of `method.tex`,
transferred from `kaufman2011leakage`), **whatever this experiment shows**. The
experiment measures what the exclusion costs; it does not decide it.

### Question and hypotheses

On unseen simulation runs, does a rule that may not read the seven inputs
complete a different share of tasks than a rule that may (today's default,
`noleak`)?

- H0: the per-seed differences `C(noprofile) - C(noleak)` are symmetric about 0.
- H1: they are not (two-sided).
- Expected direction: lower C without the inputs, because the test worlds are
  built by the same loader, so the leak is there at test time too (as with the
  transfer time, section 14). A drop would be the price of validity, not a
  defect of the exclusion.

### Configurations

`noleak` (reference: hop count and transfer time left out, 16 inputs) and
`noprofile` (`noleak` plus the seven inputs above left out, 9 inputs). Nothing
else differs.

### Data, split, runs

- `data/realistic/worlds`, 150 worlds from 5 simulation runs.
- Split `runfolds`: seed s is tested on run s mod 5 and trained on 20 worlds of
  the other runs.
- Seeds 0 to 19 for both configurations.

Command:

    python3 thesis/experiments/run_ablation.py --seeds 20 --seed-start 0 \
        --configs noleak,noprofile --reference noleak \
        --worlds-dir data/realistic/worlds --split runfolds \
        --out thesis/experiments/results_noprofile_realistic

Reproducibility check: `noleak` with seeds 0 to 19 under `runfolds` was
already run in `../results_runfolds_realistic/ablation.json`. If the code path
of `noleak` is unchanged, its C values must be the same seed for seed. A
difference is reported, not hidden.

### Design and unit of replication

Seed s of both configurations has the same training worlds, the same test run
and the same random-number start. It does **not** have the same initial
population, because the two configurations draw from different input sets
(referee review of 2026-12-11). The pairing is therefore by data and random
stream, not by population.

- **Primary analysis (conditional on these 5 runs):** an exact two-sided
  Wilcoxon signed-rank test (`wilcoxon1945individual`) over the 20 per-seed
  differences in C, at alpha = 0.05. It treats the GP's randomness as the
  noise and the 5 runs as fixed. It does not generalise to other runs.
- **Unit-level description:** the 5 per-test-run mean differences. No test:
  an exact signed-rank test over 5 units cannot go below p = 0.0625.
- **Effect size:** the median of the 20 differences, the Hodges–Lehmann-type
  estimate (median of the Walsh averages; our implementation, nothing
  attributed to `hodges1963estimates`, which is recorded as metadata only),
  and a percentile bootstrap 95% interval of the mean difference (10000
  resamples of the 20 differences, seed 0). Unpaired A12 is printed by
  `run_ablation.py` as a description only.
- **Secondary metrics R and E:** the same test, reported with uncorrected p
  and with Holm's step-down correction over the three metrics (reference not
  yet verified, `literature_notes.md` section 13). Only C is the primary
  metric.
- **Smallest effect of interest:** 0.01 in C (one task in a hundred). With 20
  pairs the test has limited power for a difference of that size. A
  non-significant result therefore does not mean that the exclusion costs
  nothing.

### Cost

One training run took 4 s on 2026-12-11, under a load average of 16 from
other work. 40 runs take about 3 minutes.

### Also reported (descriptive)

The number of `noleak` winners that read any of the seven inputs.

## Results (run 2026-12-11, after the plan above; no deviation from it)

Files:
- `ablation.json` holds the 40 runs and `run_output.txt` the script's own summary.
- `posthoc.py` writes `posthoc_output.txt`. Every number below comes from that output.
- `leak_audit.py` writes `leak_audit_output.txt`.
- `build.txt` records the optimised module (`scheduler.optimized` True; `build_type` reads "unknown" for this build).
- `commit.txt` and `working_tree.patch` record the code: base commit b639155 plus uncommitted changes, including other sessions' work in progress.

The command was the one in the plan and took 620 s.

| | C median [IQR] | R median | E median |
|---|---|---|---|
| `noleak` (16 inputs) | 0.2287 [0.2142, 0.2450] | 14.07 | 157.6 |
| `noprofile` (9 inputs) | 0.2264 [0.2190, 0.2619] | 14.11 | 157.2 |

**Primary analysis: C, paired by seed, noprofile minus noleak.**
- Median difference +0.0020; median of the Walsh averages +0.0053.
- Mean +0.0055, with a bootstrap 95% interval of [-0.0018, +0.0128].
- 7 seeds lower, 12 higher, 1 equal.
- Exact signed-rank p = 0.18.
- **No significant difference at the 5% level.** The interval excludes a loss larger than 0.002 for the mean. It does not exclude a gain of up to 0.013.

**Secondary metrics.**
- R: p = 0.76.
- E: p = 0.21.
- Holm over C, R and E (`holm1979simple`, added to the bib by another session the same day, after this plan was written): 0.54, 0.76, 0.54.

**Per test run** (the independent units; descriptive): +0.012, -0.006, +0.018, -0.012 and +0.016. Three runs are higher and two lower.

**Reproducibility.** `noleak` gives the same C and the same tree as `../results_runfolds_realistic/` for 20 of 20 seeds.

**Use of the inputs.**
- 17 of the 20 `noleak` winners read at least one of the seven inputs. By input: `sat.latency` 6, `sat.networkCapacity` 5, `sat.elevationAngle` 3, `sat.bandwidth` 3, `sat.cpuCapacity` 3, `sat.loadRatio` 2, `job.ram` 0.
- No `noprofile` winner reads any of them.

**Reading.**
- The rules of today's default often used inputs that mark the original run's outcome, but on these test worlds this gave them no measurable advantage.
- Leaving the inputs out did not cost completion here: the observed loss is at most about 0.002 in mean C.
- This is a single data set (5 runs, generated data) analysed conditionally on those runs. Over the 5 independent test runs the sign is mixed, so it says nothing about other data.
- It does not show that the inputs are harmless where the leak is stronger, for example with a larger share of rejected tasks.
