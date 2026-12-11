"""Tests for thesis/experiments/transfer_controls.py, the post-hoc controls of
thesis/literature_notes.md section 15 (d = e, and the logged transfer converted
by k_w).  A first run of those controls was invalid because the helper changed
the shared worlds in place; these tests guard against that and the other ways
the helper could silently give the wrong transfer.  No data/ folder needed."""
import csv
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
sys.path.insert(0, os.path.join(os.getcwd(), "thesis", "experiments"))

from scheduler import SimulationSnapshot                                   # noqa: E402
from data_processing.data_factory import _LINK_DELAY_S                    # noqa: E402
from test_estimated_transfer import job, sat                              # noqa: E402
import transfer_controls as tc                                            # noqa: E402

K = 0.4   # the world's factor k_w in these tests


class Override(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "world.csv")
        # transfer_time in seconds; the second row has no value.
        with open(self.path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["transfer_time"])
            w.writerows([["2.0"], [""], ["6.0"]])
        jobs = []
        for i in range(3):
            j = job(i, execution=10 + i, transfer=3, payload=5.0 * (i + 1), delay=K * _LINK_DELAY_S)
            j.deadline, j.energy = 40.0 + i, 7.0 + i
            jobs.append(j)
        self.snap = SimulationSnapshot(0.0, [sat(0, 2.0), sat(1, 3.0)], jobs)

    def tearDown(self):
        self.tmp.cleanup()

    def run_mode(self, mode, snap=None):
        return tc.override([snap or self.snap], [self.path], mode, None)[0]

    def test_originals_are_not_changed(self):
        before = [(j.payload, j.linkDelay) for j in self.snap.jobs]
        for mode in tc.MODES:
            self.run_mode(mode)
        self.assertEqual([(j.payload, j.linkDelay) for j in self.snap.jobs], before)

    def test_zero_removes_the_transfer(self):
        new = self.run_mode("zero")
        self.assertEqual([(j.payload, j.linkDelay) for j in new.jobs], [(0.0, 0.0)] * 3)

    def test_logged_scaled_converts_with_k_and_fills_the_midpoint(self):
        new = self.run_mode("logged_scaled")
        got = [j.linkDelay for j in new.jobs]
        for g, seconds in zip(got, (2.0, 4.0, 6.0)):     # 4.0: midpoint of [2, 6]
            self.assertAlmostEqual(g, K * seconds, places=12)
        self.assertEqual([j.payload for j in new.jobs], [0.0] * 3)

    def test_every_other_field_is_copied(self):
        new = self.run_mode("zero")
        for f in tc._job_fields():
            if f in ("payload", "linkDelay"):
                continue
            self.assertEqual([getattr(j, f) for j in new.jobs],
                             [getattr(j, f) for j in self.snap.jobs], f)
        self.assertIn("deadline", tc._job_fields())

    def test_refuses_worlds_it_cannot_convert(self):
        jobs = list(self.snap.jobs)
        jobs[1].linkDelay = 0.0                           # k_w not recoverable
        with self.assertRaises(ValueError):
            self.run_mode("logged_scaled", SimulationSnapshot(0.0, list(self.snap.satellites), jobs))
        jobs = list(self.snap.jobs)
        jobs[0].linkDelays = [0.1, 0.2]                   # online decoder's delays
        with self.assertRaises(ValueError):
            self.run_mode("zero", SimulationSnapshot(0.0, list(self.snap.satellites), jobs))
        with self.assertRaises(ValueError):
            self.run_mode("unknown")


if __name__ == "__main__":
    unittest.main()
