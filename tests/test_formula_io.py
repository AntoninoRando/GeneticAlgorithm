"""Tests of formula_io.py: formulas as text and JSON, and the formula log.

The text and log tests need nothing; the ExprNode tests need the compiled
module built with ExprNode.constValue (bindings.cpp) and are skipped without it.
No data/ needed.
"""
import json
import os
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.getcwd())

import formula_io  # noqa: E402
from formula_io import FormulaError, parse, to_text  # noqa: E402

NAMES = ["job.arrivalTime", "job.executionTime", "sat.cpuBusyUntil", "sat.remainingEnergy"]

try:
    import scheduler
    HAVE_MODULE = hasattr(scheduler.ExprNode(), "constValue")
except ImportError:                                          # pragma: no cover
    scheduler, HAVE_MODULE = None, False


def term(name):
    return {"term": name}


class Text(unittest.TestCase):
    def test_the_notation_of_toString_reads_back(self):
        # As ExprNode::toString prints it (constants with 3 decimals).
        text = ("(1/(MAX(job.executionTime, sat.remainingEnergy) * (job.arrivalTime "
                "/? (-sat.cpuBusyUntil))))")
        tree = parse(text, NAMES)
        self.assertEqual(tree["op"], "INV")
        mul = tree["args"][0]
        self.assertEqual(mul["op"], "MUL")
        self.assertEqual(mul["args"][0]["op"], "MAX_OP")
        self.assertEqual(mul["args"][1]["op"], "DIV")
        self.assertEqual(mul["args"][1]["args"][1], {"op": "NEG", "args": [term("sat.cpuBusyUntil")]})
        self.assertEqual(to_text(tree), text)

    def test_constants_keep_every_digit_and_their_sign(self):
        tree = {"op": "SUB", "args": [{"const": -0.123456789}, {"op": "NEG", "args": [{"const": 2.5}]}]}
        text = to_text(tree)
        self.assertEqual(text, "(-0.123456789 - (- 2.5))")
        self.assertEqual(parse(text), tree)
        self.assertEqual(parse("(job.arrivalTime + -0.500)", NAMES)["args"][1], {"const": -0.5})
        self.assertEqual(parse("-3"), {"const": -3.0})

    def test_precedence_and_functions_typed_by_hand(self):
        tree = parse("job.arrivalTime + job.executionTime * 2 - abs(sat.cpuBusyUntil)", NAMES)
        self.assertEqual(to_text(tree),
                         "((job.arrivalTime + (job.executionTime * 2)) - ABS(sat.cpuBusyUntil))")
        self.assertEqual(parse("INV(job.arrivalTime)", NAMES), parse("(1/job.arrivalTime)", NAMES))
        self.assertEqual(parse("NEG(job.arrivalTime)", NAMES), parse("(-job.arrivalTime)", NAMES))
        # "/" is the protected division; "1 / x" is DIV, "(1/x)" is INV
        self.assertEqual(parse("job.arrivalTime / 2", NAMES)["op"], "DIV")
        self.assertEqual(parse("(1 / job.arrivalTime)", NAMES)["op"], "DIV")
        self.assertEqual(parse("a - -b")["args"][1], {"op": "NEG", "args": [term("b")]})

    def test_one_over_is_inv_only_around_a_single_operand(self):
        one = {"const": 1.0}

        def div(a, b):
            return {"op": "DIV", "args": [a, b]}
        x, y = term("x"), term("y")
        # the shapes toString prints: an input, a function, a bracketed group
        self.assertEqual(parse("(1/x)"), {"op": "INV", "args": [x]})
        self.assertEqual(parse("(1/MAX(x, y))")["op"], "INV")
        self.assertEqual(parse("(1/(x + y))"), {"op": "INV", "args": [{"op": "ADD", "args": [x, y]}]})
        # anything else inside the brackets keeps the usual precedence
        self.assertEqual(parse("(1/x + y)"), {"op": "ADD", "args": [div(one, x), y]})
        self.assertEqual(parse("(1/2 * x)"), {"op": "MUL", "args": [div(one, {"const": 2.0}), x]})
        self.assertEqual(parse("(1/x - 3)"), {"op": "SUB", "args": [div(one, x), {"const": 3.0}]})
        self.assertEqual(parse("1/x + y"), {"op": "ADD", "args": [div(one, x), y]})
        self.assertEqual(parse("(1/x + y)"), parse("1/x + y"))

    def test_mistakes_are_explained(self):
        for text, part in (("", "empty"), ("(job.arrivalTime", "expected ')'"),
                           ("job.nope + 1", "unknown input"), ("MAX(job.arrivalTime)", "expected ','"),
                           ("job.arrivalTime job.arrivalTime", "unexpected"), ("1 + ", "ends too early"),
                           ("job.arrivalTime $ 2", "unexpected character")):
            with self.assertRaises(FormulaError) as caught:
                parse(text, NAMES)
            self.assertIn(part, str(caught.exception), text)

    def test_random_trees_survive_text(self):
        rng = random.Random(4)
        for _ in range(300):
            tree = random_tree(rng, 5)
            self.assertEqual(parse(to_text(tree), NAMES), tree, to_text(tree))
            self.assertEqual(formula_io.size(tree), count_nodes(tree))


def random_tree(rng, depth):
    if depth == 0 or rng.random() < 0.25:
        if rng.random() < 0.3:
            return {"const": round(rng.uniform(-5, 5), rng.choice([0, 3, 12]))}
        return term(rng.choice(NAMES))
    op = rng.choice(sorted(formula_io.OPERATORS))
    tree = {"op": op, "args": [random_tree(rng, depth - 1) for _ in range(formula_io.ARITY[op])]}
    # NEG of a constant prints as "(- c)"; NEG of a negative constant is fine too
    return tree


def count_nodes(tree):
    return 1 + sum(count_nodes(a) for a in tree.get("args", []))


class Log(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_path_is_next_to_the_metrics(self):
        self.assertEqual(formula_io.log_path(Path("metrics/run_1_metrics.csv")),
                         Path("metrics/run_1_formulas.jsonl"))

    def test_lines_only_when_the_formula_or_the_world_changes(self):
        log = formula_io.FormulaLog(self.tmp / "x_formulas.jsonl", {"seed": 3})
        log.world(0, 0, 0, "w0.csv", 11)
        a, b = term("job.arrivalTime"), {"op": "NEG", "args": [term("job.arrivalTime")]}
        self.assertTrue(log.best(1, 0, 0.1, a, (0.2, 10.0, 5.0), False))
        self.assertFalse(log.best(2, 0, 0.1, a, (0.2, 10.0, 5.0), False))
        self.assertTrue(log.best(3, 0, 0.2, b, (0.3, 9.0, 5.0), False))
        self.assertTrue(log.best(4, 0, 0.2, b, (0.3, float("nan"), 5.0), True, (0.1, 12.0, 6.0)))
        log.world(1, 0, 1, "w1.csv", 12)
        self.assertFalse(formula_io.read_log(self.tmp / "x_formulas.jsonl")["complete"])
        log.close()
        log.close()                                        # a second close writes nothing
        self.assertTrue(formula_io.read_log(self.tmp / "x_formulas.jsonl")["complete"])
        # a version-1 log (before the end line existed): completeness unknown
        old = self.tmp / "old_formulas.jsonl"
        old.write_text(json.dumps({"type": "run", "version": 1}) + "\n", encoding="utf-8")
        self.assertIsNone(formula_io.read_log(old)["complete"])
        self.assertEqual(sum('"end"' in line for line in
                             (self.tmp / "x_formulas.jsonl").read_text(encoding="utf-8").splitlines()), 1)
        # a line cut off by a run still writing is skipped
        with (self.tmp / "x_formulas.jsonl").open("a", encoding="utf-8") as handle:
            handle.write('{"type": "best", "generation": 5, "te')
        read = formula_io.read_log(self.tmp / "x_formulas.jsonl")
        self.assertEqual(read["run"]["seed"], 3)
        self.assertEqual([w["seed"] for w in read["worlds"]], [11, 12])
        self.assertEqual([r["generation"] for r in read["best"]], [1, 3, 4])
        last = read["best"][-1]
        self.assertTrue(last["world_change"])
        self.assertIsNone(last["R"])                       # NaN is not JSON
        self.assertEqual(last["next"], {"C": 0.1, "R": 12.0, "E": 6.0})
        self.assertEqual(last["text"], "(-job.arrivalTime)")


@unittest.skipUnless(HAVE_MODULE, "needs the scheduler module with ExprNode.constValue")
class Nodes(unittest.TestCase):
    def test_trees_of_a_population_survive_json_exactly(self):
        sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
        from test_paper_features import make_job, make_sat
        names = [t.name for t in scheduler.buildTerminalRegistry()]
        jobs = [make_job(i, arrival=i % 4, execution=5 + 3 * (i % 5)) for i in range(12)]
        sats = [make_sat(k, energy=60 + 20 * k) for k in range(4)]
        snap = scheduler.SimulationSnapshot(3.0, sats, jobs, 1.0)
        evaluator = scheduler.FitnessEvaluator(scheduler.buildTerminalRegistry())
        gp = scheduler.SchedulerGP(sats, jobs, seed=9)
        gp.initialize(populationSize=40, maxDepth=5)
        population = gp.getPopulation()
        holder = population[0]
        for ind in list(population)[1:]:
            tree = formula_io.from_node(ind.tree, names)
            stored = json.loads(json.dumps(tree))
            want = evaluator.evaluate_single(ind, snap)
            holder.tree = formula_io.to_node(stored, scheduler, names)
            self.assertEqual(evaluator.evaluate_single(holder, snap), want)
            self.assertEqual(formula_io.size(stored), ind.tree.size())
            self.assertEqual(formula_io.from_node(holder.tree, names), tree)

    def test_unknown_input_is_refused(self):
        names = [t.name for t in scheduler.buildTerminalRegistry()]
        with self.assertRaises(FormulaError):
            formula_io.to_node({"term": "job.nope"}, scheduler, names)


if __name__ == "__main__":
    unittest.main()
