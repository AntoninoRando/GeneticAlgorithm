"""Baselines of README.md on the test run of every seed: random search with the
budget of one GP run, the hand-written rules, and the upper bound.

    python3 thesis/experiments/results_online_fitness_realistic/random_search.py

Random search: for seed s, 1500 random trees (15 populations of 100 from
SchedulerGP's own initialisation, depth and terminal set of the configuration
"online" of run_ablation.py), each scored on the seed's 20 training worlds:
1500 x 20 = 30000 world evaluations, as the 100 trees x 300 generations of a GP
run (which then scores 20 more trees on the training worlds to select one).
The tree with the highest mean training C, then the lowest R, is tested: the
criterion run_ablation.py uses for its final selection.  Deterministic.

Writes baselines.json next to this file.  GENERATED data, real units, online
decoder: never mix with other results.
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--worlds-dir", default="data/realistic/worlds")
    ap.add_argument("--seeds", type=int, default=20)
    a = ap.parse_args()

    import run_experiments as rx
    os.environ[rx.WORLDS_DIR_ENV] = a.worlds_dir
    os.environ[rx.REAL_UNITS_ENV] = "1"
    os.environ[rx.SATELLITES_ENV] = "named"     # this script is about the default set
    import run_ablation as ra
    from scheduler import FitnessEvaluator, SchedulerGP

    snaps = rx.load_all_worlds()[0]
    config = ra.CONFIGS["online"]
    fe = FitnessEvaluator(rx.REG)
    fe.estimatedTransfer, fe.onlineDecoder = True, True
    excluded = sorted(rx.TERM[n] for n in config["dropTerminals"])
    budget = ra.POP * ra.GENS                        # world evaluations of one GP run
    out, t0 = [], time.time()
    for seed in range(a.seeds):
        split = rx.split_for(seed, None)
        train = [snaps[i] for i in split["train"]]
        test = [snaps[i] for i in split["test"]]
        populations = budget // (ra.POP * len(train))
        best, keep = None, None
        for k in range(populations):
            ga = SchedulerGP([], [], seed=1_000_000 + 1000 * seed + k)
            ga.initialize(populationSize=ra.POP, maxDepth=ra.DEPTH, hoistRate=ra.HOIST,
                          excludedTerminals=excluded)
            pop = ga.getPopulation()
            for i in range(len(pop)):
                m = rx.mean_metrics(fe, pop[i], train)
                key = (-m[0], m[1])
                if best is None or key < best:
                    best, keep = key, (ga, pop, i)
        ga, pop, i = keep
        C, R, E = rx.mean_metrics(fe, pop[i], test)
        rules = {}
        holder = SchedulerGP([], [], seed=0)
        holder.initialize(populationSize=2, maxDepth=3, hoistRate=0.0)
        P = holder.getPopulation()
        for name, tree in rx.ONLINE_BASELINES.items():
            P[0].tree = tree
            rules[name] = rx.mean_metrics(fe, P[0], test)[0]
        row = dict(seed=seed, fold=split["fold"], split=split["split"], n_train=len(train),
                   n_test=len(test), trees=populations * ra.POP,
                   random=dict(C=C, R=R, E=E, C_train=-best[0], tree=rx.tostr(pop[i].tree),
                               size=pop[i].tree.size()),
                   rules=rules, bound=rx.online_ceiling(test)[0])
        out.append(row)
        print(f"seed {seed:2d} fold {split['fold']}: random search C={C:.4f} (train {-best[0]:.4f}), "
              f"best rule {max(rules.values()):.4f}, bound {row['bound']:.4f}  "
              f"({time.time() - t0:.0f}s)", flush=True)
    json.dump(out, open(os.path.join(HERE, "baselines.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
