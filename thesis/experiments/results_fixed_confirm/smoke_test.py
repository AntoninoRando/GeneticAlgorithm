"""Smoke test of the training and scoring paths (run_fixed.py _one, score_rules.py),
NOT a result.

    python3 thesis/experiments/results_fixed_confirm/smoke_test.py | tee \
        thesis/experiments/results_fixed_confirm/smoke_output.txt

Runs dataset b = 0's five seeds (100..104) and the three arms on the real
dataset data/realistic_confirm/b00, with 2 generations and a population of 40
(larger than TOP_K = 20, so that every top-20 filter leaves rules out),
into a temporary folder that is deleted.  It checks every row against what
analysis_fixed.py will require (worlds, terminal set, fitness and weights,
test and training runs, the counterfactual picks, no left-out input in any
rule), then rebuilds every selected rule with score_rules.score_dataset, which
stops if a rebuilt rule does not reproduce its row.  No C value is printed:
at this size they mean nothing.
"""
import argparse
import contextlib
import io
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_fixed as rf                                               # noqa: E402
import analysis_fixed as af                                          # noqa: E402

rc = rf.rc
os.chdir(rc.ROOT)
sys.path.insert(0, rc.EXPERIMENTS)
import run_ablation as ra                                            # noqa: E402

rf.configure()
ra.GENS, ra.POP = 2, 40                                              # smoke only; POP > TOP_K
rf.GP = (ra.POP, ra.DEPTH, ra.GENS, ra.HOIST, ra.SWITCH)             # so the guard lets it run
b = 0
e = rc._read_json(os.path.join(HERE, "datasets.json"))[b]
with tempfile.TemporaryDirectory() as out:
    with contextlib.redirect_stdout(io.StringIO()):
        rf.cmd_one(argparse.Namespace(b=b, out=out, seed_start=rc.gp_seeds(b)[0], seeds=5,
                                      configs=",".join(rf.CONFIGS)))
    rows = rc._read_json(os.path.join(out, "ablation.json"))
bad = 0
for r in sorted(rows, key=lambda r: (r["seed"], r["config"])):
    f = r["seed"] % 5
    c = r["config"]
    cf = r.get("counterfactual", {})
    own = {af.FB: "fixed_Fb", af.FC: "fixed_Fc"}.get(c)
    ok = (r["fold"] == f and r["train_runs"] == [x for x in range(5) if x != f]
          and r["split"] == "runfolds" and r["n_test"] == 30
          and r["worker_worlds_dir"] == e["dir"] + "/worlds"
          and r["worker_worlds_sha256"] == e["worlds_sha256"]
          and r["real_units"] is False and r["estimated"] is False and r["online"] is False
          and r["fixed_bounds"] is af.FIXED[c] and r["weights"] == af.WEIGHTS[c]
          and r["excluded"] == af.EXCLUDED and not af.reads(r["tree"], af.LEFT_OUT)
          and r["gp"] == [40, 4, 2, 0.05, 10, 20, 100]
          and set(cf) == {"selected", "whole", "fixed_Fb", "fixed_Fc"}
          and cf["selected"]["C"] == r["C"] and cf["selected"]["tree"] == r["tree"]
          and all(cf["fixed_" + k]["weights"] == w for k, w in af.PICKS.items())
          and all(len(cf[k]["top_k"]) == 20 for k in ("selected", "fixed_Fb", "fixed_Fc"))
          and (own is None or (cf[own]["top_k"] == cf["selected"]["top_k"]
                               and cf[own]["index"] == cf["selected"]["index"]))
          and all("tree_json" in v for v in cf.values()))
    bad += not ok
    print(f"{c:25s} seed {r['seed']} test run {r['fold']} train runs {r['train_runs']} "
          f"excluded {r['excluded']} fixed {r['fixed_bounds']} weights {r['weights']} "
          f"picks {sorted(cf)} module {r['worker_scheduler_sha256'][:12]} {'OK' if ok else 'WRONG'}")
differs = {k: sum(r["counterfactual"][k]["index"] != r["counterfactual"]["selected"]["index"]
                  for r in rows) for k in ("whole", "fixed_Fb", "fixed_Fc")}
# For Arm P the fixed-bound filters are other filters: how many of its runs get another
# top-20 set shows that the own-set check above can fail.
other_set = {k: sum(r["counterfactual"][k]["top_k"] != r["counterfactual"]["selected"]["top_k"]
                    for r in rows if r["config"] == af.P) for k in ("fixed_Fb", "fixed_Fc")}
print(f"{len(rows)} rows, {bad} wrong; runs whose pick differs from the selected rule "
      f"(index, not C): {differs}; Arm P runs whose fixed-bound top-20 set differs from "
      f"its own: {other_set} of 5")
if bad or len(rows) != 15:
    sys.exit(1)

import score_rules as sr                                             # noqa: E402
import scheduler                                                     # noqa: E402
scored, n = sr.score_dataset(b, e, {(r["config"], r["seed"]): r for r in rows},
                             scheduler.FitnessEvaluator(sr.rx.REG))
shapes = (len(scored["sef"]) == 5 and all(len(v) == 30 for v in scored["sef"].values())
          and all(len(v) == 30 for v in scored["rmax"].values())
          and all(len(s["common"][k]) == 30 for s in scored["seeds"].values() for k in ("Fb", "Fc")))
print(f"score_rules: {n} rebuilt rules reproduce their rows; shapes {'OK' if shapes else 'WRONG'}")
sys.exit(0 if n == 15 and shapes else 1)
