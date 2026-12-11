"""End-to-end test of the formula log of main.py and of formula_test.py.

A short training run on the demo data (written to a temporary folder, so no
data/ is needed) writes its formula log; formula_test.py then rebuilds the
worlds of the run and scores its formulas.  The check that matters: a formula
scored on its rebuilt training world gives exactly the C, R, E the run logged.
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.getcwd())

import scheduler  # noqa: E402

HAVE_CONST = hasattr(scheduler.ExprNode(), "constValue")


@unittest.skipUnless(HAVE_CONST, "needs the scheduler module with ExprNode.constValue")
class FormulaTest(unittest.TestCase):
    TRAIN_ARGS = ()                 # extra main.py options of the training run

    @classmethod
    def setUpClass(cls):
        import main
        import formula_test
        cls.main, cls.ft = main, formula_test
        cls.tmp = Path(tempfile.mkdtemp())
        cls._old_dir = main.DEMO_DIR
        main.DEMO_DIR = str(cls.tmp / "demo")
        config, _ = main.resolve_config(
            ["-c", "demo", "--generations", "40", "--population", "30",
             "--convergence-threshold", "8", "--enable-metrics",
             "--metrics-dir", str(cls.tmp), "--metrics-prefix", "t", *cls.TRAIN_ARGS])
        with contextlib.redirect_stdout(io.StringIO()):
            main.run_genetic_algorithm(config)
        cls.log_path = cls.tmp / "t_formulas.jsonl"

    @classmethod
    def tearDownClass(cls):
        cls.main.DEMO_DIR = cls._old_dir
        shutil.rmtree(cls.tmp)

    def score(self, *argv):
        out = self.tmp / "out.json"
        with contextlib.redirect_stdout(io.StringIO()):
            self.ft.main_cli(["--log", str(self.log_path), "--out", str(out), *argv])
        return json.loads(out.read_text(encoding="utf-8"))

    def test_the_log_follows_the_run(self):
        import formula_io
        log = formula_io.read_log(self.log_path)
        self.assertTrue(log["run"]["demo"])
        self.assertEqual(log["run"]["terminals"], [t.name for t in scheduler.buildTerminalRegistry()])
        changes = [r for r in log["best"] if r["world_change"]]
        self.assertTrue(changes, "the run should have changed world at least once")
        # one world line per world the run trained on, and every change has "next"
        self.assertEqual(len([w for w in log["worlds"] if w["slot"] == 0]), len(changes) + 1)
        for r in changes:
            self.assertIn("next", r)
        # the run finished: the log ends with its end line, and records the
        # inputs the GP could not draw (the leakage inputs by default)
        self.assertTrue(log["complete"])
        self.assertIn("job.transferTime", log["run"]["excluded_terminals"])
        # the logged metrics are those of the metrics CSV at that generation
        import csv
        with (self.tmp / "t_metrics.csv").open(encoding="utf-8") as handle:
            rows = {int(row["generation"]): row for row in csv.DictReader(handle)}
        for r in log["best"]:
            self.assertAlmostEqual(r["C"], float(rows[r["generation"]]["best_completion_ratio"]))
            self.assertEqual(r["world_change"], rows[r["generation"]]["world_reset"] == "1")

    def test_visited_worlds_are_the_training_snapshots(self):
        out = self.score("--worlds", "visited", "--which", "all")
        self.assertEqual(out["worlds"]["mode"], "visited")
        self.assertTrue(all(out["worlds"]["in_sample"]))
        check = out["check"]
        # every best line on its world, and every world change on the next one
        import formula_io
        log = formula_io.read_log(self.log_path)
        expected = len(log["best"]) + sum("next" in r for r in log["best"])
        self.assertEqual(check["checked"] + check["not_comparable"], expected)
        self.assertEqual(check["skipped"], 0)
        self.assertEqual(check["same"], check["checked"], check["first_difference"])
        self.assertTrue(out["log_complete"])

    def test_unseen_worlds_typed_formulas_and_baselines(self):
        out = self.score("--formula", "(-job.arrivalTime)", "--baselines", "--count", "5",
                         "--schedules", "1")
        self.assertEqual(out["worlds"]["mode"], "unseen")
        self.assertFalse(any(out["worlds"]["in_sample"]))
        # the demo data is one simulation run: unseen worlds are of that run
        self.assertEqual(set(out["worlds"]["relation"]), {"same_run"})
        # the self-check runs whatever the worlds scored
        self.assertGreater(out["check"]["checked"], 0)
        self.assertEqual(out["check"]["same"], out["check"]["checked"])
        # a rule using an input the GP could not draw is flagged; the fair one is not
        by_label = {f["label"]: f for f in out["formulas"]}
        self.assertEqual(by_label["Shortest job first"]["excluded_inputs"], ["job.transferTime"])
        self.assertEqual(by_label["Shortest execution first"]["excluded_inputs"], [])
        self.assertEqual(by_label["FCFS (first-fit)"]["excluded_inputs"], [])
        typed = [f for f in out["formulas"] if f["origin"] == "typed"][0]
        fcfs = [f for f in out["formulas"] if f["label"].startswith("FCFS")][0]
        # the same rule typed by hand and as a baseline: the same numbers
        self.assertEqual(typed["per_world"], fcfs["per_world"])
        for f in out["formulas"]:
            self.assertEqual(len(f["per_world"]), len(out["worlds"]["indices"]))
        # schedules of the first world only, one per formula, inside the snapshot
        self.assertEqual(len(out["schedules"]), len(out["formulas"]))
        s = out["schedules"][0]
        self.assertTrue(all(0 <= b["lane"] < len(s["lanes"]) and b["end"] >= b["start"]
                            for b in s["bars"]))
        c = [f for f in out["formulas"] if f["id"] == s["formula"]][0]["per_world"][0]["C"]
        self.assertAlmostEqual(len(s["bars"]) / s["jobs"], c)

    def test_bad_requests_stop_with_a_message(self):
        with self.assertRaises(SystemExit):
            self.score("--formula", "job.nope")
        with self.assertRaises(SystemExit):
            self.score("--worlds", "999")

    def test_a_log_of_other_data_is_refused(self):
        # a world file of the log that is not the file of that index here
        lines = self.log_path.read_text(encoding="utf-8").splitlines()
        changed, done = [], False
        for line in lines:
            record = json.loads(line)
            if record.get("type") == "world" and not done:      # the first world line
                record["path"] = "elsewhere/not_this_world.csv"
                done = True
            changed.append(json.dumps(record))
        other = self.tmp / "other_formulas.jsonl"
        other.write_text("\n".join(changed) + "\n", encoding="utf-8")
        with self.assertRaises(SystemExit), contextlib.redirect_stdout(io.StringIO()):
            self.ft.main_cli(["--log", str(other)])

    def tampered(self, change) -> Path:
        """A copy of the log with change(record) applied to every record."""
        lines = [json.loads(line) for line in
                 self.log_path.read_text(encoding="utf-8").splitlines()]
        path = self.tmp / "tampered_formulas.jsonl"
        path.write_text("\n".join(json.dumps(change(r) or r) for r in lines) + "\n",
                        encoding="utf-8")
        return path

    def test_the_self_check_fails_when_the_world_is_not_the_run_s(self):
        # negative controls: the first world logged as another file (index and
        # name consistent, so check_paths lets it through), or a wrong logged
        # value.  (A wrong seed is no control here: on the demo worlds the
        # seed does not change the snapshot.)
        import formula_io
        paths = self.ft.world_files(formula_io.read_log(self.log_path)["run"])

        def wrong_file(r):
            if r.get("type") == "world" and r["world"] == 0 and r["slot"] == 0:
                r["file_index"] = (r["file_index"] + len(paths) // 2) % len(paths)
                r["path"] = paths[r["file_index"]]

        def wrong_value(r):
            if r.get("type") == "best" and r["generation"] == 1:
                r["C"] = r["C"] + 0.01
        for change in (wrong_file, wrong_value):
            out_path = self.tmp / "tampered.json"
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                status = self.ft.main_cli(["--log", str(self.tampered(change)), "--worlds",
                                           "visited", "--out", str(out_path)])
            out = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(status, 1, change.__name__)
            self.assertFalse(out["check"]["valid"], change.__name__)
            self.assertLess(out["check"]["same"], out["check"]["checked"], change.__name__)

    def test_r_and_e_leave_out_worlds_with_nothing_scheduled(self):
        per = [{"C": 0.5, "R": 10.0, "E": 4.0}, {"C": 0.0, "R": 0.0, "E": 0.0}]
        s = self.ft.summarize(per)
        self.assertEqual((s["C"]["n"], s["R"]["n"], s["E"]["mean"], s["none_scheduled"]),
                         (2, 1, 4.0, 1))
        self.assertAlmostEqual(s["C"]["mean"], 0.25)


class PoolOfTwoWorlds(FormulaTest):
    """The same checks on a run scored on two worlds per generation: the log
    measures on the first world of the pool (slot 0)."""
    TRAIN_ARGS = ("--worlds-per-eval", "2")

    def test_unseen_worlds_typed_formulas_and_baselines(self):
        # two worlds per step visit every demo file: "unseen" falls back to
        # the visited worlds, marked in-sample, and says so
        out = self.score("--baselines", "--count", "3")
        self.assertEqual(out["worlds"]["mode"], "visited")
        self.assertTrue(all(out["worlds"]["in_sample"]))
        self.assertIn("visited in training", out["worlds"]["note"])
        self.assertTrue(out["check"]["valid"])
        self.assertGreater(out["check"]["checked"], 0)

    def test_the_log_has_two_slots_per_world(self):
        import formula_io
        log = formula_io.read_log(self.log_path)
        self.assertEqual(log["run"]["worlds_per_eval"], 2)
        self.assertEqual({w["slot"] for w in log["worlds"]}, {0, 1})


class WorldPlan(unittest.TestCase):
    """world_plan without the module: which worlds, and how they relate to training."""

    def setUp(self):
        import formula_test
        self.ft = formula_test
        # 12 files, 3 simulation runs of 4 windows; training visited 0, 1 and 5
        self.runs = [0] * 4 + [1] * 4 + [2] * 4
        self.log = {"worlds": [{"file_index": i, "seed": 7 + i} for i in (0, 1, 5)]}

    def test_unseen_prefers_runs_the_training_never_touched(self):
        plan = self.ft.world_plan(self.log, "unseen", 3, 12, self.runs)
        self.assertEqual(set(plan["relation"]), {"other_run"})
        self.assertTrue(all(self.runs[i] == 2 for i in plan["indices"]))
        self.assertEqual(plan["seeds"], [1000 + i for i in plan["indices"]])

    def test_one_run_gives_same_run_worlds_spread_evenly(self):
        plan = self.ft.world_plan(self.log, "unseen", 3, 12, None)
        self.assertEqual(set(plan["relation"]), {"same_run"})
        self.assertNotIn(0, plan["indices"])
        self.assertGreater(max(plan["indices"]) - min(plan["indices"]), 3)   # not the first three
        self.assertIn("correlated", plan["note"])

    def test_visited_and_chosen_keep_the_training_seeds(self):
        plan = self.ft.world_plan(self.log, "visited", 0, 12, self.runs)
        self.assertEqual(plan["indices"], [0, 1, 5])
        self.assertEqual(plan["seeds"], [7, 8, 12])
        self.assertTrue(all(plan["in_sample"]))
        plan = self.ft.world_plan(self.log, "4-6", 0, 12, self.runs)
        self.assertEqual(plan["relation"], ["same_run", "trained", "same_run"])


class ExcludedInputsFallback(unittest.TestCase):
    """A log without excluded_terminals predates the profile inputs being left
    out, so the assumed set must not contain them."""

    def test_recorded_list_wins(self):
        import formula_test
        names = [t.name for t in scheduler.buildTerminalRegistry()]
        self.assertEqual(formula_test.excluded_inputs({"excluded_terminals": ["job.ram"]}, names),
                         (["job.ram"], None))

    def test_old_log_keeps_profile_inputs_drawable(self):
        import formula_test
        import main
        names = [t.name for t in scheduler.buildTerminalRegistry()]
        excluded, note = formula_test.excluded_inputs({}, names)
        self.assertEqual(sorted(excluded),
                         sorted(["job.numberOfHops", "job.transferTime", "pair.transferEstimate"]))
        self.assertFalse(set(main.PROFILE_INPUTS) & set(excluded))
        self.assertIn("unknown", note)


if __name__ == "__main__":
    unittest.main()
