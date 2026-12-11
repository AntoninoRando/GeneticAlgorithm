"""Power of the planned test (README.md), by simulation, written before the run.

    python3 thesis/experiments/results_online_fitness_realistic/power.py

20 paired differences, two-sided exact Wilcoxon signed-rank test.  The spread of
the per-seed differences is unknown before the first run, so three standard
deviations are assumed.  Differences are drawn from a normal distribution with
mean = the smallest effect of interest (0.005 of C); 2000 replicates each.
Rejection is counted at 0.05 (a single test) and at 0.05/3 (the first step of
Holm's procedure over the three planned tests, the level the smallest p must
pass).  Standard library only.
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from posthoc import wilcoxon_exact_p      # noqa: E402

N, EFFECT, REPS = 20, 0.005, 2000


def main():
    rng = random.Random(0)
    print(f"n = {N} paired differences, effect {EFFECT}, {REPS} replicates, exact Wilcoxon signed-rank")
    print(f"{'sd of differences':>18s} {'power at 0.05':>14s} {'power at 0.05/3':>16s}")
    for sd in (0.0025, 0.005, 0.01, 0.02):
        ps = [wilcoxon_exact_p([rng.gauss(EFFECT, sd) for _ in range(N)]) for _ in range(REPS)]
        print(f"{sd:18.4f} {sum(p < 0.05 for p in ps) / REPS:14.2f} {sum(p < 0.05 / 3 for p in ps) / REPS:16.2f}")
    ps = [wilcoxon_exact_p([rng.gauss(0.0, 0.01) for _ in range(N)]) for _ in range(REPS)]
    print(f"check, no effect (sd 0.01): rejections at 0.05 = {sum(p < 0.05 for p in ps) / REPS:.3f}")


if __name__ == "__main__":
    main()
