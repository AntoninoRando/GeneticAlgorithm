"""The two exact markers of the original run's outcome in the default loader
(thesis/literature_notes.md section 20), on a world built in code:

* a rejected row logs no queue length, so its task's job.ram is the midpoint
  of its type's range;
* a server with no row that logs a queue length gets sat.elevationAngle 45.0.

main.py leaves both inputs out of the terminal set by default
(main.PROFILE_INPUTS).  These tests pin the cause, so a loader change that
removes it (or a new one) shows up here.
"""
import csv
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import scheduler  # noqa: E402,F401  (the loader imports it)
from data_processing.data_factory import (create_jobs_from_csv,  # noqa: E402
                                          create_satellites_from_csv)

COLUMNS = ["Task ID", "Status", "Task Type", "Arrival Time (System)", "Execution time",
           "transfer_time", "Image_Size_MB", "Queue length", "Server Name",
           "Remaining_energy [J]"]
ROWS = [
    # Two completed tasks on server A, one rejected task on server B.
    ["1", "Completed", "CPU_Intensive", "0", "2.0", "0.5", "10", "0", "A", "100"],
    ["2", "Completed", "CPU_Intensive", "1", "4.0", "0.9", "20", "10", "A", "90"],
    ["3", "Rejected", "CPU_Intensive", "2", "3.0", "0.0", "15", "", "B", "80"],
]


class ProfileLeakMarkers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.path = os.path.join(cls.dir.name, "world.csv")
        with open(cls.path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(COLUMNS)
            w.writerows(ROWS)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def test_rejected_task_gets_the_midpoint_ram(self):
        jobs = create_jobs_from_csv(self.path)
        self.assertEqual(len(jobs), 3)
        # CPU_Intensive: ram = 4 + 8 q, q the queue length rescaled to [0, 1].
        self.assertAlmostEqual(jobs[0].ram, 4.0)
        self.assertAlmostEqual(jobs[1].ram, 12.0)
        self.assertAlmostEqual(jobs[2].ram, 8.0)      # no queue length: midpoint

    def test_server_without_queue_length_gets_45(self):
        sats = create_satellites_from_csv(self.path, seed=0)
        by_name = {s.name: s for s in sats}
        self.assertEqual(by_name["B"].elevationAngle, 45.0)
        self.assertLess(by_name["A"].elevationAngle, 14.0)

    def test_load_ratio_is_zero(self):
        # sat.loadRatio = |tasks| / cpuCapacity, and the loader leaves tasks
        # empty: the input is a constant, not an outcome marker.
        for s in create_satellites_from_csv(self.path, seed=0):
            self.assertEqual(len(s.tasks), 0)


if __name__ == "__main__":
    unittest.main()
