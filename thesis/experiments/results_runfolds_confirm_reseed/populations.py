"""How alike the INITIAL populations of the three runs are (README.md, "Why").  Not a result.

    python3 thesis/experiments/results_runfolds_confirm_reseed/populations.py | tee \
        thesis/experiments/results_runfolds_confirm_reseed/populations_output.txt

For every seed s of the first rerun (100..199) it builds the initial population
as run_ablation.train_one does (POP 100, DEPTH 4, HOIST 0.05, the excluded
terminals of each set) for noleak(s), noprofile(s) and noleak(s + 1000), and
counts, position by position, the trees with the same shape (terminals
replaced by one symbol) and the identical trees.  The pair noleak(s) /
noleak(s + 1000) is the baseline of two unrelated seeds.  Needs the scheduler
module, no data.  Nothing is trained.
"""
import os
import re
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "thesis", "experiments"))
sys.path.insert(0, ROOT)
import run_ablation as ra                                            # noqa: E402
import run_experiments as rx                                         # noqa: E402
from scheduler import SchedulerGP                                    # noqa: E402

TRANSFER_ESTIMATE = ("pair.transferEstimate",)      # dropped by train_one when not estimated
NOLEAK = tuple(ra.CONFIGS["noleak"]["dropTerminals"]) + TRANSFER_ESTIMATE
NOPROFILE = tuple(ra.CONFIGS["noprofile"]["dropTerminals"]) + TRANSFER_ESTIMATE
LEAF = re.compile(r"(?:job|sat|pair)\.[A-Za-z]+")


def population(seed, drop):
    ga = SchedulerGP([], [], seed=seed)
    ga.initialize(populationSize=ra.POP, maxDepth=ra.DEPTH, hoistRate=ra.HOIST,
                  excludedTerminals=sorted({rx.TERM[n] for n in drop}))
    return [rx.tostr(p.tree) for p in ga.getPopulation()]


def compare(a, b):
    shape = sum(LEAF.sub("X", x) == LEAF.sub("X", y) for x, y in zip(a, b))
    return shape, sum(x == y for x, y in zip(a, b))


pairs = {"noleak(s) vs noprofile(s)": [], "noleak(s) vs noleak(s+1000)": [],
         "noprofile(s) vs noleak(s+1000)": []}
for s in range(100, 200):
    nl1, np1, nl2 = population(s, NOLEAK), population(s, NOPROFILE), population(s + 1000, NOLEAK)
    pairs["noleak(s) vs noprofile(s)"].append(compare(nl1, np1))
    pairs["noleak(s) vs noleak(s+1000)"].append(compare(nl1, nl2))
    pairs["noprofile(s) vs noleak(s+1000)"].append(compare(np1, nl2))
print(f"POP {ra.POP}, DEPTH {ra.DEPTH}, HOIST {ra.HOIST}; excluded {len(NOLEAK)} (noleak) and "
      f"{len(NOPROFILE)} (noprofile); seeds s = 100..199")
for name, v in pairs.items():
    shapes, same = [x for x, _ in v], [y for _, y in v]
    print(f"{name:32s} same shape: mean {st.fmean(shapes):5.1f}, min {min(shapes):3d}, max {max(shapes):3d} "
          f"of {ra.POP}; identical trees: mean {st.fmean(same):5.1f}, max {max(same):3d}")
