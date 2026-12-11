#!/usr/bin/env python3
"""Check the thesis bibliography and every place that cites it.

Standard library only, so it runs anywhere Python 3.8+ runs.  From the
repository root:

    python3 scripts/check_bib.py            # offline checks (fast, no network)
    python3 scripts/check_bib.py --online   # also compare each DOI with Crossref
    python3 scripts/check_bib.py --doi 10.1007/BF00175355
                                            # print Crossref metadata for one DOI,
                                            # to write a new entry from it
    python3 scripts/check_bib.py --hook     # for the Claude Code Stop hook

Offline ERRORS (exit code 1):
  * a key cited in the thesis (\\cite, \\citep, \\citet, ...) that is not in
    thesis/references.bib;
  * a key cited in code comments as [key] (the project convention, e.g.
    "// tournament selection, see [koza1994gp]") that is not in the bib;
  * a key defined twice in the bib;
  * a malformed DOI field (it must start with "10." and not be a URL).

Offline WARNINGS (reported, exit code 0 unless --strict):
  * an article or inproceedings without a DOI;
  * a field that still contains TODO;
  * a bib entry that nothing cites (thesis, code or guide);
  * a bib entry with no reading note in thesis/literature_notes.md;
  * a bib entry missing from docs/onboarding/references.html.

--online compares, for every entry with a DOI, the title (fuzzy), the year
(print, online or issued) and the first author's surname with Crossref.  It
sends only the DOIs, with a generic User-Agent and no personal data.  A
mismatch is an error.  Crossref holds no record for some sources (old
journals on JSTOR, books, theses): those need checking by hand, see
.claude/skills/cite-verify/SKILL.md.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIB = ROOT / "thesis" / "references.bib"
TEX_DIRS = [ROOT / "thesis"]
NOTES = ROOT / "thesis" / "literature_notes.md"
GUIDE_REFS = ROOT / "docs" / "onboarding" / "references.html"
GUIDE_DIR = ROOT / "docs" / "onboarding"

# Where code comments may cite [key].  Generated or third-party folders are left out.
CODE_SUFFIXES = {".py", ".h", ".hpp", ".cpp", ".cc", ".js"}
SKIP_DIRS = {".git", "build", "metrics", "snapshots", "data", "papers", "node_modules",
             "__pycache__", ".venv", "venv", ".claude"}

USER_AGENT = "thesis-bibliography-check/1.0 (standard-library urllib)"
CROSSREF = "https://api.crossref.org/works/"

# \cite{a,b}, \citep[p.~3]{a}, \citet*{a}, \citeauthor{a}, \nocite{a}
TEX_CITE = re.compile(r"\\(?:no)?cite[a-zA-Z]*\*?\s*(?:\[[^\]]*\]\s*){0,2}\{([^}]*)\}")
# [koza1994gp] in a comment: lowercase, a four-digit year somewhere, no spaces.
CODE_CITE = re.compile(r"\[([a-z][a-z0-9_]*\d{4}[a-z0-9_]*)\]")


@dataclass
class Entry:
    kind: str
    key: str
    fields: dict = field(default_factory=dict)
    line: int = 0


@dataclass
class Report:
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def error(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)


# --------------------------------------------------------------------------- parsing

def _strip_comments(text: str) -> str:
    """Drop BibTeX line comments (lines whose first non-blank char is %)."""
    return "\n".join("" if ln.lstrip().startswith("%") else ln for ln in text.splitlines())


def _read_braced(text: str, i: int) -> tuple[str, int]:
    """text[i] is an opening '{' or '"'; return (content, index after the close)."""
    if text[i] == '"':
        j = i + 1
        depth = 0
        while j < len(text):
            c = text[j]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            elif c == '"' and depth == 0:
                return text[i + 1:j], j + 1
            j += 1
        raise ValueError("unterminated quoted value")
    depth = 0
    j = i
    while j < len(text):
        c = text[j]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[i + 1:j], j + 1
        j += 1
    raise ValueError("unbalanced braces")


def parse_bib(text: str) -> list[Entry]:
    """A small BibTeX parser: enough for references.bib, not a general one."""
    text = _strip_comments(text)
    entries = []
    for m in re.finditer(r"@([a-zA-Z]+)\s*\{\s*([^,\s]+)\s*,", text):
        kind = m.group(1).lower()
        if kind in {"comment", "string", "preamble"}:
            continue
        line = text.count("\n", 0, m.start()) + 1
        # The body ends at the brace that closes "@kind{".
        open_idx = text.index("{", m.start())
        body, _ = _read_braced(text, open_idx)
        body = body[body.index(",") + 1:]
        fields = {}
        i = 0
        while i < len(body):
            fm = re.compile(r"\s*([a-zA-Z_-]+)\s*=\s*").match(body, i)
            if not fm:
                break
            name = fm.group(1).lower()
            i = fm.end()
            if i < len(body) and body[i] in '{"':
                value, i = _read_braced(body, i)
            else:
                vm = re.compile(r"[^,\s}]+").match(body, i)
                value = vm.group(0) if vm else ""
                i = vm.end() if vm else i
            fields[name] = " ".join(value.split())
            cm = re.compile(r"\s*,?").match(body, i)
            i = cm.end()
        entries.append(Entry(kind, m.group(2), fields, line))
    return entries


def tex_citations(text: str) -> set[str]:
    keys = set()
    for m in TEX_CITE.finditer(text):
        for k in m.group(1).split(","):
            k = k.strip()
            if k and k != "*":
                keys.add(k)
    return keys


def code_citations(text: str) -> set[str]:
    return set(CODE_CITE.findall(text))


# --------------------------------------------------------------------------- normalising

_LATEX_ACCENT = re.compile(r"\\[`'^\"~=.uvHtcdbk]\s*\{?([a-zA-Z])\}?")


def plain(s: str) -> str:
    """LaTeX/Unicode text -> lowercase ASCII words, for comparisons."""
    s = _LATEX_ACCENT.sub(r"\1", s or "")
    s = re.sub(r"\\[a-zA-Z]+", " ", s)
    s = s.replace("{", "").replace("}", "")   # B{\"o}l{\"o}ni -> Boloni, {CL} -> CL
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"<[^>]+>", " ", s)          # Crossref titles may carry <i>, <sub>
    s = re.sub(r"[^a-zA-Z0-9]+", " ", s).lower()
    return " ".join(s.split())


def first_author_surname(author_field: str) -> str:
    first = re.split(r"\s+and\s+", author_field.strip())[0]
    if "," in first:
        surname = first.split(",")[0]
    else:
        surname = first.split()[-1] if first.split() else ""
    return plain(surname)


def title_similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, plain(a), plain(b)).ratio()


# --------------------------------------------------------------------------- files

def _iter_code_files():
    for path in ROOT.rglob("*"):
        if path.suffix not in CODE_SUFFIXES or not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        # The guide's own scripts are not code that cites the thesis.
        if rel.parts[:2] == ("docs", "onboarding"):
            continue
        if path.name == "check_bib.py" or path.name == "test_check_bib.py":
            continue
        yield path


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


# --------------------------------------------------------------------------- checks

def check_offline(report: Report) -> list[Entry]:
    entries = parse_bib(_read(BIB))
    keys: dict[str, Entry] = {}
    for e in entries:
        if e.key in keys:
            report.error(f"references.bib:{e.line}: key '{e.key}' defined twice "
                         f"(first at line {keys[e.key].line})")
        keys[e.key] = e

    # Every \cite in the thesis must resolve.
    cited_tex: dict[str, str] = {}
    for d in TEX_DIRS:
        for tex in sorted(d.rglob("*.tex")):
            for k in tex_citations(_read(tex)):
                cited_tex.setdefault(k, str(tex.relative_to(ROOT)))
    for k, where in sorted(cited_tex.items()):
        if k not in keys:
            report.error(f"{where}: \\cite{{{k}}} is not in references.bib")

    # Every [key] in code must resolve.
    cited_code: dict[str, str] = {}
    for path in _iter_code_files():
        for k in code_citations(_read(path)):
            cited_code.setdefault(k, str(path.relative_to(ROOT)))
    for k, where in sorted(cited_code.items()):
        if k not in keys:
            report.error(f"{where}: [{k}] is cited in a comment but is not in references.bib")

    for e in entries:
        doi = e.fields.get("doi", "")
        if doi and (not doi.startswith("10.") or "doi.org" in doi or " " in doi):
            report.error(f"references.bib:{e.line}: '{e.key}' has a malformed DOI '{doi}' "
                         "(write the bare DOI, e.g. 10.1007/BF00175355)")
        if not doi and e.kind in {"article", "inproceedings"}:
            report.warn(f"'{e.key}': {e.kind} without a DOI, check it by hand")
        for name, value in e.fields.items():
            if "TODO" in value:
                report.warn(f"'{e.key}': field '{name}' still contains TODO")

    guide_text = ""
    if GUIDE_DIR.is_dir():
        # references.html lists entries and changelog.html records their
        # addition: neither counts as citing them.
        guide_text = "\n".join(_read(p) for p in sorted(GUIDE_DIR.glob("*.html"))
                               if p.name not in {GUIDE_REFS.name, "changelog.html"})
    notes = _read(NOTES) if NOTES.exists() else ""
    guide_refs = _read(GUIDE_REFS) if GUIDE_REFS.exists() else ""
    for e in entries:
        k = e.key
        if k not in cited_tex and k not in cited_code and k not in guide_text:
            report.warn(f"'{k}': not cited in the thesis, in code or in the guide")
        if notes and k not in notes:
            report.warn(f"'{k}': no reading note in thesis/literature_notes.md")
        if guide_refs and f'id="{k}"' not in guide_refs:
            report.warn(f"'{k}': missing from docs/onboarding/references.html")
    return entries


def crossref(doi: str, timeout: float = 20.0) -> dict:
    url = CROSSREF + urllib.parse.quote(doi, safe="/:;()")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)["message"]


def crossref_years(msg: dict) -> set[int]:
    years = set()
    for k in ("published-print", "published-online", "issued", "published"):
        parts = (msg.get(k) or {}).get("date-parts") or [[None]]
        if parts and parts[0] and parts[0][0]:
            years.add(int(parts[0][0]))
    return years


def compare_with_crossref(e: Entry, msg: dict) -> list[str]:
    """Return a list of mismatch descriptions (empty when the entry agrees)."""
    problems = []
    cr_title = " ".join((msg.get("title") or [""])[0].split())
    cr_sub = " ".join((msg.get("subtitle") or [""])[0].split()) if msg.get("subtitle") else ""
    bib_title = e.fields.get("title", "")
    sim = title_similarity(bib_title, cr_title)
    if cr_sub:
        sim = max(sim, title_similarity(bib_title, f"{cr_title}: {cr_sub}"))
        cr_title = f"{cr_title}: {cr_sub}"
    # Some records keep only the main title: accept a bib title that extends it.
    prefix_ok = len(plain(cr_title).split()) >= 3 and plain(bib_title).startswith(plain(cr_title))
    if sim < 0.90 and not prefix_ok:
        problems.append(f"title differs (similarity {sim:.2f}): Crossref has '{cr_title}'")
    year = e.fields.get("year", "")
    years = crossref_years(msg)
    if year.isdigit() and years and int(year) not in years:
        problems.append(f"year {year} not in Crossref dates {sorted(years)}")
    authors = msg.get("author") or []
    if authors and e.fields.get("author"):
        bib_first = first_author_surname(e.fields["author"])
        cr_first = plain(authors[0].get("family", ""))
        if bib_first and cr_first and bib_first != cr_first:
            problems.append(f"first author '{bib_first}' but Crossref has '{cr_first}'")
    return problems


def check_online(entries: list[Entry], report: Report, delay: float = 0.2) -> None:
    for e in entries:
        doi = e.fields.get("doi")
        if not doi:
            continue
        try:
            msg = crossref(doi)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                report.warn(f"'{e.key}': DOI {doi} has no Crossref record "
                            "(DataCite or another agency?), check it by hand")
            else:
                report.warn(f"'{e.key}': Crossref answered HTTP {exc.code}, not checked")
            continue
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            report.warn(f"'{e.key}': Crossref not reachable ({exc}), not checked")
            continue
        for p in compare_with_crossref(e, msg):
            report.error(f"'{e.key}' ({doi}): {p}")
        time.sleep(delay)


def print_doi(doi: str) -> int:
    try:
        msg = crossref(doi)
    except Exception as exc:  # noqa: BLE001 - a CLI that reports and exits
        print(f"Crossref lookup failed: {exc}", file=sys.stderr)
        return 1
    out = {
        "DOI": msg.get("DOI"),
        "type": msg.get("type"),
        "title": (msg.get("title") or [""])[0],
        "authors": [f"{a.get('family', '')}, {a.get('given', '')}".strip(", ")
                    for a in msg.get("author") or []],
        "container": (msg.get("container-title") or [""])[0],
        "volume": msg.get("volume"),
        "issue": msg.get("issue"),
        "pages": msg.get("page"),
        "years (print/online/issued)": sorted(crossref_years(msg)),
        "publisher": msg.get("publisher"),
        "event": (msg.get("event") or {}).get("name"),
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


# --------------------------------------------------------------------------- main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--online", action="store_true", help="also compare DOIs with Crossref")
    ap.add_argument("--doi", help="print Crossref metadata for one DOI and exit")
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors")
    ap.add_argument("--quiet", action="store_true", help="print errors only")
    ap.add_argument("--hook", action="store_true",
                    help="Claude Code Stop hook mode: exit 2 with the errors on stderr")
    args = ap.parse_args(argv)

    if args.doi:
        return print_doi(args.doi)

    if args.hook:
        # A Stop hook gets JSON on stdin.  If Claude is already continuing
        # because of this hook, do not block again (avoids a loop).
        try:
            payload = json.load(sys.stdin) if not sys.stdin.isatty() else {}
        except (json.JSONDecodeError, ValueError):
            payload = {}
        if payload.get("stop_hook_active"):
            return 0

    report = Report()
    entries = check_offline(report)
    if args.online:
        check_online(entries, report)

    if args.hook:
        if report.errors:
            print("Bibliography check failed (scripts/check_bib.py). Fix these before "
                  "finishing the task:", file=sys.stderr)
            for e in report.errors:
                print(f"  - {e}", file=sys.stderr)
            return 2
        return 0

    if not args.quiet:
        for w in report.warnings:
            print(f"warning: {w}")
    for e in report.errors:
        print(f"ERROR: {e}")
    n_err, n_warn = len(report.errors), len(report.warnings)
    print(f"{len(entries)} entries, {n_err} error(s), {n_warn} warning(s)"
          + (" (online: DOIs compared with Crossref)" if args.online else ""))
    if n_err or (args.strict and n_warn):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
