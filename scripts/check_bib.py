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
  * a key cited in the thesis (\\cite, \\citep, \\citet, \\Citet, ...; LaTeX
    comments are ignored) that is not in thesis/references.bib;
  * a key cited as [key] or [key1, key2] (the project convention, e.g.
    "// tournament selection, see [koza1994gp]") in code, scripts, Markdown
    (the skills in .claude/, the notes, readme) that is not in the bib;
  * a key written in backticks in Markdown (`koza1994gp`) that is not in the bib;
  * a guide link references.html#key whose key is not in the bib;
  * a key defined twice in the bib (BibTeX keys are case-insensitive);
  * a malformed DOI field (it must start with "10." and not be a URL);
  * a bib file that cannot be parsed.
  A key is recognised in code and Markdown only if it has a year (19xx or
  20xx) in it; keys without a year (e.g. dtgpam) are not checked there.

Offline WARNINGS (reported, exit code 0 unless --strict):
  * an article or inproceedings without a DOI;
  * a field that still contains TODO;
  * a bib entry that nothing cites (thesis, code or guide);
  * a bib entry with no reading note in thesis/literature_notes.md;
  * a bib entry missing from docs/onboarding/references.html.

--online compares, for every entry with a DOI, the title (fuzzy), the year
(print, online or issued) and the first author's surname with Crossref.  It
sends only the DOIs, with a generic User-Agent and no personal data.  A
mismatch is an error, and so is a DOI Crossref does not know (an invented DOI
looks exactly like that) or a lookup that failed: the online check then says
it is incomplete.  A DOI registered with another agency (DataCite, mEDRA, ...)
is marked in its entry with  doiagency = {DataCite}  and is only warned about.
Sources with no DOI at all (old journals on JSTOR, books, theses) need checking
by hand, see .claude/skills/cite-verify/SKILL.md.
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

# Where [key] may be cited.  Generated or third-party folders are left out;
# .claude/ (skills, referee) is scanned, its settings are not text that cites.
CODE_SUFFIXES = {".py", ".h", ".hpp", ".cpp", ".cc", ".js", ".sh", ".ps1", ".json5", ".md"}
SKIP_DIRS = {".git", "build", "metrics", "snapshots", "data", "papers", "node_modules",
             "__pycache__", ".venv", "venv"}

USER_AGENT = "thesis-bibliography-check/1.0 (standard-library urllib)"
CROSSREF = "https://api.crossref.org/works/"

# \cite{a,b}, \citep[p.~3]{a}, \Citet*{a}, \citeauthor{a}, \nocite{a}
TEX_CITE = re.compile(r"\\(?:no)?[cC]ite[a-zA-Z]*\*?\s*(?:\[[^\]]*\]\s*){0,2}\{([^}]*)\}")
# A key as this bibliography writes them: lowercase letters, a year 19xx/20xx,
# then nothing or a word starting with a letter (koza1994gp, vargha2000a12).
# So mt19937 or x86_64 are not keys.
_KEY = r"[a-z][a-z_]*(?:19|20)\d{2}(?:[a-z][a-z0-9_]*)?(?![0-9])"
# [koza1994gp], [`koza1994gp`], [koza1994gp, poli2008fieldguide], [a2020; b2021]
CODE_CITE = re.compile(r"\[\s*(`?%s`?(?:\s*[,;]\s*`?%s`?)*)\s*\]" % (_KEY, _KEY))
# `koza1994gp` in Markdown.
MD_KEY = re.compile(r"`(%s)`" % _KEY)
# A guide link to an entry of references.html: only real links (href="..."),
# so text that merely mentions references.html#key is not read as one.
GUIDE_LINK = re.compile(r"""href=["'](?:\./)?references\.html#([A-Za-z0-9_:-]+)["']""")
# Hexadecimal words such as commit ids (f61991b) are not keys.
_HEX = re.compile(r"[0-9a-f]{7,40}")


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


def strip_tex_comments(text: str) -> str:
    """Drop LaTeX comments: from an unescaped % to the end of the line."""
    return re.sub(r"(?<!\\)%[^\n]*", "", text)


def tex_citations(text: str) -> set[str]:
    keys = set()
    for m in TEX_CITE.finditer(strip_tex_comments(text)):
        for k in m.group(1).split(","):
            k = k.strip()
            if k and k != "*":
                keys.add(k)
    return keys


def _is_key(word: str) -> bool:
    return not _HEX.fullmatch(word)


def code_citations(text: str) -> set[str]:
    keys = set()
    for m in CODE_CITE.finditer(text):
        for k in re.split(r"[,;]", m.group(1)):
            k = k.strip().strip("`")
            if k and _is_key(k):
                keys.add(k)
    return keys


def markdown_keys(text: str) -> set[str]:
    """Keys written in backticks in Markdown (`koza1994gp`)."""
    return {k for k in MD_KEY.findall(text) if _is_key(k)}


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


def same_surname(a: str, b: str) -> bool:
    """Compare the last word, so "van der Aalst" and "Aalst" agree."""
    a, b = plain(a).split(), plain(b).split()
    return bool(a and b) and a[-1] == b[-1]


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
    try:
        entries = parse_bib(_read(BIB))
    except (ValueError, OSError) as exc:
        report.error(f"references.bib cannot be parsed ({exc}); nothing else was checked")
        return []
    keys: dict[str, Entry] = {}
    folded: dict[str, Entry] = {}
    for e in entries:
        if e.key.lower() in folded:
            first = folded[e.key.lower()]
            report.error(f"references.bib:{e.line}: key '{e.key}' defined twice "
                         f"(first as '{first.key}' at line {first.line}; "
                         "BibTeX keys are case-insensitive)")
        folded[e.key.lower()] = e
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

    # Every [key] in code, scripts and Markdown, and every `key` in Markdown,
    # must resolve.
    cited_code: dict[str, str] = {}
    code_text: list[str] = []
    for path in _iter_code_files():
        text = _read(path)
        if path != NOTES:
            code_text.append(text)
        where = str(path.relative_to(ROOT)).replace("\\", "/")
        for k in code_citations(text):
            if k not in keys:
                report.error(f"{where}: [{k}] is cited but is not in references.bib")
            cited_code.setdefault(k, where)
        if path.suffix == ".md":
            for k in markdown_keys(text):
                if k not in keys:
                    report.error(f"{where}: `{k}` looks like a bib key but is not in "
                                 "references.bib")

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
        # Every link to references.html#key must point at a bib entry.
        for p in sorted(GUIDE_DIR.glob("*.html")):
            for k in sorted(set(GUIDE_LINK.findall(_read(p)))):
                if k not in keys:
                    report.error(f"docs/onboarding/{p.name}: link references.html#{k} "
                                 "but there is no such key in references.bib")
        # references.html lists entries and changelog.html records their
        # addition: neither counts as citing them.
        guide_text = "\n".join(_read(p) for p in sorted(GUIDE_DIR.glob("*.html"))
                               if p.name not in {GUIDE_REFS.name, "changelog.html"})
    notes = _read(NOTES) if NOTES.exists() else ""
    guide_refs = _read(GUIDE_REFS) if GUIDE_REFS.exists() else ""
    # A key counts as cited where it appears as a whole word (this also covers
    # keys without a year, which the [key] pattern does not recognise).  The
    # notes and the bib itself do not count.
    citing = "\n".join([guide_text] + code_text)

    def mentioned(k: str, text: str) -> bool:
        return re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(k), text) is not None

    for e in entries:
        k = e.key
        if k not in cited_tex and k not in cited_code and not mentioned(k, citing):
            report.warn(f"'{k}': not cited in the thesis, in code or in the guide")
        if notes and not mentioned(k, notes):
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
    # Some records keep only the main title: accept a bib title whose part before
    # a subtitle separator (":", "?", " -- ") matches it.  Words added without a
    # separator are not accepted.
    main_title = re.split(r":|\?|\s--?\s|—", bib_title, maxsplit=1)[0]
    prefix_ok = (main_title.strip() != bib_title.strip()
                 and len(plain(cr_title).split()) >= 3
                 and title_similarity(main_title, cr_title) >= 0.95)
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
        if bib_first and cr_first and not same_surname(bib_first, cr_first):
            problems.append(f"first author '{bib_first}' but Crossref has '{cr_first}'")
    return problems


def check_online(entries: list[Entry], report: Report, delay: float = 0.2,
                 lookup=None) -> tuple[int, int]:
    """Compare every DOI with Crossref.  Returns (DOIs compared, DOIs with a DOI).

    A DOI Crossref does not know is an error (an invented DOI looks like that),
    unless the entry names another registration agency in a `doiagency` field.
    A failed lookup is an error too: the check is then incomplete."""
    lookup = lookup or crossref
    compared = total = 0
    for e in entries:
        doi = e.fields.get("doi")
        if not doi:
            continue
        total += 1
        try:
            msg = lookup(doi)
        except urllib.error.HTTPError as exc:
            if exc.code == 404 and e.fields.get("doiagency"):
                report.warn(f"'{e.key}': DOI {doi} is registered with "
                            f"{e.fields['doiagency']}, not Crossref: check it by hand")
            elif exc.code == 404:
                report.error(f"'{e.key}': DOI {doi} has no Crossref record. Check it at "
                             "https://doi.org/; if another agency registered it, add "
                             "doiagency = {<agency>} to the entry")
            else:
                report.error(f"'{e.key}': Crossref answered HTTP {exc.code}, not compared")
            continue
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            report.error(f"'{e.key}': Crossref not reachable ({exc}), not compared")
            continue
        compared += 1
        for p in compare_with_crossref(e, msg):
            report.error(f"'{e.key}' ({doi}): {p}")
        time.sleep(delay)
    return compared, total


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
    try:
        entries = check_offline(report)
    except Exception as exc:  # noqa: BLE001 - a crash must block the hook, not pass it
        report.error(f"the checker itself failed: {type(exc).__name__}: {exc}")
        entries = []
    online = None
    if args.online and entries:
        online = check_online(entries, report)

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
    summary = f"{len(entries)} entries, {n_err} error(s), {n_warn} warning(s)"
    if online is not None:
        compared, total = online
        summary += (f" (online: {compared} of {total} DOIs compared with Crossref"
                    + ("" if compared == total else "; INCOMPLETE") + ")")
    print(summary)
    if n_err or (args.strict and n_warn):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
