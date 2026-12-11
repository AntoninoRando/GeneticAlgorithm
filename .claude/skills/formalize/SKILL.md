---
name: formalize
description: Use when defining or changing an operator, objective, fitness term, constraint, decoder rule or GP parameter, and when writing or reviewing mathematics in thesis/chapters/*.tex or the onboarding guide's theory pages. Covers notation, assumptions, derivations and known theoretical properties.
---

# Formalising a design choice

Every algorithmic component must be stated precisely enough that a reader
could re-implement it from the thesis alone, and its known properties must be
given or explicitly marked as unknown.

## 1. Notation

- Read the notation already used in `thesis/chapters/problem.tex` and
  `thesis/chapters/method.tex` before writing a new symbol. Reuse symbols;
  never give one symbol two meanings or one quantity two symbols.
  (Example of existing notation: in `method.tex`, $\delta_a(u)$ is the depth of
  node $u$ in tree $a$, $\eta_a(u)$ the height of its subtree, $D_{\max}$ the
  depth cap.) Search both chapters and `docs/onboarding/theory.html` for a
  symbol before using it: on 2026-12-11 $D$, $R$, $\rho$, $\delta$, $C$ and $c$
  each had more than one meaning across sections (referee review). Do not add
  to these clashes; propose a renaming to the user when you meet one.
- Define every symbol at first use: what it is, its type or domain (set,
  integer, probability, seconds, joules), and its range.
- The thesis has no global notation table yet. If a change adds several
  symbols, propose one to the user instead of adding it unasked.

## 2. The definition

- Give the operator or objective as an equation or an algorithm
  (`algorithmic` environment), with inputs, outputs and every case
  (ties, empty sets, division by zero, infeasible jobs).
- State the assumptions (independence, uniform draws, full trees, fixed
  bounds...) and say which ones the code actually satisfies.
- Check units and dimensions: a weighted sum of seconds and joules needs
  normalisation; say how (fixed bounds, `marler2004survey`).
- Point to the implementation: file and function, e.g.
  `include/scheduler/fitness_evaluator.h`.

## 3. Properties to give, when they apply

The keys below are where to look, not permission to cite a specific result.
Before attributing a result (a takeover time, a bound, a theorem) to a paper,
check its reading level in `thesis/literature_notes.md` (see the
`cite-verify` skill). If the note says "metadata only" or "not re-read" (for
example `braun2001comparison`, and the theory references of section 7), then
either derive the result yourself and say so, or state it and write that it
was not checked in the source. Never cite such a paper for the specific
result.

| Component | Give |
|---|---|
| Selection | Selection pressure: probability that rank $i$ wins, takeover time [`blickle1996selection`] |
| Crossover / mutation | Effect on depth and size, probability that a child violates a limit (see `method.tex`), what happens then (`poli2008fieldguide` Sec. 11.3.2) |
| Bloat control | Size bound implied by the depth limit ($2^{D+1}-1$ nodes for binary trees), comparison with other methods [`luke2006bloat`] |
| Fitness | Monotonicity in each objective, scale of each term, trade-off rates between terms (e.g. the weight inequality on the theory page) |
| Weighted sum vs Pareto | Weighted sums reach only the convex part of the front [`das1997weighted`]; the Pareto alternative is NSGA-II [`deb2002nsga2`] |
| Decoder / scheduling | Complexity per decision, relation to known heuristics and bounds [`graham1966bounds`, `braun2001comparison`], NP-hardness of the underlying problem [`lenstra1977complexity`] |
| Any "best" claim | No-free-lunch caveat [`wolpert1997nfl`]: superiority is only for this problem class and data |

A derivation you made yourself (not from a paper) is fine, but say so
("derived here from ..."), show the steps, and check it numerically: a small
Python or C++ check against the code (for example by sampling trees and
counting). Report the check.

## 4. Two versions

1. **Thesis** (`thesis/chapters/method.tex`, or the chapter where it belongs):
   the formal version, with `\label`s and `\citep`s.
2. **Onboarding guide** (`docs/onboarding/theory.html` or the page that
   describes the component): the same result for a junior reader, with every
   term defined, a worked numeric example (use the project's real defaults,
   e.g. population and tournament size from `config.json5`) and KaTeX
   (`\( … \)`).

Check that both versions and the code agree before finishing. Any reference
used goes through the `cite-verify` skill.
