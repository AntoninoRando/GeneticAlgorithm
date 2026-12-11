"""Tests for scripts/check_bib.py (the bibliography checker).

Run from the repository root:

    python3 -m unittest discover -s tests -v

Offline only: no test contacts Crossref.  The comparison with Crossref is
tested on hand-written records shaped like Crossref's JSON.  None of the
tests needs the `scheduler` extension or data/.
"""
import importlib.util
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(os.getcwd())
_spec = importlib.util.spec_from_file_location("check_bib", ROOT / "scripts" / "check_bib.py")
check_bib = importlib.util.module_from_spec(_spec)
sys.modules["check_bib"] = check_bib  # dataclasses look the module up here
_spec.loader.exec_module(check_bib)

SAMPLE = r"""
% A comment line with @article{notakey, that must be ignored
@article{koza1994gp,
  author  = {Koza, John R.},
  title   = {Genetic programming as a means for programming computers by natural selection},
  journal = {Statistics and Computing},
  year    = {1994},
  doi     = {10.1007/BF00175355}
}

@inproceedings{todo_entry,
  title     = "Nested {Braces} in a quoted value",
  author    = {Magliarisi, Danilo and Casalicchio, Emiliano},
  booktitle = {TODO: confirm venue},
  year      = 2025
}

@article{vargha2000a12,
  author  = {Vargha, Andr{\'a}s and Delaney, Harold D.},
  title   = {A Critique and Improvement of the {CL} Common Language Effect Size Statistics of {McGraw} and {Wong}},
  year    = {2000},
  doi     = {10.3102/10769986025002101}
}
"""


class ParseTest(unittest.TestCase):
    def test_entries_fields_and_comments(self):
        entries = check_bib.parse_bib(SAMPLE)
        self.assertEqual([e.key for e in entries], ["koza1994gp", "todo_entry", "vargha2000a12"])
        koza = entries[0]
        self.assertEqual(koza.kind, "article")
        self.assertEqual(koza.fields["doi"], "10.1007/BF00175355")
        self.assertEqual(entries[1].fields["title"], "Nested {Braces} in a quoted value")
        self.assertEqual(entries[1].fields["year"], "2025")
        self.assertIn("TODO", entries[1].fields["booktitle"])

    def test_real_bibliography_parses(self):
        entries = check_bib.parse_bib(check_bib.BIB.read_text(encoding="utf-8"))
        keys = [e.key for e in entries]
        self.assertIn("koza1994gp", keys)
        self.assertEqual(len(keys), len(set(keys)), "duplicate keys in references.bib")
        for e in entries:
            self.assertIn("title", e.fields, e.key)


class CitationTest(unittest.TestCase):
    def test_tex_commands(self):
        text = r"see \citep{a2020x, b2021} and \citet[p.~3]{c1999} \cite*{d} \nocite{e}"
        self.assertEqual(check_bib.tex_citations(text), {"a2020x", "b2021", "c1999", "d", "e"})

    def test_code_comments(self):
        text = "// tournament selection, see [koza1994gp]\nx = arr[i]  # [T] marks thesis\n"
        self.assertEqual(check_bib.code_citations(text), {"koza1994gp"})

    def test_no_dangling_citations_in_repository(self):
        report = check_bib.Report()
        check_bib.check_offline(report)
        self.assertEqual(report.errors, [])


class CrossrefCompareTest(unittest.TestCase):
    def entry(self):
        return check_bib.parse_bib(SAMPLE)[2]

    def test_accented_author_and_braced_title_match(self):
        msg = {"title": ["A Critique and Improvement of the CL Common Language Effect Size "
                         "Statistics of McGraw and Wong"],
               "author": [{"family": "Vargha", "given": "András"}],
               "published-print": {"date-parts": [[2000]]}}
        self.assertEqual(check_bib.compare_with_crossref(self.entry(), msg), [])

    def test_mismatches_are_reported(self):
        msg = {"title": ["Something else entirely"],
               "author": [{"family": "Smith"}],
               "issued": {"date-parts": [[2003]]}}
        problems = check_bib.compare_with_crossref(self.entry(), msg)
        self.assertEqual(len(problems), 3, problems)

    def test_subtitle_kept_apart_by_crossref(self):
        e = check_bib.Entry("inproceedings", "k", {
            "title": "Leakage in Data Mining: Formulation, Detection, and Avoidance",
            "author": "Kaufman, Shachar", "year": "2011"})
        msg = {"title": ["Leakage in data mining"],
               "subtitle": ["formulation, detection, and avoidance"],
               "author": [{"family": "Kaufman"}], "issued": {"date-parts": [[2011]]}}
        self.assertEqual(check_bib.compare_with_crossref(e, msg), [])

    def test_latex_normalisation(self):
        self.assertEqual(check_bib.plain(r"B{\"o}l{\"o}ni"), "boloni")
        self.assertEqual(check_bib.first_author_surname(r"Vargha, Andr{\'a}s and X, Y"), "vargha")
        self.assertEqual(check_bib.first_author_surname("John R. Koza"), "koza")


if __name__ == "__main__":
    unittest.main()
