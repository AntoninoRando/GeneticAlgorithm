"""The fixed-bound confirmatory run (thesis/experiments/results_fixed_confirm/):
its arms in run_ablation, its driver's settings and guards, and its analysis on
made-up results.  Needs no data/; the tests that import run_ablation need the
scheduler module and are skipped without it.  The driver changes module
globals of run_confirm.py, so every test restores them.
"""
import argparse
import importlib.util
import io
import os
import random
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path

EXP = Path(__file__).resolve().parents[1] / "thesis" / "experiments"
sys.path.insert(0, str(EXP / "results_fixed_confirm"))
sys.path.insert(0, str(EXP / "results_runfolds_confirm_noprofile"))
sys.path.insert(0, str(EXP / "results_runfolds_confirm"))
sys.path.insert(0, str(EXP))

import analysis as an                  # noqa: E402
import analysis_fixed as af            # noqa: E402
import run_confirm as rc               # noqa: E402
import run_fixed as rf                 # noqa: E402

SAVED = dict(vars(rc))
HAVE_SCHEDULER = importlib.util.find_spec("scheduler") is not None


def restore():
    for k in ("HERE", "CONFIGS", "DROP", "IMPORTED", "PLAN_FILES", "run_one", "provenance",
              "OUTPUT", "FOREIGN_ENV"):
        setattr(rc, k, SAVED[k])
    af.HERE = af.SRC


def fake(root, effect=0.0, weights_fb=None, tree=None, module="mod", score_hash=True,
         noise=0.0, code_hash=True, head="abc", own_set=True, drop_block=None,
         no_common=False, cf_tree=None):
    """Made-up rows of the three arms, and made-up scores, in the run's layout."""
    rng = random.Random(7)
    datasets, scores = [], dict(module_sha256=module, run_commit="abc", head="abc",
                                score_rules_sha256_lf=None, datasets={})
    hashes = af.code_hashes()
    rel = [k for k in hashes if k.endswith("score_rules.py")][0]
    scores["score_rules_sha256_lf"] = hashes[rel] if score_hash else "other"
    for b in range(an.B):
        d = dict(dataset=b, dir=f"data/realistic_confirm/b{b:02d}", report_sha256=f"r{b}",
                 trace_sha256=f"t{b}", worlds_sha256=f"w{b}")
        datasets.append(d)
        rows = []
        sc = dict(sef={}, rmax={}, seeds={})
        for f in range(an.RUNS):
            s = an.SEED_START + 5 * b + f
            sc["sef"][str(f)] = [[0.26, 17.0, 160.0]] * 30
            sc["rmax"][str(f)] = [40.0] * 30
            seed = dict(arms={}, common={})
            base = 0.24 + rng.gauss(0, 0.01)
            for arm in af.ARMS:
                C = base + (effect + rng.gauss(0, noise) if arm != af.P else 0.0)
                w = af.WEIGHTS[arm] if arm != af.FB or weights_fb is None else weights_fb
                t = tree or "(-job.executionTime)"
                pick = dict(C=C, R=14.0, E=160.0, C_train=C, index=3, tree=t, tree_json={})
                top = list(range(20))
                cf = dict(selected=dict(pick, top_k=top),
                          whole=dict(pick, index=5, tree=cf_tree or t),
                          fixed_Fb=dict(pick, weights=af.PICKS["Fb"], top_k=top),
                          fixed_Fc=dict(pick, weights=af.PICKS["Fc"], top_k=top))
                if not own_set and arm == af.FB:     # same pick, another candidate set
                    cf["fixed_Fb"]["top_k"] = list(range(1, 21))
                rows.append(dict(config=arm, seed=s, split="runfolds", fold=f,
                                 train_runs=[x for x in range(an.RUNS) if x != f], n_test=30,
                                 C=C, R=14.0, E=160.0, dataset=b, report_sha256=d["report_sha256"],
                                 trace_sha256=d["trace_sha256"], commit="abc",
                                 worker_worlds_dir=d["dir"] + "/worlds",
                                 worker_worlds_sha256=d["worlds_sha256"],
                                 worker_scheduler_sha256="mod", real_units=False, estimated=False,
                                 online=False, fixed_bounds=af.FIXED[arm], weights=w,
                                 excluded=af.EXCLUDED, gp=list(af.GP), tree=t, counterfactual=cf))
                seed["arms"][arm] = dict(per_world=[[C, 14.0, 160.0]] * 30, like_sef=False)
            for label in af.CONTRASTS:
                n = 0 if no_common and f == 0 else 20
                seed["common"][label] = [dict(n_both=n, r_f=13.0, r_p=14.0)] * 30
            sc["seeds"][str(s)] = seed
        scores["datasets"][str(b)] = sc
        os.makedirs(os.path.join(root, f"b{b:02d}"))
        if b == drop_block:                          # one run failed for good
            rows = [r for r in rows if not (r["config"] == af.FC and r["fold"] == 0)]
            del scores["datasets"][str(b)]
        rc._write_json(os.path.join(root, f"b{b:02d}", "ablation.json"), rows)
    rc._write_json(os.path.join(root, "datasets.json"), datasets)
    scores["head"] = head
    rc._write_json(os.path.join(root, "scores.json"), scores)
    if not code_hash:
        hashes = dict(hashes, **{k: "other" for k in hashes if k.endswith("analysis_fixed.py")})
    rc._write_json(os.path.join(root, "provenance.json"),
                   dict(commit="abc", scheduler_sha256="mod", analysis_sha256_lf=hashes))


class Arms(unittest.TestCase):
    @unittest.skipUnless(HAVE_SCHEDULER, "needs the scheduler module")
    def test_fixed_arms_are_noprofile_plus_the_fitness(self):
        import run_ablation as ra
        base = ra.CONFIGS["noprofile"]
        self.assertEqual(ra.CONFIGS["noprofile_fixed"], dict(base, fixedBounds=True))
        self.assertEqual(ra.CONFIGS["noprofile_fixed_noenergy"],
                         dict(base, fixedBounds=True, weights=(0.60, 0.25, 0.0)))
        rf.register(types.SimpleNamespace(CONFIGS=dict(ra.CONFIGS)))      # no SystemExit

    def test_register_adds_the_picks_and_refuses_other_arms(self):
        ra = types.SimpleNamespace(CONFIGS={k: dict(v) for k, v in rf.PLANNED.items()})
        rf.register(ra)
        for name in rf.CONFIGS:
            self.assertEqual(ra.CONFIGS[name]["counterfactualPicks"], rf.PICKS)
        for name, change in [("noprofile_fixed", dict(fixedBounds=False)),
                             ("noprofile_fixed_noenergy", dict(weights=(0.6, 0.25, 0.15))),
                             ("noprofile", dict(fixedBounds=True))]:
            bad = types.SimpleNamespace(CONFIGS={k: dict(v) for k, v in rf.PLANNED.items()})
            bad.CONFIGS[name].update(change)
            with self.assertRaises(SystemExit):
                rf.register(bad)


class Driver(unittest.TestCase):
    def tearDown(self):
        restore()

    def test_configure_points_run_confirm_at_this_experiment(self):
        rf.configure()
        self.assertEqual(rc.CONFIGS, rf.CONFIGS)
        self.assertEqual(rc.HERE, rf.HERE)
        self.assertIn("thesis/experiments/results_fixed_confirm", rc.IMPORTED)
        self.assertIn("formula_io.py", rc.IMPORTED)
        self.assertIn("formula_io.py", rc.PLAN_FILES)
        self.assertIn("thesis/experiments/results_runfolds_confirm_noprofile", rc.IMPORTED)
        self.assertIs(rc.run_one, rf.run_one)
        self.assertIn("GA_SATELLITES", rc.FOREIGN_ENV)
        for out in ("b00/ablation.json", "scores.json", "analysis_output.txt", "provenance.json"):
            self.assertTrue(rc.OUTPUT.match(out), out)
        for planned in ("datasets.json", "README.md", "run_fixed.py", "analysis_fixed.py"):
            self.assertFalse(rc.OUTPUT.match(planned), planned)

    def test_one_refuses_seeds_and_configs_outside_the_plan(self):
        for seed_start, seeds, configs in [(100, 5, "noprofile"), (115, 6, "noprofile"),
                                           (115, 5, "fixed"), (115, 5, "noprofile_onerun_rotated")]:
            with self.assertRaises(SystemExit):
                rf.cmd_one(argparse.Namespace(b=3, out="unused", seed_start=seed_start,
                                              seeds=seeds, configs=configs))

    def test_copies_of_the_first_reruns_records_are_identical(self):
        for name in ("datasets.json", "checks.json"):
            self.assertEqual(rc.sha256(os.path.join(rf.HERE, name)),
                             rc.sha256(os.path.join(rf.FIRST, name)))

    def test_analysis_and_scoring_code_is_hashed(self):
        names = {os.path.basename(p) for p in rf.ANALYSIS_FILES}
        self.assertEqual(names, {"analysis.py", "analysis_fixed.py", "score_rules.py"})


class Statistics(unittest.TestCase):
    def test_reading_table(self):
        self.assertIn("fixed-bound fitness completes more", af.reading(0.01, 0.02, 0.011, 0.03))
        self.assertIn("population-relative", af.reading(0.01, -0.02, -0.03, -0.011))
        self.assertIn("no direction", af.reading(0.01, 0.0, -0.02, 0.02))
        self.assertIn("smaller than", af.reading(0.01, 0.005, 0.001, 0.009))
        self.assertIn("no difference larger", af.reading(0.3, 0.001, -0.005, 0.005))
        self.assertIn("inconclusive", af.reading(0.3, 0.001, -0.02, 0.02))
        # "not inside" (the plan), not "outside": an interval touching the margin is not inside.
        self.assertIn("fixed-bound fitness completes more", af.reading(0.01, 0.02, 0.005, 0.01))


class Analysis(unittest.TestCase):
    def tearDown(self):
        restore()

    def run_main(self, root):
        af.HERE = root
        with redirect_stdout(io.StringIO()) as out:
            af.main()
        return out.getvalue(), an._read_json(os.path.join(root, "analysis.json"))

    def test_finds_a_planted_effect_on_both_contrasts(self):
        with tempfile.TemporaryDirectory() as root:
            fake(root, effect=0.03)
            text, out = self.run_main(root)
        self.assertIn("fixed-bound fitness completes more", out["primary"]["Fb"]["reading"])
        self.assertLess(out["primary"]["Fb"]["p"], 0.05)
        self.assertIsNone(out["primary"]["Fc"]["reading"])      # descriptive only: no test
        self.assertNotIn("p", out["primary"]["Fc"])
        self.assertEqual(text.count("Wilcoxon"), 1)
        for label in ("Fb", "Fc"):
            self.assertAlmostEqual(out["primary"][label]["hl"], 0.03, places=9)
            self.assertAlmostEqual(out["secondary"][label]["R_common"]["mean"], -1.0)
        self.assertAlmostEqual(out["fb_minus_fc"]["mean"], 0.0)
        self.assertIn("NOT a planned test", text)
        self.assertIn("PRIMARY", text)
        self.assertEqual(out["rules"]["readers"][af.P]["job.executionTime"], 100)

    def test_no_effect_reads_as_no_difference(self):
        with tempfile.TemporaryDirectory() as root:
            fake(root, effect=0.0)
            _, out = self.run_main(root)
        self.assertIn("no difference larger", out["primary"]["Fb"]["reading"])

    def test_refuses_rows_with_other_weights(self):
        with tempfile.TemporaryDirectory() as root:
            fake(root, weights_fb=[0.60, 0.25, 0.0])
            with self.assertRaises(SystemExit):
                self.run_main(root)

    def test_refuses_a_rule_reading_an_excluded_input(self):
        with tempfile.TemporaryDirectory() as root:
            fake(root, tree="(sat.latency + job.arrivalTime)")
            with self.assertRaises(SystemExit):
                self.run_main(root)

    def test_refuses_scores_from_another_module_or_script(self):
        for kwargs in (dict(module="other"), dict(score_hash=False)):
            with tempfile.TemporaryDirectory() as root:
                fake(root, **kwargs)
                with self.assertRaises(SystemExit):
                    self.run_main(root)

    def test_noisy_blocks(self):
        # Differences that vary between blocks: a clear effect and pure noise.
        with tempfile.TemporaryDirectory() as root:
            fake(root, effect=0.02, noise=0.01)
            _, out = self.run_main(root)
        self.assertLess(out["primary"]["Fb"]["p"], 0.05)
        self.assertNotEqual(len(set(out["primary"]["Fb"]["D_b"].values())), 1)
        with tempfile.TemporaryDirectory() as root:
            fake(root, effect=0.0, noise=0.03)
            _, out = self.run_main(root)
        self.assertGreaterEqual(out["primary"]["Fb"]["p"], 0.05)
        self.assertNotIn("completes more", out["primary"]["Fb"]["reading"])

    def test_refuses_a_changed_analysis_file(self):
        with tempfile.TemporaryDirectory() as root:
            fake(root, code_hash=False)
            with self.assertRaises(SystemExit):
                self.run_main(root)

    def test_an_incomplete_block_is_left_out_not_replaced(self):
        with tempfile.TemporaryDirectory() as root:
            fake(root, effect=0.03, drop_block=4)
            text, out = self.run_main(root)
        self.assertEqual(out["primary"]["Fb"]["n"], an.B - 1)
        self.assertNotIn("4", out["primary"]["Fb"]["D_b"])
        self.assertIn("MISSING [4]", text)

    def test_refuses_scores_from_another_commit(self):
        with tempfile.TemporaryDirectory() as root:
            fake(root, head="other")
            with self.assertRaises(SystemExit):
                self.run_main(root)

    def test_refuses_a_fixed_arm_whose_own_filter_is_another_set(self):
        with tempfile.TemporaryDirectory() as root:
            fake(root, own_set=False)
            with self.assertRaises(SystemExit):
                self.run_main(root)

    def test_refuses_a_counterfactual_rule_reading_an_excluded_input(self):
        with tempfile.TemporaryDirectory() as root:
            fake(root, cf_tree="(job.ram)")
            with self.assertRaises(SystemExit):
                self.run_main(root)

    def test_seeds_without_common_tasks_are_dropped_not_zero(self):
        with tempfile.TemporaryDirectory() as root:
            fake(root, no_common=True)
            _, out = self.run_main(root)
        for label in ("Fb", "Fc"):
            self.assertAlmostEqual(out["secondary"][label]["R_common"]["mean"], -1.0)
            self.assertEqual(out["secondary"][label]["R_common_dropped_seeds"], an.B)

    @unittest.skipUnless(HAVE_SCHEDULER, "score_rules imports the scheduler module")
    def test_score_rules_refuses_another_commit(self):
        import score_rules as sr
        with tempfile.TemporaryDirectory() as root:
            rc._write_json(os.path.join(root, "provenance.json"),
                           dict(commit="not-head", scheduler_sha256="mod"))
            old = (sr.HERE, sr.rc.require_committed)
            sr.HERE, sr.rc.require_committed = root, lambda: "head"
            try:
                with self.assertRaises(SystemExit) as e:
                    sr.main()
            finally:
                sr.HERE, sr.rc.require_committed = old
        self.assertIn("run's commit", str(e.exception))

    def test_refuses_without_scores(self):
        with tempfile.TemporaryDirectory() as root:
            fake(root)
            os.remove(os.path.join(root, "scores.json"))
            with self.assertRaises(SystemExit):
                self.run_main(root)


if __name__ == "__main__":
    unittest.main()
