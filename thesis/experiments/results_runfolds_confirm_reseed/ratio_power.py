"""Rough behaviour of item 5's ratio sd(T') / sd(S) and its interval (README.md, "Power").

    python3 thesis/experiments/results_runfolds_confirm_reseed/ratio_power.py | tee \
        thesis/experiments/results_runfolds_confirm_reseed/ratio_power_output.txt

Our own simulation, standard library only.  Model (README.md, item 5): per
block b, independent seed errors e1, e2, e3 ~ N(0, SIGMA) of NL1, NL2, NP1, and
a dataset-specific terminal-set effect d_b ~ N(0, SIGMA_D):

    S_b  = e2 - e1,     T'_b = e3 + d_b - e2,

so the true ratio is r = sqrt(1 + SIGMA_D^2 / (2 SIGMA^2)).  For each r, SIMS
simulated experiments of 20 blocks, each with the planned joint percentile
bootstrap (here RESAMPLES resamples, fewer than the planned 10000).  SIGMA is
the seed-error sd implied by the first two reruns' block values under the
README's model (0.0207 * sqrt(1 - 0.29) = 0.0174); the ratio's behaviour does
not depend on SIGMA, only on r and the number of blocks.
"""
import math
import random

N, SIMS, RESAMPLES, SEED = 20, 1000, 2000, 20261216
SIGMA = 0.0174
RATIOS = (1.0, 1.25, 1.5, 2.0)


def sd(x):
    m = sum(x) / len(x)
    return math.sqrt(sum((v - m) ** 2 for v in x) / (len(x) - 1))


def interval(t, s, rng):
    vals = []
    for _ in range(RESAMPLES):
        idx = [rng.randrange(N) for _ in range(N)]
        b = sd([s[i] for i in idx])
        vals.append(sd([t[i] for i in idx]) / b if b > 0 else math.inf)
    vals.sort()
    return vals[int(math.floor(0.025 * RESAMPLES))], vals[int(math.ceil(0.975 * RESAMPLES)) - 1]


rng = random.Random(SEED)
print(f"{N} blocks, {SIMS} simulated experiments per row, {RESAMPLES} bootstrap resamples, "
      f"Random({SEED}); Monte Carlo standard error at most 0.016")
print("true ratio | P(lower end > 1) | P(upper end < 1) | P(interval covers the true ratio)")
for r in RATIOS:
    sigma_d = SIGMA * math.sqrt(2 * (r * r - 1))
    above = below = cover = 0
    for _ in range(SIMS):
        e1, e2, e3 = ([rng.gauss(0, SIGMA) for _ in range(N)] for _ in range(3))
        d = [rng.gauss(0, sigma_d) if sigma_d > 0 else 0.0 for _ in range(N)]
        S = [b - a for a, b in zip(e1, e2)]
        T = [c + x - b for b, c, x in zip(e2, e3, d)]
        lo, hi = interval(T, S, rng)
        above += lo > 1
        below += hi < 1
        cover += lo <= r <= hi
    print(f"{r:10.2f} | {above / SIMS:16.3f} | {below / SIMS:16.3f} | {cover / SIMS:.3f}")
