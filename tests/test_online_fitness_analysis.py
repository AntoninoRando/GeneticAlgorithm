"""The statistics helpers of the online-fitness experiment
(thesis/experiments/results_online_fitness_realistic/posthoc.py): hand-computed cases.
Standard library only, so it also runs without the scheduler module or the data."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "thesis", "experiments", "results_online_fitness_realistic"))

import posthoc  # noqa: E402


class Wilcoxon(unittest.TestCase):
    def test_all_differences_positive(self):
        # W+ takes its largest value; only 2 of the 2^5 sign patterns are as extreme.
        self.assertAlmostEqual(posthoc.wilcoxon_exact_p([0.1, 0.2, 0.3, 0.4, 0.5]), 2 / 32)

    def test_zeros_are_dropped(self):
        self.assertAlmostEqual(posthoc.wilcoxon_exact_p([0.0, 0.1, 0.0, 0.2, 0.3]), 2 / 8)
        self.assertEqual(posthoc.wilcoxon_exact_p([0.0, 0.0]), 1.0)

    def test_balanced_differences_give_one(self):
        self.assertEqual(posthoc.wilcoxon_exact_p([1.0, -1.0, 2.0, -2.0]), 1.0)

    def test_sign_of_the_differences_does_not_matter(self):
        d = [0.3, -0.1, 0.25, 0.4, -0.05, 0.2]
        self.assertAlmostEqual(posthoc.wilcoxon_exact_p(d), posthoc.wilcoxon_exact_p([-x for x in d]))

    def test_hand_enumerated(self):
        # |d| ranks 1, 2, 3 with signs -, +, +: W+ = 5, W- = 1.  Patterns with a rank
        # sum <= 1 are {} and {1}: 2 of 8, doubled for the two sides.
        self.assertAlmostEqual(posthoc.wilcoxon_exact_p([-1.0, 2.0, 3.0]), 4 / 8)


class Holm(unittest.TestCase):
    def test_step_down(self):
        # Sorted 0.01, 0.03, 0.04 -> 3*0.01, 2*0.03, then max(0.06, 1*0.04).
        adjusted = posthoc.holm([0.01, 0.04, 0.03])
        for got, want in zip(adjusted, [0.03, 0.06, 0.06]):
            self.assertAlmostEqual(got, want)

    def test_capped_at_one_and_in_input_order(self):
        self.assertEqual(posthoc.holm([0.9, 0.5]), [1.0, 1.0])
        self.assertEqual(posthoc.holm([0.2]), [0.2])


class A12(unittest.TestCase):
    def test_values(self):
        self.assertEqual(posthoc.a12([1, 2, 3], [1, 2, 3]), 0.5)
        self.assertEqual(posthoc.a12([4, 5], [1, 2, 3]), 1.0)
        self.assertAlmostEqual(posthoc.a12([1, 3], [2, 2]), 0.5)


if __name__ == "__main__":
    unittest.main()
