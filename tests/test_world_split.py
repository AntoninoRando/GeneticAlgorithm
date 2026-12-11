"""Train/test split of the thesis experiments (thesis/experiments/world_split.py).

Pure index logic: needs neither the scheduler module nor data/.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "thesis" / "experiments"))

import world_split as ws  # noqa: E402

FIVE_RUNS = [i // 30 for i in range(150)]          # data/realistic: 5 runs x 30 windows


class FoldsOverRuns(unittest.TestCase):
    def test_test_run_is_seed_mod_runs_and_never_trained_on(self):
        for seed in range(10):
            sp = ws.split_indices(FIVE_RUNS, "runfolds", seed)
            self.assertEqual(sp["fold"], seed % 5)
            self.assertEqual(sp["test"], list(range(30 * (seed % 5), 30 * (seed % 5) + 30)))
            self.assertNotIn(sp["fold"], {FIVE_RUNS[i] for i in sp["train"]})
            self.assertEqual(sp["train_runs"], [r for r in range(5) if r != seed % 5])

    def test_twenty_worlds_five_per_run_evenly_spaced_and_interleaved(self):
        sp = ws.split_indices(FIVE_RUNS, "runfolds", 0)
        self.assertEqual(len(sp["train"]), 20)
        self.assertEqual(len(set(sp["train"])), 20)
        # Run 1 contributes windows 3, 9, 15, 21, 27 of its 30.
        self.assertEqual(sorted(i for i in sp["train"] if FIVE_RUNS[i] == 1),
                         [33, 39, 45, 51, 57])
        # Interleaved: the first four entries come from four different runs.
        self.assertEqual([FIVE_RUNS[i] for i in sp["train"][:4]], [1, 2, 3, 4])

    def test_every_run_is_trained_and_tested_over_the_folds(self):
        tested, trained = set(), set()
        for seed in range(5):
            sp = ws.split_indices(FIVE_RUNS, "runfolds", seed)
            tested.add(sp["fold"])
            trained.update(sp["train_runs"])
        self.assertEqual(tested, set(range(5)))
        self.assertEqual(trained, set(range(5)))

    def test_auto_picks_folds_on_several_runs_and_first20_on_one(self):
        self.assertEqual(ws.split_indices(FIVE_RUNS, "auto", 3)["split"], "runfolds")
        one = ws.split_indices([0] * 30, "auto", None)
        self.assertEqual(one["split"], "first20")
        self.assertEqual(one["train"], list(range(20)))
        self.assertEqual(one["test"], list(range(20, 30)))

    def test_first20_reproduces_the_old_split_on_five_runs(self):
        sp = ws.split_indices(FIVE_RUNS, "first20")
        self.assertEqual(sp["train"], list(range(20)))
        self.assertEqual(sp["test"], list(range(20, 150)))
        self.assertEqual(sp["train_runs"], [0])

    def test_one_run_arms_share_the_test_run(self):
        for seed in range(5):
            folds = ws.split_indices(FIVE_RUNS, "runfolds", seed)
            one = ws.split_indices(FIVE_RUNS, "onerun", seed)
            spaced = ws.split_indices(FIVE_RUNS, "onerun_spaced", seed)
            other = (seed + 1) % 5
            self.assertEqual(one["test"], folds["test"])
            self.assertEqual(spaced["test"], folds["test"])
            self.assertEqual(one["train"], list(range(30 * other, 30 * other + 20)))
            self.assertEqual(len(spaced["train"]), 20)
            self.assertEqual(spaced["train_runs"], [other])
            self.assertEqual(one["train_runs"], [other])

    def test_errors(self):
        with self.assertRaises(ValueError):
            ws.split_indices(FIVE_RUNS, "runfolds", None)       # needs a seed
        with self.assertRaises(ValueError):
            ws.split_indices([0] * 30, "runfolds", 0)            # needs two runs
        with self.assertRaises(ValueError):
            ws.split_indices([0] * 20, "first20")                # needs more than 20
        with self.assertRaises(ValueError):
            ws.split_indices(FIVE_RUNS, "random", 0)

    def test_uneven_quota_still_gives_twenty(self):
        runs = [i // 30 for i in range(30 * 4)]                 # 4 runs: 3 train runs
        sp = ws.split_indices(runs, "runfolds", 0)
        per_run = [sum(1 for i in sp["train"] if runs[i] == r) for r in (1, 2, 3)]
        self.assertEqual(per_run, [7, 7, 6])


class WorldRuns(unittest.TestCase):
    def _worlds(self, root, report, windows):
        worlds = Path(root) / "worlds"
        worlds.mkdir()
        if report is not None:
            (Path(root) / "report.json").write_text(json.dumps(report))
        entries = []
        for w in windows:
            name = f"world_{w:03d}.csv"
            (worlds / name).write_text("x\n")
            entries.append({"file": name, "window_index": w})
        (worlds / "manifest.json").write_text(json.dumps({"worlds": entries}))
        return [str(worlds / e["file"]) for e in entries]

    def test_runs_from_report_and_manifest_window_index(self):
        with tempfile.TemporaryDirectory() as root:
            # Window 2 is missing (an empty window): run membership follows the
            # window index, not the position in the list.
            paths = self._worlds(root, {"runs": 2, "window_s": 10.0,
                                        "scenario": {"duration_s": 30.0}}, [0, 1, 3, 4, 5])
            self.assertEqual(ws.world_runs(paths), [0, 0, 1, 1, 1])

    def test_no_report_means_one_run(self):
        with tempfile.TemporaryDirectory() as root:
            paths = self._worlds(root, None, [0, 1, 2])
            self.assertEqual(ws.world_runs(paths), [0, 0, 0])

    def test_window_after_last_run_is_an_error(self):
        with tempfile.TemporaryDirectory() as root:
            paths = self._worlds(root, {"runs": 1, "window_s": 10.0,
                                        "scenario": {"duration_s": 20.0}}, [0, 1, 2])
            with self.assertRaises(ValueError):
                ws.world_runs(paths)

    def test_realistic_data_if_present(self):
        repo = Path(__file__).resolve().parents[1]
        worlds = repo / "data" / "realistic" / "worlds"
        if not (worlds / "manifest.json").is_file():
            self.skipTest("needs data/realistic/worlds")
        sys.path.insert(0, str(repo))
        from data_processing.csv_preprocessing import load_world_paths
        paths = [str(p) for p in load_world_paths(str(worlds))]
        runs = ws.world_runs(paths)
        report = json.loads((worlds.parent / "report.json").read_text())
        self.assertEqual(len(set(runs)), report["runs"])
        self.assertEqual(runs, sorted(runs))


if __name__ == "__main__":
    unittest.main()
