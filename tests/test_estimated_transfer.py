"""Tests for the estimated transfer model (FitnessEvaluator.estimatedTransfer).

tau(j, s) = payload_j / linkRate_s + linkDelay_j replaces the logged transfer
time in the decoder's duration, d(j, s) = executionTime_j + tau(j, s), and in
the fixed bounds (thesis/literature_notes.md section 15).  The worlds are built
in code or from the synthetic demo data, so no data/ folder is needed.
"""
import contextlib
import csv
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))

from scheduler import FitnessEvaluator, NodeType, SchedulerGP, SimulationSnapshot  # noqa: E402
from test_paper_features import REG, make_job, make_sat, terminal, unary  # noqa: E402


def job(i, arrival=0, execution=10, transfer=3, payload=0.0, delay=0.0):
    j = make_job(i, arrival=arrival, execution=execution, transfer=transfer)
    j.payload, j.linkDelay = payload, delay
    return j


def sat(i, rate, energy=1000.0, until=1e9):
    s = make_sat(i, energy=energy, until=until)
    s.linkRate = rate
    return s


def population(trees):
    gp = SchedulerGP([], [], seed=1)
    gp.initialize(populationSize=len(trees), crossoverRate=0.8, mutationRate=0.08, maxDepth=3)
    pop = gp.getPopulation()
    for i, tree in enumerate(trees):
        pop[i].tree = tree
    return gp, pop


class Formula(unittest.TestCase):
    """One job: execution 10, payload 20, delay 0.5, logged transfer 3.
    Satellite 0 links at 2 (tau = 10.5, d = 20.5), satellite 1 at 10
    (tau = 2.5, d = 12.5).  The tree -pair.transferEstimate prefers satellite 1."""

    def world(self, energy1=1000.0):
        return SimulationSnapshot(0.0, [sat(0, 2.0), sat(1, 10.0, energy=energy1)],
                                  [job(0, payload=20.0, delay=0.5)])

    def tree(self):
        return unary(NodeType.NEG, terminal("pair.transferEstimate"))

    def test_off_by_default(self):
        self.assertFalse(FitnessEvaluator(REG).estimatedTransfer)

    def test_terminal_value(self):
        # TerminalDef exposes only its name, so the value is read through the
        # decoder: +pair.transferEstimate picks the satellite with the larger
        # tau (satellite 0, d = 10 + 10.5), -pair.transferEstimate the smaller
        # one (satellite 1, d = 10 + 2.5).  One job, so response = duration.
        ev = FitnessEvaluator(REG)
        ev.estimatedTransfer = True
        _, pop = population([terminal("pair.transferEstimate"), self.tree()])
        self.assertAlmostEqual(ev.evaluate_single(pop[0], self.world())[1], 20.5, places=12)
        self.assertAlmostEqual(ev.evaluate_single(pop[1], self.world())[1], 12.5, places=12)

    def test_terminal_is_zero_without_a_link_rate(self):
        # Logged model, satellite 0 without a link rate (tau read as 0),
        # satellite 1 with tau = 2.5.  +pair.transferEstimate then sends both
        # jobs to satellite 1, one after the other: responses 13 and 26.  Had
        # satellite 0 read anything above 2.5 (e.g. inf from 20 / 0), the jobs
        # would be spread and both responses would be 13.
        snap = SimulationSnapshot(0.0, [make_sat(0), sat(1, 10.0)],
                                  [job(0, payload=20.0, delay=0.5), job(1, payload=20.0, delay=0.5)])
        _, pop = population([terminal("pair.transferEstimate")])
        comp, resp, _ = FitnessEvaluator(REG).evaluate_single(pop[0], snap)
        self.assertEqual(comp, 1.0)
        self.assertAlmostEqual(resp, 19.5, places=12)

    def test_duration_depends_on_the_satellite(self):
        _, pop = population([self.tree()])
        ev = FitnessEvaluator(REG)
        ev.estimatedTransfer = True
        comp, resp, energy = ev.evaluate_single(pop[0], self.world())
        self.assertEqual(comp, 1.0)
        self.assertAlmostEqual(resp, 12.5, places=12)      # faster link: e + 2.5
        self.assertAlmostEqual(energy, 12.5, places=12)    # energy rate 1 x duration

    def test_logged_model_unchanged(self):
        # Same tree, logged model: the duration is e + logged transfer = 13 on
        # either satellite, whatever the link rates.
        _, pop = population([self.tree()])
        comp, resp, energy = FitnessEvaluator(REG).evaluate_single(pop[0], self.world())
        self.assertEqual((comp, resp, energy), (1.0, 13.0, 13.0))

    def test_energy_check_uses_the_pair_duration(self):
        # Satellite 1 has 12 energy units < 12.5, so the job must go to
        # satellite 0, where it lasts 20.5.
        _, pop = population([self.tree()])
        ev = FitnessEvaluator(REG)
        ev.estimatedTransfer = True
        comp, resp, _ = ev.evaluate_single(pop[0], self.world(energy1=12.0))
        self.assertEqual(comp, 1.0)
        self.assertAlmostEqual(resp, 20.5, places=12)

    def test_sunset_check_uses_the_pair_duration(self):
        # Satellite 1 sets at 12 < 12.5 and satellite 0 at 20 < 20.5: no
        # feasible pair under the estimate.  The logged duration 13 fits on
        # satellite 0 (13 <= 20).
        snap = SimulationSnapshot(0.0, [sat(0, 2.0, until=20.0), sat(1, 10.0, until=12.0)],
                                  [job(0, payload=20.0, delay=0.5)])
        _, pop = population([self.tree()])
        ev = FitnessEvaluator(REG)
        ev.estimatedTransfer = True
        self.assertEqual(ev.evaluate_single(pop[0], snap)[0], 0.0)
        # The same job with the logged duration 13 fits on satellite 0 (13 <= 20).
        ev.estimatedTransfer = False
        self.assertEqual(ev.evaluate_single(pop[0], snap)[0], 1.0)

    def test_needs_link_rates(self):
        snap = SimulationSnapshot(0.0, [make_sat(0)], [job(0, payload=1.0)])
        _, pop = population([self.tree()])
        ev = FitnessEvaluator(REG)
        ev.estimatedTransfer = True
        with self.assertRaises(ValueError):
            ev.evaluate_single(pop[0], snap)
        with self.assertRaises(ValueError):
            FitnessEvaluator.world_bounds(snap, estimated_transfer=True)
        # The logged model does not read linkRate.
        FitnessEvaluator(REG).evaluate_single(pop[0], snap)


class Bounds(unittest.TestCase):
    """Generalised fixed bounds (detail::computeWorldBounds, method.tex)."""

    def test_by_hand(self):
        # D_0 = 20.5, D_1 = 12.5; T_0 = min(20.5, inf, 30) = 20.5,
        # T_1 = min(12.5, inf, 25) = 12.5.  Rmax = 0 + 20.5;
        # Emax = min(20.5 + 12.5, max_s d(j, s)) = 20.5.
        snap = SimulationSnapshot(0.0, [sat(0, 2.0, energy=30.0), sat(1, 10.0, energy=25.0)],
                                  [job(0, payload=20.0, delay=0.5)])
        r_max, e_max = FitnessEvaluator.world_bounds(snap, estimated_transfer=True)
        self.assertAlmostEqual(r_max, 20.5, places=12)
        self.assertAlmostEqual(e_max, 20.5, places=12)
        # Logged model: d = 13 everywhere, D = 13; Rmax = 13, Emax = min(26, 13).
        self.assertEqual(FitnessEvaluator.world_bounds(snap), (13.0, 13.0))

    @staticmethod
    def synthetic_world():
        jobs = [job(i, arrival=i % 9, execution=5 + (i * 7) % 23, transfer=(i * 3) % 6,
                    payload=float((i * 11) % 37), delay=0.25) for i in range(40)]
        sats = [sat(s, rate=1.5 + 0.7 * s, energy=20.0 + 7.0 * s, until=48.0 + 15.0 * s)
                for s in range(8)]
        return SimulationSnapshot(8.0, sats, jobs)

    def test_every_schedule_respects_the_bounds(self):
        snap = self.synthetic_world()
        r_max, e_max = FitnessEvaluator.world_bounds(snap, estimated_transfer=True)
        gp = SchedulerGP([], [], seed=3)
        gp.initialize(populationSize=60, crossoverRate=0.8, mutationRate=0.08, maxDepth=5)
        pop = gp.getPopulation()
        ev = FitnessEvaluator(REG)
        ev.estimatedTransfer = True
        ev.fixedBounds = True
        ev.evaluate(pop, snap)
        for ind in pop:
            _, resp, energy = ev.evaluate_single(ind, snap)
            self.assertLessEqual(resp, r_max + 1e-9)
            self.assertLessEqual(energy, e_max + 1e-9)
            self.assertLessEqual(ind.fitness, ev.weightJobs + 1e-12)
            self.assertGreaterEqual(ind.fitness, -(ev.weightTime + ev.weightEnergy) - 1e-12)

    def test_every_single_job_respects_rmax(self):
        # The mean above could hide one job above Rmax.  Score each job alone
        # in its world (same satellites): its response is the response.
        snap = self.synthetic_world()
        r_max, _ = FitnessEvaluator.world_bounds(snap, estimated_transfer=True)
        _, pop = population([unary(NodeType.NEG, terminal("pair.transferEstimate"))])
        ev = FitnessEvaluator(REG)
        ev.estimatedTransfer = True
        for j in snap.jobs:
            if j.arrivalTime > snap.currentMinute:
                continue
            alone = SimulationSnapshot(snap.currentMinute, list(snap.satellites), [j])
            comp, resp, _ = ev.evaluate_single(pop[0], alone)
            if comp > 0:
                self.assertLessEqual(resp, r_max + 1e-9)

    def test_every_job_of_every_schedule_respects_rmax(self):
        # Each job inside full multi-job schedules, not only the mean.
        snap = self.synthetic_world()
        r_max, _ = FitnessEvaluator.world_bounds(snap, estimated_transfer=True)
        gp = SchedulerGP([], [], seed=4)
        gp.initialize(populationSize=40, crossoverRate=0.8, mutationRate=0.08, maxDepth=5)
        ev = FitnessEvaluator(REG)
        ev.estimatedTransfer = True
        jobs, checked = list(snap.jobs), 0
        for ind in gp.getPopulation():
            for j_idx, _, _, completion in ev.schedule(ind, snap):
                self.assertLessEqual(completion - jobs[j_idx].arrivalTime, r_max + 1e-9)
                checked += 1
        self.assertGreater(checked, 40)


class Loader(unittest.TestCase):
    """data_factory fills the inputs of the estimate from the log."""

    @classmethod
    def setUpClass(cls):
        from data_processing import demo_data
        cls._tmp = tempfile.TemporaryDirectory()
        with contextlib.redirect_stdout(io.StringIO()):
            cls.paths = [Path(p) for p in demo_data.prepare_demo_worlds(cls._tmp.name)]

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def load(self, path, seed):
        from data_processing.data_factory import create_jobs_from_csv, create_satellites_from_csv
        with contextlib.redirect_stdout(io.StringIO()):
            jobs = create_jobs_from_csv(str(path))
            sats = create_satellites_from_csv(str(path), seed=seed)
        return jobs, sats

    def test_link_rates_in_range_and_seeded(self):
        from data_processing.data_factory import _LINK_RATE_MB_PER_S
        lo, hi = _LINK_RATE_MB_PER_S
        _, a = self.load(self.paths[0], seed=5)
        _, b = self.load(self.paths[0], seed=5)
        _, c = self.load(self.paths[0], seed=6)
        self.assertTrue(all(lo <= s.linkRate <= hi for s in a))
        self.assertEqual([s.linkRate for s in a], [s.linkRate for s in b])
        self.assertNotEqual([s.linkRate for s in a], [s.linkRate for s in c])

    def test_link_rates_do_not_shift_other_draws(self):
        # The link rates come from their own stream: changing only that stream
        # changes the rates and no other value of any satellite.
        import random
        from unittest import mock
        from data_processing import data_factory
        real = random.Random

        def other_link_stream(seed=None):
            if isinstance(seed, str) and seed.startswith("link-rate:"):
                seed = seed + ":other"
            return real(seed)

        _, a = self.load(self.paths[0], seed=5)
        with mock.patch.object(data_factory.random, "Random", other_link_stream):
            _, b = self.load(self.paths[0], seed=5)
        fields = ("remainingEnergy", "cpuCapacity", "networkCapacity", "latency", "bandwidth",
                  "operationalUntil", "energyRate")
        for x, y in zip(a, b):
            for f in fields:
                if hasattr(x, f):
                    self.assertEqual(getattr(x, f), getattr(y, f), f)
        self.assertNotEqual([s.linkRate for s in a], [s.linkRate for s in b])

    def test_payload_uses_the_execution_scale(self):
        from data_processing.data_factory import _LINK_DELAY_S
        path = self.paths[0]
        with path.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        ex = [float(r["Execution time"]) for r in rows]
        k = 25.0 / (max(ex) - min(ex))
        jobs, _ = self.load(path, seed=1)
        for j, r in zip(jobs, rows):
            self.assertAlmostEqual(j.payload, float(r["Image_Size_MB"]) * k, places=9)
            self.assertAlmostEqual(j.linkDelay, _LINK_DELAY_S * k, places=12)


if __name__ == "__main__":
    unittest.main()
