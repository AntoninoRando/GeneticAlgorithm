"""Leakage audit of the real-units loader (read-only; no GP run, no test).

    python3 thesis/experiments/results_online_inputs_realistic/leak_audit.py

Question: under ``--real-units`` with the online decoder, does a value a rule
reads, or the set of satellites it chooses among, reveal the outcome of the run
that produced the log?  The criterion is the one of method.tex
(sec:legitimate-inputs), transferred from [kaufman2011leakage]: an input is
legitimate if its value is available when the decision is taken.  How a value
is BUILT decides that (literature_notes.md section 20); the numbers below only
show where a construction leaves a trace.  The construction of every value is
described in the README next to this file, from data_processing/real_units.py
and data_processing/realistic_trace/simulator.py.

GENERATED data (data/realistic/worlds), 150 worlds, first ROW_LIMIT rows each,
the same loader call as the experiments.  AUC = P(value of a positive is
larger) + P(equal)/2; 0.5 = the value says nothing.

A. Job values against the logged status of the job (completed / rejected).
B. Satellite values at the start of the world against "the logged run completed
   a job on it in this world".
C. For each job the logged run completed: does a value single out the satellite
   the logged run chose, among the job's linked candidates?
D. The candidate set: the satellites of a world are the servers its rows name.
   How does that set compare with the neighbours the simulator offered?
E. The decoder's result against the logged status, and how often each
   hand-written rule sends a job to the satellite the logged run chose.

Needs numpy and the scheduler module.
"""
import os
import statistics as st
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))

from candidate_inputs import auc      # noqa: E402


def both(values, labels):
    v, m = np.array(values, float), np.array(labels, bool)
    return v[m], v[~m]


def describe(name, values, labels, world_of):
    """Pooled AUC, and the per-world AUCs of the worlds that have both classes."""
    pos, neg = both(values, labels)
    per = []
    for w in sorted(set(world_of)):
        idx = [i for i, x in enumerate(world_of) if x == w]
        p, n = both([values[i] for i in idx], [labels[i] for i in idx])
        if len(p) and len(n):
            per.append(auc(p, n))
    q = np.quantile(per, [0.25, 0.5, 0.75]) if per else [float("nan")] * 3
    print(f"  {name:34s} pooled AUC {auc(pos, neg):.3f}; per world: median {q[1]:.3f}, "
          f"quartiles {q[0]:.3f} to {q[2]:.3f} ({len(per)} worlds with both classes)")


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
    assert geometry is not None and visibility is not None, "the geometry files are missing"
    all_rows = [_load_csv_rows(p, rx.ROW_LIMIT) for p in paths]
    for rows, snap in zip(all_rows, snaps):
        assert len(rows) == len(snap.jobs)
    print("python3 thesis/experiments/results_online_inputs_realistic/leak_audit.py")
    print(rx.provenance())
    print(f"GENERATED data, real units, online decoder; {len(snaps)} worlds, "
          f"{sum(len(s.jobs) for s in snaps)} jobs, {sum(len(s.satellites) for s in snaps)} satellites\n")

    def avail(snap):
        return [j for j, job in enumerate(snap.jobs) if job.arrivalTime <= snap.currentMinute]

    def linked(job, snap):
        return [k for k, s in enumerate(snap.satellites) if rx.pair_duration(job, s) is not None]

    # ── A. Job values against the logged status ─────────────────────────────
    print("== A. Job values against the logged status (positive = completed in the log) ==")
    done, world_of, kinds = [], [], []
    cols = {n: [] for n in ("job.arrivalTime (input)", "job.imageSize (input)", "job.executionTime (input)",
                            "Job.deadline (decoder)", "Job.energy (decoder)",
                            "number of linked candidates")}
    for w, (rows, snap) in enumerate(zip(all_rows, snaps)):
        for j in avail(snap):
            job = snap.jobs[j]
            done.append(ru._completed(rows[j]))
            world_of.append(w)
            kinds.append(job.type)
            cols["job.arrivalTime (input)"].append(job.arrivalTime)
            cols["job.imageSize (input)"].append(job.imageSize)
            cols["job.executionTime (input)"].append(job.executionTime)
            cols["Job.deadline (decoder)"].append(job.deadline)
            cols["Job.energy (decoder)"].append(job.energy)
            cols["number of linked candidates"].append(len(linked(job, snap)))
    print(f"  {sum(done)} completed, {len(done) - sum(done)} rejected")
    for name, values in cols.items():
        describe(name, values, done, world_of)
    print("  job.executionTime within one task type (pooled):")
    for kind in sorted(set(kinds)):
        idx = [i for i, k in enumerate(kinds) if k == kind]
        p, n = both([cols["job.executionTime (input)"][i] for i in idx], [done[i] for i in idx])
        if len(p) and len(n):
            print(f"    {kind:22s} {len(p):5d} completed, {len(n):5d} rejected: AUC {auc(p, n):.3f}; "
                  f"median {np.median(p):.0f} ms completed, {np.median(n):.0f} ms rejected")
        else:
            print(f"    {kind:22s} {len(p):5d} completed, {len(n):5d} rejected")
    e = np.array(cols["job.executionTime (input)"])
    d = np.array(done)
    print(f"  jobs at the 1 ms floor of the execution time: {int((e <= 1).sum())}, of which completed "
          f"{int(((e <= 1) & d).sum())} and rejected {int(((e <= 1) & ~d).sum())}")
    # The identity executionTime(completed row) = CPU demand rests on Energy_CPU = rho * demand with
    # one rho for the data set.  Evidence that can fail is in leak_audit_causes.py, section 6 (the
    # generator's report: one CPU frequency for every run).  A comparison of Energy_CPU / rho with
    # the logged "Execution time" would hold on any data, rho being the largest such ratio.

    # ── B. Satellite values at the start ────────────────────────────────────
    print("\n== B. Satellite values at the start of the world (positive = the logged run completed a job "
          "on it within the world's rows) ==")
    used, sat_world = [], []
    scol = {n: [] for n in ("sat.remainingEnergy (input)", "sat.elevationAngle (input)",
                            "sat.bandwidth (input)", "sat.cpuBusyUntil (input)",
                            "Satellite.operationalUntil (decoder)", "access-point flag (not read)")}
    for w, (rows, snap) in enumerate(zip(all_rows, snaps)):
        served = {(r.get("Server Name") or "").strip() for r in rows if ru._completed(r)}
        for s in snap.satellites:
            used.append(s.name in served)
            sat_world.append(w)
            scol["sat.remainingEnergy (input)"].append(s.remainingEnergy)
            scol["sat.elevationAngle (input)"].append(s.elevationAngle)
            scol["sat.bandwidth (input)"].append(s.bandwidth)
            scol["sat.cpuBusyUntil (input)"].append(s.cpuBusyUntil)
            scol["Satellite.operationalUntil (decoder)"].append(min(s.operationalUntil, 1e18))
            scol["access-point flag (not read)"].append(float(s.isAccessPoint))
    print(f"  {sum(used)} satellites with a completed row, {len(used) - sum(used)} without")
    for name, values in scol.items():
        describe(name, values, used, sat_world)

    # ── C. Does a value single out the satellite the logged run chose? ──────
    print("\n== C. Jobs completed in the log: the satellite the logged run chose against the job's other "
          "linked candidates ==")
    getters = {
        "sat.remainingEnergy (at the start)": lambda job, s: s.remainingEnergy,
        "sat.elevationAngle": lambda job, s: s.elevationAngle,
        "sat.bandwidth (drawn at random)": lambda job, s: s.bandwidth,
        "sat.cpuBusyUntil (at the start)": lambda job, s: s.cpuBusyUntil,
        "pair.transferEstimate": lambda job, s: rx.pair_duration(job, s) - job.executionTime,
        "Satellite.operationalUntil (decoder)": lambda job, s: min(s.operationalUntil, 1e18),
    }
    stat = {n: [[], 0, 0] for n in getters}
    n_jobs, absent, unlinked, chance = 0, 0, 0, []
    for rows, snap in zip(all_rows, snaps):
        index = {s.name: k for k, s in enumerate(snap.satellites)}
        for j in avail(snap):
            if not ru._completed(rows[j]):
                continue
            job, name = snap.jobs[j], (rows[j].get("Server Name") or "").strip()
            cand = linked(job, snap)
            if name not in index:
                absent += 1
                continue
            if index[name] not in cand:
                unlinked += 1
                continue
            others = [k for k in cand if k != index[name]]
            if not others:
                continue
            n_jobs += 1
            chance.append(1.0 / len(cand))
            for label, get in getters.items():
                x = get(job, snap.satellites[index[name]])
                ys = [get(job, snap.satellites[k]) for k in others]
                stat[label][0].append(sum((x > y) + 0.5 * (x == y) for y in ys) / len(ys))
                stat[label][1] += all(x > y for y in ys)
                stat[label][2] += all(x < y for y in ys)
    print(f"  {n_jobs} completed jobs with at least two linked candidates; logged satellite not in the world "
          f"{absent}, in the world but not linked {unlinked}; chance of picking it at random {st.fmean(chance):.3f}")
    for label, (scores, top, bottom) in stat.items():
        print(f"  {label:38s} P(logged choice > another candidate) {st.fmean(scores):.3f}; strictly the "
              f"largest in {top / n_jobs:.3f} of the jobs, strictly the smallest in {bottom / n_jobs:.3f}")

    # ── D. The candidate set ────────────────────────────────────────────────
    print("\n== D. The satellites of a world are the servers its rows name: against the neighbours the "
          "simulator offers ==")
    true_n, present_n, link_n, full, by_status = [], [], [], 0, ([], [])
    not_true = total_link = 0
    batteries = ru.BatteryTimeline.from_worlds(paths, visibility.run_starts)
    missing_per_world, known = [], {}
    for rows, snap in zip(all_rows, snaps):
        names = {s.name for s in snap.satellites}
        missing = set()
        start_s = next(a - b for a, b in ((_parse_csv_number(r.get("Arrival Time (System)")),
                                           _parse_csv_number(r.get("Arrival Time (Normalized)")))
                                          for r in rows) if a is not None and b is not None)
        for j in avail(snap):
            row, job = rows[j], snap.jobs[j]
            t = _parse_csv_number(row.get("Arrival Time (System)"))
            entry = geometry.entry(_parse_csv_number(row.get("Task ID")))
            step = geometry.update_time(t)
            near = set()
            for other in geometry.positions_at(t):
                if other == entry:
                    continue
                dist = geometry.distance_km(entry, other, t)
                if dist is not None and dist < ru.ISL_RANGE_KM and visibility.in_dome(other, step, t):
                    near.add(other)
            mine = {snap.satellites[k].name for k in linked(job, snap)}
            missing |= near - names
            true_n.append(len(near))
            present_n.append(len(near & names))
            link_n.append(len(mine))
            full += near <= names
            not_true += len(mine - near)
            total_link += len(mine)
            by_status[0 if ru._completed(row) else 1].append(len(near))
        missing_per_world.append(len(missing))
        for name in missing:
            how = batteries.at(name, start_s)[1]
            known[how] = known.get(how, 0) + 1
    print(f"  per job: neighbours of its access point in the dome (what the simulator offers) mean "
          f"{st.fmean(true_n):.2f}; of them in the world's set {st.fmean(present_n):.2f} "
          f"({sum(present_n) / max(sum(true_n), 1):.3f}); linked candidates the decoder offers {st.fmean(link_n):.2f}")
    print(f"  jobs whose every true neighbour is in the world's set: {full} of {len(true_n)}")
    print(f"  linked candidates that are NOT a neighbour in the dome when the job arrives: {not_true} of "
          f"{total_link} ({not_true / total_link:.3f})")
    print(f"  satellites offered by the simulator to some job of a world but absent from its set: mean "
          f"{st.fmean(missing_per_world):.2f} per world (the sets hold {st.fmean(len(s.satellites) for s in snaps):.2f} "
          f"satellites on average); worlds with none missing: {sum(m == 0 for m in missing_per_world)} of "
          f"{len(snaps)}")
    print("  battery of the missing satellites at the start of the world, by how the timeline of the whole "
          "data set would obtain it: " + ", ".join(f"{k} {v}" for k, v in sorted(known.items())))
    print(f"  true neighbours per job, completed in the log {st.fmean(by_status[0]):.2f}, rejected "
          f"{st.fmean(by_status[1]):.2f}; AUC {auc(np.array(by_status[0], float), np.array(by_status[1], float)):.3f}")

    # ── E. The decoder against the log ──────────────────────────────────────
    print("\n== E. Hand-written rules against the log ==")
    fe = FitnessEvaluator(rx.REG)
    fe.estimatedTransfer, fe.onlineDecoder = True, True
    holder = SchedulerGP([], [], seed=0)
    holder.initialize(populationSize=2, maxDepth=3, hoistRate=0.0)
    P = holder.getPopulation()
    print(f"  {'rule':26s} accepted of the jobs completed / rejected in the log    sent to the logged "
          "satellite (of the accepted jobs completed in the log)")
    for name, tree in rx.ONLINE_BASELINES.items():
        P[0].tree = tree
        acc, tot, same, base = [0, 0], [0, 0], 0, 0
        for rows, snap in zip(all_rows, snaps):
            where = {int(a): int(b) for a, b, _, _ in fe.schedule(P[0], snap)}
            for j in avail(snap):
                c = 0 if ru._completed(rows[j]) else 1
                tot[c] += 1
                if j in where:
                    acc[c] += 1
                    if c == 0:
                        base += 1
                        same += snap.satellites[where[j]].name == (rows[j].get("Server Name") or "").strip()
        print(f"  {name:26s} {acc[0] / tot[0]:.3f} / {acc[1] / tot[1]:.3f}"
              f"                                              {same / base:.3f}")
    print(f"  (chance of the logged satellite among the linked candidates: {st.fmean(chance):.3f})")


if __name__ == "__main__":
    main()
