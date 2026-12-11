"""Planned analysis of the noprofile confirmatory rerun (README.md in this folder).

    python3 thesis/experiments/results_runfolds_confirm_noprofile/analysis_noprofile.py | tee \
        thesis/experiments/results_runfolds_confirm_noprofile/analysis_output.txt

The primary analysis is ``../results_runfolds_confirm/analysis.py`` unchanged
(same test, estimate, intervals, bootstrap seed, margin and decision table),
pointed at this folder and at the arms ``noprofile`` (folds over runs) and
``noprofile_onerun_rotated``.  Its row checks require the noprofile terminal
set (EXCLUDED below), so a row of the first rerun cannot be read by mistake.

Before it, two checks that stop the script BEFORE any result is printed:
the analysis code must be the code hashed into provenance.json at ``train``, and
no winning rule may read one of the ten excluded inputs (anything else is a
bug, not a result).

Then, DESCRIPTIVE parts, planned but not tested:

* the terminal sets compared on the same datasets, test runs and training
  runs (and seed numbers, which do NOT give the same initial population, as the
  input sets differ): per block, the mean over its five seeds of
  C(noprofile arm) - C(noleak arm), for each arm, against the first rerun's
  rows (read through analysis.load with the first rerun's settings).  It is read
  as a comparison of terminal sets only if ``run_noprofile.py reproduce``
  reproduced the first rerun's rows at this run's commit and module;
  otherwise it is labelled as confounded with the code change;
* how many winning rules read job.executionTime or sat.remainingEnergy, the two
  inputs noprofile still allows that section 20 of the notes records as open.
"""
import hashlib
import os
import re
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
FIRST = os.path.join(os.path.dirname(HERE), "results_runfolds_confirm")
sys.path.insert(0, FIRST)
import analysis as an                                                # noqa: E402

ARMS = ("noprofile", "noprofile_onerun_rotated")
FIRST_ARMS = ("noleak", "noleak_onerun_rotated")
EXCLUDED = 10        # the nine dropped inputs and pair.transferEstimate (checked by the smoke test)
PROFILE = ("job.ram", "sat.elevationAngle", "sat.latency", "sat.bandwidth",
           "sat.networkCapacity", "sat.cpuCapacity", "sat.loadRatio")
LEFT_OUT = ("job.numberOfHops", "job.transferTime", "pair.transferEstimate") + PROFILE
STILL_OPEN = ("job.executionTime", "sat.remainingEnergy")
GP = [100, 4, 300, 0.05, 10, 20, 100]   # POP, DEPTH, GENS, HOIST, SWITCH, TOP_K, ROW_LIMIT
NAMES = re.compile(r"(?:job|sat|pair)\.[A-Za-z]+")


def configure():
    an.HERE = HERE
    an.ARMS = ARMS
    an.SPLITS = {ARMS[0]: "runfolds", ARMS[1]: "onerun_rotated"}
    an.EXCLUDED = EXCLUDED


def first_rows():
    """The first rerun's rows, through analysis.load with ITS settings (all its asserts)."""
    saved = an.HERE, an.ARMS, an.SPLITS, an.EXCLUDED
    an.HERE, an.ARMS = FIRST, FIRST_ARMS
    an.SPLITS, an.EXCLUDED = {FIRST_ARMS[0]: "runfolds", FIRST_ARMS[1]: "onerun_rotated"}, 3
    try:
        _, rows, missing, _ = an.load(FIRST)
    finally:
        an.HERE, an.ARMS, an.SPLITS, an.EXCLUDED = saved
    assert not missing, missing
    return rows


def analysis_hashes():
    """LF-normalised sha256 of the two analysis files, keyed as run_noprofile.py records them."""
    out = {}
    for path in (os.path.abspath(an.__file__), os.path.abspath(__file__)):
        with open(path, "rb") as fh:
            out[os.path.relpath(path, REPO).replace(os.sep, "/")] = \
                hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()
    return out


def readers(rows, names):
    return {a: sum(bool(set(NAMES.findall(r["tree"])) & set(names))
                   for (_, c, _), r in rows.items() if c == a) for a in ARMS}


def pre_checks():
    """Stop before any result if the code or the rules are not what was run and planned."""
    prov = an._read_json(os.path.join(HERE, "provenance.json"))
    for rel, got in analysis_hashes().items():
        if prov.get("analysis_sha256_lf", {}).get(rel) != got:
            raise SystemExit(f"{rel} is not the analysis code hashed at train (provenance.json)")
    _, rows, _, _ = an.load(HERE)
    for r in rows.values():
        assert r["gp"] == GP, (r["dataset"], r["seed"], r["gp"])
    bad = readers(rows, LEFT_OUT)
    if any(bad.values()):
        raise SystemExit(f"winning rules read an excluded input {bad}: a bug, see README.md")
    return rows


def terminal_sets(rows, old, blocks):
    """Per arm: block means of C(noprofile) - C(noleak), same dataset and seed."""
    out = {}
    for new_arm, old_arm in zip(ARMS, FIRST_ARMS):
        d = {}
        for b in blocks:
            seeds = range(an.SEED_START + 5 * b, an.SEED_START + 5 * b + 5)
            d[b] = round(st.fmean(rows[(b, new_arm, s)]["C"] - old[(b, old_arm, s)]["C"]
                                  for s in seeds), an.ROUND)
        m, lo, hi = an.bootstrap_mean([d[b] for b in blocks])
        out[new_arm] = dict(mean=m, bootstrap=[lo, hi], positive=sum(v > 0 for v in d.values()),
                            D_b={str(b): v for b, v in d.items()})
    return out


def main():
    configure()
    rows = pre_checks()
    print("noprofile arms (main.py's default terminal set); everything else as the first rerun")
    print("pre-checks passed: analysis code as hashed at train; planned GP settings in every row; "
          "no winning rule reads an excluded input")
    an.main()                                     # the planned primary analysis; writes analysis.json
    _, rows, missing, _ = an.load(HERE)
    blocks = [b for b in range(an.B) if b not in missing]
    repro_path = os.path.join(HERE, "reproduce", "result.json")
    repro = an._read_json(repro_path) if os.path.isfile(repro_path) else None
    reproduced = bool(repro and repro["reproduced"])
    ts = terminal_sets(rows, first_rows(), blocks)
    open_readers = readers(rows, STILL_OPEN)
    print("\nDESCRIPTIVE, not tested: terminal sets on the same datasets, test and training runs")
    print("  reproduction of the first rerun's noleak rows at this commit: "
          + ("REPRODUCED" if reproduced else "NOT RUN" if repro is None else "NOT REPRODUCED")
          + ("" if reproduced else " -> read the comparison below as CONFOUNDED with the code change"))
    for arm, v in ts.items():
        print(f"  C({arm}) - C(noleak counterpart), block mean {v['mean']:+.4f}, "
              f"95% bootstrap [{v['bootstrap'][0]:+.4f}, {v['bootstrap'][1]:+.4f}], "
              f"> 0 in {v['positive']} of {len(blocks)}")
    print(f"  winning rules reading job.executionTime or sat.remainingEnergy (still allowed, "
          f"open in section 20): {open_readers} of {an.RUNS * len(blocks)} per arm")
    path = os.path.join(HERE, "analysis.json")
    out = an._read_json(path)
    out.update(terminal_sets=ts, reproduced=reproduced if repro else None,
               still_open_readers=open_readers)
    an._write_json(path, out)


if __name__ == "__main__":
    main()
