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

## Results

Not run yet.
