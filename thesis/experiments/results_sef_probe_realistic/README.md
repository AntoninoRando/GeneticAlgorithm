# Does the GP miss "shortest execution first", or trade it away? (generated data)

Generated worlds only (`data/realistic/worlds`); never pool with `data/worlds`.
Default loader and decoder, configuration `noprofile` of
`thesis/experiments/run_ablation.py`. Follows
`../results_nodec_cause_realistic/README.md` ("Fixed rules against the
arms") and `thesis/literature_notes.md` section 20.

## Plan, written 2026-12-11 before the run

> **Precedence.** This plan and `probe.py` are hashed by `run.sh` before the
> run (`plan_hashes.txt`) and are not committed first. The precedence is
> asserted, not recorded. The question arose from the fixed-rule comparison of
> `results_nodec_cause_realistic`, on the same 5 test runs, so this analysis is
> **exploratory**.

### Question

On every test run, the fixed rule SEF = −`job.executionTime` has a higher test
C than the mean `noprofile` rule (0.266 against 0.235). It is also an input
`noprofile` may read. Its mean response time R is higher, but R averages only
the scheduled jobs (`method.tex`, weakness (i)). So:

- **missed:** would the GP's own fitness and selection have picked SEF if the
  search had produced it?
- **traded away:** or does the training objective rank it below the rules the
  GP kept?

The answer is only about training-time quantities. Test C is not used in any
verdict.

### Design

For each seed 0–19, `noprofile` is trained again, exactly as in `run_ablation.py`:
- population 100, depth 4, 300 generations, hoist 0.05;
- one training world per generation, switching every 10;
- seed s, split `runfolds`;
- the same excluded terminals.

**Reproduction check:** each run must reproduce the stored selected tree
(text) and test C of `../results_nodec_realistic/ablation.json`. If any run
does not, the analysis stops.

Then the final population P (evaluated on the last training world, w_last =
training world `(299 // 10) % 20 = 9`) is probed:

1. **Present already?** Does P contain a rule that behaves like SEF, i.e. has
   the same (C, R, E) as SEF on every one of the 20 training worlds? Counted;
   P is not changed by this step.
2. **Selection probe (primary).**
   - The tree of the lowest-fitness individual of P is replaced by SEF, and P
     is evaluated again on w_last with the training evaluator
     (population-relative fitness, weights 0.60/0.25/0.15).
   - Then the run's own selection is applied: the top K = 20 by fitness, then
     the best mean training C, ties broken by the lower mean training R.
   - Recorded: SEF's fitness rank (1 = best) and whether it is in the top K.
   - **Selected** means the selection would return SEF. Ties on training C
     against a behaviourally identical rule count as selected, since they give
     the same schedules.
3. **Rank over the training worlds.** The same replaced P is evaluated on each
   of the 20 training worlds in turn, as the GP does across generations.
   Recorded: SEF's fitness rank on each world, and the number of worlds where
   SEF has the highest fitness of P.
4. **Fixed-bound fitness (secondary).** The fitness of `--fixed-bounds`, with
   the same weights, depends on the world only. It is computed for SEF and for
   the selected rule on the 20 training worlds, and their means are compared.
   This tells whether the conclusion depends on the population-relative
   normalisation.

Training C, R and E of SEF and of the selected rule (means over the 20
training worlds) are reported per seed.

### How the result will be read (fixed now)

Per seed:
- **"missed"** if the selection probe selects SEF;
- **"trade-off"** if SEF is not in the top K on w_last;
- **"in top K, not selected"** otherwise.

Over the 20 seeds, and per test run (5 runs; the four seeds of a run share
their training worlds):
- If at least 16 of 20 seeds read "missed", the gap to SEF is a **search
  failure**: the objective and selection would accept SEF, and the GP did not
  find it.
- If at least 16 of 20 read "trade-off", the gap is **the objective's choice**:
  with these weights and this normalisation, the GP prefers rules with a lower
  R.
- Otherwise it is **mixed**, and the per-run counts are reported.

The fixed-bound comparison (item 4) is reported beside this, as the number of
seeds where SEF's mean fixed-bound fitness is higher than the selected rule's.

No statistical test: this is a classification of 20 seeds over 5 runs, a
description. The 16-of-20 threshold is a reading convention, not a test.

### Limits known before the run

- Replacing the worst individual can shift the min–max bounds of R and E. The
  individual removed and whether it set a bound are recorded.
- SEF is one representative of its behaviour class (−e and INV(e) rank
  alike).
- The same 5 runs; training worlds come from 4 runs per seed.

### Cost

20 training runs of about 15 s each, plus the probes: a few minutes.

## Results (run 2026-12-11)

`run.sh` hashed the plan (`plan_prerun.md`, identical to the plan above;
`c23d5024…`), `probe.py` (`9bf44050…`), `run.sh`, `run_ablation.py`
(`eff6c2ec…`, the same hash as in the `nodec` run), `run_experiments.py` and the
stored results (`ablation.json`, `e1b9e87f…`) at 2026-12-11T20:57:50Z, before the
run (`plan_hashes.txt`). Base commit 6e84510; the uncommitted list is in
`commit.txt` and the diff of tracked files in `working_tree.patch`, both taken
by `run.sh` just before the run. The module reports `build_type unknown`,
`optimized True` (`build.txt`; built before `build_type` existed). 236 s.
Output: `probe_output.txt`; every number per seed: `probe.json`.

**Reproduction check passed.** All 20 retrained runs selected the stored tree
and reproduced the stored test C exactly.

**Verdicts: "trade-off" in 20 of 20 seeds** (4 of 4 in every run). By the
planned rule, the reading is **"the objective's choice"**, measured on the
last training world only (see the revised reading).
- SEF's fitness rank on the last training world (world 9) is 41 to 97 of 100,
  never in the top K = 20 there. On other worlds it is: see post hoc check A.
- Over the 20 training worlds, SEF has the highest fitness of the population in
  0 to 8 worlds. Median rank per seed: 52 to 97.
- In 7 of 20 seeds, a rule that behaves exactly like SEF on all 20 training
  worlds is already in the final population. The search found it, and the
  fitness with the top-K filter on the last world ranked it out.

**Fixed-bound fitness (secondary): SEF is higher than the selected rule in 20
of 20 seeds.** The mean difference over seeds is +0.0199, the smallest +0.0027.

**Training means over the 20 seeds** (each the mean over that seed's 20
training worlds):

| | C | R | E |
|---|---|---|---|
| SEF | 0.2666 | 17.51 | 157.8 |
| selected rule | 0.2345 | 14.02 | 160.1 |

SEF has a higher training C than the selected rule in all 20 seeds.

| seed | run | rank on last world | SEF-like rule in P | worlds where SEF is first | median rank | fixed-bound fitness SEF / selected |
|---|---|---|---|---|---|---|
| 0 | 0 | 41 | 0 | 0 | 52.0 | −0.1829 / −0.1856 |
| 1 | 1 | 43 | 9 | 0 | 55.5 | −0.1792 / −0.1875 |
| 2 | 2 | 80 | 0 | 0 | 67.5 | −0.1984 / −0.2241 |
| 3 | 3 | 86 | 0 | 1 | 58.5 | −0.1849 / −0.2204 |
| 4 | 4 | 87 | 0 | 0 | 71.5 | −0.1882 / −0.2219 |
| 5 | 0 | 56 | 3 | 0 | 58.5 | −0.1829 / −0.1899 |
| 6 | 1 | 55 | 0 | 0 | 62.5 | −0.1792 / −0.1875 |
| 7 | 2 | 81 | 0 | 1 | 62.5 | −0.1984 / −0.2287 |
| 8 | 3 | 87 | 0 | 0 | 76.5 | −0.1849 / −0.2161 |
| 9 | 4 | 83 | 0 | 0 | 56.5 | −0.1882 / −0.1993 |
| 10 | 0 | 53 | 4 | 0 | 60.5 | −0.1829 / −0.1878 |
| 11 | 1 | 57 | 3 | 0 | 57.0 | −0.1792 / −0.1875 |
| 12 | 2 | 70 | 0 | 0 | 65.0 | −0.1984 / −0.2116 |
| 13 | 3 | 95 | 0 | 7 | 94.0 | −0.1849 / −0.2375 |
| 14 | 4 | 70 | 0 | 0 | 52.5 | −0.1882 / −0.2025 |
| 15 | 0 | 57 | 1 | 0 | 64.0 | −0.1829 / −0.1899 |
| 16 | 1 | 50 | 4 | 0 | 64.5 | −0.1792 / −0.1875 |
| 17 | 2 | 77 | 0 | 0 | 58.5 | −0.1984 / −0.2128 |
| 18 | 3 | 97 | 0 | 8 | 97.0 | −0.1849 / −0.2375 |
| 19 | 4 | 74 | 3 | 0 | 61.5 | −0.1882 / −0.2177 |

**Limit checked: the replaced individual.** The lowest-fitness individual set a
bound of R among the scheduling individuals in 7 seeds, and of E in 1 (seed
17). The post hoc check B below puts SEF in place of the median individual
instead: its rank on the last world changes by at most 6 places by the
probe's rank (seed 16: 50 to 44), at most 3 by the best rank of a tie, and
stays 41st to 96th.

### Reading (revised after the referee review)

**Planned verdict.** By the planned rule the reading is "the objective's
choice": 20 of 20 seeds, which is 5 of 5 runs, with 15 distinct selected
rules. But the verdict is measured on **one** world, the last training world
(9), on which the population had just spent 10 generations. The post hoc
checks below show it is not stable across worlds:
- with each training world in turn as the last one, 16 of 20 worlds give the
  same reading and 4 give "mixed";
- in 14 of 20 seeds, the run's own selection would return SEF for at least
  one choice of the last world.

What the probe and its checks support:
- **In 12 of 20 seeds, the step that removes SEF is the top-K filter by one
  world's population-relative fitness.** By mean training C over the whole final
  population, SEF (or a rule behaving like it) is first in 12 of 20 seeds.
  In 7 seeds, 1–3 rules have a higher training C. In seed 10 another rule
  ties SEF on C and wins on R. In those 8 seeds the selection's own criterion,
  not the filter, prefers another rule. Its rank on single worlds by that
  fitness is mostly in the lower half (median per seed 52–97). This is a
  property of the fitness **and** of the selection protocol together.
- **The fixed-bound fitness ranks it near the top.** SEF is 1st to 5th of P by
  its mean fixed-bound fitness over the training worlds, and in the top 20 on
  16–20 of 20 worlds. That fitness is close to monotone in C on these worlds:
  on one world R~ = 1 − C(1 − R̄/R_max), so the fitness is 0.6C − 0.25 +
  0.25 C(1 − R̄/R_max) − 0.15 E~. It is therefore expected to prefer the rule
  with the higher C, which SEF is in every seed (training C 0.267 against
  0.234).
- **Mechanism.** On the jobs both rules schedule, SEF has the **lower** mean
  response time in 20 of 20 seeds (post hoc check E). It schedules more jobs
  (24–26 per world against 18–25) and shorter ones (mean execution 5.1
  against 5.4–7.8). Its higher mean R therefore comes from the extra jobs it
  schedules, which finish late. That fits the cause of weakness (i) of
  `method.tex` (R is a mean over the scheduled tasks only), though not its
  stated example ("few, short tasks rewarded"): here the rules kept schedule
  fewer, longer tasks. Weakness (ii) does not appear in its extreme form: SEF
  never sets the largest R.
- **Search or objective?** Only in the 7 seeds where a rule behaving like SEF
  was already in the final population can the gap be put on the fitness and
  selection rather than on the search. In the other 13, inserting SEF into
  generation 300 says nothing about whether evolution would have kept it in
  earlier, different populations.

What this does **not** show:
- whether a GP trained with the fixed-bound fitness, on the `noprofile`
  inputs, finds SEF or something better. No such configuration exists yet:
  `fixed` in `run_ablation.py` uses the full terminal set, including the
  leaking inputs that `noprofile` removes (notes sections 14 and 20), so it is
  not comparable;
- whether SEF is better on test R in a comparable sense;
- anything beyond these 5 runs (exploratory; the same runs as before).

**Traceability.** Since this run, other sessions have changed
`run_ablation.py` and `run_experiments.py` (real-units / dome code only,
according to the referee). Their current hashes differ from `plan_hashes.txt`.
`working_tree.patch` is the diff at the time of this run, and
`posthoc_working_tree.patch` the diff at the post hoc run. The post hoc run
reproduced all 20 selected trees again.

### Post hoc checks (after the referee review, not in the plan)

`posthoc.py`, output `posthoc_output.txt`, per-seed data `posthoc.json`,
command and hashes `posthoc_record.txt`. The same retraining as `probe.py`
(all 20 trees reproduced), then on each final population:

**A. Each training world in the role of the last one** (SEF in place of the
worst individual; P evaluated on that world; the run's selection; the
planned three-way verdict):

| world | missed | in top K, not selected | trade-off | reading |
|---|---|---|---|---|
| 0 | 3 | 0 | 17 | objective's choice |
| 1 | 9 | 2 | 9 | mixed |
| 2 | 7 | 6 | 7 | mixed |
| 3 | 6 | 2 | 12 | mixed |
| 4, 9, 12, 13, 15–19 | 0 | 0 | 20 | objective's choice |
| 5, 8 | 1 | 0 | 19 | objective's choice |
| 6 | 3 | 2 | 15 | mixed |
| 7 | 3 | 0 | 17 | objective's choice |
| 10 | 2 | 2 | 16 | objective's choice |
| 11, 14 | 2 | 0 | 18 | objective's choice |

World 9 is the actual last one.

Worlds (of 20) on which each seed's selection returns SEF, per run:

| run | seeds |
|---|---|
| 0 | 5, 0, 1, 0 |
| 1 | 3, 0, 1, 2 |
| 2 | 3, 1, 0, 1 |
| 3 | 1, 1, 8, 8 |
| 4 | 1, 0, 3, 0 |

**B. Rank on the last world, with ties.**
- SEF in place of the worst individual: 41–42 to 96–97 (widest tie range
  43–53, seed 1).
- SEF in place of the median individual: 41 to 96.

**C. Selection by mean training C over the whole population** returns SEF, or
a rule behaving like it, in 12 of 20 seeds. Of the other 8, seven have 1–3
rules with a higher training C, and in seed 10 a rule ties SEF on C and has the
lower R.

**D. Fixed-bound fitness inside P.**
- SEF's rank by mean over the training worlds: 1–5 (1st in 9 seeds).
- Training worlds where SEF is in the top 20: 16–20 of 20.

**E. SEF against the selected rule** (means over the training worlds):
- Jobs scheduled per world: SEF 24.1–26.3, selected 18.2–25.1.
- Jobs both schedule: 3.8–14.3 per world.
- R on those jobs: SEF lower in 20 of 20 seeds (for example 13.45 against
  15.73 in seeds 13 and 18, where only 3.8 jobs are common).
- Mean execution time of the scheduled jobs: SEF 5.08–5.14, selected
  5.35–7.81.
