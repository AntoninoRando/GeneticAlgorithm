"""Formulas as text and as JSON: save the best formula of a run, read it back.

A *formula* is the expression tree of one GP individual (``ExprNode``).  It
scores every (job, satellite) pair; the decoder runs the highest score first.
This module turns it into two forms that can be stored on disk:

* a **tree dict**, lossless JSON: ``{"op": "ADD", "args": [...]}``,
  ``{"term": "job.arrivalTime"}`` or ``{"const": 0.25}``;
* a **text**, the notation of ``ExprNode::toString`` in
  ``include/scheduler/expr_tree.h`` (what ``main.py`` prints after
  "Best tree:"), except that constants keep every digit.

:func:`parse` reads the text back, so a formula copied from the output of a run
or typed by hand can be tested again (``formula_test.py``).

Everything except :func:`to_node` and :func:`from_node` is plain Python, so the
app (``app/``, which never imports ``scheduler``) can check a typed formula.

Notation
--------
    a + b, a - b, a * b       ADD, SUB, MUL
    a /? b                    DIV, protected: 0 when |b| < 1e-9
    MAX(a, b), MIN(a, b)      MAX_OP, MIN_OP
    (-a), NEG(a)              NEG
    ABS(a)                    ABS
    (1/a), INV(a)             INV, protected: 0 when |a| < 1e-9
    job.arrivalTime, ...      a terminal of buildTerminalRegistry()
    0.25, -3                  a constant

The usual precedence applies when brackets are left out (``*`` and ``/?``
before ``+`` and ``-``).  A plain ``/`` is read as ``/?``: the project has no
unprotected division.  ``(1/a)`` written exactly so (no spaces) is INV, as
``toString`` prints it; it gives the same value as ``1 /? a``.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

BINARY = {"ADD": "+", "SUB": "-", "MUL": "*", "DIV": "/?"}
FUNCTIONS = {"MAX": ("MAX_OP", 2), "MIN": ("MIN_OP", 2), "ABS": ("ABS", 1),
             "INV": ("INV", 1), "NEG": ("NEG", 1)}
OPERATORS = {"ADD", "SUB", "MUL", "DIV", "MAX_OP", "MIN_OP", "NEG", "ABS", "INV"}
ARITY = {"ADD": 2, "SUB": 2, "MUL": 2, "DIV": 2, "MAX_OP": 2, "MIN_OP": 2,
         "NEG": 1, "ABS": 1, "INV": 1}


class FormulaError(ValueError):
    """A formula that cannot be read; ``position`` is the offset in the text."""

    def __init__(self, message: str, position: int = -1):
        super().__init__(message if position < 0 else f"{message} (at character {position + 1})")
        self.position = position


# ═════════════════════════════════════════════════════════════════════════════
# Tree dicts
# ═════════════════════════════════════════════════════════════════════════════
def size(tree: dict) -> int:
    """Number of nodes, as ``ExprNode::size``."""
    return 1 + sum(size(a) for a in tree.get("args", ()))


def check(tree: object, names: Optional[Iterable[str]] = None) -> dict:
    """``tree`` if it is a well-formed tree dict, else :class:`FormulaError`."""
    known = set(names) if names is not None else None

    def walk(node: object) -> None:
        if not isinstance(node, dict):
            raise FormulaError("a node must be an object")
        if "const" in node:
            if isinstance(node["const"], bool) or not isinstance(node["const"], (int, float)):
                raise FormulaError("a constant must be a number")
            return
        if "term" in node:
            if not isinstance(node["term"], str):
                raise FormulaError("a terminal must be named")
            if known is not None and node["term"] not in known:
                raise FormulaError(f"unknown input '{node['term']}'")
            return
        op = node.get("op")
        if op not in OPERATORS:
            raise FormulaError(f"unknown operator {op!r}")
        args = node.get("args")
        if not isinstance(args, list) or len(args) != ARITY[op]:
            raise FormulaError(f"{op} needs {ARITY[op]} argument(s)")
        for a in args:
            walk(a)

    walk(tree)
    return tree  # type: ignore[return-value]


def _number(value: float) -> str:
    if math.isnan(value):
        return "nan"
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    text = repr(float(value))
    return text[:-2] if text.endswith(".0") else text


def to_text(tree: dict) -> str:
    """The text of a tree, in the notation of ``ExprNode::toString``."""
    if "const" in tree:
        return _number(tree["const"])
    if "term" in tree:
        return tree["term"]
    op, args = tree["op"], [to_text(a) for a in tree["args"]]
    if op in BINARY:
        return f"({args[0]} {BINARY[op]} {args[1]})"
    if op in ("MAX_OP", "MIN_OP"):
        return f"{op[:3]}({args[0]}, {args[1]})"
    if op == "NEG":
        # "(-0.5)" would read back as the constant -0.5: same value, other tree.
        return f"(- {args[0]})" if re.match(r"[-\d.]", args[0]) else f"(-{args[0]})"
    if op == "INV":
        return f"(1/{args[0]})"
    return f"ABS({args[0]})"


# ═════════════════════════════════════════════════════════════════════════════
# Reading text
# ═════════════════════════════════════════════════════════════════════════════
_TOKEN = re.compile(r"""
    (?P<space>\s+)
  | (?P<inv>\(1/(?!\?))
  | (?P<num>(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)
  | (?P<name>[A-Za-z_][A-Za-z0-9_.]*)
  | (?P<div>/\?|/)
  | (?P<sym>[-+*(),])
""", re.VERBOSE)

# After one of these a "-" directly in front of a digit starts a number.
_OPERAND_EXPECTED = {None, "(", ",", "+", "-", "*", "/?", "inv"}


def _tokens(text: str) -> List[tuple]:
    out, pos, previous = [], 0, None
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m:
            raise FormulaError(f"unexpected character {text[pos]!r}", pos)
        kind = m.lastgroup
        if kind == "space":
            pos = m.end()
            continue
        if kind == "sym" and m.group() == "-" and previous in _OPERAND_EXPECTED:
            n = _TOKEN.match(text, m.end())
            if n and n.lastgroup == "num":
                out.append(("num", -float(n.group()), pos))
                previous, pos = "num", n.end()
                continue
        if kind == "num":
            out.append(("num", float(m.group()), pos))
        elif kind == "name":
            out.append(("name", m.group(), pos))
        elif kind == "div":
            out.append(("/?", "/?", pos))
        elif kind == "inv":
            out.append(("inv", "(1/", pos))
        else:
            out.append((m.group(), m.group(), pos))
        previous, pos = out[-1][0], m.end()
    out.append(("end", None, len(text)))
    return out


def parse(text: str, names: Optional[Iterable[str]] = None) -> dict:
    """The tree dict of a formula written as text.

    ``names``: the terminal names allowed (``buildTerminalRegistry()``); None
    accepts any name with letters, digits, ``_`` and ``.``.
    """
    if not isinstance(text, str) or not text.strip():
        raise FormulaError("the formula is empty")
    known = set(names) if names is not None else None
    tokens, i = _tokens(text), 0
    binding = {"+": 10, "-": 10, "*": 20, "/?": 20}
    op_of = {"+": "ADD", "-": "SUB", "*": "MUL", "/?": "DIV"}

    def peek():
        return tokens[i]

    def take(kind: Optional[str] = None):
        nonlocal i
        token = tokens[i]
        if kind is not None and token[0] != kind:
            found = "the end" if token[0] == "end" else repr(token[1])
            raise FormulaError(f"expected {kind!r}, found {found}", token[2])
        i += 1
        return token

    def operand() -> dict:
        kind, value, pos = take()
        if kind == "num":
            return {"const": value}
        if kind == "name":
            upper = value.upper()
            if upper in FUNCTIONS and peek()[0] == "(":
                op, arity = FUNCTIONS[upper]
                take("(")
                args = [expression(0)]
                for _ in range(arity - 1):
                    take(",")
                    args.append(expression(0))
                take(")")
                return {"op": op, "args": args}
            if value.lower() in ("inf", "nan"):
                return {"const": float(value.lower())}
            if known is not None and value not in known:
                raise FormulaError(f"unknown input '{value}'", pos)
            return {"term": value}
        if kind == "(":
            inner = expression(0)
            take(")")
            return inner
        if kind == "inv":
            # toString prints INV as "(1/A)" with A a single operand (an
            # input, a number, a function call or a bracketed group).  Only
            # that shape is INV; "(1/x + y)" is "(1 /? x) + y", by the usual
            # precedence.  Both give the same value (expr_tree.h: either is 0
            # when |x| < 1e-9).
            inner = operand()
            if peek()[0] == ")":
                take(")")
                return {"op": "INV", "args": [inner]}
            rest = climb({"op": "DIV", "args": [{"const": 1.0}, inner]}, 0)
            take(")")
            return rest
        if kind == "-":
            return {"op": "NEG", "args": [expression(30)]}
        raise FormulaError("expected a number, an input or '('" if kind != "end"
                           else "the formula ends too early", pos)

    def climb(left: dict, right_binding: int) -> dict:
        while peek()[0] in binding and binding[peek()[0]] > right_binding:
            kind = take()[0]
            left = {"op": op_of[kind], "args": [left, expression(binding[kind])]}
        return left

    def expression(right_binding: int) -> dict:
        return climb(operand(), right_binding)

    tree = expression(0)
    if peek()[0] != "end":
        raise FormulaError(f"unexpected {peek()[1]!r}", peek()[2])
    return tree


# ═════════════════════════════════════════════════════════════════════════════
# ExprNode (needs the compiled module)
# ═════════════════════════════════════════════════════════════════════════════
def from_node(node, names: Sequence[str]) -> dict:
    """Tree dict of an ``ExprNode``.  ``names``: terminal names by index.

    Needs a module built with ``ExprNode.constValue`` (bindings.cpp, since
    2026-12-11); an older one raises AttributeError.
    """
    kind = node.nodeType.name
    if kind == "TERMINAL":
        return {"term": names[node.terminalIndex]}
    if kind == "CONST":
        return {"const": float(node.constValue)}
    return {"op": kind, "args": [from_node(c, names) for c in node.children]}


def to_node(tree: dict, scheduler_module, names: Sequence[str]):
    """``ExprNode`` of a tree dict.  ``names``: terminal names by index."""
    index = {name: i for i, name in enumerate(names)}
    ExprNode, NodeType = scheduler_module.ExprNode, scheduler_module.NodeType

    def build(t: dict):
        n = ExprNode()
        if "const" in t:
            n.nodeType = NodeType.CONST
            n.constValue = float(t["const"])
        elif "term" in t:
            if t["term"] not in index:
                raise FormulaError(f"unknown input '{t['term']}'")
            n.nodeType = NodeType.TERMINAL
            n.terminalIndex = index[t["term"]]
        else:
            n.nodeType = getattr(NodeType, t["op"])
            n.children = [build(a) for a in t["args"]]
        return n

    return build(check(tree))


# ═════════════════════════════════════════════════════════════════════════════
# The formula log of a run: <metrics_dir>/<prefix>_formulas.jsonl
# ═════════════════════════════════════════════════════════════════════════════
# 2: the header has excluded_terminals and the log ends with an end line.
LOG_VERSION = 2


def log_path(metrics_csv: Path) -> Path:
    """The formula log next to a metrics CSV."""
    name = Path(metrics_csv).name
    stem = name[:-len("_metrics.csv")] if name.endswith("_metrics.csv") else Path(name).stem
    return Path(metrics_csv).with_name(stem + "_formulas.jsonl")


class FormulaLog:
    """Writes the formula log of a training run, one JSON object per line.

    Lines, in order of writing (``type`` tells them apart):

    ``run``    once, first: the settings needed to rebuild the evaluator and
               the worlds (decoder options, data, row limit, terminal names).
    ``world``  every world the run trains on: its index k (0 for the first,
               k after k world changes), its slot among the worlds evaluated
               together, the file and the seed that drew its satellites.  With
               these, ``formula_test.py`` rebuilds the very snapshot.
    ``best``   whenever the best formula differs from the previous
               generation's, and at every world change: generation, world,
               fitness, size, text, tree, and the raw metrics C, R, E of that
               formula on the world it was measured on.  At a world change it
               also has ``next``: the same formula on the new world, before the
               population adapts to it.
    ``end``    last, when the run finishes (``close``).

    Each line is flushed at once, so the app can read the log while the run
    is going; a reader must skip a last line that is cut off.
    """

    def __init__(self, path: Path, header: Dict[str, object]):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._file = self.path.open("w", encoding="utf-8")
        self._last_text: Optional[str] = None
        self.write({"type": "run", "version": LOG_VERSION, **header})

    def write(self, record: Dict[str, object]) -> None:
        self._file.write(json.dumps(record, allow_nan=False) + "\n")
        self._file.flush()

    def world(self, world: int, slot: int, file_index: int, path: str, seed: int) -> None:
        self.write({"type": "world", "world": world, "slot": slot, "file_index": file_index,
                    "path": path, "seed": seed})

    def best(self, generation: int, world: int, fitness: float, tree: dict,
             metrics: Sequence[float], world_change: bool,
             next_metrics: Optional[Sequence[float]] = None) -> bool:
        """Writes a ``best`` line if the formula changed or the world changes.
        Returns True if a line was written."""
        text = to_text(tree)
        if text == self._last_text and not world_change:
            return False
        self._last_text = text
        record = {"type": "best", "generation": generation, "world": world,
                  "fitness": _clean(fitness), "size": size(tree), "text": text, "tree": tree,
                  "C": _clean(metrics[0]), "R": _clean(metrics[1]), "E": _clean(metrics[2]),
                  "world_change": bool(world_change)}
        if next_metrics is not None:
            record["next"] = {"C": _clean(next_metrics[0]), "R": _clean(next_metrics[1]),
                              "E": _clean(next_metrics[2])}
        self.write(record)
        return True

    def close(self) -> None:
        """Writes the ``end`` line (the run finished) and closes the file.  A
        log without it belongs to a run still going, or one that stopped."""
        if not self._file.closed:
            self.write({"type": "end"})
            self._file.close()


def _clean(value) -> Optional[float]:
    value = float(value)
    return value if math.isfinite(value) else None


def read_log(path: Path) -> Dict[str, object]:
    """``{"run": header or None, "worlds": [...], "best": [...], "complete":
    bool or None}`` of a formula log.  ``complete`` is True once the ``end``
    line is there (the run finished), None for a version-1 log (no end line
    existed then).  Lines that cannot be read (a last line still
    being written) are skipped."""
    out: Dict[str, object] = {"run": None, "worlds": [], "best": [], "complete": False}
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            kind = record.get("type") if isinstance(record, dict) else None
            if kind == "run" and out["run"] is None:
                out["run"] = record
            elif kind == "world":
                out["worlds"].append(record)
            elif kind == "best":
                out["best"].append(record)
            elif kind == "end":
                out["complete"] = True
    if not out["complete"] and out["run"] is not None and out["run"].get("version", 1) < 2:
        out["complete"] = None              # written before the end line existed: unknown
    return out
