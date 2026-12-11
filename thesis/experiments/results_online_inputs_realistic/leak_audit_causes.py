"""Where the associations found by leak_audit.py come from (read-only, post hoc).

    python3 thesis/experiments/results_online_inputs_realistic/leak_audit_causes.py

Written after the referee's review of leak_audit.py (2026-12-11): that script
shows associations between some values and the logged outcome, and its first
write-up explained them without measuring anything.  This one measures:

1. the logged rejections by their logged reason, and how the online decoder
   (rule "Most energy left") treats each class;
2. the execution time and the size against the LOGGED outcome and against the
   DECODER's own outcome, pooled and within a task type;
3. the satellites of a world that the logged run completed nothing on: why the
   rows name them, and their battery;
4. where the starting battery comes from, and how far the recovered values are
   from the initial energy;
5. the candidate set: a self-check of the reconstruction of the simulator's
   offer, the truncation to ROW_LIMIT rows, and the size of the alternatives;
6. requests the generator dropped without logging them.

GENERATED data, 150 worlds from 5 runs, exploratory: no test, no interval (jobs
and satellites are clustered in worlds and runs).  AUC as in leak_audit.py.
Needs numpy and the scheduler module.
"""
import collections
import json
import os
import statistics as st
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))

from candidate_inputs import auc      # noqa: E402

SHORT = {
    "No suitable server found after deadline/sunset filters": "no suitable server (at the access point)",
    "Deadline Exceeded": "deadline exceeded (at the node)",
    "Insufficient Energy for CPU": "not enough energy for CPU (at the node)",
    "Insufficient Energy for CPU+NET": "not enough energy for CPU+NET (at the node)",
}


def a(pos, neg):
    pos, neg = np.array(pos, float), np.array(neg, float)
    return auc(pos, neg) if len(pos) and len(neg) else float("nan")


def main():
    import run_experiments as rx
    os.environ[rx.WORLDS_DIR_ENV] = "data/realistic/worlds"
    os.environ[rx.REAL_UNITS_ENV] = "1"
    os.environ[rx.SATELLITES_ENV] = "named"     # this script is about the default set
    from data_processing import real_units as ru
    from data_processing.csv_preprocessing import load_world_paths
    from utils import _load_csv_rows, _parse_csv_number
    from scheduler import FitnessEvaluator, SchedulerGP

    worlds_dir = os.environ[rx.WORLDS_DIR_ENV]
    snaps = rx.load_all_worlds()[0]
    paths = [str(p) for p in load_world_paths(worlds_dir)]
    geometry = ru.Geometry.for_worlds_dir(worlds_dir)
    visibility = ru.Visibility.for_worlds_dir(worlds_dir)
    batteries = ru.BatteryTimeline.from_worlds(paths, visibility.run_starts)
    all_rows = [_load_csv_rows(p, rx.ROW_LIMIT) for p in paths]
    with open(os.path.join(os.path.dirname(os.path.abspath(worlds_dir)), "report.json"), encoding="utf-8") as fh:
        report = json.load(fh)
    num = _parse_csv_number
    server = lambda row: (row.get("Server Name") or "").strip()                      # noqa: E731
    print("python3 thesis/experiments/results_online_inputs_realistic/leak_audit_causes.py")
    print(rx.provenance())
    print(f"GENERATED data, real units, online decoder; {len(snaps)} worlds, "
          f"{sum(len(s.jobs) for s in snaps)} jobs. Decoder figures: rule 'Most energy left'.\n")

    fe = FitnessEvaluator(rx.REG)
    fe.estimatedTransfer, fe.onlineDecoder = True, True
    holder = SchedulerGP([], [], seed=0)
    holder.initialize(populationSize=2, maxDepth=3, hoistRate=0.0)
    P = holder.getPopulation()
    P[0].tree = rx.ONLINE_BASELINES["Most energy left"]

    # One record per job.
    J = []
    for w, (rows, snap) in enumerate(zip(all_rows, snaps)):
        assert len(rows) == len(snap.jobs)
        accepted = {int(x[0]) for x in fe.schedule(P[0], snap)}
        for j, (row, job) in enumerate(zip(rows, snap.jobs)):
            done = ru._completed(row)
            J.append(dict(w=w, done=done, cls="completed" if done else (row.get("Rejection Reason") or "?").strip(),
                          kind=job.type, exe=job.executionTime, size=job.imageSize, acc=j in accepted))
    done = [r for r in J if r["done"]]

    # ── 1. Logged rejections by reason ──────────────────────────────────────
    print("== 1. Jobs by logged outcome: values, and what the decoder does with them ==")
    print(f"  {'logged outcome':46s} {'n':>6s} {'median exec ms':>15s} {'median MB':>10s} "
          f"{'AUC exec':>9s} {'AUC size':>9s} {'decoder rejects':>16s}")
    classes = ["completed"] + [c for c, _ in collections.Counter(r["cls"] for r in J if not r["done"]).most_common()]
    for c in classes:
        rs = [r for r in J if r["cls"] == c]
        print(f"  {SHORT.get(c, c):46s} {len(rs):6d} {np.median([r['exe'] for r in rs]):15.0f} "
              f"{np.median([r['size'] for r in rs]):10.3f} "
              + ("        -         -" if c == "completed" else
                 f"{a([r['exe'] for r in done], [r['exe'] for r in rs]):9.3f} "
                 f"{a([r['size'] for r in done], [r['size'] for r in rs]):9.3f}")
              + f" {1 - sum(r['acc'] for r in rs) / len(rs):16.3f}")
    print("  (AUC: P(a job completed in the log has the larger value than a job of this class) + P(equal)/2)")
    floor = [r for r in J if r["exe"] <= 1]
    print(f"  jobs at the 1 ms floor: {len(floor)}; logged outcome: "
          + ", ".join(f"{SHORT.get(c, c)} {n}" for c, n in collections.Counter(r['cls'] for r in floor).items())
          + f"; the decoder rejects {sum(not r['acc'] for r in floor)} of them")

    # ── 2. Logged outcome against the decoder's outcome ─────────────────────
    print("\n== 2. AUC of a value against the LOGGED outcome and against the DECODER's outcome "
          "(positive = completed / accepted) ==")
    print(f"  {'':26s} {'execution time':>32s} {'size':>32s}")
    print(f"  {'jobs':26s} {'logged':>10s} {'decoder':>10s} {'':>10s} {'logged':>10s} {'decoder':>10s}")
    for label, rs in [("all", J)] + [(k, [r for r in J if r["kind"] == k]) for k in sorted({r["kind"] for r in J})]:
        out = []
        for key in ("exe", "size"):
            out.append(a([r[key] for r in rs if r["done"]], [r[key] for r in rs if not r["done"]]))
            out.append(a([r[key] for r in rs if r["acc"]], [r[key] for r in rs if not r["acc"]]))
        print(f"  {label:26s} {out[0]:10.3f} {out[1]:10.3f} {'':>10s} {out[2]:10.3f} {out[3]:10.3f}")
    kept = [r for r in J if r["acc"]]
    print(f"  among the {len(kept)} jobs the decoder accepts, execution time against the logged outcome: "
          f"{a([r['exe'] for r in kept if r['done']], [r['exe'] for r in kept if not r['done']]):.3f}")
    rates = [s.bandwidth for snap in snaps for s in snap.satellites]
    nominal, factor = ru.NOMINAL_ISL_MB_PER_S, 1 + ru.DEADLINE_FACTOR
    print(f"  slack gained per MB of size (deadline minus time needed; link rates {min(rates):.0f} to {max(rates):.0f} MB/s):")
    print(f"    logged system, which counts the time on the link twice (simulator._on_arrive): "
          f"{factor / nominal - 2 / min(rates):+.2e} to {factor / nominal - 2 / max(rates):+.2e} s")
    print(f"    online decoder, which counts it once:                                           "
          f"{factor / nominal - 1 / min(rates):+.2e} to {factor / nominal - 1 / max(rates):+.2e} s")

    # ── 3, 4, 5. Satellites and the candidate set ───────────────────────────
    initial = float(report["scenario"]["initial_energy_j"])
    groups = collections.defaultdict(list)          # why a satellite without a completed row is named
    positives, how_count, before_dev, before_in_window = [], collections.Counter(), [], 0
    misses = checked = 0
    over_limit = sum(len(_load_csv_rows(p)) > rx.ROW_LIMIT for p in paths)
    dome_all, dome_missing, dome_missing_known, set_sizes = [], [], collections.Counter(), []
    offered_in_set, offered_affordable = [], []
    for rows, snap in zip(all_rows, snaps):
        names = {s.name: s for s in snap.satellites}
        set_sizes.append(len(names))
        start_s = next(x - y for x, y in ((num(r.get("Arrival Time (System)")), num(r.get("Arrival Time (Normalized)")))
                                          for r in rows) if x is not None and y is not None)
        end_s = start_s + max(num(r.get("Arrival Time (Normalized)")) or 0.0 for r in rows)
        served = {server(r) for r in rows if ru._completed(r)}
        reasons = collections.defaultdict(set)
        for r in rows:
            if not ru._completed(r):
                reasons[server(r)].add((r.get("Rejection Reason") or "?").strip())
        for name, sat in names.items():
            how = batteries.at(name, start_s)[1]
            how_count[how] += 1
            if how == "before":
                before_dev.append(abs(sat.remainingEnergy - initial))
                before_in_window += name in served
            if name in served:
                positives.append(sat.remainingEnergy)
            else:
                rs = reasons[name]
                key = ("only energy rejections" if all("Energy" in x for x in rs) else
                       "only 'no suitable server'" if all(x.startswith("No suitable") for x in rs) else
                       "other or mixed")
                groups[key].append((sat.remainingEnergy, sat.isAccessPoint))
        # the candidate set against the simulator's offer, job by job
        for row, job in zip(rows, snap.jobs):
            t = num(row.get("Arrival Time (System)"))
            entry, step = geometry.entry(num(row.get("Task ID"))), geometry.update_time(t)
            near = set()
            for other in geometry.positions_at(t):
                if other == entry:
                    continue
                dist = geometry.distance_km(entry, other, t)
                if dist is not None and dist < ru.ISL_RANGE_KM and visibility.in_dome(other, step, t):
                    near.add(other)
            if server(row) != entry:                # the node the logged run chose: it must have been offered
                checked += 1
                misses += server(row) not in near
            inside = near & set(names)
            offered_in_set.append(len(inside))
            offered_affordable.append(sum(names[n].remainingEnergy >= job.energy for n in inside))
        # every satellite of the visibility file that is in the dome at some sample of the window
        in_dome = set(visibility.in_view(start_s, end_s))
        dome_all.append(len(in_dome))
        dome_missing.append(len(in_dome - set(names)))
        for n in in_dome - set(names):
            dome_missing_known[batteries.at(n, start_s)[1]] += 1

    print("\n== 3. Satellites of a world on which the logged run completed nothing in the world's rows ==")
    total = sum(len(v) for v in groups.values())
    print(f"  {len(positives)} satellites have a completed row (median battery at the start "
          f"{np.median(positives):.0f} J); {total} have none ({total / (total + len(positives)):.3f} of the set):")
    for key, vals in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        b = [v[0] for v in vals]
        print(f"    named by {key:28s} {len(vals):4d}; median battery {np.median(b):8.0f} J, below 5 kJ "
              f"{sum(x < 5000 for x in b):4d}; access points {sum(v[1] for v in vals):4d}; "
              f"AUC of the battery, satellites with a completed row against these: {a(positives, b):.3f}")

    print("\n== 4. Where the battery at the start of a world comes from ==")
    n_sat = sum(how_count.values())
    print("  " + ", ".join(f"{k} {v} ({v / n_sat:.3f})" for k, v in how_count.most_common()))
    print(f"  'before' (the value before the satellite's first completion of the run, read from a later row): "
          f"at most {max(before_dev):.1f} J from the initial {initial:.0f} J; in {before_in_window} of "
          f"{len(before_dev)} cases that later row is among the world's own rows")

    print("\n== 5. The candidate set ==")
    print(f"  self-check: the node named by a row is among the reconstructed in-dome neighbours of the job's "
          f"access point in {checked - misses} of {checked} rows whose node is not the access point")
    print(f"  world files with more than ROW_LIMIT = {rx.ROW_LIMIT} rows (the loader reads the first "
          f"{rx.ROW_LIMIT}): {over_limit} of {len(paths)}")
    print(f"  per job: offered neighbours that are in the set {st.fmean(offered_in_set):.2f}, of which with a "
          f"battery at the start that covers the job's energy {st.fmean(offered_affordable):.2f}")
    print(f"  satellites in the dome at some sample of the window (visibility file): mean {st.fmean(dome_all):.2f} "
          f"per world; the set has {st.fmean(set_sizes):.2f}; in the dome but not in the set {st.fmean(dome_missing):.2f} "
          f"per world ({sum(dome_missing)} in all; battery from the timeline: "
          + ", ".join(f"{k} {v}" for k, v in sorted(dome_missing_known.items())) + ")")

    print("\n== 6. The generator's report (data/realistic/report.json) ==")
    runs = report["per_run"]
    print(f"  requests dropped at the access-point step and never logged: {sum(r['dropped_unlogged'] for r in runs)} of "
          f"{sum(r['generated'] for r in runs)} generated ({', '.join(str(r['dropped_unlogged']) for r in runs)} per run)")
    in_service = [r.get("in_service_at_end_unlogged", 0) for r in runs]
    longest = max((_parse_csv_number(row.get("Time in system")) or 0.0) for p in paths for row in _load_csv_rows(p)
                  if row.get("Status") == "Completed")
    print(f"  requests still in service when their run ended, never logged: {sum(in_service)} "
          f"({', '.join(str(v) for v in in_service)} per run); the longest 'Time in system' of a completed row "
          f"is {longest:.3f} s (a window is {report['window_s']:g} s), so such a request arrived in the last window of its run")
    hz = report["energy_cpu_hz_used"]
    e = float(report["scenario"]["energy_coefficient"])
    rho = ru.estimate_cpu_power_w(paths)
    print(f"  CPU frequency used for the energy of every node: {len(set(hz))} value(s) over {len(runs)} runs; "
          f"e C^3 = {e * hz[0] ** 3:.4f} J/s; the loader's estimate from the log: {rho:.4f} J/s "
          f"(relative difference {abs(rho - e * hz[0] ** 3) / (e * hz[0] ** 3):.1e})")


if __name__ == "__main__":
    main()
