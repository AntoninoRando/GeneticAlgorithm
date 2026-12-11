"""The noprofile confirmatory rerun (thesis/experiments/results_runfolds_confirm_noprofile/):
its driver's settings and guards, and its analysis on made-up results.  Needs
no data/; the tests that import run_ablation need the scheduler module and are
skipped without it.  Both scripts change module globals of run_confirm.py and
analysis.py, so every test restores them.
"""
import importlib.util
import io
import os
import random
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

EXP = Path(__file__).resolve().parents[1] / "thesis" / "experiments"
sys.path.insert(0, str(EXP / "results_runfolds_confirm_noprofile"))
sys.path.insert(0, str(EXP / "results_runfolds_confirm"))
sys.path.insert(0, str(EXP))

import analysis as an                  # noqa: E402
import analysis_noprofile as anp       # noqa: E402
import run_confirm as rc               # noqa: E402
import run_noprofile as rnp            # noqa: E402
import world_split as ws               # noqa: E402

SAVED = {m: dict(vars(m)) for m in (an, rc)}
HAVE_SCHEDULER = importlib.util.find_spec("scheduler") is not None


def restore():
    for m, d in SAVED.items():
        for k in ("HERE", "ARMS", "SPLITS", "EXCLUDED", "CONFIGS", "DROP", "IMPORTED", "run_one",
                  "provenance", "OUTPUT", "FOREIGN_ENV"):
            if k in d:
                setattr(m, k, d[k])


def fake(root, arms, excluded, effect=0.0, shift=0.0, profile_tree=False, gp=True, hashes=True):
    """Made-up rows of both arms in run_confirm's layout."""
    rng = random.Random(11)
    datasets = []
    for b in range(an.B):
        d = dict(dataset=b, dir=f"data/realistic_confirm/b{b:02d}", report_sha256=f"r{b}",
                 trace_sha256=f"t{b}", worlds_sha256=f"w{b}", start_utc=rc.start_of(b).isoformat())
        datasets.append(d)
        rows = []
        for f in range(an.RUNS):
            s = an.SEED_START + 5 * b + f
            for i, arm in enumerate(arms):
                sp = ws.split_indices([j // 30 for j in range(150)],
                                      "runfolds" if i == 0 else "onerun_rotated", s)
                tree = "(sat.latency + job.arrivalTime)" if profile_tree else "(job.arrivalTime - job.executionTime)"
                rows.append(dict(config=arm, seed=s, split=sp["split"], fold=sp["fold"],
                                 train_runs=sp["train_runs"], n_test=30,
                                 C=0.24 + shift + rng.gauss(0, 0.01) + (effect if i == 0 else 0.0),
                                 R=14.0, E=160.0, dataset=b, report_sha256=d["report_sha256"],
                                 trace_sha256=d["trace_sha256"], commit="abc",
                                 worker_worlds_dir=d["dir"] + "/worlds",
                                 worker_worlds_sha256=d["worlds_sha256"],
                                 worker_scheduler_sha256="mod", real_units=False, estimated=False,
                                 online=False, fixed_bounds=False, weights=[0.60, 0.25, 0.15],
                                 excluded=excluded, tree=tree))
                if gp:
                    rows[-1]["gp"] = list(anp.GP)
        os.makedirs(os.path.join(root, f"b{b:02d}"))
        rc._write_json(os.path.join(root, f"b{b:02d}", "ablation.json"), rows)
    rc._write_json(os.path.join(root, "datasets.json"), datasets)
    rc._write_json(os.path.join(root, "provenance.json"),
                   dict(commit="abc", scheduler_sha256="mod",
                        analysis_sha256_lf=anp.analysis_hashes() if hashes else {}))


class Driver(unittest.TestCase):
    def tearDown(self):
        restore()

    def test_configure_points_run_confirm_at_this_experiment(self):
        rnp.configure()
        self.assertEqual(rc.CONFIGS, ("noprofile", "noprofile_onerun_rotated"))
        self.assertEqual(rc.HERE, rnp.HERE)
        self.assertIn("thesis/experiments/results_runfolds_confirm_noprofile", rc.IMPORTED)
        self.assertIs(rc.run_one, rnp.run_one)
        self.assertIn("GA_SATELLITES", rc.FOREIGN_ENV)
        self.assertTrue(rc.OUTPUT.match("reproduce/b00/ablation.json"))
        self.assertFalse(rc.OUTPUT.match("datasets.json"))      # the committed copy
        # Only this folder's outputs are exempt from the commit check, not the first rerun's.
        porcelain = "\n".join(["?? thesis/experiments/results_runfolds_confirm_noprofile/b03/ablation.json",
                               "?? thesis/experiments/results_runfolds_confirm/b03/ablation.json",
                               " M thesis/experiments/results_runfolds_confirm_noprofile/README.md"])
        self.assertEqual(rc.uncommitted(porcelain).splitlines(),
                         ["?? thesis/experiments/results_runfolds_confirm/b03/ablation.json",
                          " M thesis/experiments/results_runfolds_confirm_noprofile/README.md"])

    @unittest.skipUnless(HAVE_SCHEDULER, "needs the scheduler module")
    def test_drop_is_run_ablations_noprofile(self):
        import run_ablation as ra
        self.assertEqual(tuple(ra.CONFIGS["noprofile"]["dropTerminals"]), rnp.DROP)
        self.assertEqual(set(rnp.DROP) - {"job.numberOfHops", "job.transferTime"}, set(anp.PROFILE))

    def test_one_refuses_seeds_and_configs_outside_the_plan(self):
        import argparse
        for seed_start, seeds, configs in [(100, 5, "noprofile"), (115, 6, "noprofile"),
                                           (115, 5, "noleak"), (115, 5, "noleak_onerun_rotated")]:
            with self.assertRaises(SystemExit):
                rnp.cmd_one(argparse.Namespace(b=3, out="unused", seed_start=seed_start,
                                               seeds=seeds, configs=configs))

    @unittest.skipUnless(HAVE_SCHEDULER, "needs the scheduler module")
    def test_one_refuses_other_gp_settings(self):
        import argparse
        import run_ablation as ra
        old = ra.GENS
        ra.GENS = 2
        try:
            with self.assertRaises(SystemExit):
                rnp.cmd_one(argparse.Namespace(b=3, out="unused", seed_start=115, seeds=5,
                                               configs="noprofile"))
        finally:
            ra.GENS = old

    def test_copies_of_the_first_reruns_records_are_identical(self):
        for name in ("datasets.json", "checks.json"):
            self.assertEqual(rc.sha256(os.path.join(rnp.HERE, name)),
                             rc.sha256(os.path.join(rnp.FIRST, name)))


class Analysis(unittest.TestCase):
    def tearDown(self):
        restore()

    def run_main(self, root, first):
        old = anp.HERE, anp.FIRST
        anp.HERE, anp.FIRST = root, first
        try:
            with redirect_stdout(io.StringIO()) as out:
                anp.main()
            return out.getvalue(), an._read_json(os.path.join(root, "analysis.json"))
        finally:
            anp.HERE, anp.FIRST = old

    def test_end_to_end_with_terminal_set_comparison(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as first:
            fake(root, anp.ARMS, 10, shift=-0.02)
            fake(first, anp.FIRST_ARMS, 3)
            text, res = self.run_main(root, first)
        self.assertIn("READING (pre-registered table)", text)
        self.assertEqual(res["blocks"], list(range(20)))
        self.assertIn("NOT RUN -> read the comparison below as CONFOUNDED", text)
        self.assertIsNone(res["reproduced"])
        self.assertEqual(res["still_open_readers"], {"noprofile": 100, "noprofile_onerun_rotated": 100})
        for arm in anp.ARMS:              # same noise, shifted by -0.02
            self.assertAlmostEqual(res["terminal_sets"][arm]["mean"], -0.02, places=9)

    def test_other_analysis_code_or_gp_settings_stop_it_first(self):
        for kw in (dict(hashes=False), dict(gp=False)):
            with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as first:
                fake(root, anp.ARMS, 10, **kw)
                fake(first, anp.FIRST_ARMS, 3)
                with self.assertRaises((SystemExit, KeyError)):
                    self.run_main(root, first)
                self.assertFalse(os.path.exists(os.path.join(root, "analysis.json")))

    def test_rows_of_the_first_rerun_are_refused(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as first:
            fake(root, anp.ARMS, 3)       # noleak's excluded count under noprofile names
            fake(first, anp.FIRST_ARMS, 3)
            with self.assertRaises(AssertionError):
                self.run_main(root, first)

    def test_a_rule_reading_a_left_out_input_stops_the_analysis(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as first:
            fake(root, anp.ARMS, 10, profile_tree=True)
            fake(first, anp.FIRST_ARMS, 3)
            with self.assertRaises(SystemExit):
                self.run_main(root, first)
            self.assertFalse(os.path.exists(os.path.join(root, "analysis.json")))   # before any result


if __name__ == "__main__":
    unittest.main()
