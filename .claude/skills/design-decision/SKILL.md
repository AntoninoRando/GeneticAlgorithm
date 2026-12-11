---
name: design-decision
description: Use before implementing any change to the GP/GA algorithm (representation, terminals and functions, initialisation, selection, crossover, mutation, elitism, bloat control, fitness and weights, multi-objective handling, decoder, parameters, evaluation protocol), and when the user proposes such a change. Produces a decision record and makes sure the user decides with the evidence in front of them.
---

# Making and recording an algorithm decision

The thesis must be able to answer, for every choice: *what else could you have
done, why this, and what is the evidence?* This skill makes that answer exist
before the code does.

## 1. Before writing code: present the options

Reply to the user with, in this order:

1. **The question** in one sentence (e.g. "How should the depth limit be
   enforced after crossover?").
2. **Two to four options**, including the current behaviour and the option the
   literature recommends. For each: one line on how it works, the papers that
   propose or test it (checked with the `cite-verify` skill), and the known
   properties (with the `formalize` skill).
3. **What the literature says**, honestly: established, contested, or silent.
   If the user's idea has no support or goes against the literature, say so
   now and name what the literature recommends (CLAUDE.md, Goal 2).
4. **Your recommendation** and what would change your mind.
5. **How to test it**: the experiment, following the `experiment-protocol`
   skill, with an estimate of its cost.

Use plan mode for anything larger than a parameter change. Wait for the
user's choice: the decision is theirs.

## 2. The decision record

Add a numbered section to `thesis/literature_notes.md` (as sections 16 and 18
do), with these headings:

- **Question.**
- **Options considered**, with their sources and reading levels.
- **What supports the choice**: papers, maths, or both. Say which parts are
  your own derivation or transfer from another setting.
- **Scope of the criterion.** If the choice rests on a criterion that applies
  to a whole class of components (e.g. "an input is legitimate only if it is
  known at decision time"), apply it to **every** member of the class and
  record the result for each, not only to the one that prompted the change.
  The referee review of 2026-12-11 found that excluding two inputs for leakage
  while not testing the others left two leaky inputs in the default set.
- **Experiment**: link to the plan in the results folder's README, written
  before the run (`experiment-protocol` skill), then command, seeds, split,
  data set, results table, test, effect size, where the results are stored.
  Or "not run yet".
- **Reading** of the results, including what they do *not* show.
- **Decision (date)**: who decided, and what is now the default. Note what
  stays reproducible (old flags, old configurations).
- **Status**: *established* (supported by the literature in a related
  setting), or *novel / heuristic choice* (no direct support). A novel choice
  is allowed when the user chooses it, but it must carry this label in the
  code comment, the thesis and the guide.
- **Not covered**: what is still open.

## 3. Implementing it

- Code comment next to the implementation with the bib key(s), and the label
  "novel/heuristic choice, see literature_notes.md section N" when it applies.
- Keep the old behaviour reachable behind a flag or configuration when results
  already published in the thesis depend on it. A new `main.py` option also
  goes into `menu.SETTINGS` (AGENT.md).
- Thesis: the formal description in `method.tex`; results in
  `experiments.tex`.
- Guide: the pages describing the component, plus `changelog.html` (CLAUDE.md,
  Goal 1).
- Build in WSL, run the tests, run `python3 scripts/check_bib.py`.

## 4. Before saying it is done

Ask the `referee` subagent to review the change (pass it the diff and the
decision record, not your conclusion), fix or answer each point, and list for
the user the references that back the change and their reading levels.
