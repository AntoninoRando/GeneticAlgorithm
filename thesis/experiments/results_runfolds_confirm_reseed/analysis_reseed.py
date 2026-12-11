"""Planned analysis of the reseeded confirmatory rerun (README.md in this folder).

    python3 thesis/experiments/results_runfolds_confirm_reseed/analysis_reseed.py | tee \
        thesis/experiments/results_runfolds_confirm_reseed/analysis_output.txt

It refuses to run under ``python -O``: the row checks of analysis.py are asserts.

The primary analysis is ``../results_runfolds_confirm/analysis.py`` unchanged
(same test, estimate, intervals, bootstrap seed, margin and decision table),
pointed at this folder and at the seeds 1100 + 5b + f.  The arms and the
terminal set are the first rerun's, so the seed range (and the commit) is what
keeps a row of the first rerun from being read as one of this run.

Before it, checks that stop the script BEFORE any result is printed
(README.md, "Checks"): analysis code as hashed at ``train``; planned GP
settings in every row; the first rerun's test and training runs for seed - 1000
(redundant with analysis.load's split-rule asserts, kept as a direct check);
no winning rule reads an excluded input; the plan-time file hashes differ from
the first rerun's only in the files listed in README.md.

Then, DESCRIPTIVE parts, planned but not tested (README.md, "Added", items
1 to 7).  D_b(X) is the block value of run X: NL1 = noleak, seeds 100.. (first
rerun); NL2 = noleak, seeds 1100.. (this run); NP1 = noprofile, seeds 100..
(second rerun).  NP1 and NL1 share their random stream (same seed numbers, same
tree shapes in the initial population); NL2 is independent of both.

  S_b  = D_b(NL2) - D_b(NL1)    seeds only (independent runs)
  T'_b = D_b(NP1) - D_b(NL2)    terminal set + seeds (independent runs): the comparator
  T_b  = D_b(NP1) - D_b(NL1)    terminal set, coupled seeds: labelled variant only

Every comparison with the first or second rerun is labelled CONFOUNDED unless
``run_reseed.py reproduce`` reproduced the first rerun's rows at THIS run's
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
FIRST = os.path.join(os.path.dirname(HERE), "results_runfolds_confirm")
NOPROFILE = os.path.join(os.path.dirname(HERE), "results_runfolds_confirm_noprofile")
sys.path.insert(0, FIRST)
import analysis as an                                                # noqa: E402

if not __debug__:
    raise SystemExit("run without -O: analysis.py's row checks are assert statements")

SEED_START, FIRST_SEED_START = 1100, 100
ARMS = ("noleak", "noleak_onerun_rotated")
NOPROFILE_ARMS = ("noprofile", "noprofile_onerun_rotated")
EXCLUDED = 3                         # hops, transferTime, transferEstimate
LEFT_OUT = ("job.numberOfHops", "job.transferTime", "pair.transferEstimate")
GP = [100, 4, 300, 0.05, 10, 20, 100]   # POP, DEPTH, GENS, HOIST, SWITCH, TOP_K, ROW_LIMIT
NAMES = re.compile(r"(?:job|sat|pair)\.[A-Za-z]+")
DRAWS, DRAW_SEED = 10000, 20261213
BOOT_SEED_RATIO = 20261214
# Plan-time files that may differ from the first rerun's (README.md, "Code"), and
# then only with these contents: their LF-normalised sha256 at commit 3b62380,
# which changed them on real-units paths only (off in this run) and in comments.
# Any other difference stops the analysis.
ALLOWED_PLAN_DIFF = {
    "thesis/experiments/run_ablation.py": "203de729c3c4cdcc3156eb623d47273aa574b24a291159476f580bef8e7c0578",
    "thesis/experiments/run_experiments.py": "7f3ee5719dd41605956e34a6e9fb24bf01995c9e99ece2e07092293cafc8989b",
    "data_processing/data_factory.py": "52689d440c7a09f4a9eb072c04d44bd47b650ceefd7b60dda2b0606aa4e6d34b",
    "include/scheduler/fitness_evaluator.h": "e29486177e6365e2e20880a698d81688306848a8a73bc988366bdc51fa2b5e8f",
    "include/scheduler/registry.h": "2a2c06f021fc1f97d7a0fc79bd2cd7593a75290c8043ed857716f71aa67737b0"}
BOOT_SEED_COUPLING = 20261215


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
    """LF-normalised sha256 of the two analysis files, keyed as run_reseed.py records them."""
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
    first_prov = an._read_json(os.path.join(FIRST, "provenance.json"))
    a, b = prov.get("plan_files_sha256_lf", {}), first_prov.get("plan_files_sha256_lf", {})
    if set(a) != set(b):
        raise SystemExit("provenance.json lists other plan files than the first rerun's")
    other = sorted(k for k in a if a[k] != b[k] and a[k] != ALLOWED_PLAN_DIFF.get(k))
    if other:
        raise SystemExit(f"plan files {other} differ from the first rerun's and from the listed "
                         "contents (README.md, 'Code')")
    _, rows, _, _ = an.load(HERE)
    nl1 = rows_of(FIRST, ARMS, EXCLUDED, FIRST_SEED_START)
    np1 = rows_of(NOPROFILE, NOPROFILE_ARMS, 10, FIRST_SEED_START)
    first = nl1[0]
    shift = SEED_START - FIRST_SEED_START
    for (blk, arm, s), r in rows.items():
        if r.get("gp") != GP:
            raise SystemExit(f"b{blk:02d} {arm} seed {s}: GP settings {r.get('gp')}, planned {GP}")
        o = first[(blk, arm, s - shift)]
        if (r["fold"], r["train_runs"], r["n_test"]) != (o["fold"], o["train_runs"], o["n_test"]):
            raise SystemExit(f"b{blk:02d} {arm} seed {s}: not the first rerun's test and training "
                             "runs; only the GP seed may differ (README.md)")
        if set(NAMES.findall(r["tree"])) & set(LEFT_OUT):
            raise SystemExit(f"b{blk:02d} {arm} seed {s}: a winning rule reads an excluded input")
    return prov, nl1, np1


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


def recombinations(old, new, blocks, draws=None, seed=DRAW_SEED):
    """Over random recombinations of the two observed seed sets (old or new D_{b,f} per (b, f)):
    the fraction whose 90% interval lies inside the margin, and whose test rejects.
    Not a probability over GP seeds (README.md, item 6)."""
    draws = draws or DRAWS
    rng = random.Random(seed)
    inside = reject = 0
    for _ in range(draws):
        x = [round(st.fmean((old if rng.random() < 0.5 else new)[(b, f)] for f in range(an.RUNS)),
                   an.ROUND) for b in blocks]
        lo, hi, _ = an.walsh_interval(x, 0.90)
        inside += -an.MARGIN < lo and hi < an.MARGIN
        reject += an.wilcoxon_exact(x)[0] < an.ALPHA
    return inside / draws, reject / draws


def centred(per_seed, blocks):
    """D_{b,f} minus its block's mean, in (b, f) order."""
    out = []
    for b in blocks:
        m = st.fmean(per_seed[(b, f)] for f in range(an.RUNS))
        out += [per_seed[(b, f)] - m for f in range(an.RUNS)]
    return out


def coupling(nl1, nl2, np1, blocks, seed=BOOT_SEED_COUPLING, n_boot=an.BOOT):
    """corr(NL1, NP1) - corr(NL1, NL2) of the centred D_{b,f}, bootstrap over datasets."""
    x, y, z = (centred(p, blocks) for p in (nl1, nl2, np1))
    k = an.RUNS

    def diff(idx):
        cols = [[v[i * k + f] for i in idx for f in range(k)] for v in (x, y, z)]
        return st.correlation(cols[0], cols[2]) - st.correlation(cols[0], cols[1])

    rng = random.Random(seed)
    n, vals = len(blocks), []
    for _ in range(n_boot):
        try:
            vals.append(diff([rng.randrange(n) for _ in range(n)]))
        except st.StatisticsError:                 # a resample with no spread
            continue
    vals.sort()
    m = len(vals)
    return dict(nl1_np1=st.correlation(x, z), nl1_nl2=st.correlation(x, y), nl2_np1=st.correlation(y, z),
                difference=diff(range(n)), bootstrap=[vals[int(math.floor(0.025 * m))],
                                                      vals[int(math.ceil(0.975 * m)) - 1]], resamples=m)


def interval90(x):
    lo, hi, _ = an.walsh_interval(x, 0.90)
    return [lo, hi]


def main():
    configure()
    prov, (nl1_rows, old_seed, D_nl1), (_, np_seed, D_np1) = pre_checks()
    repro = reproduction(prov)
    print("noleak arms, GP seeds 1100 + 5b + f; everything else as the first rerun")
    print("pre-checks passed: analysis code as hashed at train; planned GP settings in every row; "
          "the first rerun's test and training runs in every row; no winning rule reads an "
          "excluded input; plan files as listed in README.md")
    an.main()                                     # the planned primary analysis; writes analysis.json
    _, rows, missing, _ = an.load(HERE)
    blocks = [b for b in range(an.B) if b not in missing]
    new_seed, D_nl2 = an.block_values(rows, "C", blocks)
    nl1 = [D_nl1[b] for b in blocks]
    nl2 = [D_nl2[b] for b in blocks]
    np1 = [D_np1[b] for b in blocks]
    S = [round(y - x, an.ROUND) for x, y in zip(nl1, nl2)]
    Tp = [round(z - y, an.ROUND) for y, z in zip(nl2, np1)]
    T = [round(z - x, an.ROUND) for x, z in zip(nl1, np1)]
    shift = SEED_START - FIRST_SEED_START
    tag = "" if repro == "REPRODUCED" else f"  [{repro}: CONFOUNDED with the code change]"

    def loc(x):
        m, lo, hi = an.bootstrap_mean(x)
        return dict(mean=m, bootstrap=[lo, hi], sd=sd(x))

    s_loc, tp_loc, t_loc = loc(S), loc(Tp), loc(T)
    corr = st.correlation(nl1, nl2)
    per_arm = {}
    for arm in ARMS:
        diffs = [rows[(b, arm, s)]["C"] - nl1_rows[(b, arm, s - shift)]["C"]
                 for (b, a, s) in rows if a == arm and b in blocks]
        per_arm[arm] = sd(diffs) / math.sqrt(2)
    coupled = coupling(old_seed, new_seed, np_seed, blocks)
    eq = {"NL1 noleak, seeds 100..": interval90(nl1), "NL2 noleak, seeds 1100.. (this run)": interval90(nl2),
          "NP1 noprofile, seeds 100..": interval90(np1)}
    e1, e2, e3 = eq.values()
    moves = {"NL1 to NL2, seeds only": [abs(e2[0] - e1[0]), abs(e2[1] - e1[1])],
             "NL2 to NP1, terminal set + seeds": [abs(e3[0] - e2[0]), abs(e3[1] - e2[1])],
             "NL1 to NP1, coupled (variant)": [abs(e3[0] - e1[0]), abs(e3[1] - e1[1])]}
    ratio_p = ratio_interval(Tp, S)
    ratio_c = ratio_interval(T, S)
    p_inside, p_reject = recombinations(old_seed, new_seed, blocks)
    ten = [round(st.fmean([old_seed[(b, f)] for f in range(an.RUNS)]
                          + [new_seed[(b, f)] for f in range(an.RUNS)]), an.ROUND) for b in blocks]
    p10 = an.wilcoxon_exact(ten)[0]
    hl10 = an.hodges_lehmann(ten)
    lo95, hi95, _ = an.walsh_interval(ten, 0.95)
    lo90, hi90 = interval90(ten)

    def show(name, v):
        return (f"{name}: mean {v['mean']:+.4f}, 95% bootstrap [{v['bootstrap'][0]:+.4f}, "
                f"{v['bootstrap'][1]:+.4f}], sd {v['sd']:.4f}")

    print("\nDESCRIPTIVE, not tested (README.md items 1-7), same datasets, test and training runs")
    print(f"  reproduction of the first rerun's rows at this commit and module: {repro}")
    print(f"  1. {show('S_b = D_b(NL2) - D_b(NL1), seeds only', s_loc)}{tag}")
    print(f"     correlation of D_b(NL1) and D_b(NL2): {corr:+.3f} (under README's model, the share of "
          f"the block variance from the GP seed is 1 - this){tag}")
    print("  2. per-run seed noise, sd of C(s + 1000) - C(s) / sqrt 2, 100 runs per arm (not "
          "independent across arms): " + ", ".join(f"{a} {v:.4f}" for a, v in per_arm.items()) + tag)
    print(f"  3. coupling check, correlations of D_{{b,f}} minus its dataset's mean (100 values): "
          f"NL1-NP1 {coupled['nl1_np1']:+.3f}, NL1-NL2 {coupled['nl1_nl2']:+.3f}, "
          f"NL2-NP1 {coupled['nl2_np1']:+.3f}{tag}")
    print(f"     corr(NL1, NP1) - corr(NL1, NL2) = {coupled['difference']:+.3f}, 95% bootstrap over "
          f"datasets [{coupled['bootstrap'][0]:+.3f}, {coupled['bootstrap'][1]:+.3f}] "
          f"(above 0: the same seed number couples the two terminal sets' results){tag}")
    print("  4. exact 90% intervals (margin +-0.01), and how far their ends moved (absolute):" + tag)
    for name, (lo, hi) in eq.items():
        print(f"     {name:38s} [{lo:+.4f}, {hi:+.4f}]")
    for name, (dl, dh) in moves.items():
        print(f"     {name:34s} lower end {dl:.4f}, upper end {dh:.4f}")
    print(f"  5. {show("T'_b = D_b(NP1) - D_b(NL2), terminal set + seeds", tp_loc)}{tag}")
    print(f"     sd(T') / sd(S) = {ratio_p[0]:.2f}, 95% bootstrap [{ratio_p[1]:.2f}, {ratio_p[2]:.2f}] "
          f"(block-specific terminal-set effect beyond seed noise if above 1){tag}")
    print(f"     coupled variant T_b = D_b(NP1) - D_b(NL1): mean {t_loc['mean']:+.4f}, sd {t_loc['sd']:.4f}, "
          f"sd(T) / sd(S) = {ratio_c[0]:.2f} [{ratio_c[1]:.2f}, {ratio_c[2]:.2f}] "
          f"(biased low by the shared stream){tag}")
    print(f"  6. recombinations of the two observed seed sets ({DRAWS} draws, not a probability over "
          f"seeds): 90% interval inside +-0.01 in {p_inside:.3f}, test rejects in {p_reject:.3f}{tag}")
    print(f"  7. SECONDARY, decided after the first result was known, NOT a reading: 10 seeds per block: "
          f"p = {p10:.4f}; Hodges-Lehmann {hl10:+.4f}, exact 95% [{lo95:+.4f}, {hi95:+.4f}], "
          f"exact 90% [{lo90:+.4f}, {hi90:+.4f}] (not compared with the margin){tag}")

    path = os.path.join(HERE, "analysis.json")
    out = an._read_json(path)
    out.update(reproduction=repro,
               seed_noise=dict(S_b={str(b): v for b, v in zip(blocks, S)}, correlation=corr, **s_loc),
               per_run_seed_sd=per_arm, coupling=coupled,
               equivalence_intervals=eq, interval_moves=moves,
               terminal_independent=dict(T_b={str(b): v for b, v in zip(blocks, Tp)}, ratio=ratio_p[0],
                                         ratio_bootstrap=list(ratio_p[1:]), **tp_loc),
               terminal_coupled=dict(T_b={str(b): v for b, v in zip(blocks, T)}, ratio=ratio_c[0],
                                     ratio_bootstrap=list(ratio_c[1:]), **t_loc),
               recombinations=dict(draws=DRAWS, seed=DRAW_SEED, inside=p_inside, reject=p_reject),
               ten_seeds=dict(D_b={str(b): v for b, v in zip(blocks, ten)}, p=p10, hl=hl10,
                              interval95=[lo95, hi95], interval90=[lo90, hi90]))
    an._write_json(path, out)


if __name__ == "__main__":
    main()
