"""The reseeded confirmatory rerun (thesis/experiments/results_runfolds_confirm_reseed/):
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
sys.path.insert(0, str(EXP / "results_runfolds_confirm_reseed"))
sys.path.insert(0, str(EXP / "results_runfolds_confirm"))
sys.path.insert(0, str(EXP))

import analysis as an                  # noqa: E402
import analysis_reseed as ars          # noqa: E402
import run_confirm as rc               # noqa: E402
import run_reseed as rrs               # noqa: E402
import world_split as ws               # noqa: E402

SAVED = {m: dict(vars(m)) for m in (an, rc)}
HAVE_SCHEDULER = importlib.util.find_spec("scheduler") is not None
KEYS = ("HERE", "ARMS", "SPLITS", "EXCLUDED", "SEED_START", "CONFIGS", "DROP", "IMPORTED",
        "run_one", "provenance", "OUTPUT", "FOREIGN_ENV")


def restore():
    for m, d in SAVED.items():
        for k in KEYS:
            if k in d:
                setattr(m, k, d[k])


def fake(root, arms, excluded, seed_start, effect=0.0, noise_seed=11, bad_tree=False, gp=True,
         hashes=True, commit="abc", train_runs=None, plan=None):
    """Made-up rows of both arms in run_confirm's layout."""
    rng = random.Random(noise_seed)
    datasets = []
    for b in range(an.B):
        d = dict(dataset=b, dir=f"data/realistic_confirm/b{b:02d}", report_sha256=f"r{b}",
                 trace_sha256=f"t{b}", worlds_sha256=f"w{b}", start_utc=rc.start_of(b).isoformat())
        datasets.append(d)
        rows = []
        for f in range(an.RUNS):
            s = seed_start + 5 * b + f
            for i, arm in enumerate(arms):
                sp = ws.split_indices([j // 30 for j in range(150)],
                                      "runfolds" if i == 0 else "onerun_rotated", s)
                tree = "(job.transferTime + job.arrivalTime)" if bad_tree else "(job.arrivalTime - job.executionTime)"
                rows.append(dict(config=arm, seed=s, split=sp["split"], fold=sp["fold"],
                                 train_runs=train_runs or sp["train_runs"], n_test=30,
                                 C=0.24 + rng.gauss(0, 0.01) + (effect if i == 0 else 0.0),
                                 R=14.0, E=160.0, dataset=b, report_sha256=d["report_sha256"],
                                 trace_sha256=d["trace_sha256"], commit=commit,
                                 worker_worlds_dir=d["dir"] + "/worlds",
                                 worker_worlds_sha256=d["worlds_sha256"],
                                 worker_scheduler_sha256="mod", real_units=False, estimated=False,
                                 online=False, fixed_bounds=False, weights=[0.60, 0.25, 0.15],
                                 excluded=excluded, tree=tree))
                if gp:
                    rows[-1]["gp"] = list(ars.GP)
        os.makedirs(os.path.join(root, f"b{b:02d}"))
        rc._write_json(os.path.join(root, f"b{b:02d}", "ablation.json"), rows)
    rc._write_json(os.path.join(root, "datasets.json"), datasets)
    rc._write_json(os.path.join(root, "provenance.json"),
                   dict(commit=commit, scheduler_sha256="mod",
                        plan_files_sha256_lf=plan or dict(PLAN),
                        analysis_sha256_lf=ars.analysis_hashes() if hashes else {}))


PLAN = {p: "h" for p in ("thesis/experiments/run_ablation.py", "thesis/experiments/world_split.py",
                         "include/scheduler/registry.h")}


def write_repro(root, commit="abc", module="mod", ok=True):
    os.makedirs(os.path.join(root, "reproduce"), exist_ok=True)
    rc._write_json(os.path.join(root, "reproduce", "result.json"),
                   dict(commit=commit, scheduler_sha256=module, reproduced=ok, blocks={}))


class Driver(unittest.TestCase):
    def tearDown(self):
        restore()

    def test_new_seeds_keep_every_test_and_training_run(self):
        runs = [j // 30 for j in range(150)]
        for b in range(20):
            for f in range(5):
                s = 100 + 5 * b + f
                for split in ("runfolds", "onerun_rotated"):
                    old = ws.split_indices(runs, split, s)
                    new = ws.split_indices(runs, split, s + 1000)
                    self.assertEqual((old["fold"], old["train"], old["test"]),
                                     (new["fold"], new["train"], new["test"]))
                self.assertEqual(rrs.same_split_seed(s + 1000), s)

    def test_configure_points_run_confirm_at_this_experiment(self):
        rrs.configure()
        self.assertEqual(rc.CONFIGS, ("noleak", "noleak_onerun_rotated"))
        self.assertEqual(rc.gp_seeds(3), [1115, 1116, 1117, 1118, 1119])
        self.assertEqual(rc.HERE, rrs.HERE)
        self.assertIn("thesis/experiments/results_runfolds_confirm_reseed", rc.IMPORTED)
        self.assertIs(rc.run_one, rrs.run_one)
        self.assertIn("GA_SATELLITES", rc.FOREIGN_ENV)
        self.assertTrue(rc.OUTPUT.match("reproduce/b00/ablation.json"))
        self.assertFalse(rc.OUTPUT.match("datasets.json"))      # the committed copy
        porcelain = "\n".join(["?? thesis/experiments/results_runfolds_confirm_reseed/b03/ablation.json",
                               "?? thesis/experiments/results_runfolds_confirm/b03/ablation.json"])
        self.assertEqual(rc.uncommitted(porcelain).splitlines(),
                         ["?? thesis/experiments/results_runfolds_confirm/b03/ablation.json"])

    @unittest.skipUnless(HAVE_SCHEDULER, "needs the scheduler module")
    def test_drop_is_run_ablations_noleak(self):
        import run_ablation as ra
        self.assertEqual(tuple(ra.CONFIGS["noleak"]["dropTerminals"]), rrs.DROP)

    def test_one_refuses_seeds_configs_and_an_unconfigured_run_confirm(self):
        import argparse
        with self.assertRaises(SystemExit):                    # run_confirm still on seeds 100..
            rrs.cmd_one(argparse.Namespace(b=3, out="unused", seed_start=1115, seeds=5,
                                           configs="noleak"))
        rrs.configure()
        for seed_start, seeds, configs in [(115, 5, "noleak"), (1115, 6, "noleak"),
                                           (1115, 5, "noprofile")]:
            with self.assertRaises(SystemExit):
                rrs.cmd_one(argparse.Namespace(b=3, out="unused", seed_start=seed_start,
                                               seeds=seeds, configs=configs))

    @unittest.skipUnless(HAVE_SCHEDULER, "needs the scheduler module")
    def test_one_refuses_other_gp_settings(self):
        import argparse
        import run_ablation as ra
        rrs.configure()
        old = ra.GENS
        ra.GENS = 2
        try:
            with self.assertRaises(SystemExit):
                rrs.cmd_one(argparse.Namespace(b=3, out="unused", seed_start=1115, seeds=5,
                                               configs="noleak"))
        finally:
            ra.GENS = old

    def test_copies_of_the_first_reruns_records_are_identical(self):
        for name in ("datasets.json", "checks.json"):
            self.assertEqual(rc.sha256(os.path.join(rrs.HERE, name)),
                             rc.sha256(os.path.join(rrs.FIRST, name)))


class Analysis(unittest.TestCase):
    def setUp(self):
        self.saved_draws = ars.DRAWS
        ars.DRAWS = 200                    # the planned 10000 take about a minute

    def tearDown(self):
        ars.DRAWS = self.saved_draws
        restore()

    def run_main(self, root, first, noprofile):
        old = ars.HERE, ars.FIRST, ars.NOPROFILE
        ars.HERE, ars.FIRST, ars.NOPROFILE = root, first, noprofile
        try:
            with redirect_stdout(io.StringIO()) as out:
                ars.main()
            return out.getvalue(), an._read_json(os.path.join(root, "analysis.json"))
        finally:
            ars.HERE, ars.FIRST, ars.NOPROFILE = old

    def folders(self):
        self.tmp = [tempfile.TemporaryDirectory() for _ in range(3)]
        return [t.name for t in self.tmp]

    def cleanup(self):
        for t in self.tmp:
            t.cleanup()

    def test_end_to_end(self):
        root, first, noprofile = self.folders()
        try:
            fake(root, ars.ARMS, 3, 1100, noise_seed=12)
            fake(first, ars.ARMS, 3, 100)
            fake(noprofile, ars.NOPROFILE_ARMS, 10, 100, noise_seed=13)
            text, res = self.run_main(root, first, noprofile)
        finally:
            self.cleanup()
        self.assertIn("READING (pre-registered table)", text)
        self.assertIn("[NOT RUN: CONFOUNDED with the code change]", text)
        self.assertEqual(res["reproduction"], "NOT RUN")
        self.assertEqual(res["blocks"], list(range(20)))
        self.assertEqual(len(res["seed_noise"]["S_b"]), 20)
        self.assertEqual(len(res["equivalence_intervals"]), 3)
        self.assertTrue(0 <= res["recombinations"]["inside"] <= 1)
        self.assertNotIn("inside", text.split("7. SECONDARY")[1])     # no reading of the pooled one
        # Same noise model in all three: the ratio is near 1, and its interval covers 1.
        lo, hi = res["terminal_independent"]["ratio_bootstrap"]
        self.assertLess(lo, 1)
        self.assertGreater(hi, 1)

    def test_identical_runs_give_zero_seed_noise(self):
        root, first, noprofile = self.folders()
        try:
            fake(root, ars.ARMS, 3, 1100)
            fake(first, ars.ARMS, 3, 100)                  # same noise stream: same C
            fake(noprofile, ars.NOPROFILE_ARMS, 10, 100, noise_seed=13)
            _, res = self.run_main(root, first, noprofile)
        finally:
            self.cleanup()
        self.assertEqual(res["seed_noise"]["sd"], 0)
        self.assertEqual(set(res["per_run_seed_sd"].values()), {0})

    def test_rows_of_the_first_rerun_are_refused(self):
        root, first, noprofile = self.folders()
        try:
            fake(root, ars.ARMS, 3, 100)                   # seeds 100.. in this folder
            fake(first, ars.ARMS, 3, 100)
            fake(noprofile, ars.NOPROFILE_ARMS, 10, 100)
            with self.assertRaises(AssertionError):
                self.run_main(root, first, noprofile)
            self.assertFalse(os.path.exists(os.path.join(root, "analysis.json")))
        finally:
            self.cleanup()

    def test_checks_stop_it_before_any_result(self):
        for kw in (dict(hashes=False), dict(gp=False), dict(bad_tree=True)):
            root, first, noprofile = self.folders()
            try:
                fake(root, ars.ARMS, 3, 1100, **kw)
                fake(first, ars.ARMS, 3, 100)
                fake(noprofile, ars.NOPROFILE_ARMS, 10, 100)
                with self.assertRaises((SystemExit, KeyError, AssertionError)):
                    self.run_main(root, first, noprofile)
                self.assertFalse(os.path.exists(os.path.join(root, "analysis.json")), kw)
            finally:
                self.cleanup()

    def test_reproduction_counts_only_at_this_commit_and_module(self):
        for kw, want in ((dict(), "REPRODUCED"), (dict(ok=False), "NOT REPRODUCED"),
                         (dict(commit="other"), "NOT RUN"), (dict(module="other"), "NOT RUN")):
            root, first, noprofile = self.folders()
            try:
                fake(root, ars.ARMS, 3, 1100, noise_seed=12)
                fake(first, ars.ARMS, 3, 100)
                fake(noprofile, ars.NOPROFILE_ARMS, 10, 100, noise_seed=13)
                write_repro(root, **kw)
                text, res = self.run_main(root, first, noprofile)
            finally:
                self.cleanup()
            self.assertEqual(res["reproduction"], want)
            self.assertEqual("CONFOUNDED" in text, want != "REPRODUCED")

    def test_plan_files_may_differ_only_as_listed(self):
        allowed = ars.ALLOWED_PLAN_DIFF
        for plan, stops in ((dict(PLAN, **{k: allowed[k] for k in ("thesis/experiments/run_ablation.py",
                                                                  "include/scheduler/registry.h")}), False),
                            (dict(PLAN, **{"thesis/experiments/run_ablation.py": "other content"}), True),
                            (dict(PLAN, **{"thesis/experiments/world_split.py": "x"}), True)):
            root, first, noprofile = self.folders()
            try:
                fake(root, ars.ARMS, 3, 1100, noise_seed=12, plan=plan)
                fake(first, ars.ARMS, 3, 100)
                fake(noprofile, ars.NOPROFILE_ARMS, 10, 100)
                if stops:
                    with self.assertRaises(SystemExit):
                        self.run_main(root, first, noprofile)
                    self.assertFalse(os.path.exists(os.path.join(root, "analysis.json")))
                else:
                    self.run_main(root, first, noprofile)
            finally:
                self.cleanup()

    def test_allowed_files_are_plan_files_that_really_differ(self):
        first = an._read_json(os.path.join(rrs.FIRST, "provenance.json"))["plan_files_sha256_lf"]
        for k, v in ars.ALLOWED_PLAN_DIFF.items():
            self.assertIn(k, first)
            self.assertNotEqual(first[k], v)
            self.assertEqual(len(v), 64)

    def test_coupling_is_found_when_present(self):
        rng = random.Random(3)
        blocks = list(range(20))
        base = {(b, f): rng.gauss(0, 0.01) for b in blocks for f in range(5)}
        coupled = {k: v + rng.gauss(0, 0.002) for k, v in base.items()}
        other = {k: rng.gauss(0, 0.01) for k in base}
        c = ars.coupling(base, other, coupled, blocks, n_boot=500)
        self.assertGreater(c["bootstrap"][0], 0)
        c = ars.coupling(base, coupled, other, blocks, n_boot=500)
        self.assertLess(c["bootstrap"][1], 0)

    def test_other_training_runs_than_the_first_reruns_stop_it(self):
        # analysis.load's split-rule asserts already refuse such a row; the direct
        # comparison in pre_checks is a second, redundant guard.
        root, first, noprofile = self.folders()
        try:
            fake(root, ars.ARMS, 3, 1100)
            # The first rerun's folds-over-runs rows claim other training runs.
            fake(first, ars.ARMS, 3, 100)
            path = os.path.join(first, "b00", "ablation.json")
            rows = an._read_json(path)
            rows[0]["train_runs"] = [9]
            an._write_json(path, rows)
            fake(noprofile, ars.NOPROFILE_ARMS, 10, 100)
            with self.assertRaises((SystemExit, AssertionError)):
                self.run_main(root, first, noprofile)
            self.assertFalse(os.path.exists(os.path.join(root, "analysis.json")))
        finally:
            self.cleanup()


if __name__ == "__main__":
    unittest.main()
