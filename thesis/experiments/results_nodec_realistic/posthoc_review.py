"""POST HOC checks added after the referee review of 2026-12-11 (NOT in the
plan; posthoc.py, hashed before the run, is unchanged).

Prints:
  * the observed sd of the per-seed differences in C (the plan's power used
    0.0171 from the previous experiment);
  * the power of the planned exact signed-rank test for mean losses of 0.01
    and 0.02 with that sd (normal differences, seeds treated as independent,
    2000 simulations, seed 1);
  * an exact signed-rank test over the 5 run means (the independent units;
    cannot go below p = 0.0625);
  * the share of constant-zero terminals in each arm's terminal set.
Run from the repository root:
    python3 thesis/experiments/results_nodec_realistic/posthoc_review.py
"""
import importlib.util
import json
import os
import random
import statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "noprofile_posthoc", os.path.join(HERE, "..", "results_noprofile_realistic", "posthoc.py"))
_h = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_h)

REF, ARM = "noprofile", "noprofile_nodec"


def main():
    runs = json.load(open(os.path.join(HERE, "ablation.json"), encoding="utf-8"))
    by = {c: {r["seed"]: r for r in runs if r["config"] == c} for c in (REF, ARM)}
    seeds = sorted(set(by[REF]) & set(by[ARM]))
    d = [by[ARM][s]["C"] - by[REF][s]["C"] for s in seeds]
    sd = st.stdev(d)
    print(f"observed sd of the {len(d)} differences in C: {sd:.4f} (plan assumed 0.0171)")
    for delta in (0.01, 0.02):
        rng = random.Random(1)
        reps = 2000
        hits = sum(_h.wilcoxon_exact_p([rng.gauss(-delta, sd) for _ in seeds]) < 0.05
                   for _ in range(reps))
        print(f"power of the planned test for a mean loss of {delta}: {hits / reps:.2f}")
    folds = sorted({by[REF][s]["fold"] for s in seeds})
    means = [st.mean(by[ARM][s]["C"] - by[REF][s]["C"] for s in seeds
                     if by[REF][s]["fold"] == f) for f in folds]
    print("run means: " + ", ".join(f"{m:+.4f}" for m in means)
          + f"; exact signed-rank over the {len(means)} runs p = {_h.wilcoxon_exact_p(means):.4f}")
    zero = 3   # sat.cpuBusyUntil, sat.networkBusyUntil, sat.energyReserved (default decoder)
    for name, n in ((REF, 9), (ARM, 7)):
        print(f"{name}: {zero} of {n} terminals always 0 ({zero / n:.0%} of uniform draws)")


if __name__ == "__main__":
    main()
