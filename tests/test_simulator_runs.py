"""Tests for the runs of the simulator in SIMULATOR/ (data_processing/simulator_runs).

Run from the repository root:

    python3 -m unittest discover -s tests -v

Most tests need neither data/ nor the simulator's packages: the merge of run
logs is checked on small hand-written CSV files, and the subprocess plumbing on
a fake simulator (a ten-line main.py written into a temporary folder that
behaves like SIMULATOR/main.py at its interface: SIM_CONFIG in, a result file
and the line "Simulation results saved to:" out).

The class RealSimulator runs SIMULATOR/main.py itself for a few simulated
seconds.  It is skipped when the simulator's packages (simpy, json5, skyfield,
pulp, requests) or its saved topologies (SIMULATOR/data/configurations_AP_*.json,
not in git) are missing.
"""
import csv
import json
import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, os.getcwd())

from data_processing.simulator_runs import generate as gen  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "thesis" / "experiments"))


def _row(task_id, arrival, status="Completed", task_type="Generic_Service", server="SAT-A",
         reason="N/A"):
    """One row of a result file; the time columns derive from ``arrival``."""
    row = {c: "0.0" for c in gen.COLUMNS}
    na = arrival == "N/A"
    row.update({
        "Task ID": str(task_id), "Task Type": task_type, "Status": status,
        "Arrival Time (System)": str(arrival),
        "Arrival Time (Queue)": "N/A" if status != "Completed" or na else str(arrival + 0.01),
        "Start Time": "N/A" if status != "Completed" or na else str(arrival + 0.01),
        "End Time": "N/A" if status != "Completed" or na else str(arrival + 0.5),
        "Server Name": server, "Rejection Reason": reason,
        "Routing Init Time": "N/A" if na else str(arrival),
        "Routing End Time": "N/A" if na else str(arrival + 1.0),
    })
    return row


def _write(path, rows, columns=gen.COLUMNS):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def _read(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


BASE = {
    "simulation_duration": 300, "seed": 9973, "arrival_time_exponential": 0.5,
    "initial_energy": 100000, "deadline": 10, "C_sen": {"min": 1e7, "max": 1e10},
    "request_distribution": {"distribution": "OrbitAware"}, "AP_selection": "optimal",
    "SearchNode": "ERT", "Build_Configurations": False, "Load_Configuration": True,
}


class Assignments(unittest.TestCase):
    def test_values_are_read_as_json_or_kept_as_text(self):
        self.assertEqual(gen.parse_assignment("initial_energy=80000"), ("initial_energy", 80000))
        self.assertEqual(gen.parse_assignment("C_sen.max=5e9"), ("C_sen.max", 5e9))
        self.assertEqual(gen.parse_assignment("DTS = true"), ("DTS", True))
        self.assertEqual(gen.parse_assignment("simulation_location=Roma"),
                         ("simulation_location", "Roma"))
        self.assertEqual(gen.parse_assignment('x={"a": [1, 2]}'), ("x", {"a": [1, 2]}))

    def test_malformed(self):
        for text in ("initial_energy", "=3"):
            with self.assertRaises(ValueError):
                gen.parse_assignment(text)


class BuildConfig(unittest.TestCase):
    def test_seed_duration_and_overrides(self):
        config, new = gen.build_config(BASE, seed=7, duration_s=20,
                                       overrides=[("C_sen.max", 5e9), ("delta_D", 0.3)])
        self.assertEqual(config["seed"], 7)
        self.assertEqual(config["simulation_duration"], 20)
        self.assertEqual(config["C_sen"], {"min": 1e7, "max": 5e9})
        self.assertEqual(new, ["delta_D"])                 # reported, not refused
        self.assertEqual(BASE["C_sen"]["max"], 1e10)       # the base is not changed
        self.assertEqual(BASE["seed"], 9973)

    def test_modes(self):
        for name, (distribution, ap, search) in gen.MODES.items():
            config, _ = gen.build_config(BASE, seed=1, mode=name)
            self.assertEqual((config["request_distribution"]["distribution"],
                              config["AP_selection"], config["SearchNode"]),
                             (distribution, ap, search))
            self.assertEqual(gen.mode_of(config), name)
        with self.assertRaises(ValueError):
            gen.build_config(BASE, seed=1, mode="Greedy")

    def test_refusals(self):
        with self.assertRaises(ValueError):                # a combination main.py rejects
            gen.build_config(BASE, seed=1, overrides=[("AP_selection", "base")])
        with self.assertRaises(ValueError):                # seed has its own option
            gen.build_config(BASE, seed=1, overrides=[("seed", 3)])
        with self.assertRaises(ValueError):
            gen.build_config(BASE, seed=1, duration_s=0)

    def test_always_replays_the_saved_topology(self):
        base = dict(BASE, Build_Configurations=True, Load_Configuration=False)
        config, _ = gen.build_config(base, seed=1)
        self.assertFalse(config["Build_Configurations"])
        self.assertTrue(config["Load_Configuration"])


class MergeRuns(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.run0 = self.dir / "r0.csv"
        self.run1 = self.dir / "r1.csv"
        _write(self.run0, [
            _row(240, 1.25),
            _row(5, 3.5, status="Rejected", reason="Deadline Exceeded"),
            _row(1001, 0.0, task_type="Batch"),
            _row(7, "N/A", status="In Queue", reason="In Queue at End"),
        ])
        _write(self.run1, [
            _row(240, 2.0, server="SAT-B"),                # same id as in run 0: a new task
            _row(240, 2.0, status="Rejected"),             # same id twice in one run: one task
        ])

    def tearDown(self):
        self.tmp.cleanup()

    def test_offsets_ids_and_batch(self):
        out = self.dir / "trace.csv"
        stats = gen.merge_runs([self.run0, self.run1], out, duration_s=300)
        rows = _read(out)
        self.assertEqual(list(rows[0].keys()), gen.COLUMNS)
        self.assertEqual([r["Task ID"] for r in rows], ["1", "2", "3", "4", "4"])
        self.assertNotIn("Batch", [r["Task Type"] for r in rows])
        # Run 0 is written unchanged, run 1 is shifted by one run length.
        self.assertEqual(rows[0]["Arrival Time (System)"], "1.25")
        self.assertEqual(float(rows[3]["Arrival Time (System)"]), 302.0)
        self.assertEqual(float(rows[3]["End Time"]), 302.5)
        self.assertEqual(float(rows[3]["Routing End Time"]), 303.0)
        self.assertEqual(rows[4]["Start Time"], "N/A")
        # Columns that are not times are never shifted.
        self.assertEqual(rows[3]["Execution time"], "0.0")
        s0, s1 = stats
        self.assertEqual((s0["completed"], s0["rejected"], s0["in_queue_at_end"],
                          s0["batch_rows_left_out"], s0["tasks"]), (1, 1, 1, 1, 3))
        self.assertAlmostEqual(s0["success_rate"], 1 / 3)
        self.assertEqual(s0["rejection_reasons"], {"Deadline Exceeded": 1})
        self.assertEqual((s1["tasks"], s1["rows"], s1["executing_servers"]), (1, 2, 1))

    def test_log_batch_keeps_batch_rows(self):
        out = self.dir / "trace.csv"
        gen.merge_runs([self.run0], out, duration_s=300, log_batch=True)
        self.assertIn("Batch", [r["Task Type"] for r in _read(out)])

    def test_wrong_columns(self):
        bad = self.dir / "bad.csv"
        _write(bad, [{"Task ID": 1}], columns=["Task ID"])
        with self.assertRaises(gen.SimulatorError):
            gen.merge_runs([bad], self.dir / "trace.csv", duration_s=300)


FAKE_MAIN = textwrap.dedent('''\
    """Stand-in for SIMULATOR/main.py: SIM_CONFIG in, a result file out."""
    import csv, json, os, sys
    config = json.load(open(os.environ["SIM_CONFIG"]))
    assert os.path.isfile(os.environ["SIM_IMG"])
    if config.get("fail"):
        print("boom")
        sys.exit(3)
    seed, duration = config["seed"], config["simulation_duration"]
    columns = json.load(open("columns.json"))
    folder = os.path.join("result", "seed_%d" % seed)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "results.csv")
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(columns)
        for i in range(4):
            arrival = (i + 0.5) * duration / 4
            row = {c: "0.0" for c in columns}
            row.update({"Task ID": i + 1, "Task Type": "Generic_Service", "Status": "Completed",
                        "Arrival Time (System)": arrival, "Server Name": "SAT-%d" % (seed % 3),
                        "Rejection Reason": "N/A"})
            w.writerow([row[c] for c in columns])
    print("Simulation results saved to: " + path)
''')


class FakeSimulator(unittest.TestCase):
    """generate_trace end to end, with a stand-in for the simulator."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.sim = root / "sim"
        (self.sim / "data").mkdir(parents=True)
        (self.sim / "main.py").write_text(FAKE_MAIN, encoding="utf-8")
        (self.sim / "columns.json").write_text(json.dumps(gen.COLUMNS), encoding="utf-8")
        (self.sim / "img_resolution.json5").write_text("{}", encoding="utf-8")
        (self.sim / "config.json5").write_text(json.dumps(BASE), encoding="utf-8")
        (self.sim / "data" / "configurations_AP_optimal.json").write_text(
            '{\n "t0": "2026-11-02T17:20:13+00:00",\n "interval": 2,\n "total_seconds": 330,\n'
            ' "configurations": []}', encoding="utf-8")
        self.out = root / "out"

    def tearDown(self):
        self.tmp.cleanup()

    def generate(self, **options):
        options.setdefault("runs", 3)
        options.setdefault("duration_s", 20)
        options.setdefault("required_packages", ())
        return gen.generate_trace(self.out, seed=11, simulator_dir=self.sim,
                                  progress=lambda *_: None, **options)

    def test_files_report_and_runs(self):
        report = self.generate(overrides=[("initial_energy", 80000)])
        self.assertEqual((report["runs"], report["seeds"], report["mode"]),
                         (3, [11, 12, 13], "OrbitAware"))
        self.assertEqual(report["scenario"]["duration_s"], 20.0)
        self.assertEqual(report["scenario"]["initial_energy"], 80000)
        self.assertEqual(report["topology"]["t0_utc"], "2026-11-02T17:20:13+00:00")
        self.assertEqual(report["worlds"], 6)              # 2 windows of 10 s per run
        self.assertEqual(json.loads((self.out / "report.json").read_text()), report)
        for k in range(3):
            run = self.out / "runs" / f"run_{k}"
            used = json.loads((run / "config.json").read_text())
            self.assertEqual((used["seed"], used["simulation_duration"],
                              used["initial_energy"]), (11 + k, 20, 80000))
            self.assertTrue((run / "results.csv").is_file())
            self.assertIn("Simulation results saved to:", (run / "simulator.log").read_text())
        # The base configuration is never written.
        self.assertEqual(json.loads((self.sim / "config.json5").read_text()), BASE)
        rows = _read(self.out / "trace.csv")
        self.assertEqual(len(rows), 12)
        self.assertEqual(len({r["Task ID"] for r in rows}), 12)
        arrivals = [float(r["Arrival Time (System)"]) for r in rows]
        self.assertEqual(arrivals, sorted(arrivals))
        self.assertLess(max(arrivals), 60)

    def test_world_split_sees_the_runs(self):
        import world_split
        from data_processing.csv_preprocessing import load_world_paths
        self.generate()
        paths = [str(p) for p in load_world_paths(str(self.out / "worlds"))]
        self.assertEqual(world_split.world_runs(paths), [0, 0, 1, 1, 2, 2])

    def test_a_second_generation_replaces_the_first(self):
        self.generate(runs=3)
        self.generate(runs=1)
        self.assertEqual(sorted(p.name for p in (self.out / "runs").iterdir()), ["run_0"])
        self.assertEqual(len(_read(self.out / "trace.csv")), 4)

    def test_failures(self):
        with self.assertRaises(ValueError):                # longer than the saved topology
            self.generate(duration_s=330)
        with self.assertRaises(ValueError):                # not whole 10 s windows
            self.generate(duration_s=25)
        with self.assertRaises(gen.SimulatorError) as caught:
            self.generate(runs=1, overrides=[("fail", True)])
        self.assertIn("code 3", str(caught.exception))
        self.assertIn("boom", str(caught.exception))
        (self.sim / "data" / "configurations_AP_optimal.json").unlink()
        with self.assertRaises(gen.SimulatorError):
            self.generate(runs=1)

    def test_topology_window(self):
        window = gen.topology_window(self.sim)
        self.assertEqual((window["interval_s"], window["total_s"], window["max_duration_s"]),
                         (2.0, 330.0, 328.0))

    def test_missing_packages_are_named(self):
        with self.assertRaises(gen.SimulatorError) as caught:
            self.generate(runs=1, required_packages=("no_such_package_xyz",))
        self.assertIn("no_such_package_xyz", str(caught.exception))


HAVE_SIMULATOR = (not gen.missing_packages()
                  and (gen.SIMULATOR_DIR / "data" / "configurations_AP_optimal.json").is_file())


@unittest.skipUnless(HAVE_SIMULATOR, "needs the simulator's packages (simpy, json5, skyfield, "
                                     "pulp, requests) and SIMULATOR/data/configurations_AP_*.json")
class RealSimulator(unittest.TestCase):
    """Two short runs of SIMULATOR/main.py itself (about 10 s in all)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "simulated"
        cls.report = gen.generate_trace(cls.out, runs=2, seed=5, duration_s=20, timeout=300,
                                        progress=lambda *_: None)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_log_and_worlds(self):
        self.assertEqual(self.report["runs"], 2)
        rows = _read(self.out / "trace.csv")
        self.assertGreater(len(rows), 10)
        self.assertEqual(list(rows[0].keys()), gen.COLUMNS)
        statuses = {r["Status"] for r in rows}
        self.assertIn("Completed", statuses)
        self.assertLessEqual(statuses, {"Completed", "Rejected", "In Queue"})
        self.assertEqual(len({r["Task ID"] for r in rows}),
                         sum(s["tasks"] for s in self.report["per_run"]))
        import world_split
        from data_processing.csv_preprocessing import load_world_paths
        paths = [str(p) for p in load_world_paths(str(self.out / "worlds"))]
        self.assertEqual(len(paths), self.report["worlds"])
        runs = world_split.world_runs(paths)
        self.assertEqual(sorted(set(runs)), [0, 1])

    def test_same_seed_same_log(self):
        config = json.loads((self.out / "runs" / "run_0" / "config.json").read_text())
        again = gen.run_simulator(config, Path(self.tmp.name) / "again", timeout=300)
        self.assertEqual(again.read_bytes(),
                         (self.out / "runs" / "run_0" / "results.csv").read_bytes())

    def test_worlds_load_as_jobs(self):
        try:
            import scheduler  # noqa: F401
        except ImportError:
            self.skipTest("needs the scheduler module")
        from data_processing.csv_preprocessing import load_world_paths
        from data_processing.data_factory import create_jobs_from_csv, create_satellites_from_csv
        world = str(load_world_paths(str(self.out / "worlds"))[0])
        self.assertGreater(len(create_jobs_from_csv(world)), 0)
        self.assertGreater(len(create_satellites_from_csv(world)), 0)


if __name__ == "__main__":
    unittest.main()
