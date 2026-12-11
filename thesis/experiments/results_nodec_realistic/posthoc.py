"""Planned analysis of the noprofile_nodec experiment (README.md, plan of
2026-12-11, written before the run).

Reads ablation.json in this folder and prints:
  * per configuration: median and IQR of C, R, E over the 20 seeds;
  * primary: exact two-sided Wilcoxon signed-rank test [wilcoxon1945individual]
    over the 20 per-seed differences C(noprofile_nodec) - C(noprofile), paired
    by seed (same training worlds, test run and random start; NOT the same
    initial population);
  * median difference, median of the Walsh averages (our implementation;
    nothing attributed to hodges1963estimates) and a percentile bootstrap 95%
    interval of the mean difference (10000 resamples, seed 0);
  * secondary R and E, uncorrected and Holm-adjusted [holm1979simple];
  * the test run as the unit: the 5 run means, a Student t 95% interval over
    them, and a bootstrap over the 5 runs (rough guide);
  * reproducibility of noprofile against ../results_noprofile_realistic;
  * which inputs the winners read, single-leaf winners, job.arrivalTime alone.
The helpers come from ../results_noprofile_realistic/posthoc.py.
Standard library only.  Run from the repository root:
    python3 thesis/experiments/results_nodec_realistic/posthoc.py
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
_spec.loader.exec_module(_h)          # defines helpers only; its main() is guarded

REF, ARM = "noprofile", "noprofile_nodec"
METRICS = ("C", "R", "E")
INPUTS = ("job.arrivalTime", "job.disk", "job.imageSize", "job.executionTime",
          "sat.completedTasks", "sat.cpuBusyUntil", "sat.networkBusyUntil",
          "sat.energyReserved", "sat.remainingEnergy")
REMOVED = ("job.executionTime", "sat.remainingEnergy")


def main():
    runs = json.load(open(os.path.join(HERE, "ablation.json"), encoding="utf-8"))
    by = {c: {r["seed"]: r for r in runs if r["config"] == c} for c in (REF, ARM)}
    seeds = sorted(set(by[REF]) & set(by[ARM]))
    print(f"seeds paired: {len(seeds)} ({seeds[0]}..{seeds[-1]}); split "
          f"{sorted({r['split'] for r in runs})}; test worlds per seed "
          f"{sorted({r['n_test'] for r in runs})}")
    for c in (REF, ARM):
        line = [f"{c:16s}"]
        for m in METRICS:
            q1, med, q3 = _h.quartiles([by[c][s][m] for s in seeds])
            line.append(f"{m} median {med:.4f} [IQR {q1:.4f}, {q3:.4f}]")
        print("  ".join(line))

    print(f"\nPaired by seed: {ARM} - {REF}")
    ps = []
    for m in METRICS:
        d = [by[ARM][s][m] - by[REF][s][m] for s in seeds]
        p = _h.wilcoxon_exact_p(d)
        ps.append(p)
        lo, hi = _h.bootstrap_mean_ci(d)
        neg = sum(1 for x in d if x < 0)
        pos = sum(1 for x in d if x > 0)
        print(f"  {m}: median diff {st.median(d):+.4f}, Walsh median {_h.walsh_median(d):+.4f}, "
              f"mean {st.mean(d):+.4f} [bootstrap 95% {lo:+.4f}, {hi:+.4f}], "
              f"{neg} lower / {pos} higher / {len(d) - neg - pos} equal, "
              f"signed-rank p = {p:.4f}")
    print("  Holm over C, R, E [holm1979simple]: "
          + ", ".join(f"{m} {a:.4f}" for m, a in zip(METRICS, _h.holm(ps))))

    print("\nThe test run as the unit (planned; no test with 5 units):")
    folds = sorted({by[REF][s]["fold"] for s in seeds})
    means = []
    for f in folds:
        ss = [s for s in seeds if by[REF][s]["fold"] == f]
        d = [by[ARM][s]["C"] - by[REF][s]["C"] for s in ss]
        means.append(st.mean(d))
        print(f"  test run {f}: seeds {ss}, mean C difference {means[-1]:+.4f}")
    m, sd, k = st.mean(means), st.stdev(means), len(means)
    half = 2.7764 * sd / k ** 0.5                 # Student t, 4 degrees of freedom
    print(f"  mean of the {k} run means {m:+.4f}; t interval 95% [{m - half:+.4f}, {m + half:+.4f}]")
    rng = random.Random(0)
    boot = sorted(st.mean(rng.choices(means, k=k)) for _ in range(10000))
    print(f"  bootstrap over the {k} runs (10000 resamples, seed 0): "
          f"[{boot[250]:+.4f}, {boot[9749]:+.4f}]  (rough guide)")

    old = {r["seed"]: r for r in json.load(open(os.path.join(
        HERE, "..", "results_noprofile_realistic", "ablation.json"), encoding="utf-8"))
        if r["config"] == REF}
    common = [s for s in seeds if s in old]
    same = sum(1 for s in common if old[s]["C"] == by[REF][s]["C"]
               and old[s]["tree"] == by[REF][s]["tree"])
    print(f"\nReproducibility: {REF} C and tree identical to results_noprofile_realistic "
          f"for {same} of {len(common)} seeds")

    print("\nInputs read by the winners (substring count on the tree text):")
    for c in (REF, ARM):
        used = {n: sum(1 for s in seeds if n in by[c][s]["tree"]) for n in INPUTS}
        print(f"  {c}: " + ", ".join(f"{n} {k}" for n, k in used.items() if k))
        leaves = sum(1 for s in seeds if by[c][s]["size"] == 1)
        alone = sum(1 for s in seeds if by[c][s]["tree"].strip() == "job.arrivalTime")
        print(f"    single-leaf winners {leaves}; job.arrivalTime alone {alone}")
    bad = [s for s in seeds if any(n in by[ARM][s]["tree"] for n in REMOVED)]
    print(f"{ARM} winners reading a removed input (must be 0): {len(bad)}")


if __name__ == "__main__":
    main()
