"""Rough behaviour of items 4 and 5 (README.md, "Power"): the terminal-set effect TS_b
against the interaction I_b in the 2 x 2 design.

    python3 thesis/experiments/results_runfolds_confirm_noprofile_reseed/effect_power.py | tee \
        thesis/experiments/results_runfolds_confirm_noprofile_reseed/effect_power_output.txt

Our own simulation: numpy for the draws and the bootstrap, analysis.py's exact
interval for item 4.  Model
(README.md, "Model"): per block b and seed set k = 1, 2, the seed errors of the
two terminal sets (e_NLk, e_NPk) are normal with sd SIGMA and correlation RHO
(the coupling of runs with the same seed numbers); the terminal set adds
DELTA + u_b to noprofile's block value, u_b ~ N(0, TAU).  The dataset's own value
cancels in TS_b and I_b, so it is left out:

    TS_b = DELTA + u_b + (e_NP1 + e_NP2 - e_NL1 - e_NL2) / 2
    I_b  =               (e_NL1 + e_NP2 - e_NL2 - e_NP1) / 2

Both noise terms have variance SIGMA^2 (1 - RHO).  SIGMA = 0.0168 is the per-run
seed-error sd of the noleak block values implied by the reseeded rerun
(sd of S_b 0.0237 / sqrt 2).  RHO = 0 and 0.25 (the upper end of the reseeded
rerun's coupling interval was +0.23).

Item 4: P(the exact 95% interval of TS's Hodges-Lehmann estimate excludes 0), and
the same for I (the model check's false-alarm rate), at TAU = 0.
Item 5: for a true ratio r = sqrt(1 + TAU^2 / (SIGMA^2 (1 - RHO))), the planned
joint percentile bootstrap of sd(TS) / sd(I) (here RESAMPLES resamples, fewer
than the planned 10000).
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "results_runfolds_confirm"))
import analysis as an                                                # noqa: E402

N, SIGMA, SEED = 20, 0.0168, 20261219
LOC_SIMS, RATIO_SIMS, RESAMPLES = 2000, 1000, 2000
RHOS = (0.0, 0.25)
DELTAS = (0.0, 0.005, 0.010, 0.015)
RATIOS = (1.0, 1.25, 1.5, 2.0)


def cells(rng, rho, delta, tau):
    """TS_b and I_b of one simulated experiment (numpy arrays of N blocks)."""
    z = rng.standard_normal((4, N))
    nl1, nl2 = SIGMA * z[0], SIGMA * z[1]
    np1 = SIGMA * (rho * z[0] + math.sqrt(1 - rho * rho) * z[2])
    np2 = SIGMA * (rho * z[1] + math.sqrt(1 - rho * rho) * z[3])
    u = rng.normal(0, tau, N) if tau > 0 else np.zeros(N)
    return delta + u + (np1 + np2 - nl1 - nl2) / 2, (nl1 + np2 - nl2 - np1) / 2


def excludes_zero(x):
    lo, hi, _ = an.walsh_interval(x.tolist(), 0.95)
    return lo > 0 or hi < 0


def ratio_interval(t, s, rng):
    """The planned joint percentile bootstrap of sd(t) / sd(s), vectorised."""
    idx = rng.integers(0, N, size=(RESAMPLES, N))
    a, b = t[idx].std(axis=1, ddof=1), s[idx].std(axis=1, ddof=1)
    vals = np.sort(np.where(b > 0, a / np.where(b > 0, b, 1.0), np.inf))
    return vals[int(math.floor(0.025 * RESAMPLES))], vals[int(math.ceil(0.975 * RESAMPLES)) - 1]


rng = np.random.default_rng(SEED)
print(f"{N} blocks, SIGMA {SIGMA}, numpy default_rng({SEED})")
print(f"\nItem 4, {LOC_SIMS} simulated experiments per row (Monte Carlo SE at most 0.011), TAU = 0")
print("  RHO  | true DELTA | P(TS interval excludes 0) | P(I interval excludes 0)")
for rho in RHOS:
    for delta in DELTAS:
        hit = alarm = 0
        for _ in range(LOC_SIMS):
            ts, inter = cells(rng, rho, delta, 0.0)
            hit += excludes_zero(ts)
            alarm += excludes_zero(inter)
        print(f"  {rho:.2f} | {delta:+.3f}     | {hit / LOC_SIMS:25.3f} | {alarm / LOC_SIMS:.3f}")
print(f"\nItem 5, {RATIO_SIMS} simulated experiments per row, {RESAMPLES} bootstrap resamples "
      f"(Monte Carlo SE at most 0.016), DELTA = 0")
print("  RHO  | true ratio | P(lower end > 1) | P(upper end < 1) | P(interval covers the true ratio)")
for rho in RHOS:
    for r in RATIOS:
        tau = SIGMA * math.sqrt((1 - rho) * (r * r - 1))
        above = below = cover = 0
        for _ in range(RATIO_SIMS):
            ts, inter = cells(rng, rho, 0.0, tau)
            lo, hi = ratio_interval(ts, inter, rng)
            above += lo > 1
            below += hi < 1
            cover += lo <= r <= hi
        print(f"  {rho:.2f} | {r:10.2f} | {above / RATIO_SIMS:16.3f} | {below / RATIO_SIMS:16.3f} | "
              f"{cover / RATIO_SIMS:.3f}")
