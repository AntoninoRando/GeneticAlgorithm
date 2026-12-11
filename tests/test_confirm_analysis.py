"""The pre-registered confirmatory rerun (thesis/experiments/results_runfolds_confirm/):
the statistics of analysis.py, its loading checks on made-up results, and the
data rules of run_confirm.py.  Pure Python: needs neither scheduler nor data/.
"""
import io
import itertools
import json
import os
import random
import statistics as st
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "thesis" / "experiments" / "results_runfolds_confirm"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import analysis as an        # noqa: E402
import run_confirm as rc     # noqa: E402
import world_split as ws     # noqa: E402


def brute_wilcoxon(x):
    """Two-sided exact p by listing every sign pattern of the observed ranks."""
    ranks, signs = an.signed_ranks(x)
    w = sum(r for r, s in zip(ranks, signs) if s > 0)
    vals = [sum(r for r, s in zip(ranks, pat) if s) for pat in
            itertools.product((0, 1), repeat=len(ranks))]
    lo = sum(v <= w + 1e-9 for v in vals) / len(vals)
    hi = sum(v >= w - 1e-9 for v in vals) / len(vals)
    return min(1.0, 2 * min(lo, hi))


class Statistics(unittest.TestCase):
    def test_wilcoxon_matches_enumeration_with_ties_and_zeros(self):
        rng = random.Random(3)
        for _ in range(40):
            n = rng.randint(1, 9)
            x = [rng.choice([-3, -2, -1, 0, 1, 2, 2, 3, 4]) * 0.01 for _ in range(n)]
            self.assertAlmostEqual(an.wilcoxon_exact(x)[0], brute_wilcoxon(x), places=12)

    def test_wilcoxon_floors(self):
        self.assertAlmostEqual(an.wilcoxon_exact([0.1, 0.2, 0.3, 0.4, 0.5])[0], 2 / 32)
        self.assertAlmostEqual(an.wilcoxon_exact([-v for v in range(1, 21)])[0], 2 / 2 ** 20)
        p, wp, wm, n, zeros = an.wilcoxon_exact([0.0, 0.1, -0.2])
        self.assertEqual((wp, wm, n, zeros), (1.0, 2.0, 2, 1))

    def test_hodges_lehmann_is_median_of_walsh_averages(self):
        x = [0.3, -0.1, 0.05, 0.2]
        walsh = [(x[i] + x[j]) / 2 for i in range(4) for j in range(i, 4)]
        self.assertEqual(len(an.walsh_averages(x)), 10)
        self.assertAlmostEqual(an.hodges_lehmann(x), st.median(walsh))

    def test_walsh_interval_for_twenty_blocks(self):
        # n = 20: the exact null of T+ (computed here, not cited) puts the 2.5%
        # critical value at 52, so the 95% interval is [W_(53), W_(158)] and the
        # 90% one [W_(61), W_(150)].
        rng = random.Random(1)
        x = [rng.gauss(0, 1) for _ in range(20)]
        self.assertEqual(len(set(x)), 20)
        lo, hi, cov = an.walsh_interval(x, 0.95)
        w = an.walsh_averages(x)
        self.assertEqual((lo, hi), (w[52], w[157]))
        self.assertTrue(0.95 <= cov < 0.96)
        lo90, hi90, cov90 = an.walsh_interval(x, 0.90)
        self.assertEqual((lo90, hi90), (w[60], w[149]))
        self.assertTrue(0.90 <= cov90 < 0.91)
        cdf = an._null_cdf(20)
        self.assertLessEqual(cdf[52], 0.025)
        self.assertGreater(cdf[53], 0.025)

    def test_bootstrap_is_seeded(self):
        x = [0.01, -0.02, 0.03, 0.0, 0.015]
        self.assertEqual(an.bootstrap_mean(x), an.bootstrap_mean(x))
        m, lo, hi = an.bootstrap_mean(x)
        self.assertAlmostEqual(m, st.fmean(x))
        self.assertTrue(lo <= m <= hi)

    def test_decision_table(self):
        self.assertEqual(an.reading(0.01, 0.02, 0.012, 0.03), "four runs complete more")
        self.assertTrue(an.reading(0.01, -0.02, -0.03, -0.012).startswith("one run completes more"))
        self.assertTrue(an.reading(0.01, 0.004, 0.002, 0.006).startswith("a difference exists"))
        self.assertTrue(an.reading(0.40, 0.001, -0.004, 0.005).startswith("no difference larger"))
        self.assertTrue(an.reading(0.40, -0.01, -0.03, 0.005).startswith("inconclusive"))
        self.assertTrue(an.reading(0.01, 0.0, -0.03, 0.03).startswith("significant, but"))

    def test_float_residue_does_not_hide_zeros_and_ties(self):
        # Two blocks whose differences are exactly 0 and exactly tied in exact
        # arithmetic, built from means of job fractions as C is.
        c = lambda *k: st.fmean(v / 100 for v in k)
        rows = {}
        for b, (left, right) in enumerate([((31, 7, 12), (12, 31, 7)),
                                           ((1, 2, 3), (3, 1, 1)), ((5, 2, 3), (4, 3, 2))]):
            for f in range(5):
                s0 = an.SEED_START + 5 * b + f
                rows[(b, "noleak", s0)] = dict(C=c(*left))
                rows[(b, "noleak_onerun_rotated", s0)] = dict(C=c(*right))
        _, D = an.block_values(rows, "C", range(3))
        self.assertEqual(D[0], 0.0)
        self.assertEqual(an.wilcoxon_exact(list(D.values()))[4], 1)      # one zero dropped


def fake_results(root, effect=-0.01, bad=None):
    """Made-up result files in the layout run_confirm.py writes."""
    rng = random.Random(7)
    datasets = []
    for b in range(an.B):
        d = dict(dataset=b, dir=f"data/realistic_confirm/b{b:02d}", report_sha256=f"r{b}",
                 trace_sha256=f"t{b}", worlds_sha256=f"w{b}", start_utc=rc.start_of(b).isoformat())
        datasets.append(d)
        rows = []
        for f in range(an.RUNS):
            s = an.SEED_START + 5 * b + f
            for arm in an.ARMS:
                sp = ws.split_indices([i // 30 for i in range(150)], an.SPLITS[arm], s)
                c = 0.24 + rng.gauss(0, 0.01) + (effect if arm == "noleak" else 0.0)
                rows.append(dict(config=arm, seed=s, split=sp["split"], fold=sp["fold"],
                                 train_runs=sp["train_runs"], n_test=30, C=c, R=14.0, E=160.0,
                                 dataset=b, report_sha256=d["report_sha256"],
                                 trace_sha256=d["trace_sha256"], commit="abc",
                                 worker_worlds_dir=d["dir"] + "/worlds",
                                 worker_worlds_sha256=d["worlds_sha256"],
                                 worker_scheduler_sha256="mod", real_units=False,
                                 estimated=False, online=False, fixed_bounds=False,
                                 weights=[0.60, 0.25, 0.15], excluded=3))
        if bad == b:
            rows[0]["worker_worlds_sha256"] = f"w{b + 1}"     # trained on another dataset
        if bad == "real_units" and b == 2:
            rows[3]["real_units"] = True
        os.makedirs(os.path.join(root, f"b{b:02d}"))
        rc._write_json(os.path.join(root, f"b{b:02d}", "ablation.json"), rows)
    rc._write_json(os.path.join(root, "datasets.json"), datasets)
    rc._write_json(os.path.join(root, "provenance.json"), dict(commit="abc", scheduler_sha256="mod"))


class Loading(unittest.TestCase):
    def test_load_checks_and_block_values(self):
        with tempfile.TemporaryDirectory() as root:
            fake_results(root)
            datasets, rows, missing, notes = an.load(root)
            self.assertEqual((len(rows), missing), (200, []))
            per_seed, D = an.block_values(rows, "C", range(an.B))
            b = 3
            mine = st.fmean(rows[(b, "noleak", 115 + f)]["C"] - rows[(b, "noleak_onerun_rotated", 115 + f)]["C"]
                            for f in range(5))
            self.assertAlmostEqual(D[b], mine)
            # The planted effect (-0.01) is found.
            self.assertLess(an.hodges_lehmann(list(D.values())), 0)

    def test_row_from_another_dataset_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            fake_results(root, bad=5)
            with self.assertRaises(AssertionError):
                an.load(root)

    def test_row_of_another_problem_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            fake_results(root, bad="real_units")
            with self.assertRaises(AssertionError):
                an.load(root)

    def test_incomplete_block_is_reported_missing(self):
        with tempfile.TemporaryDirectory() as root:
            fake_results(root)
            path = os.path.join(root, "b07", "ablation.json")
            rows = rc._read_json(path)
            rc._write_json(path, rows[1:])
            self.assertEqual(an.load(root)[2], [7])

    def test_main_runs_end_to_end_on_fake_results(self):
        with tempfile.TemporaryDirectory() as root:
            fake_results(root)
            old = an.HERE
            an.HERE = root
            try:
                with redirect_stdout(io.StringIO()) as out:
                    an.main()
            finally:
                an.HERE = old
            self.assertIn("READING (pre-registered table)", out.getvalue())
            self.assertTrue(os.path.isfile(os.path.join(root, "analysis.json")))


class DataRules(unittest.TestCase):
    def test_start_times_follow_the_rule_and_do_not_overlap(self):
        starts = sorted(rc.start_of(b) for b in range(rc.B))
        self.assertEqual(rc.start_of(0).strftime("%H:%M:%S"), "11:00:44")
        self.assertEqual(rc.start_of(19).strftime("%H:%M:%S"), "01:50:44")
        self.assertEqual(rc.start_of(18).strftime("%H:%M:%S"), "18:30:44")
        # Slots of 3000 s, back to back, except the one gap left for data/realistic.
        gaps = [(b - a).total_seconds() for a, b in zip(starts, starts[1:])]
        self.assertEqual(sorted(gaps), [3000] * 18 + [6000])
        # None inside data/realistic's slot (10:10:44 .. 11:00:44).
        for s in starts:
            self.assertFalse(rc.EPOCH <= s < rc.EPOCH + __import__("datetime").timedelta(seconds=3000))

    def test_only_own_outputs_are_exempt_from_the_commit_check(self):
        own = "thesis/experiments/results_runfolds_confirm/"
        porcelain = "\n".join([f"?? {own}datasets.json", f"?? {own}b03/ablation.json",
                               f"?? {own}analysis_output.txt",
                               f" M {own}analysis.py", f" M {own}README.md",
                               f" M {own}power_output.txt",
                               " M thesis/experiments/run_ablation.py",
                               "?? data_processing/new.py"])
        self.assertEqual(rc.uncommitted(porcelain).splitlines(),
                         [f" M {own}analysis.py", f" M {own}README.md", f" M {own}power_output.txt",
                          " M thesis/experiments/run_ablation.py", "?? data_processing/new.py"])

    def test_kept_dataset_is_checked_against_the_rules(self):
        good = dict(seed=3030, runs=5, first_start_utc="2026-11-19T08:30:44Z",
                    energy_cpu_hz_used=[4641588833.612779],
                    orbits=dict(file_sha256=rc.ORBITS_SHA256))
        self.assertEqual(rc.follows_rules(3, good, False), [])
        # The generator prints its Julian-day start cut to whole seconds.
        self.assertEqual(rc.follows_rules(3, dict(good, first_start_utc="2026-11-19T08:30:43Z"),
                                          False), [])
        self.assertEqual(len(rc.follows_rules(3, dict(good, first_start_utc="2026-11-19T08:30:41Z"),
                                              False)), 1)
        self.assertEqual(len(rc.follows_rules(3, good, True)), 1)          # replaced: seed + 5
        self.assertEqual(len(rc.follows_rules(4, good, False)), 2)         # other seed and start

    def test_one_refuses_seeds_and_configs_outside_the_plan(self):
        import argparse
        for seed_start, seeds, configs in [(100, 5, "noleak"), (114, 1, "noleak"),
                                           (115, 6, "noleak"), (115, 5, "baseline")]:
            with self.assertRaises(SystemExit):
                rc.cmd_one(argparse.Namespace(b=3, out="unused", seed_start=seed_start,
                                              seeds=seeds, configs=configs))

    def test_seeds_are_fresh_and_disjoint(self):
        data = {rc.data_seed(b, r) + k for b in range(rc.B) for r in (False, True) for k in range(5)}
        self.assertEqual(len(data), rc.B * 2 * 5)
        self.assertFalse(data & set(range(2026, 2031)))
        gp = [s for b in range(rc.B) for s in rc.gp_seeds(b)]
        self.assertEqual(gp, list(range(100, 200)))
        for b in range(rc.B):
            self.assertEqual([s % 5 for s in rc.gp_seeds(b)], [0, 1, 2, 3, 4])
            self.assertEqual({s // 5 for s in rc.gp_seeds(b)}, {20 + b})


if __name__ == "__main__":
    unittest.main()
