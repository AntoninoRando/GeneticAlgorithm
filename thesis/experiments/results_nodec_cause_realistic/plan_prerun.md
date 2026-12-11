# Why does hiding the execution time and the battery cost completion? (generated data)

Generated worlds only (`data/realistic/worlds`); never pool with `data/worlds`.
Default loader and decoder. Follows `../results_nodec_realistic/` and
`thesis/literature_notes.md` section 20. No GP training: the 40 rules stored in
`../results_nodec_realistic/ablation.json` are scored again on rewritten worlds.

## Plan, written 2026-12-11 before any scoring

> **Precedence.** This plan and `cause.py` are hashed by `run.sh` before the
> scoring (`plan_hashes.txt`). They are not committed before the run, because
> the assistant commits only when asked. Read the precedence as asserted, not
> recorded. This analysis was designed **after** seeing the `nodec` result, on
> the same 5 test runs, so it is **exploratory**.

### Question

Hiding `job.executionTime` and `sat.remainingEnergy` lowered C on these runs:
mean −0.020, 16 of 20 seeds lower. Is that because the rules lost legitimate
information (how long a job is, how much battery a satellite has)? Or because
they lost the marks of the original run's outcome that these two values carry?

### How the two inputs carry the outcome (from `realistic_trace/simulator.py`, `_collect`)

- **Execution time.** A completed row logs `now − queue_arrival`, which is
  queue wait + CPU + network. A rejected row logs the CPU demand alone. A
  short value therefore hints "rejected", and a rejected row also logs a
  transfer time of 0, which the decoder adds to the duration.
- **Remaining energy.** Batteries never recharge. A completed row logs the
  battery when the task ends; a rejected row logs the battery at the end of
  the run. The loader averages these per satellite, future rows included.

### Rewritten ("outcome-free") worlds

Each of the 150 world files is rewritten row by row and then loaded with the
unchanged default loader and the same seeds (1000 + index). Every field not
named below is unchanged.

- **E (execution).** Every row gets its CPU demand.
  - Completed rows: `Energy_CPU [J]` / rho, with rho = e · f³ = 5e−26 ·
    (4.6416e9 Hz)³ ≈ 5000 J/s. These are the generator's own constants
    (`data/realistic/report.json`: `energy_coefficient`, `energy_cpu_hz`,
    one value for all runs; `scenario.cpu_energy_j`).
  - Rejected rows keep their value, which is already the CPU demand.
  - The value no longer depends on the row's status, and it stays a
    legitimate job length.
- **B (battery).** Every row of a satellite gets that satellite's battery at
  the world's start time. It is reconstructed by
  `real_units.BatteryTimeline`, which the real-units loader already uses, from
  the completed rows of all worlds and the run starts of `visibility.csv`:
  the battery after the satellite's last completion before the window, or
  before its first one. A satellite with no completion in the run keeps its
  rejected-row value, which then equals its battery throughout. The value is
  the same for every row of a satellite and depends only on the past. It
  ignores tasks in progress, so it is an upper estimate, as in the real-units
  setting. If no value can be found, 100 000 J (the initial budget) is used,
  and the number of such cases is printed.
- **EB:** both.
- **O:** the original worlds.

The decoder's own use of the logged transfer time (0 on rejected rows) is
**not** removed in any variant. That leak stays the same for both arms.

### Scoring

- Each of the 20 `noprofile` and 20 `noprofile_nodec` winners (seeds 0–19) is
  scored on its own seed's 30 test worlds (run s mod 5, split `runfolds`).
- Scoring uses the same `FitnessEvaluator` settings as `run_ablation.py` for
  these configurations (defaults), on O, E, B and EB.
- **Sanity check:** on O, each rule must reproduce its stored C exactly. If
  any rule does not, the analysis stops.
- **Stored constant (found by a parse-only check before any scoring).**
  `run_experiments.tostr` prints a constant as `c`, without its value. It
  occurs once (`noprofile`, seed 7), in `MIN(job.executionTime *
  sat.networkBusyUntil, c)`. `networkBusyUntil` is 0 in every world, so the
  term adds one constant to every score and cannot change a decision. The
  script substitutes 0, and the sanity check verifies it.

### Quantities

For seed s and variant v: D_v(s) = C_nodec(s) − C_noprofile(s), the cost of
hiding the two inputs on that variant.

- **Primary:** Δ(s) = D_EB(s) − D_O(s). This is how much of the cost
  disappears when the two inputs no longer carry the outcome. Exact
  two-sided Wilcoxon signed-rank test over the 20 seeds
  (`wilcoxon1945individual`), alpha 0.05, conditional on the 5 runs.
- **Also reported:**
  - mean D_v for each variant, with a bootstrap 95% interval over seeds
    (10000 resamples, seed 0) and the exact signed-rank p of D_v against 0;
  - Δ for E and B separately;
  - the 5 per-run means of D_EB and Δ, with a t interval over the 5 runs;
  - mean C of each arm on each variant.
- **Descriptive:** C of "shortest execution first" (−`job.executionTime`) on
  O and E, and of FCFS (−`job.arrivalTime`), on the same test worlds. These
  are the value of the execution time as a legitimate input.
- **Multiplicity:** Holm (`holm1979simple`) over the three Δ tests (EB, E, B)
  and over the three D tests (EB, E, B), each family on its own. Only Δ_EB is
  primary.

### How the result will be read (fixed now)

- **Cost persists:** D_EB is negative with its interval below 0, and Δ_EB is
  not significant. Then the two inputs are worth having even without the
  marks: the cost is mainly lost legitimate information, at least as these
  rewritten values carry it.
- **Cost disappears:** the interval of D_EB includes 0 and Δ_EB > 0 is
  significant. Then the advantage of reading them depended on the marks.
- **Otherwise:** inconclusive. The E and B rows show which input drives what
  can be seen.

**Limits, whatever the result:**
- The rules were trained on marked worlds. A rule that exploits the marks may
  simply fail on unmarked worlds, which is a change of distribution, not a
  clean ablation.
- E changes the decoder's durations and B its energy constraint, for both
  arms alike.
- These are the same 5 test runs, used for the third time. The analysis is
  exploratory and gives no confirmatory claim.
- Power is unknown. The seed-level sd of D_O was 0.031.

### Cost

Scoring only: 40 rules × 30 worlds × 4 variants, plus rewriting 150 files.
Expected to take a few minutes.

## Results

Not run yet.
