# noleak vs pairtransfer (generated data)

Generated worlds (`data/realistic/worlds`): never pool these results with
`data/worlds`. Decision record: `thesis/literature_notes.md`, section 15.

## Plan, written 2026-12-11 before the run

**Question.** How much do the results change when the decoder and the inputs
use the per-pair estimate tau(j, s) = payload_j / linkRate_s + linkDelay_j
instead of the logged transfer time t_j?

**Decided before the run.** The default model is chosen on validity grounds
(only the estimate is known at decision time). A lower completion ratio C is
*not* a reason to reject the estimated model; the experiment measures how much
the problem and the rules change.

**Configurations** (`run_ablation.py`, seeds 0 to 19 each, the same search
settings as every earlier ablation):

- `noleak`: logged model, without `job.numberOfHops` and `job.transferTime`
  (today's default of `main.py`);
- `pairtransfer`: estimated model (`FitnessEvaluator.estimatedTransfer`), the
  same inputs plus `pair.transferEstimate`.

Every selected rule is scored on the 130 test worlds with its own model
(`C`, `R`, `E`) and with the other one (`C_other`, ...).

**Primary comparison.** C under the *estimated* model: the `pairtransfer`
rules (`C`) against the `noleak` rules (`C_other`). Both numbers are the same
quantity there. Two-sided Mann-Whitney U, alpha = 0.05 [mann1947test],
Vargha-Delaney A12 [vargha2000a12], bootstrap 95% interval of the difference of
means (10000 resamples, seed 0).

**Secondary.**

- R and E under the estimated model, same tests.
- The same three metrics under the logged model (`C_other` of `pairtransfer`
  against `C` of `noleak`).
- Each configuration with its own model. These are *different problems*, so
  this difference is reported as description only, not as a test of the
  estimate.
- Fixed rules (FCFS, shortest execution, shortest total under each model) on
  the test worlds under both models: how much the problem itself moves.
- How many of the 20 `pairtransfer` rules read `pair.transferEstimate`.

## Command

    python3 thesis/experiments/run_ablation.py --seeds 20 --configs noleak,pairtransfer \
        --reference noleak --split first20 --worlds-dir data/realistic/worlds \
        --out thesis/experiments/results_pairtransfer_realistic

Then the analysis of this plan:

    python3 thesis/experiments/results_pairtransfer_realistic/posthoc.py

## Results (2026-12-11, uncommitted working tree on top of commit 9d27d00)

Run time 328 s. `noleak` reproduces section 14 exactly (mean C 0.2435).
Full output: `posthoc_output.txt`. Medians [IQR]; p two-sided Mann-Whitney U;
A12 of pairtransfer over noleak; diff = difference of means with bootstrap
95% interval.

| Scored with | Metric | noleak | pairtransfer | p | A12 | diff |
|---|---|---|---|---|---|---|
| estimated (primary) | C | 0.2925 [0.2690, 0.2977] | 0.3085 [0.3003, 0.3121] | <0.001 | 0.86 | +0.0275 [+0.0145, +0.0420] |
| estimated | R | 13.96 [13.78, 14.05] | 14.86 [13.91, 15.40] | 0.021 | 0.71 | +0.74 [+0.29, +1.20] |
| estimated | E | 162.3 [161.1, 163.2] | 158.8 [157.5, 159.2] | <0.001 | 0.12 | -3.47 [-4.85, -2.02] |
| logged | C | 0.2544 [0.2374, 0.2586] | 0.2681 [0.2606, 0.2691] | <0.001 | 0.87 | +0.0216 [+0.0113, +0.0331] |
| logged | R | 14.35 [14.26, 14.60] | 15.36 [14.44, 15.89] | 0.008 | 0.75 | +0.78 [+0.29, +1.27] |
| logged | E | 165.5 [165.3, 165.8] | 163.2 [162.0, 164.7] | <0.001 | 0.17 | -1.79 [-2.67, -0.82] |

Fixed rules, C on the 130 test worlds (logged | estimated model): FCFS 0.1968 |
0.2227; -e 0.2697 | 0.3129; -(e+t) 0.2715 | 0.3124; -(e+tau) 0.2689 | 0.3142.
5 of the 20 pairtransfer rules read `pair.transferEstimate`.

## Post hoc, added after seeing the results above

Not in the plan. Configuration `pairtransfer_noinput` (estimated decoder, the
terminal set of noleak, so the same initial populations as noleak):

    python3 thesis/experiments/run_ablation.py --seeds 20 --configs pairtransfer_noinput \
        --reference pairtransfer_noinput --split first20 --worlds-dir data/realistic/worlds \
        --out thesis/experiments/results_pairtransfer_realistic/noinput

Run time 165 s. Under the estimated model: pairtransfer against noinput, C p =
0.72, A12 0.54 (the input adds nothing measurable); noinput against noleak, median C
0.3059 against 0.2925, p = 0.002, A12 0.78, and 0.2652 against 0.2544 when both
are scored with the logged model (p = 0.003). Runs below C = 0.24 under the
logged model: noleak 5, noinput 0, pairtransfer 0. `posthoc.py` section 5
prints these numbers.

## Corrections and controls after the referee's review (2026-12-11)

- The base commit was 9d27d00 (first written as 61549b7). The code was not
  committed; `working_tree.patch` records it after the controls below. This
  plan was not committed before the run either, so its order cannot be checked
  from the repository.
- Every run here uses the first-20 split. The two commands above originally had no `--split` (it was the default then); `--split first20` was added afterwards so they reproduce. `posthoc.py` sets `GA_SPLIT=first20`
  (the default became folds over runs afterwards, literature_notes.md
  section 16).
- The plan called the time conversion a "physical scale". It is not: the
  execution-time map is affine (offset 5), so tau / e is 0.026 at the median in
  seconds but 0.0042 in decoder units.

Controls (post hoc, `thesis/experiments/transfer_controls.py`): the estimated
decoder with tau = 0 (`transfer_zero`, d = e) and with the logged transfer
converted by the same k_w (`transfer_logged_scaled`). A first run was wrong (the
helper changed the shared worlds in place) and was discarded; both were rerun:

    python3 thesis/experiments/run_ablation.py --seeds 20 \
        --configs transfer_zero,transfer_logged_scaled --reference transfer_zero \
        --split first20 --worlds-dir data/realistic/worlds \
        --out thesis/experiments/results_pairtransfer_realistic/controls

Run time 473 s. Main figures (all in `posthoc_output.txt`, sections 6 and 7; section 8 adds the rest):
fixed rule -e reaches C 0.3171 with d = e, 0.3161 with the scaled logged
transfer and 0.3129 with the estimate; GP rules scored with the logged model:
`transfer_zero` median C 0.2619 against `noinput` 0.2652 (p = 0.13). These
figures alone do not show equivalence; see the second review below.

## Second review (2026-12-11, post hoc, `posthoc.py` section 8)

- The comparison that tests "estimated model ≈ d = e" directly, `pairtransfer`
  against `transfer_zero` scored with the logged model, was missing: median C
  0.2681 against 0.2619, p = 0.011, A12 0.74, difference of means +0.0038
  [+0.0010, +0.0065]. It does not hold after Holm's correction over the
  post-hoc family (16 distinct tests, adjusted p = 0.13). So: approximately d = e, with
  at most a small gain from the estimate; no equivalence margin was fixed.
- The logged-scaled control: the medians do not differ from d = e (p = 0.94),
  but the mean is lower by 0.0085 [-0.0191, +0.0002], driven by its 4 low runs;
  no equivalence was tested. Its 4 of 20
  runs below 0.24 against 0 of 20 give Fisher p = 0.11. There is no evidence
  that the logged value misleads the search.
- Provenance: `working_tree.patch` was regenerated and now also holds
  `world_split.py`; `world_split_at_save.py` is that file as saved, which was
  changed (15:23) after the runs (14:28, 14:32, 15:09). Only its `first20`
  branch was used: worlds 0-19 train, 20-149 test. `worlds_sha256.txt` hashes
  the 150 world files and the manifest (combined hash, the sha256 of the
  file's first column, `cut -d' ' -f1 worlds_sha256.txt | sha256sum`:
  aabcf5c68f7b464b39777c42f67edb5b7e724d9012ea0a2536cc1786df63c293); they were
  generated with `python3 -m data_processing.realistic_trace` (seed 2026, 5 runs;
  `data/realistic/report.json`, sha256
  e7a2415bf6b1726db11f3e9e9b8d1b4df2912c64f6c9e165de8fcc31c8559383). The
  discarded first run of the controls was not kept.

## Decision (2026-12-11)

The user kept the time conversion as implemented. The estimated model is
labelled "in practice d ≈ e on this data" and stays off by default; these
results are not evidence that a decision-time transfer estimate helps
(literature_notes.md section 15).
