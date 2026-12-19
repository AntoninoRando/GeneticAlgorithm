"""Evolving trees over terminals known by name only, scored outside the module.

Run from the repository root, after building the `scheduler` extension:

    python3 -m unittest tests.test_named_terminals -v
"""
import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.getcwd())

from formula_io import from_node, to_text  # noqa: E402
from scheduler import SchedulerGP, buildTerminalRegistry  # noqa: E402

NAMES = ["a", "b", "c"]


def value(tree, env):
    """Evaluates a tree dict with the protected operators of expr_tree.h."""
    if "term" in tree:
        return env[tree["term"]]
    if "const" in tree:
        return tree["const"]
    x = [value(t, env) for t in tree["args"]]
    return {"ADD": lambda: x[0] + x[1], "SUB": lambda: x[0] - x[1], "MUL": lambda: x[0] * x[1],
            "DIV": lambda: 0.0 if abs(x[1]) < 1e-9 else x[0] / x[1],
            "MAX_OP": lambda: max(x), "MIN_OP": lambda: min(x), "NEG": lambda: -x[0],
            "ABS": lambda: abs(x[0]), "INV": lambda: 0.0 if abs(x[0]) < 1e-9 else 1.0 / x[0]}[tree["op"]]()


CASES = [{"a": a, "b": b, "c": c} for a in (-2, 1, 3) for b in (-1, 2) for c in (0.5, 4)]


def score(tree):
    """Highest (0) for a tree equal to a * b + c on every case."""
    return -sum(abs(value(tree, env) - (env["a"] * env["b"] + env["c"])) for env in CASES)


def evolve(seed, generations=25):
    gp = SchedulerGP(terminals=NAMES, seed=seed)
    gp.initialize(populationSize=200, maxDepth=4, cloneRetries=3)
    best = []
    for generation in range(generations):
        if generation:
            gp.solveNextGeneration()
        for individual in gp.getPopulation():
            individual.fitness = score(from_node(individual.tree, NAMES))
        best.append(max((i.fitness, to_text(from_node(i.tree, NAMES))) for i in gp.getPopulation()))
    return best


class NamedTerminals(unittest.TestCase):
    def test_fitness_written_from_python_drives_the_search(self):
        best = evolve(seed=3)
        self.assertAlmostEqual(best[-1][0], 0.0, msg=best[-1][1])
        fitnesses = [fitness for fitness, _ in best]
        self.assertEqual(fitnesses, sorted(fitnesses))  # elitism, on a fixed fitness

    def test_same_seed_same_evolution(self):
        self.assertEqual(evolve(seed=5, generations=6), evolve(seed=5, generations=6))

    def test_same_draws_as_the_scheduling_registry(self):
        """Only the names differ: the scheduling constructor is the same evolution."""
        names = [t.name for t in buildTerminalRegistry()]
        texts = []
        for gp in (SchedulerGP([], [], 7), SchedulerGP(terminals=names, seed=7)):
            gp.initialize(populationSize=50, maxDepth=4)
            for _ in range(3):
                for i, individual in enumerate(gp.getPopulation()):
                    individual.fitness = float(i % 11)
                gp.solveNextGeneration()
            texts.append([to_text(from_node(i.tree, names)) for i in gp.getPopulation()])
        self.assertEqual(*texts)

    def test_breeder_answers_a_generation_for_every_score(self):
        said = [{"terminals": ["a.b", "c"], "seed": 3, "initialize": {"populationSize": 10, "maxDepth": 4}},
                {"fitness": [float(i) for i in range(10)]}]
        told = subprocess.run([sys.executable, "breeder.py"], input="".join(json.dumps(line) + "\n" for line in said),
                              capture_output=True, text=True, check=True).stdout.splitlines()
        generations = [json.loads(line) for line in told]
        self.assertEqual([g["generation"] for g in generations], [0, 1])
        self.assertEqual([len(g["formulas"]) for g in generations], [10, 10])
        self.assertIn(generations[0]["formulas"][9], generations[1]["formulas"])  # the best is kept

    def test_no_terminals_is_refused(self):
        with self.assertRaises(ValueError):
            SchedulerGP(terminals=[])


if __name__ == "__main__":
    unittest.main()
