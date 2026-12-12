"""How much does the energy term of the fixed-bound fitness matter, on schedules
the decoder can actually produce? (2026-12-12, after the referee's review of
draft 3; on data/realistic, NOT on the confirmatory data; exploratory.)

The batch decoder keeps committing while any feasible (job, satellite) pair
exists, so every schedule it builds is maximal (provided every score is
finite: a pair scored NaN or -inf never beats the initial -inf): a job left out
fits nowhere.
Two trees therefore never differ "by one added job"; they differ in which jobs
they schedule and where.  This script compares the two fixed-bound fitnesses
of the plan on real decoder schedules:

    Fb: f = 0.60 C - 0.25 R~ - 0.15 E/Emax       Fc: f = 0.60 C - 0.25 R~

on random initial populations (the noprofile terminal set, POP 100, DEPTH 4,
as run_ablation initialises them), seeds 0..4, on 15 worlds (every 10th of
the 150).  Per (seed, world) it reports:

* the spread over the population of 0.60 C and of 0.15 E/Emax (population sd);
* Spearman's rank correlation between Fb and Fc (mid-ranks);
* how many of the top 20 by Fb are also in the top 20 by Fc;
* among pairs of rules with different C, the share that each fitness orders
  against C (the rule with the lower C scored higher).

Initial populations only: evolved populations are more alike, and the shares
there may differ.

    GA_WORLDS_DIR=data/realistic/worlds python3 \
        thesis/experiments/results_fixed_confirm/energy_term.py
"""
import os
import statistics as st
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "thesis", "experiments"))
os.chdir(REPO)
os.environ.setdefault("GA_WORLDS_DIR", "data/realistic/worlds")

import run_ablation as ra            # noqa: E402
import run_experiments as rx         # noqa: E402
from scheduler import FitnessEvaluator, SchedulerGP   # noqa: E402

WEIGHTS = {"Fb": (0.60, 0.25, 0.15), "Fc": (0.60, 0.25, 0.0)}
SEEDS, WORLDS, TOP = range(5), range(0, 150, 10), 20


def ranks(x):
    order = sorted(range(len(x)), key=lambda i: x[i])
    r, i = [0.0] * len(x), 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and x[order[j + 1]] == x[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a, b):
    ra_, rb = ranks(a), ranks(b)
    ma, mb = st.fmean(ra_), st.fmean(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra_, rb))
    den = (sum((x - ma) ** 2 for x in ra_) * sum((y - mb) ** 2 for y in rb)) ** 0.5
    return num / den if den else float("nan")


def against_c(fit, C):
    pairs = bad = 0
    for i in range(len(C)):
        for j in range(len(C)):
            if C[i] > C[j]:
                pairs += 1
                bad += fit[j] > fit[i]
    return bad / pairs if pairs else float("nan")


def main():
    snaps = rx.load_all_worlds()[0]
    drop = tuple(ra.CONFIGS["noprofile"]["dropTerminals"]) + ("pair.transferEstimate",)
    excluded = sorted(rx.TERM[n] for n in drop)
    fes = {}
    for k, w in WEIGHTS.items():
        fe = FitnessEvaluator(rx.REG)
        fe.fixedBounds = True
        fe.weightJobs, fe.weightTime, fe.weightEnergy = w
        fes[k] = fe
    plain = FitnessEvaluator(rx.REG)
    rows = []
    for seed in SEEDS:
        ga = SchedulerGP([], [], seed=seed)
        ga.initialize(populationSize=ra.POP, maxDepth=ra.DEPTH, hoistRate=ra.HOIST,
                      excludedTerminals=excluded)
        P = ga.getPopulation()
        for wi in WORLDS:
            w = snaps[wi]
            _, emax = FitnessEvaluator.world_bounds(w)
            m = [plain.evaluate_single(P[i], w) for i in range(len(P))]
            C = [x[0] for x in m]
            Etil = [x[2] / emax for x in m]
            fit = {}
            for k, fe in fes.items():
                fe.evaluate(P, w)
                fit[k] = [P[i].fitness for i in range(len(P))]
            top = {k: set(sorted(range(len(P)), key=lambda i: -v[i])[:TOP]) for k, v in fit.items()}
            rows.append(dict(sd_c=st.pstdev(0.60 * c for c in C),
                             sd_e=st.pstdev(0.15 * e for e in Etil),
                             e_med=st.median(Etil),
                             rho=spearman(fit["Fb"], fit["Fc"]),
                             overlap=len(top["Fb"] & top["Fc"]),
                             bad_b=against_c(fit["Fb"], C), bad_c=against_c(fit["Fc"], C)))
    q = lambda k: (min(r[k] for r in rows), st.median(r[k] for r in rows), max(r[k] for r in rows))
    print(f"{len(rows)} (seed, world) pairs: seeds {list(SEEDS)}, worlds {list(WORLDS)} of "
          f"{os.environ['GA_WORLDS_DIR']}; random initial noprofile populations of {ra.POP}")
    print("                                              min      median   max")
    for k, label in (("sd_c", "population sd of 0.60 C"),
                     ("sd_e", "population sd of 0.15 E/Emax"),
                     ("e_med", "median E/Emax in the population"),
                     ("rho", "Spearman rho, Fb against Fc"),
                     ("overlap", f"top-{TOP} overlap, Fb and Fc"),
                     ("bad_b", "Fb: share of pairs ordered against C"),
                     ("bad_c", "Fc: share of pairs ordered against C")):
        lo, med, hi = q(k)
        print(f"  {label:42s} {lo:8.4f} {med:8.4f} {hi:8.4f}")


if __name__ == "__main__":
    main()
