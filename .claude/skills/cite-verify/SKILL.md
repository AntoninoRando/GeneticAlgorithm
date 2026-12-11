---
name: cite-verify
description: Use whenever a reference is added to, changed in, or cited from thesis/references.bib, a thesis chapter, a code comment or the onboarding guide, or when a claim is attributed to a paper. Covers checking the reference exists, recording how much was read, and writing the reading note.
---

# Verifying and recording a reference

A citation in this project is a promise that (1) the paper exists with exactly
this metadata and (2) it says what we claim. Step 1 is checked by a tool. Step 2
depends on what was actually read, and must be written down honestly.

## 1. Find the source, never recall it

- Never write a reference from memory, even a famous one. Find it (Crossref,
  the publisher's page, the author's page, the PDF) and copy the metadata.
- Look up a DOI with the checker, which uses Crossref and sends only the DOI:
  `python3 scripts/check_bib.py --doi 10.xxxx/yyyy`
  (on the user's Windows machine Python runs in WSL:
  `wsl -d Ubuntu --cd /mnt/c/Users/anton/Documents/Projects/GeneticAlgorithm -- python3 scripts/check_bib.py --doi ...`).
- No DOI found on Crossref (old journals on JSTOR, books, theses, software)? Check
  the publisher, JSTOR, the library record or the title page, and write in a
  `%` comment above the entry where the metadata came from. JSTOR refuses
  automated fetches (a "client challenge" page): ask the user to open the page
  and confirm the fields, or to supply the PDF.
- A DOI registered with another agency than Crossref (DataCite, mEDRA, ...):
  check it at https://doi.org/ and add `doiagency = {DataCite}` to the entry,
  otherwise `--online` reports it as an unknown DOI.
- If it cannot be verified: **do not add it.** Tell the user what is missing.
  A method used without a verified source (e.g. Holm's correction on
  2026-12-11) is named in the text with "(reference not yet verified)", never
  cited.

## 2. Record how much was read

Use exactly one of these levels, in the bib comment, the reading note and,
when it matters, the guide's references page:

| Level | Meaning | What it may support |
|---|---|---|
| **Metadata only, not read** | Title/venue checked, nothing else | Only the paper's stated subject ("a survey of X exists") |
| **Abstract** | Abstract read | The headline claim of the abstract |
| **Sections X–Y** | Named sections read | Claims from those sections, with section/page numbers |
| **Full text** | Read in full | Anything in it, with section/page numbers |

Never present a claim as coming from a paper beyond what the level allows.
"Widely reported" is not a source. When you transfer a result from another
setting (e.g. supervised learning to GP scheduling), say that the transfer is
yours, as in section 12 of `thesis/literature_notes.md`.

Paywalled papers are usually unreadable here: say "not read (paywalled)"
rather than guessing the content. Ask the user whether they have a copy
(they keep PDFs in Google Drive; `thesis/papers/` holds open-access copies and
is gitignored).

## 3. Write it everywhere it belongs

1. `thesis/references.bib`: the entry, under a `% ===` block with the date,
   and a `%` comment "Cited for: ...  <reading level>". Bare DOI (`10.…`),
   never a URL. Key style: `firstauthorYEARword` (e.g. `koza1994gp`).
2. `thesis/literature_notes.md`: a new numbered section (or a row in the
   current one) with what the paper says, the reading level, and why it
   supports the choice. Follow the existing sections.
3. Code: cite next to the implementation as `[key]`, e.g.
   `// tournament selection, see [koza1994gp]`. The checker resolves these.
4. Thesis: `\citep{key}` / `\citet{key}` (natbib, `plainnat`).
5. Guide: an entry in `docs/onboarding/references.html`
   (`<div class="ref" id="key">…<div class="use">what we use it for</div></div>`).

## 4. Check before finishing

- `python3 scripts/check_bib.py` must report **0 errors** (it also runs as a
  Stop hook). Read its warnings for the keys you touched: no DOI, TODO fields,
  not cited, no reading note, missing from the guide.
- After adding entries with DOIs: `python3 scripts/check_bib.py --online`
  compares title, year and first author with Crossref. Its summary must read
  "N of N DOIs compared"; "INCOMPLETE" means some lookups failed, so the new
  entries are not checked yet.
- The checker also reads Markdown (the skills, the notes, readme) and the
  guide's `references.html#key` links, so a key written there must exist too.
- Commit a bib entry and its reading note **in the same commit** as the files
  that cite it. Run the checker on the commit's own tree (`git archive HEAD`
  into a scratch folder, with the current `scripts/check_bib.py` copied in),
  not only on the working tree: uncommitted entries can hide a dangling
  citation in the commit. Never stash: other sessions may be working in the
  same checkout.
- In your final message, list every reference you added with its reading level.
