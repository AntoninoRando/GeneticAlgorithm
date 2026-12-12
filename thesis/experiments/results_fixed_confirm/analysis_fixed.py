"""Planned analysis of the fixed-bound confirmatory run (README.md in this folder).

    python3 thesis/experiments/results_fixed_confirm/score_rules.py | tee \
        thesis/experiments/results_fixed_confirm/score_output.txt
    python3 thesis/experiments/results_fixed_confirm/analysis_fixed.py | tee \
        thesis/experiments/results_fixed_confirm/analysis_output.txt

Standard library only.  The statistics are those of
``../results_runfolds_confirm/analysis.py``, imported unchanged: the exact
signed-rank test, the Hodges-Lehmann estimate with its exact Walsh interval,
the bootstrap of the mean (same seed and resamples).  New here: ``load``
(three arms, all on folds over runs, the fixed-bound ones with their own
weights), ``reading`` (the plan's table, which has an HL = 0 row and reads
"not inside"), and the descriptive parts.  One primary test (the user's
decision of 2026-12-12): Fb - P.  Fc - P gets the same statistics but no
reading and no test claim; Fb - Fc is descriptive.  The test is on C only, so
it cannot by itself justify a new default (README.md).

Before any result is printed, the script stops unless: the analysis code and
score_rules.py are the code hashed at training (provenance.json); scores.json
comes from the run's module and from that score_rules.py; every row has the
planned GP settings, terminal set, fitness and weights; and no winning rule
reads an excluded input.
"""
import hashlib
import os
import re
import statistics as st
import sys

SRC = os.path.dirname(os.path.abspath(__file__))     # this code (hashed)
HERE = SRC                                           # the results (tests point it elsewhere)
REPO = os.path.abspath(os.path.join(SRC, "..", "..", ".."))
FIRST = os.path.join(os.path.dirname(SRC), "results_runfolds_confirm")
NOPROFILE = os.path.join(os.path.dirname(SRC), "results_runfolds_confirm_noprofile")
sys.path.insert(0, FIRST)
import analysis as an                                                # noqa: E402

P, FB, FC = "noprofile", "noprofile_fixed", "noprofile_fixed_noenergy"
ARMS = (P, FB, FC)
CONTRASTS = {"Fb": FB, "Fc": FC}                  # each against P; only Fb is the primary test
PRIMARY = "Fb"
FIXED = {P: False, FB: True, FC: True}
WEIGHTS = {P: [0.60, 0.25, 0.15], FB: [0.60, 0.25, 0.15], FC: [0.60, 0.25, 0.0]}
PICKS = {"Fb": [0.60, 0.25, 0.15], "Fc": [0.60, 0.25, 0.0]}
EXCLUDED = 10        # the nine dropped inputs and pair.transferEstimate
GP = [100, 4, 300, 0.05, 10, 20, 100]   # POP, DEPTH, GENS, HOIST, SWITCH, TOP_K, ROW_LIMIT
LEFT_OUT = ("job.numberOfHops", "job.transferTime", "pair.transferEstimate", "job.ram",
            "sat.elevationAngle", "sat.latency", "sat.bandwidth", "sat.networkCapacity",
            "sat.cpuCapacity", "sat.loadRatio")
WATCHED = ("job.executionTime", "sat.remainingEnergy")
NAMES = re.compile(r"(?:job|sat|pair)\.[A-Za-z]+")
SCORED = ("analysis_fixed.py", "score_rules.py")


# --- Code and provenance -------------------------------------------------------

def _lf_hash(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()


def code_hashes():
    """LF-normalised sha256 of the analysis code, keyed as run_fixed.py records it."""
    paths = [os.path.abspath(an.__file__)] + [os.path.join(SRC, n) for n in SCORED]
    return {os.path.relpath(p, REPO).replace(os.sep, "/"): _lf_hash(p) for p in paths}


# --- Loading and checks ------------------------------------------------------------

def need(ok, where):
    """A row check that python -O cannot strip: stop before any result."""
    if not ok:
        raise SystemExit(f"a row is not as planned (README.md): {where}")


def reads(tree, names):
    return bool(set(NAMES.findall(tree)) & set(names))


def load(here=None):
    """(datasets, rows, missing blocks, notes); asserts every row's origin and settings."""
    here = here or HERE
    datasets = an._read_json(os.path.join(here, "datasets.json"))
    prov = an._read_json(os.path.join(here, "provenance.json"))
    rows, missing, notes = {}, [], dict(reruns=[], failures=[])
    for b in range(an.B):
        path = os.path.join(here, f"b{b:02d}", "ablation.json")
        got = an._read_json(path) if os.path.isfile(path) else []
        e = datasets[b]
        for name in ("reruns", "failures"):
            extra = os.path.join(here, f"b{b:02d}", f"{name}.json")
            if os.path.isfile(extra):
                notes[name] += [dict(x, dataset=b) for x in an._read_json(extra)]
        for r in got:
            s, c = r["seed"], r["config"]
            # Origin: its own dataset, as the worker recorded it; one commit and module.
            need(r["dataset"] == b, (b, s))
            need(r["worker_worlds_dir"] == e["dir"] + "/worlds", (b, s))
            need(r["worker_worlds_sha256"] == e["worlds_sha256"], (b, s))
            need(r["worker_scheduler_sha256"] == prov["scheduler_sha256"], (b, s))
            need(r["commit"] == prov["commit"], (b, s))
            need(r["report_sha256"] == e["report_sha256"], (b, s))
            need(r["trace_sha256"] == e["trace_sha256"], (b, s))
            # The planned problem and arm.
            need(c in ARMS, (b, c))
            need(r["real_units"] is False and r["estimated"] is False, (b, s))
            need(r["online"] is False, (b, s))
            need(r["fixed_bounds"] is FIXED[c] and r["weights"] == WEIGHTS[c], (b, c, s))
            need(r["excluded"] == EXCLUDED and r["gp"] == GP, (b, c, s))
            need(r["split"] == "runfolds", (b, c, s))
            need(an.SEED_START + 5 * b <= s < an.SEED_START + 5 * b + 5, (b, s))
            f = s % an.RUNS
            need(r["fold"] == f and r["n_test"] == 30, (b, s))
            need(r["train_runs"] == [x for x in range(an.RUNS) if x != f], (b, s))
            need(an.math.isfinite(r["C"]), (b, s))
            cf = r["counterfactual"]
            need(set(cf) == {"selected", "whole", "fixed_Fb", "fixed_Fc"}, (b, c, s))
            need(cf["selected"]["C"] == r["C"] and cf["selected"]["tree"] == r["tree"], (b, c, s))
            for label, w in PICKS.items():
                need(cf["fixed_" + label]["weights"] == w, (b, c, s))
            need(all(len(cf[k]["top_k"]) == min(GP[0], GP[5])
                     for k in ("selected", "fixed_Fb", "fixed_Fc")), (b, c, s))
            # A fixed-bound arm's filter by its own weights is its own filter: the same
            # top-K set (a wrong world or wrong weights would change it), so the same pick.
            own = {FB: "fixed_Fb", FC: "fixed_Fc"}.get(c)
            if own:
                need(cf[own]["top_k"] == cf["selected"]["top_k"]
                     and cf[own]["index"] == cf["selected"]["index"], (b, c, s))
            rows[(b, c, s)] = r
        complete = all((b, a, an.SEED_START + 5 * b + f) in rows for a in ARMS for f in range(an.RUNS))
        if not complete:
            missing.append(b)
    return datasets, rows, missing, notes


def load_scores(prov, blocks):
    path = os.path.join(HERE, "scores.json")
    if not os.path.isfile(path):
        raise SystemExit("scores.json is missing: run score_rules.py first (README.md)")
    sc = an._read_json(path)
    if sc["module_sha256"] != prov["scheduler_sha256"] or sc["head"] != prov["commit"]:
        raise SystemExit("scores.json was not computed with the run's module at the run's "
                         "commit (provenance.json)")
    rel = os.path.relpath(os.path.join(SRC, "score_rules.py"), REPO).replace(os.sep, "/")
    if sc["score_rules_sha256_lf"] != prov["analysis_sha256_lf"][rel]:
        raise SystemExit("scores.json was not written by the score_rules.py hashed at train")
    if set(sc["datasets"]) != {str(b) for b in blocks}:
        raise SystemExit("scores.json does not cover exactly the complete blocks")
    return sc


def pre_checks():
    """Stop before any result if the code, the scores or the rules are not as planned."""
    prov = an._read_json(os.path.join(HERE, "provenance.json"))
    for rel, got in code_hashes().items():
        if prov.get("analysis_sha256_lf", {}).get(rel) != got:
            raise SystemExit(f"{rel} is not the code hashed at train (provenance.json)")
    datasets, rows, missing, notes = load(HERE)
    # Every stored rule, the counterfactual picks included.
    bad = {a: sum(any(reads(t, LEFT_OUT) for t in [r["tree"]] +
                      [v["tree"] for v in r["counterfactual"].values()])
                  for (_, c, _), r in rows.items() if c == a)
           for a in ARMS}
    if any(bad.values()):
        raise SystemExit(f"winning rules read an excluded input {bad}: a bug, see README.md")
    blocks = [b for b in range(an.B) if b not in missing]
    return prov, datasets, rows, missing, notes, blocks, load_scores(prov, blocks)


# --- Statistics ------------------------------------------------------------------------

def reading(p, hl, eq_lo, eq_hi, alpha=an.ALPHA, margin=an.MARGIN):
    """The plan's decision table (README.md, 'Analysis'), for the primary contrast only."""
    inside = -margin < eq_lo and eq_hi < margin
    if p < alpha and hl == 0:
        return "significant, but the estimate is 0: no direction (inconclusive)"
    if p < alpha and not inside:
        return ("training with the fixed-bound fitness completes more: put the default to the user"
                if hl > 0 else "the population-relative fitness completes more: the default stays")
    if p < alpha:
        return "a difference exists, smaller than %.2f of C" % margin
    if inside:
        return "no difference larger than %.2f of C" % margin
    return "inconclusive: no evidence either way"


def seed_of(b, f):
    return an.SEED_START + 5 * b + f


def block_diff(blocks, value):
    """Per block, the mean over its five seeds of value(b, s)."""
    return {b: round(st.fmean(value(b, seed_of(b, f)) for f in range(an.RUNS)), an.ROUND)
            for b in blocks}


def primary(rows, blocks):
    out = {}
    for label, arm in CONTRASTS.items():
        D = block_diff(blocks, lambda b, s: rows[(b, arm, s)]["C"] - rows[(b, P, s)]["C"])
        x = [D[b] for b in blocks]
        p, wp, wm, n, zeros = an.wilcoxon_exact(x)
        lo95, hi95, cov95 = an.walsh_interval(x, 0.95)
        lo90, hi90, cov90 = an.walsh_interval(x, 0.90)
        mean, blo, bhi = an.bootstrap_mean(x)
        nz = [abs(v) for v in x if v != 0]
        out[label] = dict(arm=arm, D_b={str(b): D[b] for b in blocks}, p=p, w_plus=wp,
                          w_minus=wm, n=n, zeros=zeros, ties=len(nz) - len(set(nz)),
                          hl=an.hodges_lehmann(x), hl_interval=[lo95, hi95], hl_coverage=cov95,
                          equivalence=[lo90, hi90], equivalence_coverage=cov90,
                          mean=mean, mean_bootstrap=[blo, bhi], positive=sum(v > 0 for v in x))
    o = out[PRIMARY]
    o["reading"] = reading(o["p"], o["hl"], *o["equivalence"])
    for k in CONTRASTS:
        if k != PRIMARY:                             # descriptive: no test, no reading
            for key in ("p", "w_plus", "w_minus", "equivalence", "equivalence_coverage"):
                out[k].pop(key)
            out[k]["reading"] = None
    return out


def described(D, blocks):
    m, lo, hi = an.bootstrap_mean([D[b] for b in blocks])
    return dict(mean=m, bootstrap=[lo, hi], positive=sum(D[b] > 0 for b in blocks), n=len(blocks))


def secondary(rows, blocks, scores):
    out = {}
    for label, arm in CONTRASTS.items():
        o = {}
        for metric in ("R", "E"):
            o[metric] = described(block_diff(
                blocks, lambda b, s: rows[(b, arm, s)][metric] - rows[(b, P, s)][metric]), blocks)

        def common(b, s):
            cs = [c for c in scores["datasets"][str(b)]["seeds"][str(s)]["common"][label]
                  if c["n_both"]]
            return st.fmean(c["r_f"] - c["r_p"] for c in cs) if cs else None
        # A seed with no common task on any world has no value: dropped, not imputed as 0;
        # a block keeps the mean of its other seeds, and a block with none is dropped.
        vals = {b: [v for v in (common(b, seed_of(b, f)) for f in range(an.RUNS))
                    if v is not None] for b in blocks}
        kept = [b for b in blocks if vals[b]]
        o["R_common"] = described({b: round(st.fmean(vals[b]), an.ROUND) for b in kept}, kept)
        o["R_common_dropped_seeds"] = sum(an.RUNS - len(vals[b]) for b in blocks)
        o["n_common"] = st.fmean(c["n_both"] for b in blocks for f in range(an.RUNS)
                                 for c in scores["datasets"][str(b)]["seeds"][str(seed_of(b, f))]
                                 ["common"][label])

        def r_tilde(b, s, a):
            f = s % an.RUNS
            pw = scores["datasets"][str(b)]["seeds"][str(s)]["arms"][a]["per_world"]
            rmax = scores["datasets"][str(b)]["rmax"][str(f)]
            # As the C++ does: with a bound of (nearly) 0 the scheduled responses count 0,
            # so R~ = 1 - C.
            return st.fmean(1 - x[0] * (1 - (x[1] / m if m > 1e-12 else 0.0))
                            for x, m in zip(pw, rmax))
        o["R_tilde"] = described(block_diff(blocks, lambda b, s: r_tilde(b, s, arm) - r_tilde(b, s, P)),
                                 blocks)
        out[label] = o
    return out


def counterfactuals(rows, blocks):
    """Mean test C of each arm's own pick and of the other picks (descriptive)."""
    out = {}
    for arm in ARMS:
        out[arm] = {k: st.fmean(rows[(b, arm, seed_of(b, f))]["counterfactual"][k]["C"]
                                for b in blocks for f in range(an.RUNS))
                    for k in ("selected", "whole", "fixed_Fb", "fixed_Fc")}
        out[arm]["same_as_selected"] = {
            k: sum(rows[(b, arm, seed_of(b, f))]["counterfactual"][k]["index"]
                   == rows[(b, arm, seed_of(b, f))]["counterfactual"]["selected"]["index"]
                   for b in blocks for f in range(an.RUNS))
            for k in ("whole", "fixed_Fb", "fixed_Fc")}
    # P re-filtered by each fixed-bound fitness, against P's own pick and against F.
    for label, arm in CONTRASTS.items():
        key = "fixed_" + label
        out[f"P_{key}_minus_P"] = described(block_diff(
            blocks, lambda b, s: rows[(b, P, s)]["counterfactual"][key]["C"] - rows[(b, P, s)]["C"]),
            blocks)
        out[f"{label}_minus_P_{key}"] = described(block_diff(
            blocks, lambda b, s: rows[(b, arm, s)]["C"] - rows[(b, P, s)]["counterfactual"][key]["C"]),
            blocks)
    return out


def rules(rows, blocks, scores):
    sef_c = {b: st.fmean(st.fmean(x[0] for x in scores["datasets"][str(b)]["sef"][str(f)])
                         for f in range(an.RUNS)) for b in blocks}
    vs_sef = {a: described({b: st.fmean(rows[(b, a, seed_of(b, f))]["C"] for f in range(an.RUNS))
                            - sef_c[b] for b in blocks}, blocks) for a in ARMS}
    readers = {a: {n: sum(reads(rows[(b, a, seed_of(b, f))]["tree"], (n,))
                          for b in blocks for f in range(an.RUNS)) for n in WATCHED} for a in ARMS}
    like = {a: sum(scores["datasets"][str(b)]["seeds"][str(seed_of(b, f))]["arms"][a]["like_sef"]
                   for b in blocks for f in range(an.RUNS)) for a in ARMS}
    # Stratified by whether the winner reads job.executionTime, whose logged value depends
    # on the original run's outcome (notes section 20): mean test C in each stratum, per arm.
    # Descriptive only; the strata are chosen by evolution, not assigned.
    strata = {}
    for a in ARMS:
        cs = {True: [], False: []}
        for b in blocks:
            for f in range(an.RUNS):
                r = rows[(b, a, seed_of(b, f))]
                cs[reads(r["tree"], (WATCHED[0],))].append(r["C"])
        strata[a] = {("reads" if k else "does_not_read"): dict(n=len(v), C=st.fmean(v) if v else None)
                     for k, v in cs.items()}
    return dict(sef_C=st.fmean(sef_c.values()), sef_C_by_block={str(b): v for b, v in sef_c.items()},
                arm_minus_sef=vs_sef, readers=readers, like_sef=like, by_execution_time=strata)


def reproduction(rows, blocks):
    """Arm P against the stored noprofile rows of the second rerun (descriptive)."""
    same = total = 0
    for b in blocks:
        path = os.path.join(NOPROFILE, f"b{b:02d}", "ablation.json")
        old = {r["seed"]: r for r in an._read_json(path) if r["config"] == P} \
            if os.path.isfile(path) else {}
        for f in range(an.RUNS):
            s = seed_of(b, f)
            total += 1
            same += s in old and old[s]["C"] == rows[(b, P, s)]["C"] \
                and old[s]["tree"] == rows[(b, P, s)]["tree"]
    return dict(identical=same, of=total)


# --- Output --------------------------------------------------------------------------------

def main():
    prov, datasets, rows, missing, notes, blocks, scores = pre_checks()
    print("Fixed-bound confirmatory run, generated data (data/realistic_confirm): planned analysis")
    print("pre-checks passed: code and scores as hashed at train; planned settings in every row; "
          "no winning rule reads an excluded input")
    print(f"blocks complete: {len(blocks)} of {an.B}" + (f"; MISSING {missing}: the primary "
          "analysis uses the complete blocks only, n below" if missing else ""))
    print(f"runs rerun once under the failure rule: {notes['reruns'] or 'none'}")
    print(f"runs still failed after the rerun: {notes['failures'] or 'none'}")

    prim = primary(rows, blocks)
    for label in [PRIMARY] + [k for k in CONTRASTS if k != PRIMARY]:
        o = prim[label]
        lo90, hi90 = o.get("equivalence", (None, None))
        if label == PRIMARY:
            print("\nPRIMARY (C, block = dataset): Fb - P, the one planned test")
        else:
            print(f"\nDESCRIPTIVE (same statistics, NOT a planned test): {label} - P")
        print(f"  {label} ({o['arm']}) - P:")
        if label == PRIMARY:
            print(f"    exact two-sided Wilcoxon signed-rank: p = {o['p']:.4f} "
                  f"(W+ = {o['w_plus']:g}, W- = {o['w_minus']:g}, n = {o['n']}, "
                  f"zeros dropped = {o['zeros']})")
        print(f"    Hodges-Lehmann {o['hl']:+.4f}, exact 95% interval [{o['hl_interval'][0]:+.4f}, "
              f"{o['hl_interval'][1]:+.4f}] (coverage {o['hl_coverage']:.3f})")
        print(f"    mean D_b {o['mean']:+.4f}, 95% bootstrap [{o['mean_bootstrap'][0]:+.4f}, "
              f"{o['mean_bootstrap'][1]:+.4f}]; D_b > 0 in {o['positive']} of {len(blocks)}")
        if label == PRIMARY:
            print(f"    equivalence at +-{an.MARGIN}: exact 90% interval [{lo90:+.4f}, {hi90:+.4f}] "
                  f"(coverage {o['equivalence_coverage']:.3f}): "
                  f"{'inside' if -an.MARGIN < lo90 and hi90 < an.MARGIN else 'not inside'}")
        if o["zeros"] or o["ties"]:
            print(f"    WARNING: {o['zeros']} zero and {o['ties']} tied |D_b|: the interval uses "
                  "the no-tie null, the test mid-ranks; they can disagree")
        if label == PRIMARY:
            print(f"    READING (pre-registered table): {o['reading']}")
            print("    (C only: this reading cannot by itself justify a new default; see R and E "
                  "below, README.md)")
    fbfc = described(block_diff(blocks, lambda b, s: rows[(b, FB, s)]["C"] - rows[(b, FC, s)]["C"]),
                     blocks)
    print(f"\nDESCRIPTIVE: Fb - Fc in C, block mean {fbfc['mean']:+.4f}, 95% bootstrap "
          f"[{fbfc['bootstrap'][0]:+.4f}, {fbfc['bootstrap'][1]:+.4f}], > 0 in {fbfc['positive']} "
          f"of {fbfc['n']}")

    sec = secondary(rows, blocks, scores)
    print("\nSECONDARY, descriptive (no test): block means of F - P, 95% bootstrap")
    for label, o in sec.items():
        print(f"  {label}:")
        for k, name in (("R", "R over scheduled tasks (not comparable: weakness (i))"),
                        ("R_common", f"R over the tasks both schedule (mean {o['n_common']:.1f} "
                                     f"per world; {o['R_common_dropped_seeds']} seeds with none "
                                     f"dropped)"),
                        ("R_tilde", "fixed-bound time term on the test worlds (F's own objective)"),
                        ("E", "E")):
            v = o[k]
            print(f"    {name}: {v['mean']:+.4f} [{v['bootstrap'][0]:+.4f}, {v['bootstrap'][1]:+.4f}], "
                  f"> 0 in {v['positive']} of {v['n']}")

    cf = counterfactuals(rows, blocks)
    print("\nDESCRIPTIVE: other picks from the same final populations (mean test C over all runs)")
    print("  arm                         own pick   whole pop.  Fb filter  Fc filter   "
          "(same rule as own pick: whole / Fb / Fc)")
    for arm in ARMS:
        v = cf[arm]
        s = v["same_as_selected"]
        print(f"  {arm:27s} {v['selected']:.4f}     {v['whole']:.4f}      {v['fixed_Fb']:.4f}     "
              f"{v['fixed_Fc']:.4f}      ({s['whole']} / {s['fixed_Fb']} / {s['fixed_Fc']} "
              f"of {an.RUNS * len(blocks)})")
    for label in CONTRASTS:
        a, z = cf[f"P_fixed_{label}_minus_P"], cf[f"{label}_minus_P_fixed_{label}"]
        print(f"  P re-filtered by {label}'s fitness - P: {a['mean']:+.4f} "
              f"[{a['bootstrap'][0]:+.4f}, {a['bootstrap'][1]:+.4f}]; "
              f"{label} - P re-filtered: {z['mean']:+.4f} [{z['bootstrap'][0]:+.4f}, "
              f"{z['bootstrap'][1]:+.4f}]")

    ru = rules(rows, blocks, scores)
    print("\nDESCRIPTIVE: rules")
    print(f"  shortest execution first, mean test C over the datasets: {ru['sef_C']:.4f}")
    for arm in ARMS:
        v = ru["arm_minus_sef"][arm]
        print(f"  {arm:27s} - SEF: {v['mean']:+.4f} [{v['bootstrap'][0]:+.4f}, "
              f"{v['bootstrap'][1]:+.4f}], > 0 in {v['positive']} of {v['n']}; "
              f"winners reading {WATCHED[0]}: {ru['readers'][arm][WATCHED[0]]}, "
              f"{WATCHED[1]}: {ru['readers'][arm][WATCHED[1]]}; scoring like SEF on all 30 "
              f"test worlds: {ru['like_sef'][arm]} of {an.RUNS * len(blocks)}")
    print(f"  mean test C by whether the winner reads {WATCHED[0]} (an outcome-dependent "
          "value: notes section 20; descriptive):")
    for arm in ARMS:
        st_ = ru["by_execution_time"][arm]
        print("    " + f"{arm:27s} " + "; ".join(
            f"{k}: n {v['n']}, C " + (f"{v['C']:.4f}" if v["C"] is not None else "-")
            for k, v in st_.items()))

    rep = reproduction(rows, blocks)
    print(f"\nArm P against the stored noprofile rows of the second rerun (same seeds): "
          f"{rep['identical']} of {rep['of']} identical in C and tree"
          + ("" if rep["identical"] == rep["of"] else " (the code changed between the commits)"))
    print("The per-call Mann-Whitney p-values printed by run_ablation are not used.")

    an._write_json(os.path.join(HERE, "analysis.json"),
                   dict(blocks=blocks, missing=missing, reruns=notes["reruns"],
                        failures=notes["failures"], primary=prim, fb_minus_fc=fbfc, secondary=sec,
                        counterfactuals=cf, rules=ru, reproduction=rep))


if __name__ == "__main__":
    main()
