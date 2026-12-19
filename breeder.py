#!/usr/bin/env python3
"""Breeds formulas for a problem that is scored somewhere else.

The evolution of this repository (``SchedulerGP``: selection, crossover, mutation,
hoist) over terminals another program names, and whose formulas that program
scores. The two talk over the standard input and output, one JSON object a line:

1. the other program writes how to breed::

       {"terminals": ["a", "b"], "seed": 3, "initialize": {"populationSize": 60}}

   ``initialize`` is passed as it is to ``SchedulerGP.initialize()``;
2. this one answers with a generation, the text of every individual::

       {"generation": 0, "formulas": ["(a + b)", "(1/a)"]}

3. the other one writes a score for each, in that order, higher being better
   (a formula that could not be scored gets a very low one, not NaN)::

       {"fitness": [0.4, -1.0]}

   and gets the next generation, and so on until it closes the input.

Formulas are in the notation of ``formula_io`` (``/?`` is the protected division,
0 when the divisor is 0, and so is ``(1/x)``).

    python3 breeder.py < requests
"""
import json
import math
import sys

from formula_io import from_node, to_text
from scheduler import SchedulerGP


def main() -> int:
    asked = json.loads(sys.stdin.readline())
    names = asked["terminals"]
    gp = SchedulerGP(terminals=names, seed=asked.get("seed", -1))
    gp.initialize(**asked.get("initialize", {}))
    generation = 0
    while True:
        population = gp.getPopulation()
        formulas = [to_text(from_node(individual.tree, names)) for individual in population]
        print(json.dumps({"generation": generation, "formulas": formulas}), flush=True)
        line = sys.stdin.readline()
        if not line.strip():
            return 0
        fitness = json.loads(line)["fitness"]
        if len(fitness) != len(formulas) or not all(math.isfinite(score) for score in fitness):
            print(f"Expected {len(formulas)} finite scores.", file=sys.stderr)
            return 1
        for individual, score in zip(population, fitness):
            individual.fitness = float(score)
        gp.solveNextGeneration()
        generation += 1


if __name__ == "__main__":
    sys.exit(main())
