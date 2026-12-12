"""Rough power of the planned analysis of the fixed-bound run (our own simulation).

    python3 thesis/experiments/results_fixed_confirm/power.py | tee \
        thesis/experiments/results_fixed_confirm/power_output.txt

No paired data exist for THIS comparison (noprofile inputs, runfolds split, the
20 confirmatory datasets).  Three scenarios for the sd of the 20 block values D_b,
each an assumption of ours:

* 0.0058: the sd over 10 seeds of C(fixed) - C(baseline) in
  ../results_ablation_realistic (full, leaking terminal set; split first20; ONE
  test set of 130 worlds; data/realistic).  It is a seed-level sd, not a block
  sd: a block averages 5 seeds (which would shrink it) but adds the spread
  between datasets and test runs (which would grow it), and neither is known;
* 0.0103: half of the next one, as a middle value;
* 0.0207: the block sd of the first confirmatory rerun on these datasets, for a
  different comparison (training on four runs against one).

The D_b are drawn as independent normals.  For each true mean difference, the
script estimates how often the exact two-sided signed-rank test rejects at 5%
and how often the exact 90% Walsh interval lies inside +-0.01 (the planned
equivalence check), with the shared code of ../results_runfolds_confirm/analysis.py.
Monte Carlo standard error of each probability: at most sqrt(0.25 / 2000) = 0.011.
"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "results_runfolds_confirm"))
import analysis as an                                                # noqa: E402

N, REPS, SEED = 20, 2000, 20261213
rng = random.Random(SEED)
print(f"n = {N} blocks, {REPS} simulated experiments per row, seed {SEED}; "
      f"Monte Carlo SE <= 0.011")
print("block sd                     true mean D   P(test rejects)   P(90% interval inside +-0.01)")
for label, sd in (("0.0058 (earlier ablation)", 0.0058), ("0.0103 (middle)", 0.0103),
                  ("0.0207 (earlier rerun)", 0.0207)):
    for delta in (0.0, 0.005, 0.01, 0.015, 0.02):
        rej = inside = 0
        for _ in range(REPS):
            x = [round(rng.gauss(delta, sd), 12) for _ in range(N)]
            rej += an.wilcoxon_exact(x)[0] < 0.05
            lo, hi, _ = an.walsh_interval(x, 0.90)
            inside += -0.01 < lo and hi < 0.01
        print(f"  {label:26s} {delta:+.3f}        {rej / REPS:.3f}             {inside / REPS:.3f}")
