"""Tests for the real-units loader (data_processing/real_units.py).

The loader reads the physical values of the trace instead of rescaling them
(thesis/literature_notes.md section 17).  The small worlds are written by the
tests themselves; the last class needs data/realistic and is skipped without it.
"""
import csv
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))

from data_processing import real_units as ru  # noqa: E402

RHO = 5000.0            # joules per second of CPU in the hand-made log
COLUMNS = ["Task ID", "Task Type", "Status", "Arrival Time (System)", "End Time", "Execution time",
           "Server Name", "Num Hops", "Num Hops Routing", "transfer_time", "Image_Size_MB",
           "Energy_CPU [J]", "Energy_NET [J]", "Energy_TOTAL [J]", "Remaining_energy [J]",
           "Arrival Time (Normalized)"]


def completed(task, arrival, cpu_s, server, remaining, wait_s=0.0, size=0.0, start=100.0):
    """A completed row: 'Execution time' = wait + CPU, energy = rho * CPU."""
    return [task, "CPU_Intensive", "Completed", start + arrival, start + arrival + wait_s + cpu_s,
            wait_s + cpu_s, server, 1, 2,
            0.004, size, RHO * cpu_s, 0.0, RHO * cpu_s, remaining, arrival]


def rejected(task, arrival, cpu_s, server, remaining, size=0.0, start=100.0):
    """A rejected row: 'Execution time' is the bare CPU demand, energy 0."""
    return [task, "Generic_Service", "Rejected", start + arrival, "N/A", cpu_s, server, 0, "N/A",
            0.0, size, 0.0, 0.0, 0.0, remaining, arrival]


def write_world(folder, rows, name="world_000.csv", columns=COLUMNS):
    path = Path(folder) / name
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        writer.writerows(rows)
    return str(path)


def write_visibility(folder, rows):
    path = Path(folder) / "visibility.csv"
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Run", "Time", "Server Name", "Elevation [deg]", "In dome", "Sunset [s]",
                         "Access point", "Slant range [km]"])
        writer.writerows(rows)
    return path


def write_geometry(folder, positions, entries):
    """positions: (time, server, x, y, z) in km; entries: (task id, access point)."""
    with (Path(folder) / "positions.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Run", "Time", "Server Name", "X [km]", "Y [km]", "Z [km]"])
        writer.writerows([0] + list(row) for row in positions)
    with (Path(folder) / "entry_points.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Task ID", "Entry Server"])
        writer.writerows(entries)
    return ru.Geometry.load(Path(folder) / "positions.csv", Path(folder) / "entry_points.csv")


class Loader(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        # A waits 0 s for 0.2 s of CPU; B waited 0.3 s for 0.1 s of CPU.
        self.path = write_world(self.tmp.name, [
            completed(1, 0.0, 0.2, "A", remaining=9000.0),
            completed(2, 1.5, 0.1, "B", remaining=400.0, wait_s=0.3, size=215.0),
            rejected(3, 2.0, 0.05, "B", remaining=7.0, size=21.5),
            completed(4, 3.0, 0.4, "A", remaining=7000.0),
        ])

    def load(self, **kw):
        return ru.load_real_world(self.path, cpu_power_w=RHO, **kw)

    def test_cpu_power_is_the_largest_energy_per_second(self):
        # Row 1 did not wait: 1000 J / 0.2 s = 5000.  Row 2 waited: 500 / 0.4 = 1250.
        self.assertAlmostEqual(ru.estimate_cpu_power_w([self.path]), RHO)

    def test_times_are_milliseconds_from_the_first_arrival(self):
        world = self.load()
        self.assertEqual([j.arrivalTime for j in world.jobs], [0, 1500, 2000, 3000])
        self.assertEqual(world.minute, 3000.0)
        self.assertEqual(world.start_s, 100.0)

    def test_cpu_demand_of_a_completed_task_comes_from_its_energy(self):
        # Job 1 logged "Execution time" 0.4 s (0.3 s of it waiting): the demand is 0.1 s.
        world = self.load()
        self.assertEqual([j.executionTime for j in world.jobs], [200, 100, 50, 400])

    def test_deadline_is_eq_6_2(self):
        # D = 1.1 (c + size / 2150): job 1 has size 215 MB, so c_net = 0.1 s.
        world = self.load()
        self.assertAlmostEqual(world.jobs[0].deadline, 1.1 * 200.0)
        self.assertAlmostEqual(world.jobs[1].deadline, 1.1 * (100.0 + 100.0))
        self.assertAlmostEqual(world.jobs[2].deadline, 1.1 * (50.0 + 10.0))

    def test_energy_is_the_logged_joules_or_eq_6_3(self):
        world = self.load()
        self.assertAlmostEqual(world.jobs[0].energy, 1000.0)                  # logged
        self.assertAlmostEqual(world.jobs[2].energy, RHO * 0.05 + 1.0 * 0.01)  # rho c + P c_net
        self.assertAlmostEqual(world.energy_rate, RHO / 1000.0)

    def test_payload_gives_a_transfer_time_in_milliseconds(self):
        world = self.load(seed=1)
        job, sat = world.jobs[1], next(s for s in world.satellites if s.name == "B")
        self.assertTrue(2150.0 <= sat.linkRate <= 3125.0)
        self.assertAlmostEqual(job.payload / sat.linkRate, 215.0 / sat.linkRate * 1000.0)
        self.assertAlmostEqual(job.linkDelay, 659.0 / 299792.458 * 1000.0)

    def test_battery_is_the_value_before_the_first_completed_task(self):
        # A: max(9000 + 1000, 7000 + 2000) = 10000.  B: 400 + 500 = 900; its
        # rejected row (7 J, written at the end of the run) is not used.
        world = self.load()
        battery = {s.name: s.remainingEnergy for s in world.satellites}
        self.assertEqual(battery, {"A": 10000.0, "B": 900.0})

    def test_a_server_with_only_rejected_rows_keeps_that_value(self):
        path = write_world(self.tmp.name, [rejected(1, 0.0, 0.05, "C", remaining=12.0),
                                           rejected(2, 1.0, 0.05, "C", remaining=30.0)], "w1.csv")
        world = ru.load_real_world(path, cpu_power_w=RHO)
        self.assertEqual(world.satellites[0].remainingEnergy, 30.0)

    def test_satellites_are_ordered_by_name(self):
        # Not by how often the original run used them: B has more rows here.
        path = write_world(self.tmp.name, [completed(1, 0.0, 0.1, "B", remaining=900.0),
                                           completed(2, 1.0, 0.1, "B", remaining=400.0),
                                           completed(3, 2.0, 0.1, "A", remaining=900.0)], "order.csv")
        self.assertEqual([s.name for s in ru.load_real_world(path, cpu_power_w=RHO).satellites],
                         ["A", "B"])

    def test_durations_are_whole_milliseconds_and_the_deadline_follows(self):
        # 0.3 ms of CPU becomes 1 ms, and the deadline is 1.1 times THAT.
        path = write_world(self.tmp.name, [rejected(1, 0.0, 0.0003, "A", remaining=50.0)], "tiny.csv")
        job = ru.load_real_world(path, cpu_power_w=RHO).jobs[0]
        self.assertEqual(job.executionTime, 1)
        self.assertAlmostEqual(job.deadline, 1.1)

    def test_link_delay_can_be_set(self):
        self.assertEqual(self.load(link_delay_s=0.0).jobs[0].linkDelay, 0.0)
        self.assertAlmostEqual(self.load(link_delay_s=0.001).jobs[0].linkDelay, 1.0)

    def test_satellites_have_five_slots_and_nothing_invented(self):
        world = self.load()
        for s in world.satellites:
            self.assertEqual(s.cpuSlots, 5)
            self.assertEqual((s.latency, s.networkCapacity, s.cpuBusyUntil), (0.0, 0.0, 0.0))
            self.assertEqual(s.bandwidth, s.linkRate)
        for j in world.jobs:
            self.assertEqual((j.ram, j.disk), (0.0, 0.0))
        self.assertEqual([j.imageSize for j in world.jobs], [0.0, 215.0, 21.5, 0.0])

    def test_without_a_visibility_file_the_sunset_is_not_modelled(self):
        self.assertTrue(all(math.isinf(s.operationalUntil) for s in self.load().satellites))

    def test_sunset_from_the_visibility_file(self):
        # The world starts at trace second 100 and ends at 103.  A is in the dome
        # at 100 with 40 s left.  B enters at 102 with 150 s left.
        path = write_visibility(self.tmp.name, [
            [0, 98.0, "A", 55.0, "True", 42, "False", 500.0],
            [0, 100.0, "A", 56.0, "True", 40, "True", 495.0],
            [0, 100.0, "B", 39.0, "False", 0, "False", 700.0],
            [0, 102.0, "B", 40.5, "True", 150, "False", 690.0],
        ])
        world = self.load(visibility=ru.Visibility.load(path))
        sats = {s.name: s for s in world.satellites}
        self.assertEqual(sats["A"].operationalUntil, 40000.0)
        self.assertEqual(sats["B"].operationalUntil, 152000.0)
        # A is inside from the start; B enters at 102 and can run nothing before:
        # its slots are free from 2000 ms on.
        self.assertEqual((sats["A"].cpuBusyUntil, sats["B"].cpuBusyUntil), (0.0, 2000.0))
        self.assertEqual((sats["A"].elevationAngle, sats["A"].isAccessPoint), (56.0, True))
        self.assertEqual((sats["B"].elevationAngle, sats["B"].isAccessPoint), (39.0, False))

    def test_a_satellite_that_is_never_in_the_dome_cannot_run_anything(self):
        path = write_visibility(self.tmp.name, [[0, 100.0, "A", 30.0, "False", 0, "False", 800.0],
                                                [0, 200.0, "A", 50.0, "True", 90, "False", 600.0]])
        world = self.load(visibility=ru.Visibility.load(path))
        sats = {s.name: s for s in world.satellites}
        self.assertEqual(sats["A"].operationalUntil, 0.0)     # in the dome only after the world
        self.assertEqual(sats["B"].operationalUntil, 0.0)     # not in the file at all

    def test_visibility_is_found_next_to_the_worlds_directory(self):
        worlds = Path(self.tmp.name) / "worlds"
        worlds.mkdir()
        self.assertIsNone(ru.Visibility.for_worlds_dir(str(worlds)))
        write_visibility(self.tmp.name, [[0, 100.0, "A", 56.0, "True", 40, "False", 495.0]])
        self.assertIsNotNone(ru.Visibility.for_worlds_dir(str(worlds)))

    def test_limit_keeps_the_first_rows(self):
        world = ru.load_real_world(self.path, limit=2, cpu_power_w=RHO)
        self.assertEqual(len(world.jobs), 2)
        self.assertEqual(world.minute, 1500.0)

    def test_a_log_without_energy_columns_is_refused(self):
        drop = COLUMNS.index("Energy_CPU [J]")
        short = [c for c in COLUMNS if c != "Energy_CPU [J]"]
        row = completed(1, 0.0, 0.2, "A", remaining=9000.0)
        path = write_world(self.tmp.name, [row[:drop] + row[drop + 1:]], "bad.csv", short)
        with self.assertRaises(ru.RealUnitsError) as caught:
            ru.load_real_world(path, cpu_power_w=RHO)
        self.assertIn("Energy_CPU [J]", str(caught.exception))

    def test_the_world_runs_in_both_decoders(self):
        from scheduler import FitnessEvaluator, SimulationSnapshot
        from test_online_decoder import constant_tree, individuals
        from test_paper_features import REG
        world = self.load(seed=1)
        snap = SimulationSnapshot(world.minute, world.satellites, world.jobs, world.energy_rate)
        _, pop = individuals([constant_tree()])
        link = {s.id: s.linkRate for s in world.satellites}

        def duration(job, sat_id):                      # ms, estimated transfer model
            return job.executionTime + job.payload / link[sat_id] + job.linkDelay

        online = FitnessEvaluator(REG)
        online.onlineDecoder = online.estimatedTransfer = True
        plan = online.schedule(pop[0], snap)
        # Light load, five slots: every job starts when it arrives and meets its deadline.
        self.assertEqual(sorted(p[0] for p in plan), [0, 1, 2, 3])
        for j, s, start, end in plan:
            self.assertEqual(start, world.jobs[j].arrivalTime)
            self.assertAlmostEqual(end - start, duration(world.jobs[j], s))
            self.assertLessEqual(end - start, world.jobs[j].deadline)
        comp, resp, energy = online.evaluate_single(pop[0], snap)
        self.assertEqual(comp, 1.0)
        # The online decoder charges the joules of the log (Job.energy) ...
        self.assertAlmostEqual(energy, 1000.0 + 500.0 + (RHO * 0.05 + 0.01) + 2000.0)

        batch = FitnessEvaluator(REG)
        batch.estimatedTransfer = True
        comp_b, resp_b, energy_b = batch.evaluate_single(pop[0], snap)
        self.assertEqual(comp_b, 1.0)
        # ... the batch decoder charges rate * duration, and starts every job at the
        # last arrival (3000 ms), so its responses contain the waiting for the window.
        self.assertGreater(energy_b, energy)
        self.assertGreater(resp_b, resp + 1000.0)

    def test_a_tight_deadline_is_enforced_only_online(self):
        from scheduler import FitnessEvaluator, SimulationSnapshot
        from test_online_decoder import constant_tree, individuals
        from test_paper_features import REG
        world = self.load(seed=1)
        world.jobs[3].deadline = 100.0                  # its CPU demand alone is 400 ms
        snap = SimulationSnapshot(world.minute, world.satellites, world.jobs, world.energy_rate)
        _, pop = individuals([constant_tree()])
        online = FitnessEvaluator(REG)
        online.onlineDecoder = online.estimatedTransfer = True
        self.assertEqual(online.evaluate_single(pop[0], snap)[0], 0.75)
        batch = FitnessEvaluator(REG)
        batch.estimatedTransfer = True
        self.assertEqual(batch.evaluate_single(pop[0], snap)[0], 1.0)


class PairDelay(unittest.TestCase):
    """The propagation delay of a (job, satellite) pair from the satellites'
    positions (literature_notes.md section 18)."""

    C = 299792.458              # km/s

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.worlds = Path(self.tmp.name) / "worlds"
        self.worlds.mkdir()
        # Task 1 enters at A (t = 100.0), task 2 at A (t = 102.5), task 3 at B (t = 103.0).
        self.path = write_world(self.worlds, [
            completed(1, 0.0, 0.2, "B", remaining=9000.0),
            rejected(2, 2.5, 0.05, "A", remaining=7.0),
            completed(3, 3.0, 0.1, "C", remaining=500.0),
        ])
        # Positions are held for 2 s.  At 100: B is 300 km from A, C is not in
        # the network.  At 102: B is 400 km from A, C 700 km from A and 300 from B.
        self.geometry = write_geometry(self.tmp.name, [
            (100.0, "A", 0.0, 0.0, 0.0), (100.0, "B", 300.0, 0.0, 0.0),
            (102.0, "A", 0.0, 0.0, 0.0), (102.0, "B", 0.0, 400.0, 0.0), (102.0, "C", 0.0, 700.0, 0.0),
        ], [(1, "A"), (2, "A"), (3, "B")])

    def delays(self, **kw):
        world = ru.load_real_world(self.path, cpu_power_w=RHO, geometry=self.geometry, **kw)
        self.assertEqual([s.name for s in world.satellites], ["A", "B", "C"])
        self.assertEqual([s.id for s in world.satellites], [0, 1, 2])
        return [list(j.linkDelays) for j in world.jobs]

    def ms(self, km):
        return km / self.C * 1000.0

    def assert_delays(self, got, expected):
        for row, want in zip(got, expected):
            self.assertEqual(len(row), len(want))
            for value, target in zip(row, want):
                self.assertAlmostEqual(value, target, places=9)

    def test_distance_is_taken_at_the_update_in_force(self):
        self.assertEqual(self.geometry.distance_km("A", "B", 101.9), 300.0)
        self.assertEqual(self.geometry.distance_km("A", "B", 102.0), 400.0)
        self.assertIsNone(self.geometry.distance_km("A", "C", 100.5))      # C not in the network
        self.assertEqual(self.geometry.entry(3), "B")
        self.assertIsNone(self.geometry.entry(99))

    def test_neighbours_of_the_access_point(self):
        # No link: the access point itself, a satellite 700 km away, one not in the network.
        self.assert_delays(self.delays(), [[-1.0, self.ms(300), -1.0],
                                           [-1.0, self.ms(400), -1.0],
                                           [self.ms(400), -1.0, self.ms(300)]])

    def test_with_the_access_point_itself(self):
        self.assert_delays(self.delays(reach="with_access_point"),
                           [[0.0, self.ms(300), -1.0],
                            [0.0, self.ms(400), -1.0],
                            [self.ms(400), 0.0, self.ms(300)]])

    def test_every_satellite(self):
        # Beyond the range the straight line still counts; "not in the network" does not.
        self.assert_delays(self.delays(reach="all"),
                           [[0.0, self.ms(300), -1.0],
                            [0.0, self.ms(400), self.ms(700)],
                            [self.ms(400), 0.0, self.ms(300)]])

    def test_the_range_limit_is_strict(self):
        geometry = write_geometry(self.tmp.name, [
            (100.0, "A", 0.0, 0.0, 0.0), (100.0, "B", 659.0, 0.0, 0.0),
            (102.0, "A", 0.0, 0.0, 0.0), (102.0, "B", 658.999, 0.0, 0.0), (102.0, "C", 0.0, 1.0, 0.0),
        ], [(1, "A"), (2, "A"), (3, "B")])
        self.assertEqual(geometry.link_delays_ms(1, 100.0, ["B"]), [-1.0])
        self.assertAlmostEqual(geometry.link_delays_ms(2, 102.0, ["B"])[0], self.ms(658.999))

    def test_a_constant_delay_when_asked_or_without_geometry(self):
        world = ru.load_real_world(self.path, cpu_power_w=RHO, geometry=self.geometry,
                                   link_delay_s=0.001)
        self.assertEqual([list(j.linkDelays) for j in world.jobs], [[], [], []])
        self.assertAlmostEqual(world.jobs[0].linkDelay, 1.0)
        self.assertEqual(world.delay_model, "constant")
        plain = ru.load_real_world(self.path, cpu_power_w=RHO)
        self.assertEqual(list(plain.jobs[0].linkDelays), [])
        self.assertAlmostEqual(plain.jobs[0].linkDelay, 659.0 / self.C * 1000.0)

    def test_the_world_says_which_model_it_has(self):
        world = ru.load_real_world(self.path, cpu_power_w=RHO, geometry=self.geometry)
        self.assertEqual(world.delay_model, "geometry/neighbours")
        self.assertEqual([j.linkDelay for j in world.jobs], [0.0, 0.0, 0.0])

    def test_a_task_without_an_access_point_is_an_error(self):
        geometry = write_geometry(self.tmp.name, [(100.0, "A", 0.0, 0.0, 0.0)], [(1, "A")])
        with self.assertRaises(ru.RealUnitsError):
            ru.load_real_world(self.path, cpu_power_w=RHO, geometry=geometry)

    def test_an_access_point_without_a_position_is_an_error(self):
        # Task 3 enters at B, but the file has no position for B at that update:
        # it does not belong to these worlds.  Silently "no link" would hide it.
        geometry = write_geometry(self.tmp.name, [
            (100.0, "A", 0.0, 0.0, 0.0), (100.0, "B", 300.0, 0.0, 0.0),
            (102.0, "A", 0.0, 0.0, 0.0), (102.0, "C", 0.0, 700.0, 0.0),
        ], [(1, "A"), (2, "A"), (3, "B")])
        with self.assertRaises(ru.RealUnitsError):
            ru.load_real_world(self.path, cpu_power_w=RHO, geometry=geometry)

    def test_updates_need_not_fall_on_multiples_of_the_step(self):
        # A run that starts at 101.0 has its updates at 101, 103, ...
        geometry = write_geometry(self.tmp.name, [
            (101.0, "A", 0.0, 0.0, 0.0), (101.0, "B", 300.0, 0.0, 0.0),
            (103.0, "A", 0.0, 0.0, 0.0), (103.0, "B", 400.0, 0.0, 0.0),
        ], [(1, "A")])
        self.assertEqual(geometry.update_time(102.9), 101.0)
        self.assertEqual(geometry.distance_km("A", "B", 102.9), 300.0)
        self.assertEqual(geometry.distance_km("A", "B", 103.0), 400.0)
        self.assertIsNone(geometry.update_time(100.0))
        self.assertIsNone(geometry.distance_km("A", "B", 100.0))
        self.assertEqual(sorted(geometry.positions_at(104.0)), ["A", "B"])

    def test_dome_membership_at_an_update(self):
        path = write_visibility(self.tmp.name, [
            (0, 100.0, "A", 55.0, True, 40, True, 600.0),
            (0, 100.0, "B", 30.0, False, 0, False, 900.0),
            (0, 102.0, "A", 41.0, True, 0, False, 800.0),
        ])
        visibility = ru.Visibility.load(path)
        self.assertTrue(visibility.in_dome("A", 100.0))
        self.assertFalse(visibility.in_dome("B", 100.0))        # buffer zone
        self.assertFalse(visibility.in_dome("A", 102.0))        # leaving: no time left
        self.assertFalse(visibility.in_dome("A", 101.0))        # no sample at that time
        self.assertFalse(visibility.in_dome("Z", 100.0))

    def test_an_unknown_reach_is_refused(self):
        with self.assertRaises(ru.RealUnitsError):
            ru.load_real_world(self.path, cpu_power_w=RHO, geometry=self.geometry, reach="far")

    def test_the_files_are_found_next_to_the_worlds_directory(self):
        self.assertIsNotNone(ru.Geometry.for_worlds_dir(str(self.worlds)))
        worlds = ru.load_real_worlds([self.path], worlds_dir=str(self.worlds), seeds=[1])
        self.assertEqual(worlds[0].delay_model, "geometry/neighbours")
        constant = ru.load_real_worlds([self.path], worlds_dir=str(self.worlds), seeds=[1],
                                       link_delay_s=0.0)
        self.assertEqual(constant[0].delay_model, "constant")
        os.remove(Path(self.tmp.name) / "entry_points.csv")
        self.assertIsNone(ru.Geometry.for_worlds_dir(str(self.worlds)))

    def test_the_decoder_only_uses_real_links(self):
        from scheduler import FitnessEvaluator, SchedulerGP, SimulationSnapshot
        from test_paper_features import REG
        world = ru.load_real_world(self.path, cpu_power_w=RHO, geometry=self.geometry, seed=1)
        snap = SimulationSnapshot(world.minute, world.satellites, world.jobs, world.energy_rate)
        gp = SchedulerGP([], [], seed=1)
        gp.initialize(populationSize=6, crossoverRate=0.8, mutationRate=0.08, maxDepth=3)
        ev = FitnessEvaluator(REG)
        ev.onlineDecoder = ev.estimatedTransfer = True
        for individual in gp.getPopulation():
            plan = ev.schedule(individual, snap)
            self.assertTrue(plan)
            for j, s, start, end in plan:
                delay = world.jobs[j].linkDelays[s]
                self.assertGreaterEqual(delay, 0.0)
                self.assertAlmostEqual(end - start, world.jobs[j].executionTime
                                       + world.jobs[j].payload / world.satellites[s].linkRate + delay)
        self.assertEqual(ru.pair_delay(world.jobs[0], world.satellites[1]), world.jobs[0].linkDelays[1])
        self.assertIsNone(ru.pair_delay(world.jobs[0], world.satellites[0]))


class Batteries(unittest.TestCase):
    """The battery at the start of a window is reconstructed from the whole run
    (BatteryTimeline), never read from the end of the run."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        # One run, three windows of 10 s starting at 100, 110, 120.
        #   A completes in windows 0 and 2 only; in window 1 it has a rejected
        #   row, which the simulator stamps with A's END-OF-RUN battery (6500).
        #   C never completes anything: its battery is 80 throughout.
        self.paths = [
            write_world(self.tmp.name, [completed(1, 0.0, 0.2, "A", remaining=9000.0)],
                        "world_000.csv"),
            write_world(self.tmp.name, [rejected(2, 0.0, 0.05, "A", remaining=6500.0, start=110.0),
                                        rejected(3, 1.0, 0.05, "C", remaining=80.0, start=110.0)],
                        "world_001.csv"),
            write_world(self.tmp.name, [completed(4, 0.0, 0.5, "A", remaining=6500.0, start=120.0)],
                        "world_002.csv"),
        ]
        self.timeline = ru.BatteryTimeline.from_worlds(self.paths)

    def test_before_the_first_completion(self):
        self.assertEqual(self.timeline.at("A", 100.0), (10000.0, "before"))

    def test_after_the_last_completion(self):
        # At 110 A holds what its completion at 100.2 left, not the 6500 of the end.
        self.assertEqual(self.timeline.at("A", 110.0), (9000.0, "after"))
        self.assertEqual(self.timeline.at("A", 125.0), (6500.0, "after"))

    def test_a_server_that_never_completes_keeps_its_logged_value(self):
        self.assertEqual(self.timeline.at("C", 110.0), (80.0, "idle"))
        self.assertEqual(self.timeline.at("nobody", 110.0), (None, "unknown"))

    def test_energy_of_tasks_in_progress(self):
        # A's second task arrives at 120 and ends at 120.5 (2500 J of CPU):
        # at 120.2 it is in progress and at() has not subtracted it.
        self.assertEqual(self.timeline.at("A", 120.2), (9000.0, "after"))
        self.assertAlmostEqual(self.timeline.in_progress("A", 120.2), 2500.0)
        self.assertEqual(self.timeline.in_progress("A", 119.0), 0.0)
        self.assertEqual(self.timeline.in_progress("A", 121.0), 0.0)
        self.assertEqual(self.timeline.in_progress("C", 110.0), 0.0)

    def test_the_loader_uses_the_timeline(self):
        world = ru.load_real_world(self.paths[1], cpu_power_w=RHO, batteries=self.timeline)
        self.assertEqual({s.name: s.remainingEnergy for s in world.satellites},
                         {"A": 9000.0, "C": 80.0})
        # Without the data set's timeline only this file is known: A has no
        # completion in it, so the loader can do no better than the logged value.
        alone = ru.load_real_world(self.paths[1], cpu_power_w=RHO)
        self.assertEqual({s.name: s.remainingEnergy for s in alone.satellites},
                         {"A": 6500.0, "C": 80.0})
        worlds = ru.load_real_worlds(self.paths)
        self.assertEqual(worlds[1].satellites[0].remainingEnergy, 9000.0)

    def test_a_new_run_resets_the_battery(self):
        # Second run from 400 on: A is full again (9950 + 50 before its first task).
        later = write_world(self.tmp.name, [completed(5, 0.0, 0.01, "A", remaining=9950.0, start=400.0),
                                            completed(6, 5.0, 0.01, "A", remaining=9900.0, start=400.0)],
                            "world_003.csv")
        paths = self.paths + [later]
        given = ru.BatteryTimeline.from_worlds(paths, run_starts=[100.0, 400.0])
        self.assertEqual(given.at("A", 400.0), (10000.0, "before"))
        self.assertEqual(given.at("A", 399.0), (6500.0, "after"))
        self.assertEqual(given.at("C", 402.0), (None, "unknown"))      # C has no row in run 2
        # Without run starts the reset is found where the battery goes up.
        found = ru.BatteryTimeline.from_worlds(paths)
        self.assertEqual(len(found.run_starts), 1)
        self.assertEqual(found.at("A", 400.0), (10000.0, "before"))
        self.assertEqual(found.at("A", 403.0), (9950.0, "after"))
        self.assertEqual(found.at("A", 115.0), (9000.0, "after"))
        # The boundary is placed just after A's last completion of the first run
        # (120.5), the only evidence there is: later instants of that run are
        # read as the next run.  The visibility file gives the exact starts.
        self.assertTrue(120.5 < found.run_starts[0] < 120.6)


class DomeSatellites(unittest.TestCase):
    """satellites="dome": the satellites of a world come from the visibility
    file, not from the rows (literature_notes.md section 22)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        # The world runs from trace second 100 to 103 and names A and B.
        self.path = write_world(self.tmp.name, [
            completed(1, 0.0, 0.2, "A", remaining=9000.0),
            completed(2, 1.5, 0.1, "B", remaining=400.0, wait_s=0.3, size=215.0),
            rejected(3, 2.0, 0.05, "B", remaining=7.0, size=21.5),
            completed(4, 3.0, 0.4, "A", remaining=7000.0),
        ])
        # A: in the dome from the start.  B: named by the log, never in the dome.
        # C: in the dome, never named.  D: enters at 102, never named.
        # E: in the dome only after the world.
        self.rows = [
            [0, 100.0, "A", 56.0, "True", 40, "True", 495.0],
            [0, 100.0, "B", 20.0, "False", 0, "False", 900.0],
            [0, 102.0, "B", 21.0, "False", 0, "False", 890.0],
            [0, 100.0, "C", 61.0, "True", 90, "False", 480.0],
            [0, 100.0, "D", 39.0, "False", 0, "False", 700.0],
            [0, 102.0, "D", 40.5, "True", 150, "False", 690.0],
            [0, 100.0, "E", 30.0, "False", 0, "False", 800.0],
            [0, 200.0, "E", 50.0, "True", 90, "False", 600.0],
        ]
        self.visibility = ru.Visibility.load(write_visibility(self.tmp.name, self.rows))

    def load(self, **kw):
        kw.setdefault("visibility", self.visibility)
        kw.setdefault("batteries", ru.BatteryTimeline.from_worlds([self.path]))
        return ru.load_real_world(self.path, cpu_power_w=RHO, **kw)

    def test_without_the_data_set_s_timeline_there_is_a_warning(self):
        with self.assertWarns(RuntimeWarning):
            ru.load_real_world(self.path, cpu_power_w=RHO, visibility=self.visibility,
                               satellites="dome")

    def test_a_satellite_drained_in_an_earlier_window_keeps_its_battery(self):
        # One run, two windows.  Window 0 (trace second 100) drains D; window 1
        # (110) names only A.  D is in view in window 1: it is in the set with
        # the 30 J the log gives it, not with a full battery.  N is named by no
        # row of the run: it gets the largest battery the log shows.
        first = write_world(self.tmp.name, [completed(1, 0.0, 0.2, "D", remaining=30.0)], "w0.csv")
        second = write_world(self.tmp.name,
                             [completed(2, 0.0, 0.2, "A", remaining=9000.0, start=110.0)], "w1.csv")
        visibility = ru.Visibility.load(write_visibility(self.tmp.name, [
            [0, 100.0, "D", 60.0, "True", 300, "False", 480.0],
            [0, 110.0, "D", 60.0, "True", 290, "False", 480.0],
            [0, 110.0, "A", 56.0, "True", 40, "False", 495.0],
            [0, 110.0, "N", 50.0, "True", 80, "False", 600.0]]))
        timeline = ru.BatteryTimeline.from_worlds([first, second], visibility.run_starts)
        world = ru.load_real_world(second, cpu_power_w=RHO, visibility=visibility,
                                   batteries=timeline, satellites="dome")
        self.assertEqual({s.name: s.remainingEnergy for s in world.satellites},
                         {"A": 10000.0, "D": 30.0, "N": 10000.0})

    def test_the_window_starts_at_the_sample_in_force_at_the_first_arrival(self):
        # The world runs from trace second 101 to 101.5; samples are 2 s apart,
        # so the sample in force at its start is the one of second 100.
        path = write_world(self.tmp.name, [
            completed(1, 0.0, 0.2, "A", remaining=9000.0, start=101.0),
            completed(2, 0.5, 0.2, "A", remaining=8000.0, start=101.0)], "odd.csv")
        visibility = ru.Visibility.load(write_visibility(self.tmp.name, [
            [0, 98.0, "G", 41.0, "True", 2, "False", 480.0],        # left before the world
            [0, 100.0, "G", 39.0, "False", 0, "False", 480.0],
            [0, 100.0, "F", 41.0, "True", 2, "False", 480.0],       # in the dome at 100 only
            [0, 102.0, "F", 39.0, "False", 0, "False", 480.0],
            [0, 100.0, "A", 56.0, "True", 40, "False", 495.0],
            [0, 102.0, "H", 41.0, "True", 90, "False", 495.0]]))    # enters after the last arrival
        world = ru.load_real_world(path, cpu_power_w=RHO, visibility=visibility, satellites="dome",
                                   batteries=ru.BatteryTimeline.from_worlds([path]))
        sats = {s.name: s for s in world.satellites}
        self.assertEqual(sorted(sats), ["A", "F"])
        self.assertEqual(sats["F"].operationalUntil, 1000.0)        # leaves at 102, 1 s after the start

    def test_a_world_reads_only_the_samples_of_its_own_run(self):
        # Run 0 ends at trace second 300, where run 1 begins: the file has a
        # sample of each run at 300.  BOTH is a name the two runs share.
        path = write_world(self.tmp.name,
                           [completed(1, 0.0, 0.2, "NEW", remaining=9000.0, start=300.0)], "run1.csv")
        visibility = ru.Visibility.load(write_visibility(self.tmp.name, [
            [0, 298.0, "OLD", 60.0, "True", 50, "False", 480.0],
            [0, 300.0, "OLD", 60.0, "True", 48, "False", 480.0],
            [0, 300.0, "BOTH", 60.0, "True", 48, "False", 480.0],
            [1, 300.0, "BOTH", 30.0, "False", 0, "False", 800.0],
            [1, 300.0, "NEW", 56.0, "True", 40, "False", 495.0],
            [1, 300.0, "TOO", 50.0, "True", 80, "False", 600.0]]))
        self.assertEqual(visibility.run_starts, [298.0, 300.0])
        world = ru.load_real_world(path, cpu_power_w=RHO, visibility=visibility, satellites="dome",
                                   batteries=ru.BatteryTimeline.from_worlds([path], visibility.run_starts))
        self.assertEqual([s.name for s in world.satellites], ["NEW", "TOO"])
        self.assertEqual(visibility.in_view(298.0, 299.5), ["OLD"])
        self.assertFalse(visibility.in_dome("OLD", 300.0))          # 300 belongs to run 1
        self.assertTrue(visibility.in_dome("OLD", 300.0, 299.0))    # asked for the run of 299
        self.assertTrue(visibility.in_dome("NEW", 300.0))
        self.assertFalse(visibility.in_dome("BOTH", 300.0))
        self.assertTrue(visibility.in_dome("BOTH", 300.0, 299.0))
        # The same holds for the sunset of a satellite the rows name.
        self.assertEqual(visibility.window("BOTH", 300.0, 303.0)[1], None)
        self.assertEqual(visibility.window("BOTH", 298.5, 300.0)[1], 348.0)

    def test_samples_need_not_lie_on_even_seconds(self):
        # A run that starts on an odd second has its samples at 101, 103, ...
        # The sample in force at 102.5 is the one of 101, as for the geometry.
        path = write_world(self.tmp.name, [
            completed(1, 0.0, 0.2, "A", remaining=9000.0, start=102.5),
            completed(2, 0.4, 0.2, "A", remaining=8000.0, start=102.5)], "offgrid.csv")
        visibility = ru.Visibility.load(write_visibility(self.tmp.name, [
            [0, 101.0, "A", 56.0, "True", 40, "True", 495.0],
            [0, 103.0, "A", 57.0, "True", 38, "False", 495.0],
            [0, 101.0, "Y", 50.0, "True", 80, "False", 600.0],
            [0, 103.0, "Y", 51.0, "True", 78, "False", 600.0],
            [0, 99.0, "Z", 41.0, "True", 2, "False", 480.0],        # its last sample is 3.5 s old
            [0, 103.0, "LATE", 41.0, "True", 90, "False", 480.0]])) # after the last arrival
        self.assertEqual(visibility.in_view(102.5, 102.9), ["A", "Y"])
        self.assertEqual(visibility.window("Y", 102.5, 102.9), (102.5, 181.0, 50.0, False))
        self.assertEqual(visibility.window("A", 102.5, 102.9), (102.5, 141.0, 56.0, True))
        self.assertEqual(visibility.window("Z", 102.5, 102.9), (None, None, 0.0, False))
        world = ru.load_real_world(path, cpu_power_w=RHO, visibility=visibility, satellites="dome",
                                   batteries=ru.BatteryTimeline.from_worlds([path]))
        self.assertEqual([s.name for s in world.satellites], ["A", "Y"])

    def test_a_time_before_the_first_run_reads_the_first_run(self):
        visibility = ru.Visibility.load(write_visibility(self.tmp.name, [
            [0, 298.0, "OLD", 60.0, "True", 50, "False", 480.0],
            [1, 300.0, "NEW", 56.0, "True", 40, "False", 495.0]]))
        self.assertTrue(visibility.in_dome("OLD", 298.0, 100.0))
        self.assertFalse(visibility.in_dome("NEW", 300.0, 100.0))

    def test_a_world_across_two_runs_is_refused(self):
        path = write_world(self.tmp.name, [
            completed(1, 0.0, 0.2, "OLD", remaining=9000.0, start=299.0),
            completed(2, 1.5, 0.2, "OLD", remaining=8000.0, start=299.0)], "across.csv")
        visibility = ru.Visibility.load(write_visibility(self.tmp.name, [
            [0, 298.0, "OLD", 60.0, "True", 50, "False", 480.0],
            [1, 300.0, "NEW", 56.0, "True", 40, "False", 495.0]]))
        with self.assertRaisesRegex(ru.RealUnitsError, "inside one run"):
            ru.load_real_world(path, cpu_power_w=RHO, visibility=visibility)

    def test_two_runs_with_one_start_time_are_refused(self):
        folder = Path(self.tmp.name)
        with self.assertRaisesRegex(ru.RealUnitsError, "same trace time"):
            ru.Visibility.load(write_visibility(self.tmp.name, [
                [0, 300.0, "OLD", 60.0, "True", 50, "False", 480.0],
                [1, 300.0, "NEW", 56.0, "True", 40, "False", 495.0]]))
        with (folder / "positions.csv").open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerows([["Run", "Time", "Server Name", "X [km]", "Y [km]", "Z [km]"],
                              [0, 300.0, "OLD", 0, 0, 0], [1, 300.0, "NEW", 100, 0, 0]])
        with (folder / "entry_points.csv").open("w", newline="") as handle:
            csv.writer(handle).writerows([["Task ID", "Entry Server"], [1, "NEW"]])
        with self.assertRaisesRegex(ru.RealUnitsError, "same trace time"):
            ru.Geometry.load(folder / "positions.csv", folder / "entry_points.csv")

    def test_geometry_reads_only_the_updates_of_its_own_run(self):
        folder = Path(self.tmp.name)
        with (folder / "positions.csv").open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["Run", "Time", "Server Name", "X [km]", "Y [km]", "Z [km]"])
            writer.writerows([[0, 298.0, "OLD", 0, 0, 0], [0, 300.0, "OLD", 0, 0, 0],
                              [0, 300.0, "BOTH", 10, 0, 0],
                              [1, 300.0, "NEW", 100, 0, 0], [1, 300.0, "BOTH", 500, 0, 0],
                              [1, 302.0, "NEW", 100, 0, 0]])
        with (folder / "entry_points.csv").open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerows([["Task ID", "Entry Server"], [1, "NEW"]])
        geometry = ru.Geometry.load(folder / "positions.csv", folder / "entry_points.csv")
        self.assertEqual(sorted(geometry.positions_at(300.5)), ["BOTH", "NEW"])
        self.assertEqual(sorted(geometry.positions_at(300.0)), ["BOTH", "NEW"])   # 300 is run 1
        self.assertEqual(geometry.positions_at(300.0)["BOTH"], (500.0, 0.0, 0.0))
        self.assertEqual(sorted(geometry.positions_at(299.0)), ["OLD"])
        self.assertIsNone(geometry.distance_km("OLD", "NEW", 300.5))
        self.assertEqual(geometry.distance_km("BOTH", "NEW", 300.5), 400.0)
        self.assertEqual((geometry.update_time(299.9), geometry.update_time(300.0)), (298.0, 300.0))
        delays = geometry.link_delays_ms(1, 300.5, ["BOTH", "NEW", "OLD"])
        self.assertEqual((delays[1], delays[2]), (-1.0, -1.0))      # itself; not in this run
        self.assertAlmostEqual(delays[0], 400.0 / ru.SPEED_OF_LIGHT_KM_S * 1000.0)

    def test_the_default_is_the_servers_the_rows_name(self):
        world = self.load()
        self.assertEqual([s.name for s in world.satellites], ["A", "B"])
        self.assertEqual(world.satellite_set, "named")

    def test_dome_is_every_satellite_in_view_during_the_window(self):
        world = self.load(satellites="dome")
        self.assertEqual([s.name for s in world.satellites], ["A", "C", "D"])
        self.assertEqual([s.id for s in world.satellites], [0, 1, 2])
        self.assertEqual(world.satellites[0].neighbors, [1, 2])
        self.assertEqual(world.satellite_set, "dome")
        self.assertEqual(self.visibility.in_view(100.0, 103.0), ["A", "C", "D"])

    def test_sunset_and_entry_of_a_satellite_the_log_does_not_name(self):
        sats = {s.name: s for s in self.load(satellites="dome").satellites}
        self.assertEqual((sats["C"].operationalUntil, sats["C"].cpuBusyUntil), (90000.0, 0.0))
        self.assertEqual((sats["D"].operationalUntil, sats["D"].cpuBusyUntil), (152000.0, 2000.0))
        self.assertEqual(sats["C"].elevationAngle, 61.0)

    def test_a_named_satellite_keeps_its_battery_and_an_unnamed_one_gets_the_largest(self):
        sats = {s.name: s for s in self.load(satellites="dome").satellites}
        # A: 9000 J left after a task of 0.2 s * 5000 J/s.  The largest battery
        # the log shows is that 10000 J (B shows 900 J before its first task).
        self.assertEqual(sats["A"].remainingEnergy, 10000.0)
        self.assertEqual(sats["C"].remainingEnergy, 10000.0)
        self.assertEqual(sats["D"].remainingEnergy, 10000.0)
        timeline = ru.BatteryTimeline.from_worlds([self.path])
        self.assertEqual(timeline.largest(100.0), 10000.0)
        self.assertEqual(timeline.at("C", 100.0), (None, "unknown"))

    def test_the_largest_battery_is_that_of_the_run(self):
        paths = [write_world(self.tmp.name, [completed(1, 0.0, 0.2, "A", remaining=9000.0)],
                             "run0.csv"),
                 write_world(self.tmp.name, [rejected(2, 0.0, 0.05, "B", remaining=600.0, start=500.0)],
                             "run1.csv")]
        timeline = ru.BatteryTimeline.from_worlds(paths, run_starts=[100.0, 500.0])
        self.assertEqual(timeline.largest(100.0), 10000.0)
        self.assertEqual(timeline.largest(500.0), 600.0)
        self.assertIsNone(ru.BatteryTimeline({}, {}).largest(0.0))

    def test_the_link_rate_of_a_satellite_does_not_depend_on_the_others(self):
        rate = {s.name: s.linkRate for s in self.load(satellites="dome", seed=7).satellites}
        without_c = ru.Visibility.load(write_visibility(
            self.tmp.name, [r for r in self.rows if r[2] != "C"]))
        other = {s.name: s.linkRate
                 for s in self.load(satellites="dome", seed=7, visibility=without_c).satellites}
        self.assertEqual(sorted(other), ["A", "D"])
        self.assertEqual((rate["A"], rate["D"]), (other["A"], other["D"]))
        self.assertNotEqual(rate["A"], rate["C"])
        self.assertNotEqual(rate["A"], self.load(satellites="dome", seed=8).satellites[0].linkRate)
        for value in rate.values():
            self.assertTrue(2150.0 <= value <= 3125.0)

    def test_the_default_draws_the_link_rates_as_before(self):
        import random
        rng = random.Random("link-rate:7")
        expected = [rng.uniform(2150.0, 3125.0) for _ in range(2)]
        self.assertEqual([s.linkRate for s in self.load(seed=7).satellites], expected)

    def test_pair_delays_cover_the_dome_satellites(self):
        geometry = write_geometry(self.tmp.name, [
            (100.0, "A", 0.0, 0.0, 0.0), (100.0, "C", 300.0, 0.0, 0.0),
            (100.0, "D", 0.0, 400.0, 0.0), (100.0, "B", 5000.0, 0.0, 0.0),
            (102.0, "A", 0.0, 0.0, 0.0), (102.0, "C", 300.0, 0.0, 0.0),
            (102.0, "D", 0.0, 400.0, 0.0), (102.0, "B", 5000.0, 0.0, 0.0),
        ], [(1, "A"), (2, "A"), (3, "A"), (4, "A")])
        world = self.load(satellites="dome", geometry=geometry)
        delays = world.jobs[0].linkDelays                  # A (the access point), C, D
        self.assertEqual(len(delays), 3)
        self.assertLess(delays[0], 0.0)
        self.assertAlmostEqual(delays[1], 300.0 / ru.SPEED_OF_LIGHT_KM_S * 1000.0)
        self.assertAlmostEqual(delays[2], 400.0 / ru.SPEED_OF_LIGHT_KM_S * 1000.0)

    def test_the_online_decoder_can_use_a_satellite_the_log_does_not_name(self):
        from scheduler import (FitnessEvaluator, SchedulerGP, SimulationSnapshot,
                               buildTerminalRegistry)
        # The access point is A: under the link rule "neighbours" it runs nothing
        # itself, so every job goes to C or D, which no row names.
        geometry = write_geometry(self.tmp.name, [
            (t, name, x, 0.0, 0.0) for t in (100.0, 102.0)
            for name, x in (("A", 0.0), ("C", 300.0), ("D", 400.0))
        ], [(1, "A"), (2, "A"), (3, "A"), (4, "A")])
        world = self.load(satellites="dome", geometry=geometry, seed=1)
        snap = SimulationSnapshot(world.minute, world.satellites, world.jobs, world.energy_rate)
        fe = FitnessEvaluator(buildTerminalRegistry())
        fe.estimatedTransfer, fe.onlineDecoder = True, True
        ga = SchedulerGP([], [], seed=0)
        ga.initialize(populationSize=2, maxDepth=2, hoistRate=0.0)
        placed = fe.schedule(ga.getPopulation()[0], snap)
        self.assertEqual(len(placed), 4)
        self.assertTrue(all(world.satellites[int(p[1])].name in ("C", "D") for p in placed))

    def test_dome_needs_a_visibility_file(self):
        with self.assertRaises(ru.RealUnitsError) as caught:
            ru.load_real_world(self.path, cpu_power_w=RHO, satellites="dome")
        self.assertIn("visibility.csv", str(caught.exception))

    def test_a_visibility_file_of_other_worlds_is_an_error(self):
        elsewhere = ru.Visibility.load(write_visibility(
            self.tmp.name, [[0, 900.0, "A", 56.0, "True", 40, "False", 495.0]]))
        with self.assertRaises(ru.RealUnitsError):
            self.load(satellites="dome", visibility=elsewhere)

    def test_an_unknown_set_is_refused(self):
        with self.assertRaises(ru.RealUnitsError):
            self.load(satellites="all")

    def test_load_real_worlds_passes_the_set_on(self):
        worlds = Path(self.tmp.name) / "worlds"
        worlds.mkdir()
        path = write_world(worlds, [completed(1, 0.0, 0.2, "A", remaining=9000.0)])
        named = ru.load_real_worlds([path], worlds_dir=str(worlds), seeds=[1])[0]
        dome = ru.load_real_worlds([path], worlds_dir=str(worlds), seeds=[1], satellites="dome")[0]
        self.assertEqual([s.name for s in named.satellites], ["A"])
        self.assertEqual([s.name for s in dome.satellites], ["A", "C"])     # the world is one instant


class MainEndToEnd(unittest.TestCase):
    """main.py --real-units on worlds written here (no data/ needed)."""

    def setUp(self):
        import main
        self.main = main
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.worlds = Path(self.tmp.name) / 'worlds'
        self.worlds.mkdir()
        for w in range(2):
            write_world(self.worlds, [
                completed(1, 0.0, 0.2, 'A', remaining=9000.0, start=100.0 + 10 * w),
                completed(2, 1.5, 0.1, 'B', remaining=400.0, wait_s=0.3, size=215.0, start=100.0 + 10 * w),
                rejected(3, 2.0, 0.05, 'B', remaining=7.0, size=21.5, start=100.0 + 10 * w),
                completed(4, 3.0, 0.4, 'A', remaining=7000.0, start=100.0 + 10 * w),
            ], name=f'world_{w:03d}.csv')

    def run_main(self, extra):
        import contextlib
        import io
        argv = ['--worlds-dir', str(self.worlds), '--generations', '2', '--population', '10',
                '--max-depth', '3', '--seed', '1', '--print-every', '0', '--disable-metrics']
        config, _ = self.main.resolve_config(argv + extra)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.main.run_genetic_algorithm(config)
        return out.getvalue()

    def test_real_units_online(self):
        out = self.run_main(['--real-units', '--online-decoder', '--estimated-transfer'])
        self.assertIn('REAL UNITS', out)
        self.assertIn('CPU power 5000 J/s', out)
        self.assertIn('NOT modelled', out)                 # no visibility.csv here
        self.assertIn('Jobs scheduled: 100%', out)
        self.assertIn(' ms  |  Energy: 3750.0 J', out)

    def test_dome_satellites(self):
        write_visibility(self.tmp.name, [
            [0, 100.0 + 10 * w, name, 56.0, "True", 400, "False", 495.0]
            for w in range(2) for name in ("A", "B", "C")])
        out = self.run_main(['--real-units', '--online-decoder', '--estimated-transfer',
                             '--dome-satellites'])
        self.assertIn('every satellite in view', out)
        named = self.run_main(['--real-units', '--online-decoder', '--estimated-transfer'])
        self.assertIn('those the log names', named)
        # The worlds main.py builds really have the other satellites.
        paths = sorted(str(p) for p in self.worlds.glob('world_*.csv'))
        for dome, names in ((True, ['A', 'B', 'C']), (False, ['A', 'B'])):
            context = self.main.real_units_context(paths, str(self.worlds), False,
                                                   dome_satellites=dome)
            sats = self.main.load_world(paths[0], 0, 1, real=context)[0]
            self.assertEqual([s.name for s in sats], names)

    def test_dome_satellites_needs_real_units_and_a_visibility_file(self):
        import contextlib
        import io
        for extra, text in ((['--dome-satellites'], '--real-units'),
                            (['--dome-satellites', '--real-units'], 'visibility.csv')):
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as caught:
                self.run_main(extra)
            self.assertIn(text, str(caught.exception))

    def test_real_units_says_what_is_missing(self):
        out = self.run_main(['--real-units'])
        self.assertIn('without --estimated-transfer', out)
        self.assertIn('without --online-decoder', out)

    def test_demo_data_is_refused_with_a_reason(self):
        old = self.main.DEMO_DIR
        self.main.DEMO_DIR = self.tmp.name
        self.addCleanup(setattr, self.main, 'DEMO_DIR', old)
        config, _ = self.main.resolve_config(['--demo', '--real-units', '--generations', '1',
                                              '--print-every', '0', '--disable-metrics'])
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as caught:
            self.main.run_genetic_algorithm(config)
        self.assertIn('--real-units', str(caught.exception))


class DomeEndToEnd(unittest.TestCase):
    """A run with --dome-satellites, and formula_test.py rebuilding its worlds."""

    def setUp(self):
        import main
        import formula_test
        self.main, self.ft = main, formula_test
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.worlds = Path(self.tmp.name) / 'worlds'
        self.worlds.mkdir()
        # Four jobs of 1000 J per world.  A, the only satellite the log names,
        # has 1100 J in the first world and 100 J in the second.  C is in view
        # and named by no row: it gets the largest battery of the log, 1100 J.
        # So C is 1/4 then 0 on the named set, and 2/4 then 1/4 with C.
        for w in range(2):
            start = 100.0 + 10 * w
            write_world(self.worlds, [
                completed(1, 0.0, 0.2, 'A', remaining=100.0, start=start),
                rejected(2, 1.0, 0.2, 'A', remaining=100.0, start=start),
                rejected(3, 2.0, 0.2, 'A', remaining=100.0, start=start),
                rejected(4, 3.0, 0.2, 'A', remaining=100.0, start=start),
            ], name=f'world_{w:03d}.csv')
        write_visibility(self.tmp.name, [
            [0, 100.0 + 10 * w, name, 56.0, "True", 400, "False", 495.0]
            for w in range(2) for name in ("A", "C")])

    def train(self, extra):
        import contextlib
        import io
        config, _ = self.main.resolve_config(
            ['--worlds-dir', str(self.worlds), '--generations', '3', '--population', '10',
             '--max-depth', '3', '--seed', '1', '--print-every', '0', '--enable-metrics',
             '--metrics-dir', self.tmp.name, '--metrics-prefix', 't', '--real-units',
             '--online-decoder', '--estimated-transfer', *extra])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.main.run_genetic_algorithm(config)
        return out.getvalue()

    def test_the_two_sets_give_other_success_rates_here(self):
        import re
        rate = lambda text: re.search(r'Jobs scheduled: (\d+)%', text).group(1)   # noqa: E731
        self.assertIn(rate(self.train([])), ('25', '0'))
        self.assertIn(rate(self.train(['--dome-satellites'])), ('50', '25'))

    def test_formula_test_rebuilds_the_worlds_of_a_dome_run(self):
        import contextlib
        import io
        import formula_io
        self.train(['--dome-satellites'])
        log = Path(self.tmp.name) / 't_formulas.jsonl'
        self.assertTrue(formula_io.read_log(log)["run"]["dome_satellites"])
        out = Path(self.tmp.name) / 'out.json'
        with contextlib.redirect_stdout(io.StringIO()):
            code = self.ft.main_cli(['--log', str(log), '--worlds', 'visited', '--out', str(out)])
        result = json.loads(out.read_text(encoding='utf-8'))
        # Every logged measurement is reproduced: with the named set it would not be.
        self.assertEqual(code, 0)
        self.assertTrue(result["check"]["valid"])
        self.assertTrue(result["settings"]["dome_satellites"])


REALISTIC = Path("data/realistic")


@unittest.skipUnless((REALISTIC / "worlds" / "manifest.json").is_file()
                     and (REALISTIC / "report.json").is_file(), "needs data/realistic")
class GeneratedData(unittest.TestCase):
    """The loader against the worlds of data_processing.realistic_trace."""

    @classmethod
    def setUpClass(cls):
        from data_processing.csv_preprocessing import load_world_paths
        cls.paths = [str(p) for p in load_world_paths(str(REALISTIC / "worlds"))]
        cls.report = json.loads((REALISTIC / "report.json").read_text())

    def test_estimated_cpu_power_matches_the_generator(self):
        # rho = e C^3 with the frequency the generator reports.
        true_rho = 5e-26 * self.report["energy_cpu_hz_used"][0] ** 3
        estimate = ru.estimate_cpu_power_w(self.paths)
        self.assertLessEqual(estimate, true_rho * (1 + 1e-9))
        self.assertGreater(estimate, true_rho * 0.999)

    def test_every_battery_can_be_dated(self):
        visibility = ru.Visibility.for_worlds_dir(str(REALISTIC / "worlds"))
        self.assertEqual(len(visibility.run_starts), self.report["runs"])
        timeline = ru.BatteryTimeline.from_worlds(self.paths, visibility.run_starts)
        rho = ru.estimate_cpu_power_w(self.paths)
        kinds = set()
        for path in self.paths[:30]:
            world = ru.load_real_world(path, cpu_power_w=rho, visibility=visibility,
                                       batteries=timeline, seed=1)
            for s in world.satellites:
                value, kind = timeline.at(s.name, world.start_s)
                kinds.add(kind)
                self.assertEqual(s.remainingEnergy, value)
        self.assertNotIn("unknown", kinds)
        self.assertIn("after", kinds)

    @unittest.skipUnless((REALISTIC / "positions.csv").is_file()
                         and (REALISTIC / "entry_points.csv").is_file(),
                         "needs positions.csv and entry_points.csv (generate the data again)")
    def test_pair_delays_reproduce_the_logged_transfer_time(self):
        # The simulator logs size / link + distance / c for the node it chose,
        # with the link between 2150 and 3125 MB/s: the loader's delay for that
        # pair must fit, and that node must be a neighbour of the access point.
        from utils import _load_csv_rows
        worlds = ru.load_real_worlds(self.paths[:20], worlds_dir=str(REALISTIC / "worlds"),
                                     seeds=list(range(20)))
        checked = 0
        for world, path in zip(worlds, self.paths[:20]):
            self.assertEqual(world.delay_model, "geometry/neighbours")
            index = {s.name: s.id for s in world.satellites}
            for job, row in zip(world.jobs, _load_csv_rows(path)):
                delays = list(job.linkDelays)
                self.assertEqual(len(delays), len(world.satellites))
                self.assertTrue(all(d < 2.1982 for d in delays))             # below 659 km
                if row["Status"].strip() != "Completed":
                    continue
                delay_s = delays[index[row["Server Name"].strip()]] / 1000.0
                self.assertGreater(delay_s, 0.0)
                size, logged = float(row["Image_Size_MB"]), float(row["transfer_time"])
                self.assertLessEqual(size / 3125.0 + delay_s, logged + 1e-9)
                self.assertGreaterEqual(size / 2150.0 + delay_s, logged - 1e-9)
                checked += 1
        self.assertGreater(checked, 1000)

    def test_dome_holds_every_named_satellite_and_more(self):
        visibility = ru.Visibility.for_worlds_dir(str(REALISTIC / "worlds"))
        timeline = ru.BatteryTimeline.from_worlds(self.paths, visibility.run_starts)
        rho = ru.estimate_cpu_power_w(self.paths)
        budget = self.report["scenario"]["initial_energy_j"]
        more = 0
        for path in self.paths[:30]:
            kw = dict(cpu_power_w=rho, visibility=visibility, batteries=timeline, seed=1, limit=100)
            named = ru.load_real_world(path, **kw)
            dome = ru.load_real_world(path, satellites="dome", **kw)
            in_dome = {s.name: s for s in dome.satellites}
            for s in named.satellites:
                self.assertIn(s.name, in_dome)
                self.assertEqual(s.remainingEnergy, in_dome[s.name].remainingEnergy)
                self.assertEqual(s.operationalUntil, in_dome[s.name].operationalUntil)
            for s in dome.satellites:
                self.assertTrue(0.0 < s.remainingEnergy <= budget + 1e-6)
                self.assertGreater(s.operationalUntil, 0.0)
                # The battery is the timeline's whenever a row of the run names
                # the satellite, in this window or another.
                value, kind = timeline.at(s.name, dome.start_s)
                self.assertEqual(s.remainingEnergy,
                                 timeline.largest(dome.start_s) if kind == "unknown" else value)
            more += len(dome.satellites) - len(named.satellites)
        self.assertGreater(more, 0)

    @unittest.skipUnless((REALISTIC / "positions.csv").is_file(), "needs positions.csv")
    def test_dome_at_a_run_boundary_holds_only_satellites_of_that_run(self):
        # The last visibility sample of a run and the first of the next one have
        # the same trace time; a world must read only its own run's.
        visibility = ru.Visibility.for_worlds_dir(str(REALISTIC / "worlds"))
        geometry = ru.Geometry.for_worlds_dir(str(REALISTIC / "worlds"))
        timeline = ru.BatteryTimeline.from_worlds(self.paths, visibility.run_starts)
        rho = ru.estimate_cpu_power_w(self.paths)
        per_run = len(self.paths) // self.report["runs"]
        for index in range(per_run, len(self.paths), per_run):       # first world of runs 1, 2, ...
            world = ru.load_real_world(self.paths[index], cpu_power_w=rho, visibility=visibility,
                                       batteries=timeline, seed=1, limit=100, satellites="dome")
            self.assertGreaterEqual(world.start_s, visibility.run_starts[index // per_run])
            in_network = geometry.positions_at(world.start_s + 4.0)
            for s in world.satellites:
                self.assertIn(s.name, in_network)

    def test_the_stored_outputs_name_their_satellite_set(self):
        from unittest import mock
        sys.path.insert(0, str(Path("thesis/experiments").resolve()))
        import run_experiments as rx
        env = {rx.WORLDS_DIR_ENV: str(REALISTIC / "worlds"), rx.REAL_UNITS_ENV: "1"}
        with mock.patch.dict(os.environ, env):
            os.environ.pop(rx.SATELLITES_ENV, None)
            self.assertIn("Satellites of a world: named.", rx.provenance())
            with mock.patch.dict(os.environ, {rx.SATELLITES_ENV: "dome"}):
                self.assertIn("Satellites of a world: dome.", rx.provenance())
        # The audits of the default set pin it, whatever the environment says.
        for script in ("results_online_inputs_realistic/leak_audit.py",
                       "results_online_inputs_realistic/leak_audit_causes.py",
                       "results_online_inputs_realistic/diagnostic.py",
                       "results_online_fitness_realistic/headroom.py",
                       "results_online_fitness_realistic/random_search.py"):
            text = (Path("thesis/experiments") / script).read_text(encoding="utf-8")
            self.assertIn('os.environ[rx.SATELLITES_ENV] = "named"', text, script)

    def test_the_experiment_scripts_read_the_set_from_the_environment(self):
        from unittest import mock
        sys.path.insert(0, str(Path("thesis/experiments").resolve()))
        import run_experiments as rx
        env = {rx.WORLDS_DIR_ENV: str(REALISTIC / "worlds"), rx.REAL_UNITS_ENV: "1"}
        with mock.patch.dict(os.environ, env):
            os.environ.pop(rx.SATELLITES_ENV, None)
            named = [len(s.satellites) for s in rx.load_all_worlds()[0]]
            with mock.patch.dict(os.environ, {rx.SATELLITES_ENV: "dome"}):
                dome = [len(s.satellites) for s in rx.load_all_worlds()[0]]
            self.assertEqual(named, [len(s.satellites) for s in rx.load_all_worlds()[0]])
        self.assertTrue(all(d >= n for d, n in zip(dome, named)))
        self.assertGreater(sum(dome), sum(named))

    def test_values_are_physical(self):
        rho = ru.estimate_cpu_power_w(self.paths)
        visibility = ru.Visibility.for_worlds_dir(str(REALISTIC / "worlds"))
        self.assertIsNotNone(visibility)
        budget = self.report["scenario"]["initial_energy_j"]
        for path in self.paths[:10]:
            world = ru.load_real_world(path, cpu_power_w=rho, visibility=visibility, seed=1)
            for s in world.satellites:
                self.assertTrue(0.0 <= s.remainingEnergy <= budget + 1e-6)
                self.assertTrue(0.0 <= s.operationalUntil <= 900_000.0)      # at most 15 minutes
            for j in world.jobs:
                self.assertGreater(j.deadline, 0.0)
                self.assertGreater(j.energy, 0.0)
                self.assertLessEqual(j.arrivalTime, 10_000)


if __name__ == "__main__":
    unittest.main()
