"""Tests for scripts/check_bib.py (the bibliography checker).

Run from the repository root:

    python3 -m unittest discover -s tests -v

Offline only: no test contacts Crossref.  The comparison with Crossref is
tested on hand-written records shaped like Crossref's JSON.  None of the
tests needs the `scheduler` extension or data/.
"""
import importlib.util
import io
import os
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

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

    def test_tex_capitals_comments_and_line_breaks(self):
        text = ("\\Citet{a2020x} and \\Citep[see][]{b2021}\n"
                "% \\cite{ghost2020} is commented out\n"
                "50\\% of tasks \\citep{c1999,%\n  d2001}\n")
        self.assertEqual(check_bib.tex_citations(text), {"a2020x", "b2021", "c1999", "d2001"})

    def test_code_lists_backticks_and_non_keys(self):
        text = ("# see [koza1994gp, poli2008fieldguide] and [a2020x; b2021]\n"
                "# skill text: [`vargha2000a12`]\n"
                "rng = std::mt19937 [mt19937] x86_64 [x2020_64] commit [f61991b]\n")
        self.assertEqual(check_bib.code_citations(text),
                         {"koza1994gp", "poli2008fieldguide", "a2020x", "b2021", "vargha2000a12"})

    def test_markdown_backticks(self):
        text = "uses `vargha2000a12`, see `run_ablation.py`, `mt19937`, commit `f61991b`"
        self.assertEqual(check_bib.markdown_keys(text), {"vargha2000a12"})

    def test_no_dangling_citations_in_repository(self):
        report = check_bib.Report()
        check_bib.check_offline(report)
        self.assertEqual(report.errors, [])


class FakeRepo:
    """A throw-away repository layout, with the checker's paths pointed at it."""

    NAMES = ("ROOT", "BIB", "TEX_DIRS", "NOTES", "GUIDE_REFS", "GUIDE_DIR")

    def __init__(self, bib, files=None):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "thesis").mkdir()
        (root / "thesis" / "references.bib").write_text(bib, encoding="utf-8")
        for rel, text in (files or {}).items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        self.saved = {n: getattr(check_bib, n) for n in self.NAMES}
        check_bib.ROOT = root
        check_bib.BIB = root / "thesis" / "references.bib"
        check_bib.TEX_DIRS = [root / "thesis"]
        check_bib.NOTES = root / "thesis" / "literature_notes.md"
        check_bib.GUIDE_DIR = root / "docs" / "onboarding"
        check_bib.GUIDE_REFS = check_bib.GUIDE_DIR / "references.html"

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        for n, v in self.saved.items():
            setattr(check_bib, n, v)
        self.tmp.cleanup()


class OfflineCheckTest(unittest.TestCase):
    def errors(self, bib, files=None):
        with FakeRepo(bib, files):
            report = check_bib.Report()
            check_bib.check_offline(report)
            return report.errors

    def test_clean_layout_has_no_errors(self):
        files = {"thesis/a.tex": r"\cite{koza1994gp}",
                 ".claude/skills/x/SKILL.md": "cite [`vargha2000a12`] and `koza1994gp`",
                 "docs/onboarding/theory.html": '<a href="references.html#koza1994gp">'
                 " links are written <code>references.html#key</code>"}
        self.assertEqual(self.errors(SAMPLE, files), [])

    def test_dangling_keys_everywhere_are_errors(self):
        files = {"thesis/a.tex": r"\citep{ghost2020a}",
                 ".claude/skills/x/SKILL.md": "see [`ghost2021b`]",
                 "thesis/literature_notes.md": "as in `ghost2022c`",
                 "scripts/run.sh": "# [ghost2023d]",
                 "docs/onboarding/theory.html": '<a href="references.html#ghost2024e">'}
        errs = "\n".join(self.errors(SAMPLE, files))
        for k in ("ghost2020a", "ghost2021b", "ghost2022c", "ghost2023d", "ghost2024e"):
            self.assertIn(k, errs)

    def test_duplicate_keys_differing_in_case(self):
        bib = SAMPLE + "\n@article{Koza1994GP, title={Again}, year={1994}}\n"
        self.assertTrue(any("defined twice" in e for e in self.errors(bib)))

    def test_malformed_doi(self):
        bib = SAMPLE.replace("10.1007/BF00175355", "https://doi.org/10.1007/BF00175355")
        self.assertTrue(any("malformed DOI" in e for e in self.errors(bib)))

    def test_unparseable_bib_is_an_error(self):
        errs = self.errors(SAMPLE + "\n@article{broken,\n title={x\n")
        self.assertTrue(errs and "cannot be parsed" in errs[0], errs)


class HookTest(unittest.TestCase):
    def run_hook(self, bib, payload):
        with FakeRepo(bib), mock.patch("sys.stdin", io.StringIO(payload)), \
                mock.patch("sys.stderr", io.StringIO()) as err:
            return check_bib.main(["--hook"]), err.getvalue()

    def test_clean_bib_lets_the_stop_through(self):
        self.assertEqual(self.run_hook(SAMPLE, "{}")[0], 0)

    def test_errors_block_with_exit_2(self):
        bib = SAMPLE + "\n@article{koza1994gp, title={Twice}, year={1994}}\n"
        code, err = self.run_hook(bib, "{}")
        self.assertEqual(code, 2)
        self.assertIn("defined twice", err)

    def test_unparseable_bib_blocks(self):
        self.assertEqual(self.run_hook(SAMPLE + "@article{broken,\n title={x\n", "{}")[0], 2)

    def test_retry_after_a_block_is_not_blocked_again(self):
        bib = SAMPLE + "\n@article{koza1994gp, title={Twice}, year={1994}}\n"
        self.assertEqual(self.run_hook(bib, '{"stop_hook_active": true}')[0], 0)


class OnlineCheckTest(unittest.TestCase):
    """check_online with a fake lookup: no network."""

    def run_online(self, lookup, extra=None):
        entries = check_bib.parse_bib(SAMPLE)
        entries[0].fields.update(extra or {})
        report = check_bib.Report()
        counts = check_bib.check_online(entries, report, delay=0, lookup=lookup)
        return report, counts

    @staticmethod
    def http_error(code):
        def lookup(doi):
            raise urllib.error.HTTPError("u", code, "x", {}, None)
        return lookup

    def test_unknown_doi_is_an_error(self):
        report, counts = self.run_online(self.http_error(404))
        self.assertEqual(counts, (0, 2))
        self.assertEqual(len(report.errors), 2)
        self.assertIn("no Crossref record", report.errors[0])

    def test_other_agency_is_only_a_warning(self):
        report, _ = self.run_online(self.http_error(404), {"doiagency": "DataCite"})
        self.assertEqual(len(report.errors), 1)       # the second entry has no marker
        self.assertTrue(any("DataCite" in w for w in report.warnings))

    def test_network_failure_makes_the_check_incomplete(self):
        def lookup(doi):
            raise urllib.error.URLError("offline")
        report, counts = self.run_online(lookup)
        self.assertEqual(counts, (0, 2))
        self.assertTrue(all("not compared" in e for e in report.errors))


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

    def test_words_added_without_a_separator_are_a_mismatch(self):
        e = check_bib.Entry("inproceedings", "k", {
            "title": "Leakage in data mining and something else entirely different",
            "author": "Kaufman, Shachar", "year": "2011"})
        msg = {"title": ["Leakage in data mining"], "author": [{"family": "Kaufman"}],
               "issued": {"date-parts": [[2011]]}}
        self.assertEqual(len(check_bib.compare_with_crossref(e, msg)), 1)

    def test_surname_particles(self):
        e = check_bib.Entry("article", "k", {"title": "Process mining", "year": "2016",
                                             "author": "Wil van der Aalst"})
        msg = {"title": ["Process mining"], "author": [{"family": "van der Aalst"}],
               "issued": {"date-parts": [[2016]]}}
        self.assertEqual(check_bib.compare_with_crossref(e, msg), [])

    def test_latex_normalisation(self):
        self.assertEqual(check_bib.plain(r"B{\"o}l{\"o}ni"), "boloni")
        self.assertEqual(check_bib.first_author_surname(r"Vargha, Andr{\'a}s and X, Y"), "vargha")
        self.assertEqual(check_bib.first_author_surname("John R. Koza"), "koza")


if __name__ == "__main__":
    unittest.main()
