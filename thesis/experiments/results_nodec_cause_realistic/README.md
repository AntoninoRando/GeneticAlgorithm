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

## Results (run 2026-12-11)

`run.sh` hashed the plan (`plan_prerun.md`, identical to the plan above;
SHA-256 `fbec58f8…`), `cause.py` (`cc2b4111…`), the helper
`../results_noprofile_realistic/posthoc.py` (`cbb3f2ac…`) and the stored
rules (`../results_nodec_realistic/ablation.json`, `e1b9e87f…`) at
2026-12-11T20:31:38Z, before scoring (`plan_hashes.txt`). Base commit 6e84510
plus the uncommitted tree (`commit.txt`). The module reports `build_type
unknown`, `optimized True` (`build.txt`). The scoring took 8 s. Output:
`cause_output.txt`; every score: `scores.json`.

**Sanity check passed.** All 40 stored C values were reproduced exactly on O,
including `noprofile` seed 7, where the printed constant was replaced by 0.

**Rewrite counts** (over every row of the files; the loaded counts are lower, see "Other notes").
- E wrote the execution time of 14 977 rows (completed rows changed; rejected rows already hold the CPU demand).
- B looked up 1 488 (world, satellite) batteries:
  - 1 186 "after" a completion before the window;
  - 291 "before" the satellite's first completion in the run;
  - 11 "idle" (no completion in the run);
  - 0 unknown, so the 100 000 J fallback was never used.

**Mean C over the 20 seeds.**

| arm | O | E | B | EB |
|---|---|---|---|---|
| `noprofile` | 0.2350 | 0.2353 | 0.2302 | 0.2304 |
| `noprofile_nodec` | 0.2154 | 0.2154 | 0.2106 | 0.2105 |

**D_v = C(nodec) − C(noprofile), paired by seed.**

| v | mean | bootstrap 95% | lower / higher | signed-rank p | Holm (E, B, EB) |
|---|---|---|---|---|---|
| O | −0.0196 | [−0.0323, −0.0058] | 16 / 4 | 0.0167 | (not in the family) |
| E | −0.0199 | [−0.0328, −0.0060] | 16 / 4 | 0.0167 | 0.0396 |
| B | −0.0196 | [−0.0325, −0.0057] | 16 / 4 | 0.0149 | 0.0396 |
| EB | −0.0199 | [−0.0327, −0.0061] | 16 / 4 | 0.0132 | 0.0396 |

**Δ_v = D_v − D_O (primary: EB).**

| v | mean | bootstrap 95% | up / down | signed-rank p | Holm |
|---|---|---|---|---|---|
| EB | −0.0004 | [−0.0014, +0.0007] | 9 / 11 | 0.5397 | 1.0000 |
| E | −0.0003 | [−0.0005, −0.0001] | 5 / 13 | 0.0154 | 0.0461 |
| B | −0.0000 | [−0.0011, +0.0010] | 10 / 10 | 0.8911 | 1.0000 |

**Per test run** (the 5 independent units; descriptive):

| | run 0 | run 1 | run 2 | run 3 | run 4 | mean, t interval 95% |
|---|---|---|---|---|---|---|
| D_O | −0.0295 | −0.0289 | −0.0181 | +0.0186 | −0.0399 | −0.0196 [−0.0477, +0.0086] |
| D_EB | −0.0330 | −0.0285 | −0.0183 | +0.0198 | −0.0397 | −0.0199 [−0.0492, +0.0093] |
| Δ_EB | −0.0035 | +0.0004 | −0.0002 | +0.0013 | +0.0002 | −0.0004 [−0.0026, +0.0019] |

**Fixed rules** (mean over the 5 test runs):

| rule | O | E | B | EB |
|---|---|---|---|---|
| shortest execution first, −`job.executionTime` | 0.2660 | 0.2661 | 0.2622 | 0.2623 |
| FCFS, −`job.arrivalTime` | 0.1934 | 0.1930 | 0.1898 | 0.1893 |

### Reading, by the rule fixed in the plan, and where it does not apply

By the planned rule the outcome is **"cost persists"**: D_EB is −0.020 with a
seed interval below 0, and Δ_EB is −0.0004 (p = 0.54). That verdict holds
only at the seed level. The 20 seeds are not 20 independent units: the four
seeds of a run share their training worlds, and several selected the same rule
(`noprofile` seeds 1, 6, 11, 16 all score 0.226354; `noprofile` 13 and 18 and
`nodec` 12 and 17 are `job.arrivalTime` alone). Over the 5 runs, the cost being
explained is not established: D_EB's t interval is [−0.049, +0.009].

Per input:

- **Battery (B): the mark was removed, and no effect beyond the decoder's
  budget was detected.** Within a world, satellites with and without a
  completed row were perfectly separated by the logged value (median AUC
  1.000) and barely by the rebuilt one (0.571). 1 316 of 1 484 satellites
  changed value. The cost did not move: Δ_B per run −0.0033, +0.0001, +0.0004,
  +0.0015, +0.0010, t interval [−0.0024, +0.0023]. This test was weak by
  construction, though. Under the logged decoder `sat.remainingEnergy` **is**
  the decoder's energy budget (`fitness_evaluator.h`), so a rule that reads it
  reads exactly the quantity the constraint already enforces, in O and B alike.
  B can only detect a use of the mark beyond the budget. The budget itself is
  built from logged outcomes for both arms, and this design does not touch it.
- **Execution time (E): the test was nearly empty, because the mark is tiny.**
  On the 10 326 loaded completed rows, logged execution minus CPU demand
  (queue wait + network) is a median 0.017 of one step of the loader's rescaling
  to integers 5–30 (p90 0.051; 1.7% above half a step). The rounding then
  turns most of these differences into exactly zero: only 473 of 14 359 jobs
  changed (3.3%), and the completed-versus-rejected AUC hardly moved (median
  within world 0.634 → 0.630). E therefore did not test the execution time, and
  EB is in effect B. Δ_E is "significant" (Holm 0.046; the exact test dropped
  2 zero differences), but at −0.0003 it is negligible, a slightly *larger*
  cost. That the fixed rule −`job.executionTime` scores the same on O and E is
  no evidence either way, since E changed almost nothing.
- **The candidate channel named before (post hoc control, below).** A rejected
  row logs a transfer time of 0, which the decoder adds to the duration. A
  short execution time could hint at it. With every job's transfer time set to
  the same value for both arms, the decoder's transfer leak is gone, and the
  cost stays: D = −0.0219, 16 of 20 seeds lower, per run −0.031, −0.035, −0.022,
  +0.018, −0.040.

**Overall (exploratory):**
- Neither the battery's end-of-run mark (beyond the decoder's budget) nor the
  decoder's transfer leak accounts for the cost.
- The execution time, as loaded, differs from the CPU demand (a job property
  known on arrival) by a median 0.017 of a rescale step. What the rules lose
  is therefore, as far as this design can tell, legitimate job-length
  information.
- All of this is conditional on the same 5 test runs, used for the third time.
  Across runs the cost itself is not established.

**Caveats to the B variant.**
- B also changes the decoder's energy constraint for both arms. Both lose
  about 0.005 C from O to B, so absolute C on B is not comparable with O. The
  paired difference D_B stays fair.
- The rebuilt battery is an estimate, not the true state at the window's
  start:
  - "after" ignores tasks already started but not yet finished, so it is too
    high by their energy;
  - "before" is the battery just before the satellite's first completion of
    the run, plus that task's own energy. Batteries never recharge
    (`simulator.py`), so it is at most the battery at the window's start. It
    differs from it by the energy of other tasks drained between the start and
    that completion, so a little information from after the start remains in
    291 of 1 488 values;
  - "idle" is the end-of-run battery: every rejected row logs the battery when
    the log is written, after the simulation (`simulator.py`, `_collect`), so
    all of them carry the same value. It is too low by all the energy the
    satellite spent in the run, which for a satellite that completed nothing is
    routing energy and the CPU energy of tasks still in service at the end;
  - the routing energy an access point pays for forwarding is in no row and is
    missed everywhere.
  
  None of this depends on a row's status, which is what B had to remove.
- The rules were trained on the original worlds. Scoring them on rewritten
  worlds changes the input distribution for both arms, not only the mark.

**Other notes.**
- The rewrite counters count every row of a file. The loader reads only the
  first 100 rows, so the loaded counts are lower: 14 977 rows written against
  14 359 jobs loaded, and 1 488 battery lookups against 1 484 satellites
  loaded. In E only completed rows change; rejected rows already hold the CPU
  demand.
- E also changes `sat.cpuCapacity`, which the loader builds from the mean
  execution time. It is a terminal of neither arm and is unused by the logged
  decoder.
- The Holm family over D_E, D_B and D_EB adds little: the three tests are
  nearly identical.
- `build.txt` reports `build_type unknown`: the module was built before
  `build_type` existed. `optimized True`, and the exact reproduction of all 40
  stored C shows the same code path.
- **Code state.** `commit.txt` gives the base commit and the list of
  uncommitted files at run time; the diff itself was not stored then.
  `posthoc_working_tree.patch` is the diff of tracked files when
  `check_rewrite.py` ran (`posthoc_record.txt`), later the same day. It does
  not cover untracked files. The stored rules are covered by the hash of
  `ablation.json` in `plan_hashes.txt`, and the analysis scripts by their own
  hashes. The exact reproduction of all 40 stored C values is the evidence
  that loader and decoder matched the earlier run.

### Post hoc checks (after the scoring, not in the plan)

`check_rewrite.py`, output `check_rewrite_output.txt`; its command, hashes and
base commit are in `posthoc_record.txt`. It covers the AUC, the mark size, the
counts above, the run-level Δ intervals, the transfer control, and the fixed
rules. The control and the fixed-rule table were added after the referee
review of 2026-12-11.

**Transfer control.** On copies of the original worlds, every job gets
`transferTime` 1, the value a rejected row gets after rescaling. A row-level
rewrite of the `transfer_time` column would not work: a constant column is
rescaled to the midpoint. The rules cannot read `job.transferTime` (excluded
in both arms), so only the decoder's durations change. The control changes
more than the leak: completed jobs logged 1–8 after rescaling (mean 1.54), so
it also shortens their durations, for both arms, and is a change of
distribution like B.

| | `noprofile` | `noprofile_nodec` | D, mean [seed bootstrap 95%] | lower / higher | signed-rank p | per run | t interval over runs |
|---|---|---|---|---|---|---|---|
| transfer 1 | 0.2399 | 0.2179 | −0.0219 [−0.0350, −0.0079] | 16 / 4 | 0.0062 | −0.031, −0.035, −0.022, +0.018, −0.040 | [−0.051, +0.007] |

**Fixed rules against the arms, original worlds** (C per run; then the mean over runs of C, R, E):

| rule / arm | run 0 | run 1 | run 2 | run 3 | run 4 | C | R | E |
|---|---|---|---|---|---|---|---|---|
| shortest execution first, −`job.executionTime` | 0.231 | 0.240 | 0.320 | 0.253 | 0.286 | 0.2660 | 17.58 | 159.7 |
| shortest job first, −(`executionTime` + `transferTime`) | 0.233 | 0.244 | 0.321 | 0.253 | 0.287 | 0.2676 | 17.32 | 159.2 |
| FCFS | 0.169 | 0.174 | 0.231 | 0.184 | 0.209 | 0.1934 | 21.78 | 162.0 |
| `noprofile`, mean of 4 seeds | 0.221 | 0.226 | 0.278 | 0.195 | 0.254 | 0.2350 | 14.19 | 162.9 |
| `noprofile_nodec`, mean of 4 seeds | 0.191 | 0.197 | 0.260 | 0.214 | 0.214 | 0.2154 | 14.49 | 163.3 |

- Shortest execution first reads only `job.executionTime`, which `noprofile`
  may use. It is higher in C than the mean rule of both arms on every test
  run, and lower in E. Its R is higher (17.6 against 14.2).
- R is a mean over the jobs a rule schedules, and this rule schedules about
  13% more. Part of that difference is therefore the metric, not the schedule
  (`method.tex`, weakness (i)). Whether the rule is worse in R on comparable
  jobs is not measured here.
- The arms were trained on the fitness 0.6 C − 0.25 R̂ − 0.15 Ê, with R̂ and Ê normalised
  over the population, so a fixed rule has no fitness of its own to compare
  with. Whether the GP misses this rule or trades it away for R: see
  `../results_sef_probe_realistic/README.md`.
- Leaving the transfer time out changes the rule's C by only 0.0016.
- This is not new: `literature_notes.md` section 15 already records −e beating
  the GP runs in C on another split.
