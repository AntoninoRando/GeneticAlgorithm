"""Tests of the desktop app (app/): analysis, job runner and HTTP server.

Standard library only; no compiled module and no data needed, so they run in
CI and on a fresh clone.  The server listens on a free port (port 0).
"""

import json
import math
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import analysis                      # noqa: E402
from app.jobs import JobStore                 # noqa: E402
from app.server import App, make_server       # noqa: E402

HEADER = ",".join(analysis.METRIC_COLUMNS)


def write_csv(path: Path, rows, partial: str = "") -> Path:
    lines = [HEADER] + [",".join(str(v) for v in row) for row in rows]
    path.write_text("\n".join(lines) + "\n" + partial, encoding="utf-8")
    return path


# generation, best, mean, std, C, R, E, jobs, sats, stagnation, reset
ROWS = [
    (1, 0.10, -0.1, 0.05, 0.20, 17.0, 180.0, 100, 9, 0, 0),
    (2, 0.12, -0.05, 0.05, 0.25, 16.0, 176.0, 100, 9, 0, 0),
    (3, 0.12, -0.04, 0.05, 0.25, 16.0, 176.0, 100, 9, 1, 1),   # moves on after this one
    (4, 0.05, -0.08, 0.04, 0.30, 14.0, 140.0, 100, 7, 0, 0),
    (5, 0.07, -0.06, 0.04, 0.32, 13.5, 138.0, 100, 7, 0, 0),
]


class Analysis(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_a_row_still_being_written_is_skipped(self):
        path = write_csv(self.tmp / "x_metrics.csv", ROWS, partial="6,0.1,")
        columns = analysis.read_metrics_csv(path)
        self.assertEqual(columns["generation"], [1, 2, 3, 4, 5])

    def test_worlds_follow_the_reset_column(self):
        columns = analysis.read_metrics_csv(write_csv(self.tmp / "x_metrics.csv", ROWS))
        worlds = analysis.per_world(columns, worlds_per_eval=3)
        self.assertEqual([(w["first"], w["last"]) for w in worlds], [(1, 3), (4, 5)])
        self.assertEqual([w["world_file_index"] for w in worlds], [0, 3])
        self.assertEqual(worlds[0]["C"], 0.25)      # the reset row belongs to the old world
        self.assertTrue(worlds[0]["complete"])
        self.assertFalse(worlds[1]["complete"])

    def test_run_summary(self):
        s = analysis.summarise_run(analysis.read_metrics_csv(write_csv(self.tmp / "x_metrics.csv", ROWS)))
        self.assertEqual((s["generations"], s["worlds"]), (5, 2))
        self.assertEqual((s["final_C"], s["best_C"], s["best_R"], s["best_E"]), (0.32, 0.32, 13.5, 138.0))

    def test_best_formula_and_final_line_from_the_log(self):
        log = ("Gen    5 | Best fitness: 0.11 | Best tree: job.arrivalTime\n"
               "Gen   10 | Best fitness: 0.13 | Best tree: (job.arrivalTime - job.executionTime)\n"
               "Jobs scheduled: 26%  |  Mean response: 15.3 min  |  Energy: 160.0 Wmin\n")
        self.assertEqual(analysis.best_formula(log),
                         {"generation": 10, "fitness": 0.13, "tree": "(job.arrivalTime - job.executionTime)"})
        self.assertEqual(analysis.final_line(log), {"C": 0.26, "R": 15.3, "E": 160.0})
        self.assertIsNone(analysis.best_formula("nothing"))

    def test_data_sources_are_told_apart(self):
        self.assertEqual(analysis.data_source({"demo": True, "worlds_dir": "data/worlds"}), "demo")
        self.assertEqual(analysis.data_source({"demo": False, "worlds_dir": "data/worlds"}), "original")
        self.assertEqual(analysis.data_source({"demo": False, "worlds_dir": "data/realistic/worlds/"}), "realistic")
        self.assertEqual(analysis.data_source({"demo": False, "worlds_dir": "x/w"}), "folder:x/w")
        self.assertEqual(analysis.data_source(None, "realistic_metrics"), "realistic")
        self.assertEqual(analysis.data_source(None, "ga_20261120"), "unknown")

    def test_mann_whitney_and_a12(self):
        a, b = [1, 2, 3, 4, 5], [6, 7, 8, 9, 10]
        # normal approximation with continuity correction: z = 12 / sqrt(25 * 11 / 12)
        self.assertAlmostEqual(analysis.mann_whitney_p(a, b), math.erfc(12 / math.sqrt(275 / 12) / math.sqrt(2)))
        self.assertAlmostEqual(analysis.mann_whitney_p(a, b), analysis.mann_whitney_p(b, a))
        self.assertEqual(analysis.mann_whitney_p([1, 1], [1, 1]), 1.0)
        self.assertEqual(analysis.a12(a, b), 0.0)
        self.assertEqual(analysis.a12(b, a), 1.0)
        self.assertEqual(analysis.a12([1, 2], [1, 2]), 0.5)
        self.assertEqual([analysis.a12_label(x) for x in (0.52, 0.6, 0.66, 0.8)],
                         ["negligible", "small", "medium", "large"])

    def test_verdict_needs_a_test_and_enough_runs(self):
        low, high = [0.1 + 0.01 * i for i in range(8)], [0.5 + 0.01 * i for i in range(8)]
        out = analysis.compare_groups({"ref": low, "up": high, "few": [0.9, 0.95]}, "ref", "higher")
        self.assertEqual(out["up"]["verdict"], "better")
        self.assertEqual(out["few"]["verdict"], "too few runs to test")
        self.assertNotIn("verdict", out["ref"])
        lower_is_better = analysis.compare_groups({"ref": low, "up": high}, "ref", "lower")
        self.assertEqual(lower_is_better["up"]["verdict"], "worse")
        same = analysis.compare_groups({"ref": low, "same": list(low)}, "ref", "higher")
        self.assertEqual(same["same"]["verdict"], "no significant difference")

    def test_describe(self):
        d = analysis.describe([4, 1, 3, 2])
        self.assertEqual((d["n"], d["mean"], d["median"], d["min"], d["max"]), (4, 2.5, 2.5, 1, 4))
        self.assertAlmostEqual(d["sd"], math.sqrt(5 / 3))
        self.assertEqual(analysis.describe([])["n"], 0)

    def test_ablation_summary(self):
        runs = [{"config": c, "seed": s, "C": base + 0.01 * s, "R": 14.0, "E": 150.0, "size": 5,
                 "diversity": 0.5, "tree": "t", "seconds": 1.0}
                for c, base in (("baseline", 0.2), ("better", 0.4)) for s in range(6)]
        out = analysis.summarise_ablation(runs)
        self.assertEqual(out["configs"], ["baseline", "better"])
        self.assertEqual(out["metrics"]["C"]["compare"]["better"]["verdict"], "better")
        self.assertEqual(out["seeds"]["better"], list(range(6)))
        other = analysis.summarise_ablation(runs, reference="better")
        self.assertEqual(other["metrics"]["C"]["compare"]["baseline"]["verdict"], "worse")

    def test_study_summary(self):
        run = lambda tag, value, seed: {"tag": tag, "value": value, "seed": seed, "test": [0.2, 14.0, 150.0],
                                        "train": [0.3, 13.0, 140.0], "random": [0.19, 16.0, 151.0], "size": 3,
                                        "curve": [[1, 0.1, 20.0, 160.0], [51, 0.2, 15.0, 150.0]], "tree": "t"}
        data = {"baselines": {"FCFS": [0.2, 20.0, 158.0]}, "defaults": {"pop": 100}, "n_train": 20,
                "n_test": 10, "runs": [run("main", None, s) for s in range(3)] + [run("sweep:depth", d, 0) for d in (2, 4)]}
        out = analysis.summarise_study(data)
        self.assertEqual(out["tags"], ["main", "sweep:depth"])
        self.assertEqual([r["value"] for r in out["groups"]["sweep:depth"]], [2, 4])
        point = out["groups"]["main"][0]["curve"][1]
        self.assertEqual(point["generation"], 51)
        for key, value in {"C": 0.2, "C_sd": 0.0, "R": 15.0, "R_sd": 0.0, "E": 150.0, "E_sd": 0.0}.items():
            self.assertAlmostEqual(point[key], value)
        self.assertIn("C", out["main_vs_random"])

    def test_results_files_are_found_and_labelled(self):
        folder = self.tmp / "thesis" / "experiments" / "results_ablation_realistic"
        folder.mkdir(parents=True)
        (folder / "ablation.json").write_text("[]", encoding="utf-8")
        found = analysis.experiment_files(self.tmp)
        self.assertEqual(found, [{"path": "thesis/experiments/results_ablation_realistic/ablation.json",
                                  "folder": "results_ablation_realistic", "file": "ablation.json",
                                  "kind": "ablation", "data": "realistic"}])


class Jobs(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.store = JobStore(ROOT, self.tmp)

    def wait(self, job, timeout=20):
        end = time.time() + timeout
        while job.status == "running" and time.time() < end:
            time.sleep(0.05)
        return job.status

    def test_a_job_runs_and_keeps_its_output(self):
        job = self.store.start("tests", "hello", ["python3", "-c", "print('hello from the job')"])
        self.assertEqual(self.wait(job), "finished")
        self.assertEqual(job.returncode, 0)
        self.assertIn("hello from the job", job.read_log()["text"])
        record = json.loads((self.tmp / f"{job.id}.json").read_text())
        self.assertEqual(record["status"], "finished")
        # a new store reads the history back
        again = JobStore(ROOT, self.tmp)
        self.assertEqual(again.get(job.id).status, "finished")

    def test_failure_and_log_offsets(self):
        job = self.store.start("tests", "fail", ["python3", "-c", "import sys; print('x'); sys.exit(3)"])
        self.assertEqual(self.wait(job), "failed")
        first = job.read_log(0, 5)
        rest = job.read_log(first["offset"])
        self.assertEqual(first["text"] + rest["text"], job.read_log()["text"])

    @unittest.skipUnless(sys.platform != "win32", "signals are POSIX")
    def test_stop(self):
        job = self.store.start("tests", "sleep", ["python3", "-c", "import time; time.sleep(60)"])
        time.sleep(0.3)
        job.stop()
        self.assertEqual(self.wait(job), "stopped")

    def test_a_job_left_running_is_marked_interrupted(self):
        (self.tmp / "old.json").write_text(json.dumps({"id": "old", "kind": "train", "title": "t",
                                                       "command": [], "status": "running", "started": 1}))
        self.assertEqual(JobStore(ROOT, self.tmp).get("old").status, "interrupted")

    def test_python3_is_the_apps_python(self):
        command = self.store.real_command(["python3", "main.py"])
        self.assertIn(sys.executable, command)
        self.assertNotIn("python3", command)


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.app = App(ROOT, jobs_folder=cls.tmp)
        cls.server = make_server(cls.app, 0)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        shutil.rmtree(cls.tmp)

    def request(self, path, body=None, headers=None, method=None):
        url = f"http://127.0.0.1:{self.port}{path}"
        data = None if body is None else json.dumps(body).encode()
        base = {"Content-Type": "application/json", "X-GA-App": "1"} if body is not None else {}
        base.update(headers or {})
        req = urllib.request.Request(url, data=data, headers=base, method=method)
        try:
            with urllib.request.urlopen(req, timeout=20) as reply:
                raw = reply.read()
                kind = reply.headers.get("Content-Type", "")
                return reply.status, (json.loads(raw) if "json" in kind else raw)
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                return exc.code, json.loads(raw)
            except ValueError:
                return exc.code, raw

    def test_state_lists_every_setting_of_the_menu(self):
        import menu
        status, state = self.request("/api/state")
        self.assertEqual(status, 200)
        self.assertEqual([s["key"] for s in state["settings"]], [s.key for s in menu.SETTINGS])
        self.assertIn("module", state)

    def test_preview_builds_the_command_with_menu(self):
        status, out = self.request("/api/preview", {"kind": "train",
                                                    "values": {"demo": True, "generations": 7}})
        self.assertEqual(status, 200, out)
        self.assertTrue(out["command"].startswith("python3 main.py --no-start-prompt"))
        self.assertIn("--generations 7", out["command"])
        self.assertIn("--demo", out["command"])
        self.assertIn("--metrics-prefix", out["command"])     # the app always names the files
        self.assertEqual(out["info"]["data"], "demo")

    def test_wrong_values_are_refused(self):
        for values in ({"generations": "7"}, {"generations": 0}, {"generations": 2.5},
                       {"hoist_rate": 2.0}, {"fixed_bounds": "yes"}, {"nonsense": 1},
                       {"metrics_dir": "../elsewhere"}, {"metrics_dir": "/tmp"}):
            status, out = self.request("/api/preview", {"kind": "train",
                                                        "values": dict(values, demo=True)})
            self.assertEqual(status, 400, values)
            self.assertIn("error", out)
        status, _ = self.request("/api/preview", {"kind": "train", "base": "no-such-file", "values": {}})
        self.assertEqual(status, 400)
        status, _ = self.request("/api/preview", {"kind": "rm -rf"})
        self.assertEqual(status, 400)

    def test_other_jobs(self):
        status, out = self.request("/api/preview", {"kind": "tests", "file": "test_app.py"})
        self.assertEqual((status, out["command"]), (200, "python3 -m unittest tests.test_app -v"))
        status, _ = self.request("/api/preview", {"kind": "tests", "file": "../../evil.py"})
        self.assertEqual(status, 400)
        status, out = self.request("/api/preview", {"kind": "generate", "source": "walker",
                                                    "options": {"runs": 2}})
        self.assertEqual((status, out["command"]),
                         (200, "python3 -m data_processing.realistic_trace --walker --runs 2"))
        status, _ = self.request("/api/preview", {"kind": "generate", "source": "walker",
                                                  "options": {"policy": "Other"}})
        self.assertEqual(status, 400)

    def test_posts_need_the_app_header_and_origin(self):
        url = f"http://127.0.0.1:{self.port}/api/preview"
        req = urllib.request.Request(url, data=b"{}", headers={"Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req)
        self.assertEqual(ctx.exception.code, 403)
        status, _ = self.request("/api/preview", {"kind": "tests"}, {"Origin": "http://evil.example"})
        self.assertEqual(status, 403)

    def test_unknown_host_is_refused(self):
        status, _ = self.request("/api/state", headers={"Host": "attacker.example:80"})
        self.assertEqual(status, 403)

    def test_files(self):
        status, page = self.request("/app/")
        self.assertEqual(status, 200)
        self.assertIn(b"GP Scheduler", page)
        self.assertEqual(self.request("/docs/onboarding/index.html")[0], 200)
        self.assertEqual(self.request("/metrics_tracker.py")[0], 200)   # the guide links to sources
        for path in ("/docs/../menu.py", "/docs/%2e%2e/menu.py", "/.git/config", "/data/x.json",
                     "/app/../menu.py", "/nothing.exe", "/build/x.py"):
            self.assertEqual(self.request(path)[0], 404, path)

    def test_guide_links_to_the_app_sources_work(self):
        """/app/ is the app's pages (app/static), but the guide links to the
        sources of the app with ../../app/server.py, which is /app/server.py."""
        def get(path):
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=20) as reply:
                return reply.headers.get("Content-Type", ""), reply.read()

        for name in ("server.py", "jobs.py", "analysis.py", "__main__.py"):
            kind, body = get("/app/" + name)
            self.assertTrue(kind.startswith("text/plain"), (name, kind))      # shown, never run
            self.assertEqual(body, (ROOT / "app" / name).read_bytes(), name)
        kind, body = get("/app/app.js")                    # a page of the app keeps its own type
        self.assertIn("javascript", kind)
        self.assertEqual(body, (ROOT / "app" / "static" / "app.js").read_bytes())
        for path in ("/app/nothing.py", "/app/static/app.css", "/app/static/",
                     "/app/__pycache__/server.cpython-312.pyc", "/app/%2e%2e/menu.py"):
            self.assertEqual(self.request(path)[0], 404, path)

    def test_every_source_link_of_the_guide_is_served(self):
        """A link ../../path/file in a guide page must not be a 404 in the app."""
        import re
        missing = []
        for page in sorted((ROOT / "docs" / "onboarding").glob("*.html")):
            for href in set(re.findall(r'href="\.\./\.\./([^"#?]+)', page.read_text(encoding="utf-8"))):
                if href.endswith("/") or "." not in href.rsplit("/", 1)[-1]:
                    continue                               # a folder, or a file without a suffix
                if any(part.startswith(".") for part in href.split("/")):
                    continue                               # hidden files are refused on purpose
                if not (ROOT / href).is_file():
                    continue                               # not on this machine (data, results)
                if self.app.file_for("/" + href) is None:
                    missing.append(f"{page.name}: {href}")
        self.assertEqual(missing, [])

    def test_unknown_run_and_results_are_404(self):
        self.assertEqual(self.request("/api/runs/one?name=metrics/none_metrics.csv")[0], 404)
        self.assertEqual(self.request("/api/runs/one?name=../../etc/passwd")[0], 400)
        self.assertEqual(self.request("/api/experiments/summary?path=thesis/x.json")[0], 404)
        self.assertEqual(self.request("/api/jobs/none")[0], 404)


class MetricsWithoutMatplotlib(unittest.TestCase):
    def test_the_csv_is_written_without_matplotlib(self):
        import metrics_tracker
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        with mock.patch.dict(sys.modules, {"matplotlib": None, "matplotlib.pyplot": None}):
            collector = metrics_tracker.MetricsCollector(str(tmp), "t", 1)
            collector.record(metrics_tracker.GenerationMetrics(1, 0.1, 0.0, 0.1, 0.2, 15.0, 150.0,
                                                               100, 9, 0, 0))
            collector.close()
        self.assertTrue((tmp / "t_metrics.csv").is_file())
        self.assertFalse((tmp / "t_metrics.png").exists())
        self.assertEqual(analysis.read_metrics_csv(tmp / "t_metrics.csv")["best_energy"], [150.0])


if __name__ == "__main__":
    unittest.main()
