"""Rough power of the planned analysis for the noprofile rerun (our own simulation).

    python3 thesis/experiments/results_runfolds_confirm_noprofile/power.py | tee \
        thesis/experiments/results_runfolds_confirm_noprofile/power_output.txt

Assumption (ours): the 20 block values D_b are independent normal draws with
standard deviation 0.0207, the spread observed for the noleak arms in
../results_runfolds_confirm (analysis.json), and 1.25 and 1.5 times that, since
the noprofile arms may spread more (the exploratory noprofile arm on
data/realistic had a wider spread of C than noleak, literature_notes.md
section 20).  Monte Carlo standard error of each probability: at most
sqrt(0.25 / 2000) = 0.011, about 0.005 near 0.05.  For each true mean difference, it estimates how often the exact
two-sided signed-rank test rejects at 5% and how often the exact 90% Walsh
interval lies inside +-0.01 (the planned equivalence check).
"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "results_runfolds_confirm"))
import analysis as an                                                # noqa: E402

SD0, N, REPS, SEED = 0.0207, 20, 2000, 20261212
rng = random.Random(SEED)
print(f"n = {N} blocks, {REPS} simulated experiments per row, seed {SEED}; "
      f"Monte Carlo SE <= 0.011")
print("block sd          true mean D   P(test rejects)   P(90% interval inside +-0.01)")
for label, sd in (("0.0207 (observed)", SD0), ("0.0259 (x1.25)", SD0 * 1.25),
                  ("0.0311 (x1.5)", SD0 * 1.5)):
    for delta in (0.0, 0.005, 0.01, 0.015, 0.02):
        rej = inside = 0
        for _ in range(REPS):
            x = [round(rng.gauss(delta, sd), 12) for _ in range(N)]
            rej += an.wilcoxon_exact(x)[0] < 0.05
            lo, hi, _ = an.walsh_interval(x, 0.90)
            inside += -0.01 < lo and hi < 0.01
        print(f"  {label:17s} {delta:+.3f}        {rej / REPS:.3f}             {inside / REPS:.3f}")
