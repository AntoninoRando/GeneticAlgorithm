"""Planned analysis of the noprofile rerun with new GP seeds (README.md in this folder).

    python3 thesis/experiments/results_runfolds_confirm_noprofile_reseed/analysis_np_reseed.py | tee \
        thesis/experiments/results_runfolds_confirm_noprofile_reseed/analysis_output.txt

It refuses to run under ``python -O``: the row checks of analysis.py are asserts.

The primary analysis is ``../results_runfolds_confirm/analysis.py`` unchanged
(same test, estimate, intervals, bootstrap seed, margin and decision table),
pointed at this folder, at the noprofile arms and at the seeds 1100 + 5b + f.

Before it, checks that stop the script BEFORE any result is printed
(README.md, "Checks"): analysis code as hashed at ``train``; planned GP
settings in every row; the noprofile rerun's test and training runs for
seed - 1000; no winning rule reads one of the ten excluded inputs; the
plan-time file hashes differ from the noprofile rerun's only as listed in
README.md.  The rows of the three earlier runs are loaded, with their own
checks, before any result.

Then, DESCRIPTIVE parts, planned but not tested as readings (README.md,
"Added", items 1 to 7).  The four runs form a 2 x 2 design, terminal set x
seed set, on the same datasets, test runs and training runs:

            seeds 100 + 5b + f    seeds 1100 + 5b + f
  noleak    NL1 (first rerun)     NL2 (reseeded rerun)
  noprofile NP1 (second rerun)    NP2 (this run)

Runs in one column share their seed numbers, hence their initial tree shapes
(coupled); runs in different columns are independently seeded.  With D_b(X)
the block value of run X:

  TS_b = (D_b(NP1) + D_b(NP2) - D_b(NL1) - D_b(NL2)) / 2   terminal set, per dataset
  I_b  = (D_b(NL1) + D_b(NP2) - D_b(NL2) - D_b(NP1)) / 2   terminal set x seed set

Under README's model I_b is pure seed noise with the same variance as the
noise in TS_b, whatever the coupling within a column and whatever the seed
noise of each terminal set (README.md, "Model").

Every comparison with an earlier run is labelled CONFOUNDED unless
``run_np_reseed.py reproduce`` reproduced NP1's and NL2's rows at THIS run's
commit and module.
"""
import hashlib
import math
import os
import random
import re
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
EXP = os.path.dirname(HERE)
FIRST = os.path.join(EXP, "results_runfolds_confirm")                 # NL1
NOPROFILE = os.path.join(EXP, "results_runfolds_confirm_noprofile")   # NP1
RESEED = os.path.join(EXP, "results_runfolds_confirm_reseed")         # NL2
sys.path.insert(0, FIRST)
import analysis as an                                                # noqa: E402

if not __debug__:
    raise SystemExit("run without -O: analysis.py's row checks are assert statements")

SEED_START, FIRST_SEED_START = 1100, 100
ARMS = ("noprofile", "noprofile_onerun_rotated")
NOLEAK_ARMS = ("noleak", "noleak_onerun_rotated")
EXCLUDED, NOLEAK_EXCLUDED = 10, 3
PROFILE = ("job.ram", "sat.elevationAngle", "sat.latency", "sat.bandwidth",
           "sat.networkCapacity", "sat.cpuCapacity", "sat.loadRatio")
LEFT_OUT = ("job.numberOfHops", "job.transferTime", "pair.transferEstimate") + PROFILE
STILL_OPEN = ("job.executionTime", "sat.remainingEnergy")
GP = [100, 4, 300, 0.05, 10, 20, 100]   # POP, DEPTH, GENS, HOIST, SWITCH, TOP_K, ROW_LIMIT
NAMES = re.compile(r"(?:job|sat|pair)\.[A-Za-z]+")
BOOT_SEED_COUPLING, BOOT_SEED_RATIO = 20261217, 20261218
# Plan-time files that may differ from the noprofile rerun's (34bd557; README.md,
# "Code"), and then only with these contents: their LF-normalised sha256 at the
# plan's base commit 284a374.  3b62380 changed the first three on real-units
# paths and in comments; 3b62380 and 284a374 changed run_ablation.py (new
# configurations and an opt-in path, unused here) and fitness_evaluator.h
# (comments only).  Any other difference stops the analysis.
ALLOWED_PLAN_DIFF = {
    "thesis/experiments/run_experiments.py": "7f3ee5719dd41605956e34a6e9fb24bf01995c9e99ece2e07092293cafc8989b",
    "data_processing/data_factory.py": "52689d440c7a09f4a9eb072c04d44bd47b650ceefd7b60dda2b0606aa4e6d34b",
    "include/scheduler/registry.h": "2a2c06f021fc1f97d7a0fc79bd2cd7593a75290c8043ed857716f71aa67737b0",
    "thesis/experiments/run_ablation.py": "c8b955b463f7c88ef9bd3f14ce394bbcb8b8da7453b5ce9892ce50dbebb52f62",
    "include/scheduler/fitness_evaluator.h": "9072ad806b4d2986a0619122a2e56ab2af6e5e7877e81f5295671fde720044ec"}


def configure():
    an.HERE = HERE
    an.ARMS = ARMS
    an.SPLITS = {ARMS[0]: "runfolds", ARMS[1]: "onerun_rotated"}
    an.EXCLUDED = EXCLUDED
    an.SEED_START = SEED_START


def rows_of(folder, arms, excluded, seed_start):
    """Rows of another run, through analysis.load with ITS settings (all its asserts)."""
    saved = an.HERE, an.ARMS, an.SPLITS, an.EXCLUDED, an.SEED_START
    an.HERE, an.ARMS = folder, arms
    an.SPLITS = {arms[0]: "runfolds", arms[1]: "onerun_rotated"}
    an.EXCLUDED, an.SEED_START = excluded, seed_start
    try:
        _, rows, missing, _ = an.load(folder)
        per_seed, D = an.block_values(rows, "C", [b for b in range(an.B) if b not in missing])
    finally:
        an.HERE, an.ARMS, an.SPLITS, an.EXCLUDED, an.SEED_START = saved
    if missing:
        raise SystemExit(f"{folder}: blocks {missing} incomplete")
    return rows, per_seed, D


def analysis_hashes():
    """LF-normalised sha256 of the two analysis files, keyed as run_np_reseed.py records them."""
    out = {}
    for path in (os.path.abspath(an.__file__), os.path.abspath(__file__)):
        with open(path, "rb") as fh:
            out[os.path.relpath(path, REPO).replace(os.sep, "/")] = \
                hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()
    return out


def reproduction(prov):
    """'REPRODUCED', 'NOT REPRODUCED' or 'NOT RUN' (also when run at another commit or module)."""
    path = os.path.join(HERE, "reproduce", "result.json")
    if not os.path.isfile(path):
        return "NOT RUN"
    r = an._read_json(path)
    if r.get("commit") != prov.get("commit") or r.get("scheduler_sha256") != prov.get("scheduler_sha256"):
        return "NOT RUN"
    return "REPRODUCED" if r.get("reproduced") else "NOT REPRODUCED"


def pre_checks():
    """Stop before any result if the code, the rules or the splits are not as planned."""
    prov = an._read_json(os.path.join(HERE, "provenance.json"))
    for rel, got in analysis_hashes().items():
        if prov.get("analysis_sha256_lf", {}).get(rel) != got:
            raise SystemExit(f"{rel} is not the analysis code hashed at train (provenance.json)")
    np1_prov = an._read_json(os.path.join(NOPROFILE, "provenance.json"))
    a, b = prov.get("plan_files_sha256_lf", {}), np1_prov.get("plan_files_sha256_lf", {})
    if set(a) != set(b):
        raise SystemExit("provenance.json lists other plan files than the noprofile rerun's")
    other = sorted(k for k in a if a[k] != b[k] and a[k] != ALLOWED_PLAN_DIFF.get(k))
    if other:
        raise SystemExit(f"plan files {other} differ from the noprofile rerun's and from the "
                         "listed contents (README.md, 'Code')")
    _, rows, _, _ = an.load(HERE)
    nl1 = rows_of(FIRST, NOLEAK_ARMS, NOLEAK_EXCLUDED, FIRST_SEED_START)
    np1 = rows_of(NOPROFILE, ARMS, EXCLUDED, FIRST_SEED_START)
    nl2 = rows_of(RESEED, NOLEAK_ARMS, NOLEAK_EXCLUDED, SEED_START)
    shift = SEED_START - FIRST_SEED_START
    for (blk, arm, s), r in rows.items():
        if r.get("gp") != GP:
            raise SystemExit(f"b{blk:02d} {arm} seed {s}: GP settings {r.get('gp')}, planned {GP}")
        o = np1[0][(blk, arm, s - shift)]
        if (r["fold"], r["train_runs"], r["n_test"]) != (o["fold"], o["train_runs"], o["n_test"]):
            raise SystemExit(f"b{blk:02d} {arm} seed {s}: not the noprofile rerun's test and "
                             "training runs; only the GP seed may differ (README.md)")
        if set(NAMES.findall(r["tree"])) & set(LEFT_OUT):
            raise SystemExit(f"b{blk:02d} {arm} seed {s}: a winning rule reads an excluded input")
    return prov, nl1, np1, nl2


def sd(x):
    return st.stdev(x) if len(x) > 1 else float("nan")


def ratio_interval(t, s, seed=BOOT_SEED_RATIO, n_boot=an.BOOT, confidence=0.95):
    """sd(t) / sd(s) and a percentile bootstrap interval, blocks drawn jointly."""
    rng = random.Random(seed)
    n, vals = len(t), []
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        a, b = sd([t[i] for i in idx]), sd([s[i] for i in idx])
        vals.append(a / b if b > 0 else math.inf)
    vals.sort()
    lo = vals[int(math.floor((1 - confidence) / 2 * n_boot))]
    hi = vals[int(math.ceil((1 + confidence) / 2 * n_boot)) - 1]
    return (sd(t) / sd(s) if sd(s) > 0 else math.inf), lo, hi


def centred(per_seed, blocks):
    """D_{b,f} minus its block's mean, in (b, f) order."""
    out = []
    for b in blocks:
        m = st.fmean(per_seed[(b, f)] for f in range(an.RUNS))
        out += [per_seed[(b, f)] - m for f in range(an.RUNS)]
    return out


def coupling(nl1, nl2, np1, np2, blocks, seed=BOOT_SEED_COUPLING, n_boot=an.BOOT):
    """Mean correlation of the centred D_{b,f} across terminal sets within a seed set
    (NL1-NP1, NL2-NP2: coupled) minus across seed sets (NL1-NP2, NL2-NP1: independent),
    with a percentile bootstrap over datasets."""
    v = {k: centred(p, blocks) for k, p in (("nl1", nl1), ("nl2", nl2), ("np1", np1), ("np2", np2))}
    k = an.RUNS

    def corrs(idx):
        c = {n: [x[i * k + f] for i in idx for f in range(k)] for n, x in v.items()}
        return {p: st.correlation(c[p[:3]], c[p[4:]])
                for p in ("nl1-np1", "nl2-np2", "nl1-np2", "nl2-np1", "nl1-nl2", "np1-np2")}

    def diff(c):
        return (c["nl1-np1"] + c["nl2-np2"]) / 2 - (c["nl1-np2"] + c["nl2-np1"]) / 2

    rng = random.Random(seed)
    n, vals = len(blocks), []
    for _ in range(n_boot):
        try:
            vals.append(diff(corrs([rng.randrange(n) for _ in range(n)])))
        except st.StatisticsError:                 # a resample with no spread
            continue
    vals.sort()
    m = len(vals)
    full = corrs(range(n))
    return dict(correlations=full, difference=diff(full),
                bootstrap=[vals[int(math.floor(0.025 * m))], vals[int(math.ceil(0.975 * m)) - 1]],
                resamples=m)


def location(x):
    """Mean with analysis.py's bootstrap; Hodges-Lehmann with its exact 95% interval; exact p."""
    m, lo, hi = an.bootstrap_mean(x)
    wlo, whi, _ = an.walsh_interval(x, 0.95)
    return dict(mean=m, bootstrap=[lo, hi], sd=sd(x), hl=an.hodges_lehmann(x),
                interval95=[wlo, whi], p=an.wilcoxon_exact(x)[0], positive=sum(v > 0 for v in x))


def interval90(x):
    lo, hi, _ = an.walsh_interval(x, 0.90)
    return [lo, hi]


def readers(rows, names):
    return {a: sum(bool(set(NAMES.findall(r["tree"])) & set(names))
                   for (_, c, _), r in rows.items() if c == a) for a in ARMS}


def main():
    configure()
    prov, (_, nl1_seed, D_nl1), (np1_rows, np1_seed, D_np1), (_, nl2_seed, D_nl2) = pre_checks()
    repro = reproduction(prov)
    print("noprofile arms, GP seeds 1100 + 5b + f; everything else as the noprofile rerun")
    print("pre-checks passed: analysis code as hashed at train; planned GP settings in every row; "
          "the noprofile rerun's test and training runs in every row; no winning rule reads an "
          "excluded input; plan files as listed in README.md; the three earlier runs' rows load "
          "with their own checks")
    an.main()                                     # the planned primary analysis; writes analysis.json
    _, rows, missing, _ = an.load(HERE)
    blocks = [b for b in range(an.B) if b not in missing]
    np2_seed, D_np2 = an.block_values(rows, "C", blocks)
    nl1, nl2, np1, np2 = ([D[b] for b in blocks] for D in (D_nl1, D_nl2, D_np1, D_np2))
    Sp = [round(y - x, an.ROUND) for x, y in zip(np1, np2)]
    TS = [round((c + d - a - b) / 2, an.ROUND) for a, b, c, d in zip(nl1, nl2, np1, np2)]
    I = [round((a + d - b - c) / 2, an.ROUND) for a, b, c, d in zip(nl1, nl2, np1, np2)]
    shift = SEED_START - FIRST_SEED_START
    tag = "" if repro == "REPRODUCED" else f"  [{repro}: CONFOUNDED with the code change]"

    sp_loc = dict(zip(("mean", "lo", "hi"), an.bootstrap_mean(Sp)), sd=sd(Sp))
    corr = st.correlation(np1, np2)
    per_arm = {}
    for arm in ARMS:
        diffs = [rows[(b, arm, s)]["C"] - np1_rows[(b, arm, s - shift)]["C"]
                 for (b, a, s) in rows if a == arm and b in blocks]
        per_arm[arm] = sd(diffs) / math.sqrt(2)
    coupled = coupling(nl1_seed, nl2_seed, np1_seed, np2_seed, blocks)
    ts, inter = location(TS), location(I)
    ratio = ratio_interval(TS, I)
    ten = [round(st.fmean([np1_seed[(b, f)] for f in range(an.RUNS)]
                          + [np2_seed[(b, f)] for f in range(an.RUNS)]), an.ROUND) for b in blocks]
    p10 = an.wilcoxon_exact(ten)[0]
    hl10 = an.hodges_lehmann(ten)
    lo95, hi95, _ = an.walsh_interval(ten, 0.95)
    lo90, hi90 = interval90(ten)
    four = {"NL1 noleak, seeds 100..": nl1, "NP1 noprofile, seeds 100..": np1,
            "NL2 noleak, seeds 1100..": nl2, "NP2 noprofile, seeds 1100.. (this run)": np2}
    summary = {}
    for name, x in four.items():
        p, hl, (lo, hi) = an.wilcoxon_exact(x)[0], an.hodges_lehmann(x), interval90(x)
        summary[name] = dict(p=p, hl=hl, interval90=[lo, hi], reading=an.reading(p, hl, lo, hi))
    open_readers = readers(rows, STILL_OPEN)

    def show(v):
        return (f"mean {v['mean']:+.4f}, 95% bootstrap [{v['bootstrap'][0]:+.4f}, "
                f"{v['bootstrap'][1]:+.4f}], sd {v['sd']:.4f}; Hodges-Lehmann {v['hl']:+.4f}, exact "
                f"95% [{v['interval95'][0]:+.4f}, {v['interval95'][1]:+.4f}], exact p = {v['p']:.4f}, "
                f"> 0 in {v['positive']} of {len(blocks)}")

    print("\nDESCRIPTIVE (README.md items 1-7), same datasets, test and training runs; three of "
          "the four runs were known when these items were fixed")
    print(f"  reproduction of NP1's and NL2's rows at this commit and module: {repro}")
    print("  0. the four runs' primary readings (summary, no rule):" + tag)
    for name, v in summary.items():
        print(f"     {name:40s} p = {v['p']:.4f}, exact 90% [{v['interval90'][0]:+.4f}, "
              f"{v['interval90'][1]:+.4f}]: {v['reading']}")
    print(f"  1. S'_b = D_b(NP2) - D_b(NP1), seeds only: mean {sp_loc['mean']:+.4f}, 95% bootstrap "
          f"[{sp_loc['lo']:+.4f}, {sp_loc['hi']:+.4f}], sd {sp_loc['sd']:.4f}{tag}")
    print(f"     correlation of D_b(NP1) and D_b(NP2): {corr:+.3f} (point estimate; under README's "
          f"model the share of the block variance from the GP seed is 1 - this){tag}")
    print("  2. per-run seed noise, sd of C(s + 1000) - C(s) / sqrt 2, 100 runs per arm (not "
          "independent across arms): " + ", ".join(f"{a} {v:.4f}" for a, v in per_arm.items()) + tag)
    c = coupled["correlations"]
    print("  3. coupling check, correlations of D_{b,f} minus its dataset's mean (100 values): "
          + ", ".join(f"{k} {v:+.3f}" for k, v in c.items()) + tag)
    print(f"     coupled minus independent (mean of NL1-NP1, NL2-NP2 minus mean of NL1-NP2, "
          f"NL2-NP1) = {coupled['difference']:+.3f}, 95% bootstrap over datasets "
          f"[{coupled['bootstrap'][0]:+.3f}, {coupled['bootstrap'][1]:+.3f}] "
          f"(above 0: the same seed numbers couple the two terminal sets' results){tag}")
    print(f"  4. TS_b, terminal set (noprofile - noleak), two seed sets each: {show(ts)}{tag}")
    print(f"     model check I_b, terminal set x seed set (0 expected): {show(inter)}{tag}")
    print(f"  5. sd(TS) / sd(I) = {ratio[0]:.2f}, 95% bootstrap [{ratio[1]:.2f}, {ratio[2]:.2f}] "
          f"(a dataset-specific terminal-set effect beyond seed noise if above 1){tag}")
    print(f"  6. SECONDARY, NOT a reading: noprofile with 10 seeds per block (NP1 and NP2): "
          f"p = {p10:.4f}; Hodges-Lehmann {hl10:+.4f}, exact 95% [{lo95:+.4f}, {hi95:+.4f}], "
          f"exact 90% [{lo90:+.4f}, {hi90:+.4f}] (not compared with the margin){tag}")
    print(f"  7. winning rules of this run reading job.executionTime or sat.remainingEnergy (still "
          f"allowed, open in section 20): {open_readers} of {an.RUNS * len(blocks)} per arm")

    path = os.path.join(HERE, "analysis.json")
    out = an._read_json(path)
    out.update(reproduction=repro, four_runs=summary,
               seed_noise=dict(S_b={str(b): v for b, v in zip(blocks, Sp)}, correlation=corr,
                               mean=sp_loc["mean"], bootstrap=[sp_loc["lo"], sp_loc["hi"]],
                               sd=sp_loc["sd"]),
               per_run_seed_sd=per_arm, coupling=coupled,
               terminal_set=dict(TS_b={str(b): v for b, v in zip(blocks, TS)}, **ts),
               interaction=dict(I_b={str(b): v for b, v in zip(blocks, I)}, **inter),
               ratio=dict(value=ratio[0], bootstrap=list(ratio[1:]), seed=BOOT_SEED_RATIO),
               ten_seeds=dict(D_b={str(b): v for b, v in zip(blocks, ten)}, p=p10, hl=hl10,
                              interval95=[lo95, hi95], interval90=[lo90, hi90]),
               still_open_readers=open_readers)
    an._write_json(path, out)


if __name__ == "__main__":
    main()
