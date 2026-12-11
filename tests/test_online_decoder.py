"""Tests for the online decoder (FitnessEvaluator.onlineDecoder).

Jobs are dispatched in order of arrival, the formula chooses the satellite, a
satellite runs Satellite.cpuSlots jobs at once, and a satellite is a candidate
only if the job would end before its sunset, within Job.deadline of its arrival
and within the battery (thesis/literature_notes.md section 17).  Every world
is built in code and small enough to check by hand, so no data/ is needed.
"""
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))

from scheduler import ExprNode, FitnessEvaluator, NodeType, SchedulerGP, SimulationSnapshot  # noqa: E402
from test_paper_features import REG, make_job, make_sat, terminal, unary  # noqa: E402


def job(i, arrival=0, execution=10, transfer=0, deadline=0.0, energy=0.0):
    j = make_job(i, arrival=arrival, execution=execution, transfer=transfer)
    j.deadline, j.energy = deadline, energy
    return j


def sat(i, slots=1, energy=1e9, until=1e9, busy=0.0):
    s = make_sat(i, energy=energy, until=until)
    s.cpuSlots, s.cpuBusyUntil = slots, busy
    return s


def binary(op, a, b):
    n = ExprNode()
    n.nodeType, n.children = op, [a, b]
    return n


def constant_tree():
    """A score that is the same for every pair: 0."""
    return binary(NodeType.SUB, terminal("job.arrivalTime"), terminal("job.arrivalTime"))


def individuals(trees):
    gp = SchedulerGP([], [], seed=1)
    gp.initialize(populationSize=max(2, len(trees)), crossoverRate=0.8, mutationRate=0.08,
                  maxDepth=3)
    pop = gp.getPopulation()
    for i, tree in enumerate(trees):
        pop[i].tree = tree
    return gp, pop


def online(**options):
    ev = FitnessEvaluator(REG)
    ev.onlineDecoder = True
    for name, value in options.items():
        setattr(ev, name, value)
    return ev


def snapshot(sats, jobs, rate=1.0):
    return SimulationSnapshot(float(max(j.arrivalTime for j in jobs)), sats, jobs, rate)


class Dispatch(unittest.TestCase):
    def test_off_by_default(self):
        self.assertFalse(FitnessEvaluator(REG).onlineDecoder)

    def test_a_job_starts_when_it_arrives(self):
        # The batch decoder starts everything at the snapshot instant (5): job 0
        # would have response 15.  Online, it starts at its own arrival.
        snap = snapshot([sat(0), sat(1)], [job(0, arrival=0), job(1, arrival=5)])
        _, pop = individuals([constant_tree()])
        self.assertEqual(online().schedule(pop[0], snap), [(0, 0, 0.0, 10.0), (1, 0, 10.0, 20.0)])
        comp, resp, energy = online().evaluate_single(pop[0], snap)
        self.assertEqual((comp, resp, energy), (1.0, 12.5, 20.0))     # responses 10 and 15

    def test_jobs_are_taken_in_order_of_arrival_not_of_index(self):
        snap = snapshot([sat(0)], [job(0, arrival=7), job(1, arrival=2)])
        _, pop = individuals([constant_tree()])
        self.assertEqual([a[0] for a in online().schedule(pop[0], snap)], [1, 0])

    def test_slots_run_in_parallel(self):
        jobs = [job(i, arrival=0) for i in range(3)]
        _, pop = individuals([constant_tree()])
        # One slot: 10, 20, 30.  Three slots: all three end at 10.
        self.assertEqual(online().evaluate_single(pop[0], snapshot([sat(0, slots=1)], jobs))[1], 20.0)
        self.assertEqual(online().evaluate_single(pop[0], snapshot([sat(0, slots=3)], jobs))[1], 10.0)
        # Two slots: the third job waits for the first free slot (10) and ends at 20.
        self.assertEqual(online().schedule(pop[0], snapshot([sat(0, slots=2)], jobs))[2],
                         (2, 0, 10.0, 20.0))

    def test_a_backlog_delays_the_first_job(self):
        snap = snapshot([sat(0, busy=4.0)], [job(0, arrival=0)])
        _, pop = individuals([constant_tree()])
        self.assertEqual(online().schedule(pop[0], snap), [(0, 0, 4.0, 14.0)])

    def test_the_tree_chooses_the_satellite(self):
        snap = snapshot([sat(0, energy=50.0), sat(1, energy=80.0)], [job(0)])
        _, pop = individuals([terminal("sat.remainingEnergy"),
                              unary(NodeType.NEG, terminal("sat.remainingEnergy"))])
        self.assertEqual(online().schedule(pop[0], snap)[0][1], 1)
        self.assertEqual(online().schedule(pop[1], snap)[0][1], 0)


class Feasibility(unittest.TestCase):
    def test_deadline_rejects_a_job_that_would_wait_too_long(self):
        # One slot.  Job 1 arrives at 1, would start at 10 and end at 20:
        # response 19 > deadline 12.  It is rejected, not delayed.
        snap = snapshot([sat(0)], [job(0, arrival=0, deadline=12.0), job(1, arrival=1, deadline=12.0)])
        _, pop = individuals([constant_tree()])
        self.assertEqual(online().schedule(pop[0], snap), [(0, 0, 0.0, 10.0)])
        self.assertEqual(online().evaluate_single(pop[0], snap)[0], 0.5)

    def test_deadline_is_met_exactly_at_the_limit(self):
        snap = snapshot([sat(0)], [job(0, arrival=3, deadline=10.0)])
        _, pop = individuals([constant_tree()])
        self.assertEqual(online().evaluate_single(pop[0], snap)[0], 1.0)

    def test_an_infeasible_favourite_is_skipped(self):
        # The tree prefers satellite 0 (more energy), but there the job would
        # miss its deadline, so it goes to satellite 1.
        snap = snapshot([sat(0, energy=900.0, busy=5.0), sat(1, energy=100.0)],
                        [job(0, deadline=11.0)])
        _, pop = individuals([terminal("sat.remainingEnergy")])
        self.assertEqual(online().schedule(pop[0], snap), [(0, 1, 0.0, 10.0)])

    def test_sunset(self):
        snap = snapshot([sat(0, until=9.0), sat(1, until=10.0)], [job(0)])
        _, pop = individuals([constant_tree()])
        self.assertEqual(online().schedule(pop[0], snap)[0][1], 1)

    def test_energy_from_the_rate(self):
        # Rate 2 per time unit: the job costs 20.  Satellite 0 has 19.
        snap = snapshot([sat(0, energy=19.0), sat(1, energy=20.0)], [job(0)], rate=2.0)
        _, pop = individuals([constant_tree()])
        self.assertEqual(online().schedule(pop[0], snap)[0][1], 1)
        self.assertEqual(online().evaluate_single(pop[0], snap)[2], 20.0)

    def test_job_energy_replaces_the_rate(self):
        # The job says it costs 7, whatever the rate and its duration.
        snap = snapshot([sat(0, energy=6.0), sat(1, energy=7.0)], [job(0, energy=7.0)], rate=2.0)
        _, pop = individuals([constant_tree()])
        self.assertEqual(online().schedule(pop[0], snap)[0][1], 1)
        self.assertEqual(online().evaluate_single(pop[0], snap)[2], 7.0)

    def test_the_battery_drains_job_by_job(self):
        snap = snapshot([sat(0, slots=5, energy=25.0)], [job(i, arrival=i) for i in range(4)])
        _, pop = individuals([constant_tree()])
        comp, _, energy = online().evaluate_single(pop[0], snap)
        self.assertEqual((comp, energy), (0.5, 20.0))                 # two jobs of 10 fit in 25

    def test_a_rejected_job_is_not_tried_again(self):
        # Job 0 cannot meet its deadline at time 0 (the slot is busy until 6).
        # The slot is free when job 1 arrives, but job 0 stays rejected.
        snap = snapshot([sat(0, busy=6.0)], [job(0, arrival=0, deadline=12.0),
                                             job(1, arrival=6, deadline=12.0)])
        _, pop = individuals([constant_tree()])
        self.assertEqual(online().schedule(pop[0], snap), [(1, 0, 6.0, 16.0)])

    def test_future_jobs_are_not_available(self):
        snap = SimulationSnapshot(3.0, [sat(0)], [job(0, arrival=0), job(1, arrival=4)])
        _, pop = individuals([constant_tree()])
        self.assertEqual(online().evaluate_single(pop[0], snap)[0], 0.5)

    def test_negative_duration_is_refused(self):
        # Proposition 4 assumes durations >= 0.
        snap = snapshot([sat(0)], [job(0, execution=-3)])
        _, pop = individuals([constant_tree()])
        with self.assertRaises(ValueError):
            online().evaluate_single(pop[0], snap)

    def test_negative_energy_rate_is_refused(self):
        # The energy bound of Proposition 4 assumes costs >= 0.
        snap = snapshot([sat(0)], [job(0)])
        snap.energyPerMinute = [-1.0]          # the constructor ignores a rate <= 0
        _, pop = individuals([constant_tree()])
        with self.assertRaises(ValueError):
            online().evaluate_single(pop[0], snap)

    def test_negative_deadline_is_refused(self):
        snap = snapshot([sat(0)], [job(0, deadline=-1.0)])
        _, pop = individuals([constant_tree()])
        with self.assertRaises(ValueError):
            online().evaluate_single(pop[0], snap)
        FitnessEvaluator(REG).evaluate_single(pop[0], snap)          # the batch decoder ignores it


class WhatTheTreeSees(unittest.TestCase):
    def test_cpu_busy_until_is_the_start_time_on_that_satellite(self):
        # Satellite 0 is busy until 8, satellite 1 until 3.  -sat.cpuBusyUntil
        # sends the job where it starts first; +sat.cpuBusyUntil where it starts last.
        snap = snapshot([sat(0, busy=8.0), sat(1, busy=3.0)], [job(0, arrival=1)])
        _, pop = individuals([unary(NodeType.NEG, terminal("sat.cpuBusyUntil")),
                              terminal("sat.cpuBusyUntil")])
        self.assertEqual(online().schedule(pop[0], snap), [(0, 1, 3.0, 13.0)])
        self.assertEqual(online().schedule(pop[1], snap), [(0, 0, 8.0, 18.0)])

    def test_an_idle_satellite_reads_the_arrival_time(self):
        # Waiting time = sat.cpuBusyUntil - job.arrivalTime: 0 on idle satellite 1,
        # 6 on satellite 0.  The tree maximises minus the waiting time.
        wait = binary(NodeType.SUB, terminal("sat.cpuBusyUntil"), terminal("job.arrivalTime"))
        snap = snapshot([sat(0, busy=10.0), sat(1)], [job(0, arrival=4)])
        _, pop = individuals([unary(NodeType.NEG, wait)])
        self.assertEqual(online().schedule(pop[0], snap), [(0, 1, 4.0, 14.0)])

    def test_cpu_busy_until_is_not_pruned_as_constant(self):
        snap = snapshot([sat(0), sat(1)], [job(0)])
        index = [t.name for t in REG].index("sat.cpuBusyUntil")
        self.assertIn(index, FitnessEvaluator(REG).constant_terminals(snap))
        self.assertNotIn(index, online().constant_terminals(snap))

    def test_completed_tasks_is_live(self):
        # -sat.completedTasks spreads three simultaneous jobs over three satellites.
        snap = snapshot([sat(0), sat(1), sat(2)], [job(i) for i in range(3)])
        _, pop = individuals([unary(NodeType.NEG, terminal("sat.completedTasks"))])
        self.assertEqual(sorted(a[1] for a in online().schedule(pop[0], snap)), [0, 1, 2])


class Ties(unittest.TestCase):
    def world(self):
        return snapshot([sat(0, busy=5.0), sat(1)], [job(0)])

    def test_lowest_index_by_default(self):
        _, pop = individuals([constant_tree()])
        self.assertEqual(online().schedule(pop[0], self.world()), [(0, 0, 5.0, 15.0)])

    def test_earliest_start_with_the_tie_break(self):
        _, pop = individuals([constant_tree()])
        self.assertEqual(online(earliestFreeTieBreak=True).schedule(pop[0], self.world()),
                         [(0, 1, 0.0, 10.0)])

    def test_a_higher_score_beats_an_earlier_start(self):
        _, pop = individuals([terminal("sat.cpuBusyUntil")])
        self.assertEqual(online(earliestFreeTieBreak=True).schedule(pop[0], self.world())[0][1], 0)

    def test_nan_and_minus_infinity_still_schedule(self):
        # 1 /? 0 is protected, so build NaN as inf - inf: INV(0) is protected
        # too in this function set; use a score that overflows instead.
        big = terminal("sat.remainingEnergy")
        for _ in range(12):
            big = binary(NodeType.MUL, big, big)                     # (1e300)^4096 = inf
        nan = binary(NodeType.SUB, big, big)                          # inf - inf = NaN
        snap = snapshot([sat(0, energy=1e300)], [job(0)])
        _, pop = individuals([nan, unary(NodeType.NEG, big)])
        for individual in (pop[0], pop[1]):
            self.assertEqual(online().evaluate_single(individual, snap)[0], 1.0)


class Bounds(unittest.TestCase):
    def test_hand_computed(self):
        # Two jobs of 10 and 4, no deadline, backlog 3, sunsets far away:
        # G = max(3 - 0, 0) + 14 = 17.  Batteries 30 + 5, all work costs 14.
        snap = snapshot([sat(0, energy=30.0, busy=3.0), sat(1, energy=5.0)],
                        [job(0, execution=10), job(1, arrival=2, execution=4)])
        self.assertEqual(FitnessEvaluator.world_bounds(snap, False, True), (17.0, 14.0))

    def test_deadlines_and_sunset_tighten_the_response_bound(self):
        jobs = [job(0, execution=10, deadline=12.0), job(1, arrival=2, execution=4, deadline=5.0)]
        self.assertEqual(FitnessEvaluator.world_bounds(snapshot([sat(0)], jobs), False, True)[0], 12.0)
        # Sunset at 9: no job can end later, so r <= 9 - a_min = 9.
        self.assertEqual(
            FitnessEvaluator.world_bounds(snapshot([sat(0, until=9.0)], jobs), False, True)[0], 9.0)

    def test_job_energy_enters_the_energy_bound(self):
        snap = snapshot([sat(0, energy=100.0)], [job(0, energy=7.0), job(1, energy=8.0)])
        self.assertEqual(FitnessEvaluator.world_bounds(snap, False, True)[1], 15.0)

    def test_no_schedule_exceeds_the_bounds(self):
        # Random worlds, random trees: every response is at most Rmax and the
        # total energy at most Emax (the property the fixed-bound fitness needs).
        rng = random.Random(7)
        gp = SchedulerGP([], [], seed=3)
        gp.initialize(populationSize=30, crossoverRate=0.8, mutationRate=0.08, maxDepth=4)
        pop = gp.getPopulation()
        for trial in range(40):
            sats = [sat(i, slots=rng.randint(1, 3), energy=rng.uniform(5, 80),
                        until=rng.choice([1e9, rng.uniform(10, 60)]), busy=rng.choice([0.0, rng.uniform(0, 6)]))
                    for i in range(rng.randint(1, 4))]
            jobs = [job(i, arrival=rng.randint(0, 20), execution=rng.randint(1, 12),
                        transfer=rng.randint(0, 3), deadline=rng.choice([0.0, rng.uniform(5, 30)]),
                        energy=rng.choice([0.0, rng.uniform(1, 20)]))
                    for i in range(rng.randint(1, 12))]
            # Half the worlds under the estimated transfer model, where the
            # duration depends on the satellite (the model of every reported number).
            estimated = trial % 2 == 1
            for s in sats:
                s.linkRate = rng.uniform(1.0, 5.0)
            for j in jobs:
                j.payload, j.linkDelay = rng.uniform(0.0, 10.0), rng.uniform(0.0, 1.0)
                # A delay per satellite, some without a link: in half the worlds of
                # each model (10 estimated, where the table is read, and 10 logged,
                # where it must be ignored).
                if trial % 4 in (0, 1):
                    j.linkDelays = [rng.choice([-1.0, rng.uniform(0.0, 4.0)]) for _ in sats]
            snap = snapshot(sats, jobs, rate=rng.choice([1.0, 0.5, 2.0]))
            for tie_break in (False, True):
                ev = online(earliestFreeTieBreak=tie_break, estimatedTransfer=estimated)
                rmax, emax = FitnessEvaluator.world_bounds(snap, estimated, True)
                for individual in pop:
                    plan = ev.schedule(individual, snap)
                    for j, s, start, end in plan:
                        if estimated and jobs[j].linkDelays:
                            self.assertGreaterEqual(jobs[j].linkDelays[s], 0.0)     # a real link
                        self.assertGreaterEqual(start, jobs[j].arrivalTime)
                        self.assertLessEqual(end - jobs[j].arrivalTime, rmax + 1e-9, (trial, j))
                    self.assertLessEqual(ev.evaluate_single(individual, snap)[2], emax + 1e-9, trial)

    def test_fixed_bound_fitness_stays_in_range(self):
        snap = snapshot([sat(0, slots=2, energy=40.0), sat(1, energy=25.0)],
                        [job(i, arrival=i, execution=5 + i, deadline=20.0) for i in range(8)])
        gp, pop = individuals([constant_tree()] * 6)
        ev = online(fixedBounds=True)
        ev.evaluate(pop, snap)
        for individual in pop:
            self.assertGreaterEqual(individual.fitness, -(ev.weightTime + ev.weightEnergy) - 1e-12)
            self.assertLessEqual(individual.fitness, ev.weightJobs + 1e-12)


class ChosenFitness(unittest.TestCase):
    """The fitness chosen for the online decoder (literature_notes.md section 19):
    fixed bounds, weights (0.60, 0.25, 0) for jobs, response time and energy."""

    W_C, W_R = 0.60, 0.25

    def world(self, reverse_energy=False):
        rng = random.Random(19)
        jobs = [job(i, arrival=i, execution=rng.randint(3, 12), energy=rng.uniform(1.0, 50.0))
                for i in range(14)]
        if reverse_energy:
            # The same energies on other jobs: Emax is unchanged, the energy of a
            # schedule that accepts only some of the jobs is not.
            for j, value in zip(jobs, [j.energy for j in reversed(jobs)]):
                j.energy = value
        for j in jobs:
            j.deadline = 1.5 * j.executionTime
        return snapshot([sat(i) for i in range(3)], jobs), jobs       # batteries never bind

    def scored(self, snap, weight_energy=0.0):
        trees = [constant_tree(), terminal("sat.completedTasks"),
                 unary(NodeType.NEG, terminal("sat.completedTasks")), terminal("sat.cpuBusyUntil")]
        gp, pop = individuals(trees)
        ev = online(fixedBounds=True)
        ev.weightJobs, ev.weightTime, ev.weightEnergy = self.W_C, self.W_R, weight_energy
        ev.evaluate(pop, snap)
        return gp, pop, ev

    def test_closed_form_and_range(self):
        # N f = (w_C + w_R) n - w_R sum(r_j / Rmax) - w_R N, from the schedule alone.
        snap, jobs = self.world()
        gp, pop, ev = self.scored(snap)
        rmax, _ = FitnessEvaluator.world_bounds(snap, False, True)
        for individual in pop:
            plan = ev.schedule(individual, snap)
            total = sum((end - jobs[j].arrivalTime) / rmax for j, s, start, end in plan)
            want = ((self.W_C + self.W_R) * len(plan) - self.W_R * total) / len(jobs) - self.W_R
            self.assertAlmostEqual(individual.fitness, want, places=12)
            c = len(plan) / len(jobs)
            # w_C C - w_R  <=  f  <=  (w_C + w_R) C - w_R: an accepted job never costs fitness.
            self.assertGreaterEqual(individual.fitness, self.W_C * c - self.W_R - 1e-12)
            self.assertLessEqual(individual.fitness, (self.W_C + self.W_R) * c - self.W_R + 1e-12)

    def test_the_jobs_energy_does_not_enter(self):
        snap, jobs = self.world()
        moved, _ = self.world(reverse_energy=True)
        _g1, pop, ev = self.scored(snap)
        _g2, other, _ = self.scored(moved)
        # The premise: some jobs are rejected, so moving the energies between jobs
        # changes the energy of the schedule.
        self.assertTrue(all(0 < len(ev.schedule(i, snap)) < len(jobs) for i in pop))
        self.assertEqual([i.fitness for i in pop], [i.fitness for i in other])
        # Control: with an energy term the same change moves the fitness.
        _g3, with_e, _ = self.scored(snap, weight_energy=0.15)
        _g4, with_e_moved, _ = self.scored(moved, weight_energy=0.15)
        self.assertTrue(any(abs(a.fitness - b.fitness) > 1e-6 for a, b in zip(with_e, with_e_moved)))


def est_sat(i, rate=1.0, **options):
    s = sat(i, **options)
    s.linkRate = rate
    return s


def est_job(i, delays=None, payload=0.0, delay=0.0, **options):
    j = job(i, **options)
    j.payload, j.linkDelay = payload, delay
    if delays is not None:
        j.linkDelays = delays
    return j


class PairDelay(unittest.TestCase):
    """A propagation delay per (job, satellite) pair, and pairs without a link
    (Job.linkDelays; thesis/literature_notes.md section 18).  Read only under
    the estimated transfer model."""

    def plan(self, sats, jobs, tree=None, **options):
        _, pop = individuals([tree or constant_tree()])
        return online(estimatedTransfer=True, **options).schedule(pop[0], snapshot(sats, jobs))

    def test_empty_by_default(self):
        self.assertEqual(list(job(0).linkDelays), [])

    def test_each_satellite_has_its_own_delay(self):
        # Execution 10, delays 5 and 2: the job ends at 15 on satellite 0 and at
        # 12 on satellite 1.  With a deadline of 13 only satellite 1 can take it.
        got = self.plan([est_sat(0), est_sat(1)], [est_job(0, delays=[5.0, 2.0], deadline=13.0)])
        self.assertEqual(got, [(0, 1, 0.0, 12.0)])

    def test_the_table_replaces_the_job_delay(self):
        got = self.plan([est_sat(0)], [est_job(0, delays=[3.0], delay=100.0)])
        self.assertEqual(got[0][3], 13.0)

    def test_a_pair_without_a_link_is_never_offered(self):
        # Equal scores go to the lowest index, satellite 0, but it has no link.
        got = self.plan([est_sat(0), est_sat(1)], [est_job(0, delays=[-1.0, 1.0])])
        self.assertEqual(got, [(0, 1, 0.0, 11.0)])

    def test_a_job_with_no_link_at_all_is_rejected(self):
        got = self.plan([est_sat(0), est_sat(1)],
                        [est_job(0, delays=[-1.0, -1.0]), est_job(1, delays=[0.0, -1.0])])
        self.assertEqual([g[0] for g in got], [1])

    def test_the_transfer_estimate_terminal_reads_the_pair(self):
        # Score = -(payload / rate + delay): the nearer satellite wins.
        nearest = binary(NodeType.SUB, constant_tree(), terminal("pair.transferEstimate"))
        got = self.plan([est_sat(0), est_sat(1)], [est_job(0, delays=[5.0, 2.0])], tree=nearest)
        self.assertEqual(got[0][1], 1)

    def test_the_logged_model_ignores_the_table(self):
        _, pop = individuals([constant_tree()])
        snap = snapshot([est_sat(0)], [est_job(0, delays=[-1.0])])
        self.assertEqual(online().schedule(pop[0], snap), [(0, 0, 0.0, 10.0)])

    def test_the_batch_decoder_skips_pairs_without_a_link(self):
        _, pop = individuals([constant_tree()])
        ev = FitnessEvaluator(REG)
        ev.estimatedTransfer = True
        snap = snapshot([est_sat(0), est_sat(1)],
                        [est_job(0, delays=[-1.0, 2.0]), est_job(1, delays=[-1.0, -1.0])])
        plan = ev.schedule(pop[0], snap)
        self.assertEqual([(j, s) for j, s, _, _ in plan], [(0, 1)])
        self.assertEqual(plan[0][3] - plan[0][2], 12.0)
        self.assertEqual(ev.evaluate_single(pop[0], snap)[0], 0.5)

    def test_the_bounds_leave_out_pairs_without_a_link(self):
        # Satellite 1 is slow (990 units of transfer), satellite 0 fast (0.99).
        sats = [est_sat(0, rate=1000.0), est_sat(1, rate=1.0)]
        both = snapshot(sats, [est_job(0, delays=[0.0, 0.0], payload=990.0)])
        cut = snapshot(sats, [est_job(0, delays=[0.0, -1.0], payload=990.0)])
        none = snapshot(sats, [est_job(0, delays=[-1.0, -1.0], payload=990.0)])
        for is_online in (True, False):
            self.assertAlmostEqual(FitnessEvaluator.world_bounds(both, True, is_online)[0], 1000.0)
            self.assertAlmostEqual(FitnessEvaluator.world_bounds(cut, True, is_online)[0], 10.99)
            self.assertEqual(FitnessEvaluator.world_bounds(none, True, is_online), (0.0, 0.0))

    def refused(self, sats, jobs):
        _, pop = individuals([constant_tree()])
        with self.assertRaises(ValueError):
            online(estimatedTransfer=True).evaluate_single(pop[0], snapshot(sats, jobs))

    def test_a_table_of_the_wrong_size_is_refused(self):
        self.refused([est_sat(0), est_sat(1)], [est_job(0, delays=[1.0])])

    def test_the_table_is_indexed_by_satellite_id(self):
        # Satellite ids must be their positions in the snapshot.
        self.refused([est_sat(1), est_sat(0)], [est_job(0, delays=[1.0, 1.0])])

    def test_nan_and_infinity_are_refused(self):
        self.refused([est_sat(0)], [est_job(0, delays=[math.nan])])
        self.refused([est_sat(0)], [est_job(0, delays=[math.inf])])
        self.refused([est_sat(0)], [est_job(0, delays=[-math.inf])])


class BatchDecoderUnchanged(unittest.TestCase):
    def test_the_new_fields_do_not_reach_the_batch_decoder(self):
        plain = [make_job(i, arrival=i, execution=4 + i) for i in range(6)]
        loaded = [job(i, arrival=i, execution=4 + i, deadline=1.0, energy=999.0) for i in range(6)]
        sats_a = [make_sat(0, energy=30.0), make_sat(1, energy=30.0)]
        sats_b = [sat(0, slots=5, energy=30.0), sat(1, slots=5, energy=30.0)]
        _, pop = individuals([unary(NodeType.NEG, terminal("job.executionTime"))])
        ev = FitnessEvaluator(REG)
        self.assertEqual(ev.evaluate_single(pop[0], SimulationSnapshot(5.0, sats_a, plain)),
                         ev.evaluate_single(pop[0], SimulationSnapshot(5.0, sats_b, loaded)))

    def test_schedule_matches_evaluate_single(self):
        snap = SimulationSnapshot(3.0, [make_sat(0), make_sat(1)],
                                  [make_job(i, arrival=i) for i in range(4)])
        _, pop = individuals([unary(NodeType.NEG, terminal("job.arrivalTime"))])
        ev = FitnessEvaluator(REG)
        plan = ev.schedule(pop[0], snap)
        comp, resp, _ = ev.evaluate_single(pop[0], snap)
        self.assertEqual(len(plan) / 4, comp)
        self.assertTrue(math.isclose(sum(end - snap.jobs[j].arrivalTime for j, _, _, end in plan) / len(plan),
                                     resp))


if __name__ == "__main__":
    unittest.main()
