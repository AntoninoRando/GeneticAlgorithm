"""POST HOC, added after the run (not in the plan of README.md): how much room is
there above the hand-written rule "most energy left" among the random trees?

    python3 thesis/experiments/results_online_fitness_realistic/headroom.py

For each seed, the same 1500 random trees as random_search.py are scored on the
seed's test run, and the best of them ON THE TEST RUN is kept.  That is an
oracle: it selects on the test worlds, so it is not a rule anyone could have
obtained, only an optimistic bound on what a selection among these trees could
reach.  It is compared with "most energy left" on the same test run.

Self-check: the tree random_search.py selected (by training C, then R) is
recomputed and must equal the one stored in baselines.json.

GENERATED data, real units, online decoder: never mix with other results.
"""
import json
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))


def main():
    import run_experiments as rx
    os.environ[rx.WORLDS_DIR_ENV] = "data/realistic/worlds"
    os.environ[rx.REAL_UNITS_ENV] = "1"
    os.environ[rx.SATELLITES_ENV] = "named"     # this script is about the default set
    import run_ablation as ra
    from scheduler import FitnessEvaluator, SchedulerGP

    snaps = rx.load_all_worlds()[0]
    base = {b["seed"]: b for b in json.load(open(os.path.join(HERE, "baselines.json")))}
    fe = FitnessEvaluator(rx.REG)
    fe.estimatedTransfer, fe.onlineDecoder = True, True
    excluded = sorted(rx.TERM[n] for n in ra.CONFIGS["online"]["dropTerminals"])
    gains, above, shared = [], [], {}
    print("seed fold  oracle best C  most energy left   gain  trees above it (of 1500)  distinct test C")
    for seed in sorted(base):
        split = rx.split_for(seed, None)
        train = [snaps[i] for i in split["train"]]
        test = [snaps[i] for i in split["test"]]
        shared.setdefault(split["fold"], set()).add(tuple(split["train"]))
        best_train, chosen, test_c = None, None, []
        for k in range((ra.POP * ra.GENS) // (ra.POP * len(train))):
            ga = SchedulerGP([], [], seed=1_000_000 + 1000 * seed + k)
            ga.initialize(populationSize=ra.POP, maxDepth=ra.DEPTH, hoistRate=ra.HOIST,
                          excludedTerminals=excluded)
            pop = ga.getPopulation()
            for i in range(len(pop)):
                m = rx.mean_metrics(fe, pop[i], train)
                c = rx.mean_metrics(fe, pop[i], test)[0]
                test_c.append(c)
                key = (-m[0], m[1])
                if best_train is None or key < best_train:
                    best_train, chosen = key, (rx.tostr(pop[i].tree), c)
        assert chosen[0] == base[seed]["random"]["tree"], f"seed {seed}: not the trees of random_search.py"
        assert abs(chosen[1] - base[seed]["random"]["C"]) < 1e-12, f"seed {seed}: test C differs"
        rule = base[seed]["rules"]["Most energy left"]
        gains.append(max(test_c) - rule)
        above.append(sum(c > rule + 1e-12 for c in test_c))
        print(f"{seed:4d} {split['fold']:4d} {max(test_c):14.4f} {rule:17.4f} {gains[-1]:+7.4f} "
              f"{above[-1]:12d} {len({round(c, 9) for c in test_c}):22d}", flush=True)
    print(f"\nself-check passed: the selected trees are those of baselines.json ({len(base)} seeds)")
    print("the seeds of one test run share their training worlds: "
          + ", ".join(f"run {f}: {'yes' if len(v) == 1 else 'NO, ' + str(len(v)) + ' sets'}"
                      for f, v in sorted(shared.items())))
    print(f"gain of the oracle over 'most energy left': mean {st.fmean(gains):+.4f}, "
          f"min {min(gains):+.4f}, max {max(gains):+.4f}; "
          f"seeds with a gain of at least 0.005: {sum(g >= 0.005 for g in gains)} of {len(gains)}")
    print(f"random trees above 'most energy left' on the test run: median {st.median(above):.0f} "
          f"of 1500 (min {min(above)}, max {max(above)})")


if __name__ == "__main__":
    main()
