"""The noprofile rerun with new GP seeds (thesis/experiments/results_runfolds_confirm_noprofile_reseed/):
its driver's settings and guards, and its analysis on made-up results, including
the 2 x 2 estimators (terminal set x seed set) on data with a known effect.
Needs no data/; the tests that import run_ablation need the scheduler module and
are skipped without it.  Both scripts change module globals of run_confirm.py and
analysis.py, so every test restores them.
"""
import argparse
import functools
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
sys.path.insert(0, str(EXP / "results_runfolds_confirm_noprofile_reseed"))
sys.path.insert(0, str(EXP / "results_runfolds_confirm"))
sys.path.insert(0, str(EXP))

import analysis as an                  # noqa: E402
import analysis_np_reseed as anr       # noqa: E402
import analysis_reseed as ars          # noqa: E402
import run_confirm as rc               # noqa: E402
import run_np_reseed as rnr            # noqa: E402
import world_split as ws               # noqa: E402

SAVED = {m: dict(vars(m)) for m in (an, rc)}
HAVE_SCHEDULER = importlib.util.find_spec("scheduler") is not None
KEYS = ("HERE", "ARMS", "SPLITS", "EXCLUDED", "SEED_START", "CONFIGS", "DROP", "IMPORTED",
        "run_one", "provenance", "OUTPUT", "FOREIGN_ENV")
NL, NP = anr.NOLEAK_ARMS, anr.ARMS
PLAN = {p: "h" for p in ("thesis/experiments/run_ablation.py", "thesis/experiments/world_split.py",
                         "include/scheduler/registry.h")}


def restore():
    for m, d in SAVED.items():
        for k in KEYS:
            if k in d:
                setattr(m, k, d[k])


def fake(root, arms, excluded, seed_start, effect=0.0, noise_seed=11, bad_tree=False, gp=True,
         hashes=True, commit="abc", plan=None, block_effect=None, noise=0.01):
    """Made-up rows of both arms in run_confirm's layout.  Arm A's C gets
    effect + block_effect[b] added, so D_b's expectation is that sum."""
    rng = random.Random(noise_seed)
    datasets = []
    for b in range(an.B):
        d = dict(dataset=b, dir=f"data/realistic_confirm/b{b:02d}", report_sha256=f"r{b}",
                 trace_sha256=f"t{b}", worlds_sha256=f"w{b}", start_utc=rc.start_of(b).isoformat())
        datasets.append(d)
        rows = []
        shift = effect + (block_effect[b] if block_effect else 0.0)
        for f in range(an.RUNS):
            s = seed_start + 5 * b + f
            for i, arm in enumerate(arms):
                sp = ws.split_indices([j // 30 for j in range(150)],
                                      "runfolds" if i == 0 else "onerun_rotated", s)
                tree = ("(sat.cpuCapacity + job.arrivalTime)" if bad_tree
                        else "(job.arrivalTime - job.executionTime)")
                rows.append(dict(config=arm, seed=s, split=sp["split"], fold=sp["fold"],
                                 train_runs=sp["train_runs"], n_test=30,
                                 C=0.24 + rng.gauss(0, noise) + (shift if i == 0 else 0.0),
                                 R=14.0, E=160.0, dataset=b, report_sha256=d["report_sha256"],
                                 trace_sha256=d["trace_sha256"], commit=commit,
                                 worker_worlds_dir=d["dir"] + "/worlds",
                                 worker_worlds_sha256=d["worlds_sha256"],
                                 worker_scheduler_sha256="mod", real_units=False, estimated=False,
                                 online=False, fixed_bounds=False, weights=[0.60, 0.25, 0.15],
                                 excluded=excluded, tree=tree))
                if gp:
                    rows[-1]["gp"] = list(anr.GP)
        os.makedirs(os.path.join(root, f"b{b:02d}"))
        rc._write_json(os.path.join(root, f"b{b:02d}", "ablation.json"), rows)
    rc._write_json(os.path.join(root, "datasets.json"), datasets)
    rc._write_json(os.path.join(root, "provenance.json"),
                   dict(commit=commit, scheduler_sha256="mod",
                        plan_files_sha256_lf=plan or dict(PLAN),
                        analysis_sha256_lf=anr.analysis_hashes() if hashes else {}))


def write_repro(root, commit="abc", module="mod", ok=True):
    os.makedirs(os.path.join(root, "reproduce"), exist_ok=True)
    rc._write_json(os.path.join(root, "reproduce", "result.json"),
                   dict(commit=commit, scheduler_sha256=module, reproduced=ok, runs={}))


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
                self.assertEqual(rnr.same_split_seed(s + 1000), s)

    def test_configure_points_run_confirm_at_this_experiment(self):
        rnr.configure()
        self.assertEqual(rc.CONFIGS, NP)
        self.assertEqual(rc.DROP, rnr.DROP)
        self.assertEqual(rc.gp_seeds(3), [1115, 1116, 1117, 1118, 1119])
        self.assertEqual(rc.HERE, rnr.HERE)
        self.assertIn("thesis/experiments/results_runfolds_confirm_noprofile_reseed", rc.IMPORTED)
        self.assertIs(rc.run_one, rnr.run_one)
        self.assertIn("GA_SATELLITES", rc.FOREIGN_ENV)
        self.assertTrue(rc.OUTPUT.match("reproduce/np1/b00/ablation.json"))
        self.assertTrue(rc.OUTPUT.match("reproduce/result.json"))
        self.assertFalse(rc.OUTPUT.match("datasets.json"))      # the committed copy

    def test_reproduction_reruns_np1_and_nl2_with_their_own_drivers(self):
        runs = {label: (driver, configs, start, folder)
                for label, driver, configs, start, folder in rnr.REPRO_RUNS}
        self.assertEqual(set(runs), {"np1", "nl2"})
        self.assertEqual(runs["np1"][1:3], (NP, 100))
        self.assertEqual(runs["nl2"][1:3], (NL, 1100))
        for driver, _, _, folder in runs.values():
            self.assertTrue(os.path.isfile(driver), driver)
            self.assertEqual(os.path.dirname(driver), folder)
            self.assertTrue(os.path.isfile(os.path.join(folder, "b00", "ablation.json")))
        self.assertEqual(rnr.REPRO_BLOCKS, (0, 1))

    @unittest.skipUnless(HAVE_SCHEDULER, "needs the scheduler module")
    def test_drop_is_run_ablations_noprofile(self):
        import run_ablation as ra
        self.assertEqual(tuple(ra.CONFIGS["noprofile"]["dropTerminals"]), rnr.DROP)

    def test_one_refuses_seeds_configs_and_an_unconfigured_run_confirm(self):
        with self.assertRaises(SystemExit):                    # run_confirm still on seeds 100..
            rnr.cmd_one(argparse.Namespace(b=3, out="unused", seed_start=1115, seeds=5,
                                           configs="noprofile"))
        rnr.configure()
        for seed_start, seeds, configs in [(115, 5, "noprofile"), (1115, 6, "noprofile"),
                                           (1115, 5, "noleak")]:
            with self.assertRaises(SystemExit):
                rnr.cmd_one(argparse.Namespace(b=3, out="unused", seed_start=seed_start,
                                               seeds=seeds, configs=configs))

    @unittest.skipUnless(HAVE_SCHEDULER, "needs the scheduler module")
    def test_one_refuses_other_gp_settings(self):
        import run_ablation as ra
        rnr.configure()
        old = ra.GENS
        ra.GENS = 2
        try:
            with self.assertRaises(SystemExit):
                rnr.cmd_one(argparse.Namespace(b=3, out="unused", seed_start=1115, seeds=5,
                                               configs="noprofile"))
        finally:
            ra.GENS = old

    def test_copies_of_the_first_reruns_records_are_identical(self):
        for name in ("datasets.json", "checks.json"):
            self.assertEqual(rc.sha256(os.path.join(rnr.HERE, name)),
                             rc.sha256(os.path.join(rnr.FIRST, name)))


class Estimators(unittest.TestCase):
    def test_coupling_is_found_when_present_and_not_otherwise(self):
        rng = random.Random(3)
        blocks = list(range(20))
        keys = [(b, f) for b in blocks for f in range(5)]
        base1 = {k: rng.gauss(0, 0.01) for k in keys}
        base2 = {k: rng.gauss(0, 0.01) for k in keys}
        near1 = {k: v + rng.gauss(0, 0.003) for k, v in base1.items()}
        near2 = {k: v + rng.gauss(0, 0.003) for k, v in base2.items()}
        c = anr.coupling(base1, base2, near1, near2, blocks, n_boot=500)
        self.assertGreater(c["bootstrap"][0], 0)
        indep = [{k: rng.gauss(0, 0.01) for k in keys} for _ in range(4)]
        c = anr.coupling(*indep, blocks, n_boot=500)
        self.assertLess(c["bootstrap"][0], 0)
        self.assertGreater(c["bootstrap"][1], 0)

    def test_ratio_is_one_for_equal_spreads_and_large_for_a_block_effect(self):
        rng = random.Random(5)
        t = [rng.gauss(0, 1) for _ in range(20)]
        s = [rng.gauss(0, 1) for _ in range(20)]
        _, lo, hi = anr.ratio_interval(t, s, n_boot=500)
        self.assertLess(lo, 1)
        self.assertGreater(hi, 1)
        _, lo, _ = anr.ratio_interval([v * 4 for v in t], s, n_boot=500)
        self.assertGreater(lo, 1)


class Analysis(unittest.TestCase):
    def setUp(self):
        # Fewer resamples than the planned 10000, which take minutes here.
        self.saved = anr.coupling, anr.ratio_interval
        anr.coupling = functools.partial(self.saved[0], n_boot=500)
        anr.ratio_interval = functools.partial(self.saved[1], n_boot=500)

    def tearDown(self):
        anr.coupling, anr.ratio_interval = self.saved
        restore()

    def run_main(self, root, nl1, np1, nl2):
        old = anr.HERE, anr.FIRST, anr.NOPROFILE, anr.RESEED
        anr.HERE, anr.FIRST, anr.NOPROFILE, anr.RESEED = root, nl1, np1, nl2
        try:
            with redirect_stdout(io.StringIO()) as out:
                anr.main()
            return out.getvalue(), an._read_json(os.path.join(root, "analysis.json"))
        finally:
            anr.HERE, anr.FIRST, anr.NOPROFILE, anr.RESEED = old

    def folders(self):
        self.tmp = [tempfile.TemporaryDirectory() for _ in range(4)]
        return [t.name for t in self.tmp]

    def cleanup(self):
        for t in self.tmp:
            t.cleanup()

    def four(self, np_effect=0.0, np_block=None, this=None, **kw):
        """NP2 (this run) in folders()[0], then NL1, NP1, NL2."""
        root, nl1, np1, nl2 = self.folders()
        fake(root, NP, 10, 1100, effect=np_effect, block_effect=np_block, noise_seed=14,
             **(this or {}))
        fake(nl1, NL, 3, 100, noise_seed=11, **kw)
        fake(np1, NP, 10, 100, effect=np_effect, block_effect=np_block, noise_seed=12)
        fake(nl2, NL, 3, 1100, noise_seed=13)
        return root, nl1, np1, nl2

    def test_end_to_end(self):
        dirs = self.four()
        try:
            text, res = self.run_main(*dirs)
        finally:
            self.cleanup()
        self.assertIn("READING (pre-registered table)", text)
        self.assertIn("[NOT RUN: CONFOUNDED with the code change]", text)
        self.assertEqual(res["reproduction"], "NOT RUN")
        self.assertEqual(res["blocks"], list(range(20)))
        self.assertEqual(len(res["four_runs"]), 4)
        self.assertEqual(len(res["terminal_set"]["TS_b"]), 20)
        self.assertNotIn("inside", text.split("6. SECONDARY")[1].split("7.")[0])   # no reading
        # No effect anywhere: TS's and I's intervals cover 0, the ratio's covers 1.
        for k in ("terminal_set", "interaction"):
            lo, hi = res[k]["interval95"]
            self.assertLess(lo, 0, k)
            self.assertGreater(hi, 0, k)
        lo, hi = res["ratio"]["bootstrap"]
        self.assertLess(lo, 1)
        self.assertGreater(hi, 1)

    def test_a_uniform_terminal_set_effect_is_recovered_by_ts_not_by_i(self):
        dirs = self.four(np_effect=0.03)
        try:
            _, res = self.run_main(*dirs)
        finally:
            self.cleanup()
        self.assertGreater(res["terminal_set"]["interval95"][0], 0)
        self.assertAlmostEqual(res["terminal_set"]["mean"], 0.03, delta=0.006)
        lo, hi = res["interaction"]["interval95"]
        self.assertTrue(lo < 0 < hi)
        lo, hi = res["ratio"]["bootstrap"]                  # a uniform shift leaves the ratio at 1
        self.assertTrue(lo < 1 < hi)

    def test_a_dataset_specific_effect_raises_the_ratio(self):
        rng = random.Random(8)
        dirs = self.four(np_block=[rng.gauss(0, 0.04) for _ in range(20)])
        try:
            _, res = self.run_main(*dirs)
        finally:
            self.cleanup()
        self.assertGreater(res["ratio"]["bootstrap"][0], 1)

    def test_identical_seed_sets_give_zero_seed_noise(self):
        root, nl1, np1, nl2 = self.folders()
        try:
            fake(root, NP, 10, 1100, noise_seed=12)
            fake(nl1, NL, 3, 100, noise_seed=11)
            fake(np1, NP, 10, 100, noise_seed=12)            # same noise stream as this run
            fake(nl2, NL, 3, 1100, noise_seed=13)
            _, res = self.run_main(root, nl1, np1, nl2)
        finally:
            self.cleanup()
        self.assertEqual(res["seed_noise"]["sd"], 0)
        self.assertEqual(set(res["per_run_seed_sd"].values()), {0})

    def test_rows_of_another_run_are_refused(self):
        for kw in (dict(seeds=100, arms=NP, excluded=10), dict(seeds=1100, arms=NL, excluded=3)):
            root, nl1, np1, nl2 = self.folders()
            try:
                fake(root, kw["arms"], kw["excluded"], kw["seeds"])
                fake(nl1, NL, 3, 100)
                fake(np1, NP, 10, 100)
                fake(nl2, NL, 3, 1100)
                with self.assertRaises((AssertionError, SystemExit, KeyError)):
                    self.run_main(root, nl1, np1, nl2)
                self.assertFalse(os.path.exists(os.path.join(root, "analysis.json")), kw)
            finally:
                self.cleanup()

    def test_checks_stop_it_before_any_result(self):
        for kw in (dict(hashes=False), dict(gp=False), dict(bad_tree=True)):
            dirs = self.four(this=kw)
            try:
                with self.assertRaises((SystemExit, KeyError, AssertionError)):
                    self.run_main(*dirs)
                self.assertFalse(os.path.exists(os.path.join(dirs[0], "analysis.json")), kw)
            finally:
                self.cleanup()

    def test_an_incomplete_earlier_run_stops_it(self):
        dirs = self.four()
        try:
            os.remove(os.path.join(dirs[3], "b05", "ablation.json"))     # NL2
            with self.assertRaises((SystemExit, AssertionError, FileNotFoundError)):
                self.run_main(*dirs)
            self.assertFalse(os.path.exists(os.path.join(dirs[0], "analysis.json")))
        finally:
            self.cleanup()

    def test_other_training_runs_than_the_noprofile_reruns_stop_it(self):
        dirs = self.four()
        try:
            path = os.path.join(dirs[2], "b00", "ablation.json")      # NP1
            rows = an._read_json(path)
            rows[0]["train_runs"] = [9]
            an._write_json(path, rows)
            with self.assertRaises((SystemExit, AssertionError)):
                self.run_main(*dirs)
            self.assertFalse(os.path.exists(os.path.join(dirs[0], "analysis.json")))
        finally:
            self.cleanup()

    def test_reproduction_counts_only_at_this_commit_and_module(self):
        for kw, want in ((dict(), "REPRODUCED"), (dict(ok=False), "NOT REPRODUCED"),
                         (dict(commit="other"), "NOT RUN"), (dict(module="other"), "NOT RUN")):
            dirs = self.four()
            try:
                write_repro(dirs[0], **kw)
                text, res = self.run_main(*dirs)
            finally:
                self.cleanup()
            self.assertEqual(res["reproduction"], want)
            self.assertEqual("CONFOUNDED" in text, want != "REPRODUCED")

    def test_plan_files_may_differ_from_the_noprofile_reruns_only_as_listed(self):
        allowed = anr.ALLOWED_PLAN_DIFF
        cases = ((dict(PLAN, **{k: allowed[k] for k in ("thesis/experiments/run_ablation.py",
                                                         "include/scheduler/registry.h")}), False),
                 (dict(PLAN, **{"thesis/experiments/run_ablation.py": "other content"}), True),
                 (dict(PLAN, **{"thesis/experiments/world_split.py": "x"}), True),
                 (dict(PLAN, extra="h"), True))
        for plan, stops in cases:
            dirs = self.four(this=dict(plan=plan))
            try:
                if stops:
                    with self.assertRaises(SystemExit):
                        self.run_main(*dirs)
                    self.assertFalse(os.path.exists(os.path.join(dirs[0], "analysis.json")))
                else:
                    self.run_main(*dirs)
            finally:
                self.cleanup()

    def test_allowed_files_are_plan_files_that_really_differ(self):
        np1 = an._read_json(os.path.join(anr.NOPROFILE, "provenance.json"))["plan_files_sha256_lf"]
        nl2 = an._read_json(os.path.join(anr.RESEED, "provenance.json"))["plan_files_sha256_lf"]
        self.assertEqual(set(anr.ALLOWED_PLAN_DIFF), set(ars.ALLOWED_PLAN_DIFF))
        for k, v in anr.ALLOWED_PLAN_DIFF.items():
            self.assertIn(k, np1)
            self.assertNotEqual(np1[k], v)
            self.assertEqual(len(v), 64)
        # Files the 3b62380 commit left as NL2 ran them; the other two changed after NL2.
        same = {k for k, v in anr.ALLOWED_PLAN_DIFF.items() if v == nl2[k]}
        self.assertEqual(same, {"thesis/experiments/run_experiments.py",
                                "data_processing/data_factory.py", "include/scheduler/registry.h"})


if __name__ == "__main__":
    unittest.main()
