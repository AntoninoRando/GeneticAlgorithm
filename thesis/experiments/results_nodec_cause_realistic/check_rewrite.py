"""POST HOC checks (added after the scoring, not in the plan).  First: did the
rewrite remove the marks?  For the first ROW_LIMIT rows of every world, as the loader
builds them:
  * job.executionTime: share of jobs whose value changed (O -> E), and the AUC
    of completed vs rejected tasks, pooled and median within world, on O and E;
  * sat.remainingEnergy: share of satellites whose value changed (O -> B), and
    the AUC of satellites with vs without a completed row, on O and B.
AUC = P(value of a completed item > value of a rejected item) + 0.5 P(=).
Second: the fixed rules per test run on the original worlds, beside the two
arms' per-run means, with R and E as well as C (referee review: the GP was
trained on a weighted fitness of C, R and E, not on C).
Third (referee review): the size of the execution-time mark in rescale steps,
the run-level interval of Delta_B, and a control that removes the logged
transfer time from the decoder for both arms (every job.transferTime set to
1, the value a rejected row gets) and recomputes the cost D.
Run from the repository root:
    GA_WORLDS_DIR=data/realistic/worlds python3 \
        thesis/experiments/results_nodec_cause_realistic/check_rewrite.py
"""
import os
import statistics as st
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cause                                                       # noqa: E402  (sets paths)
from cause import rewrite, load, rx                                # noqa: E402
from data_processing.csv_preprocessing import load_world_paths    # noqa: E402
from data_processing.real_units import BatteryTimeline, Visibility  # noqa: E402
from utils import _load_csv_rows                                   # noqa: E402


def auc(pos, neg):
    if not pos or not neg:
        return None
    gt = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return gt / (len(pos) * len(neg))


def main():
    wd = os.environ.get("GA_WORLDS_DIR", "data/realistic/worlds")
    paths = [str(p) for p in load_world_paths(wd)]
    vis = Visibility.for_worlds_dir(wd)
    bt = BatteryTimeline.from_worlds(paths, vis.run_starts if vis else None)
    snaps = {"O": rx.load_all_worlds()[0]}
    with tempfile.TemporaryDirectory() as tmp:
        for v, (ex, bat) in {"E": (True, False), "B": (False, True)}.items():
            os.makedirs(os.path.join(tmp, v))
            c = {"rows": 0, "after": 0, "before": 0, "idle": 0, "unknown": 0}
            out = []
            for p in paths:
                q = os.path.join(tmp, v, os.path.basename(p))
                rewrite(p, q, ex, bat, bt, c)
                out.append(q)
            snaps[v] = load(out)

    status = [[(r.get("Status") or "").strip() == "Completed"
               for r in _load_csv_rows(p, rx.ROW_LIMIT, random_sample=False)] for p in paths]

    def job_stats(v):
        pos, neg, per = [], [], []
        for w, snap in enumerate(snaps[v]):
            vals = [float(j.executionTime) for j in snap.jobs]
            p = [x for x, s in zip(vals, status[w]) if s]
            n = [x for x, s in zip(vals, status[w]) if not s]
            pos += p
            neg += n
            a = auc(p, n)
            if a is not None:
                per.append(a)
        return auc(pos, neg), st.median(per)

    changed = sum(a.executionTime != b.executionTime for so, se in zip(snaps["O"], snaps["E"])
                  for a, b in zip(so.jobs, se.jobs))
    total = sum(len(s.jobs) for s in snaps["O"])
    print(f"job.executionTime changed O->E for {changed} of {total} jobs")
    for v in ("O", "E"):
        pooled, within = job_stats(v)
        print(f"  {v}: AUC completed vs rejected, pooled {pooled:.3f}, median within world {within:.3f}")

    def sat_stats(v):
        pos, neg, per = [], [], []
        for w, snap in enumerate(snaps[v]):
            rows = _load_csv_rows(paths[w], rx.ROW_LIMIT, random_sample=False)
            done = {(r.get("Server Name") or "").strip() for r in rows
                    if (r.get("Status") or "").strip() == "Completed"}
            p = [s.remainingEnergy for s in snap.satellites if s.name in done]
            n = [s.remainingEnergy for s in snap.satellites if s.name not in done]
            pos += p
            neg += n
            a = auc(p, n)
            if a is not None:
                per.append(a)
        return auc(pos, neg), (st.median(per) if per else None), len(per)

    changed = sum(abs(a.remainingEnergy - b.remainingEnergy) > 1e-9
                  for so, sb in zip(snaps["O"], snaps["B"])
                  for a, b in zip(so.satellites, sb.satellites))
    total = sum(len(s.satellites) for s in snaps["O"])
    print(f"sat.remainingEnergy changed O->B for {changed} of {total} satellites")
    for v in ("O", "B"):
        pooled, within, k = sat_stats(v)
        print(f"  {v}: AUC with vs without a completed row, pooled {pooled:.3f}, "
              f"median within world {within:.3f} ({k} worlds with both kinds)")


def fixed_rules():
    """Per test run, on the original worlds O: the fixed rules against the mean
    C of each arm's four seeds of that run (scores.json)."""
    import json
    import formula_io
    import scheduler
    names = [t.name for t in rx.REG]
    fe = scheduler.FitnessEvaluator(rx.REG)
    gp = scheduler.SchedulerGP([], [], seed=1)
    gp.initialize(populationSize=2, maxDepth=2)
    holder = gp.getPopulation()[0]
    snaps = rx.load_all_worlds()[0]
    scores = json.load(open(os.path.join(HERE, "scores.json"), encoding="utf-8"))
    rows = [("shortest execution first", "(-job.executionTime)"),
            ("shortest job first (+transfer)", "(-(job.executionTime + job.transferTime))"),
            ("FCFS", "(-job.arrivalTime)")]
    print("\nPer test run, original worlds O: mean C")
    print("  " + " " * 32 + "  ".join(f"run {f}" for f in range(5)) + "   mean")
    mre = {}
    for label, text in rows:
        holder.tree = formula_io.to_node(formula_io.parse(text, names), scheduler, names)
        per = [rx.mean_metrics(fe, holder, [snaps[i] for i in rx.split_for(f, "runfolds")["test"]])
               for f in range(5)]
        mre[label] = [st.mean(m[k] for m in per) for k in range(3)]
        print(f"  {label:32s}" + "  ".join(f"{m[0]:.3f}" for m in per) + f"  {mre[label][0]:.4f}")
    for arm in (cause.REF, cause.ARM):
        per = [st.mean(r["O"] for r in scores if r["config"] == arm and r["fold"] == f)
               for f in range(5)]
        print(f"  {arm + ' (mean of 4 seeds)':32s}" + "  ".join(f"{x:.3f}" for x in per)
              + f"  {st.mean(per):.4f}")
    # R and E of the arms: the stored test values of the 20 seeds (ablation.json),
    # averaged per run and then over the 5 runs, as C above.
    stored = json.load(open(os.path.join(HERE, "..", "results_nodec_realistic", "ablation.json"),
                            encoding="utf-8"))
    for arm in (cause.REF, cause.ARM):
        mre[arm] = [st.mean(st.mean(r[k] for r in stored if r["config"] == arm
                                    and r["seed"] % 5 == f) for f in range(5)) for k in "CRE"]
    print("\nMean over the 5 test runs of C (higher better), R and E (lower better)")
    for label, (c, r, e) in mre.items():
        print(f"  {label:32s} C {c:.4f}  R {r:.2f}  E {e:.1f}")
    print("  The arms were trained on 0.6 C + 0.25 R + 0.15 E with R and E normalised "
          "over the population, so no rule above has a fitness of its own.")


def mark_size():
    """Completed rows among the loaded ones: (logged execution - CPU demand)
    divided by one step of the loader's rescaling, (max - min) / 25 of the
    world's logged execution times."""
    from utils import _parse_csv_number
    paths = [str(p) for p in load_world_paths(os.environ.get("GA_WORLDS_DIR", "data/realistic/worlds"))]
    gaps = []
    for p in paths:
        rows = _load_csv_rows(p, rx.ROW_LIMIT, random_sample=False)
        ex = [_parse_csv_number(r.get("Execution time")) for r in rows]
        known = [x for x in ex if x is not None]
        step = (max(known) - min(known)) / 25.0
        if not step > 0:
            continue
        for r, x in zip(rows, ex):
            if (r.get("Status") or "").strip() == "Completed" and x is not None:
                cpu = _parse_csv_number(r.get("Energy_CPU [J]")) / cause.RHO
                gaps.append((x - cpu) / step)
    gaps.sort()
    q = lambda f: gaps[min(len(gaps) - 1, int(f * len(gaps)))]
    print(f"\nExecution-time mark on {len(gaps)} loaded completed rows, in rescale steps: "
          f"median {q(0.5):.3f}, p90 {q(0.9):.3f}, max {gaps[-1]:.3f}; "
          f"share above half a step {sum(g > 0.5 for g in gaps) / len(gaps):.3f}")


def battery_run_level():
    import json
    scores = json.load(open(os.path.join(HERE, "scores.json"), encoding="utf-8"))
    by = {(r["config"], r["seed"]): r for r in scores}
    seeds = sorted({r["seed"] for r in scores})
    for v in ("B", "EB"):
        delta = {s: (by[(cause.ARM, s)][v] - by[(cause.REF, s)][v])
                 - (by[(cause.ARM, s)]["O"] - by[(cause.REF, s)]["O"]) for s in seeds}
        per = [st.mean(delta[s] for s in seeds if by[(cause.REF, s)]["fold"] == f) for f in range(5)]
        m, lo, hi = cause.interval_t(per)
        print(f"Delta_{v} per run: " + ", ".join(f"{x:+.4f}" for x in per)
              + f"; t interval 95% [{lo:+.4f}, {hi:+.4f}]")


def uniform_transfer():
    """Control for the decoder's logged transfer time (0 on rejected rows,
    rescaled to 1): every job gets transferTime 1, for both arms, on copies of
    the original worlds.  The rules cannot read job.transferTime (excluded in
    both arms), so only the decoder's durations change."""
    import json
    import formula_io
    import scheduler
    import re
    from transfer_controls import _copy
    names = [t.name for t in rx.REG]
    fe = scheduler.FitnessEvaluator(rx.REG)
    gp = scheduler.SchedulerGP([], [], seed=1)
    gp.initialize(populationSize=2, maxDepth=2)
    holder = gp.getPopulation()[0]
    snaps = []
    for snap in rx.load_all_worlds()[0]:
        jobs = [_copy(j) for j in snap.jobs]
        for j in jobs:
            j.transferTime = 1
        snaps.append(scheduler.SimulationSnapshot(snap.currentMinute, list(snap.satellites), jobs))
    stored = json.load(open(os.path.join(HERE, "..", "results_nodec_realistic", "ablation.json"),
                            encoding="utf-8"))
    C = {}
    for r in stored:
        if r["config"] not in (cause.REF, cause.ARM):
            continue
        text = re.sub(r"(?<![\w.])c(?![\w.])", "0", r["tree"])
        holder.tree = formula_io.to_node(formula_io.parse(text, names), scheduler, names)
        test = rx.split_for(r["seed"], "runfolds")["test"]
        C[(r["config"], r["seed"])] = rx.mean_metrics(fe, holder, [snaps[i] for i in test])[0]
    seeds = sorted({s for _, s in C})
    D = [C[(cause.ARM, s)] - C[(cause.REF, s)] for s in seeds]
    lo, hi = cause._h.bootstrap_mean_ci(D)
    per = [st.mean(d for d, s in zip(D, seeds) if s % 5 == f) for f in range(5)]
    m, tlo, thi = cause.interval_t(per)
    print(f"\nUniform transfer time 1 (decoder's transfer leak removed for both arms):")
    print(f"  mean C {cause.REF} {st.mean(C[(cause.REF, s)] for s in seeds):.4f}, "
          f"{cause.ARM} {st.mean(C[(cause.ARM, s)] for s in seeds):.4f}")
    print(f"  D mean {st.mean(D):+.4f} [seed bootstrap 95% {lo:+.4f}, {hi:+.4f}], "
          f"{sum(d < 0 for d in D)} lower / {sum(d > 0 for d in D)} higher, "
          f"signed-rank p = {cause._h.wilcoxon_exact_p(D):.4f}")
    print("  per run: " + ", ".join(f"{x:+.4f}" for x in per)
          + f"; t interval 95% [{tlo:+.4f}, {thi:+.4f}]")


if __name__ == "__main__":
    main()
    fixed_rules()
    mark_size()
    battery_run_level()
    uniform_transfer()
