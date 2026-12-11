"""The two satellite sets of the real-units loader, side by side (descriptive).

    python3 thesis/experiments/results_online_inputs_realistic/candidate_set.py

"named": the satellites of a world are the servers its rows name (the loader's
default).  "dome": every satellite in view during the window, from
visibility.csv (data_processing/real_units.py, argument ``satellites``; opt-in,
chosen by the user on 2026-12-11; literature_notes.md section 22).

They are two PROBLEMS, not two methods: nothing here says that one is better.
The script shows how the instances differ and what the hand-written rules and
the upper bounds give on each, on the same 150 GENERATED worlds (5 runs), with
the online decoder and the estimated transfer model.  The rules are
deterministic; no GP run, no test.  A paired difference per world is given
with its sign counts and per simulation run, because the worlds of one run are
not independent.

Needs numpy and the scheduler module.  A few minutes (the battery bound).
"""
import collections
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))

SETS = ("named", "dome")


def main():
    import run_experiments as rx
    import diagnostic
    os.environ[rx.WORLDS_DIR_ENV] = "data/realistic/worlds"
    os.environ[rx.REAL_UNITS_ENV] = "1"
    from data_processing import real_units as ru
    from data_processing.csv_preprocessing import load_world_paths
    from utils import _load_csv_rows, _parse_csv_number as num
    from scheduler import FitnessEvaluator, SchedulerGP

    worlds_dir = os.environ[rx.WORLDS_DIR_ENV]
    paths = [str(p) for p in load_world_paths(worlds_dir)]
    geometry = ru.Geometry.for_worlds_dir(worlds_dir)
    visibility = ru.Visibility.for_worlds_dir(worlds_dir)
    batteries = ru.BatteryTimeline.from_worlds(paths, visibility.run_starts)
    all_rows = [_load_csv_rows(p, rx.ROW_LIMIT) for p in paths]
    snaps, runs = {}, None
    for name in SETS:
        os.environ[rx.SATELLITES_ENV] = name
        snaps[name], runs = rx.load_all_worlds()
    n_worlds = len(paths)
    print("python3 thesis/experiments/results_online_inputs_realistic/candidate_set.py")
    print(rx.provenance().replace("Satellites of a world: dome.", "Satellites of a world: named and dome, "
                                  "each labelled below; link-rate seed of world i: 1000 + i."))
    print(f"GENERATED data, real units, online decoder, estimated transfer; {n_worlds} worlds from "
          f"{len(set(runs))} runs, {sum(len(s.jobs) for s in snaps['named'])} jobs. Two problems, not two methods.\n")

    fe = FitnessEvaluator(rx.REG)
    fe.estimatedTransfer, fe.onlineDecoder = True, True
    holder = SchedulerGP([], [], seed=0)
    holder.initialize(populationSize=2, maxDepth=3, hoistRate=0.0)
    P = holder.getPopulation()

    def linked(job, snap):
        return [k for k, s in enumerate(snap.satellites) if rx.pair_duration(job, s) is not None]

    # ── 1. The instances ────────────────────────────────────────────────────
    print("== 1. The instances ==")
    starts = []
    for rows in all_rows:
        starts.append(next(a - b for a, b in ((num(r.get("Arrival Time (System)")),
                                               num(r.get("Arrival Time (Normalized)"))) for r in rows)
                           if a is not None and b is not None))
    for name in SETS:
        sizes, cand, offered, inside, stray, total, zero = [], [], 0, 0, 0, 0, 0
        for rows, snap in zip(all_rows, snaps[name]):
            names = {s.name for s in snap.satellites}
            sizes.append(len(names))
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
                mine = {snap.satellites[k].name for k in linked(job, snap)}
                cand.append(len(mine))
                zero += not mine
                offered += len(near)
                inside += len(near & names)
                stray += len(mine - near)
                total += len(mine)
        print(f"  {name:6s} satellites per world {st.fmean(sizes):6.2f} (min {min(sizes)}, max {max(sizes)}); linked "
              f"candidates per job {st.fmean(cand):5.2f} (jobs with none: {zero}); neighbours the simulator "
              f"offers that are in the set {inside / offered:.3f}; linked candidates that are not such a "
              f"neighbour at arrival {stray / total:.3f}")
    how, same, extra, shared = collections.Counter(), 0, [], []
    for w, (a, b) in enumerate(zip(snaps["named"], snaps["dome"])):
        named = {s.name: s for s in a.satellites}
        for s in b.satellites:
            if s.name in named:
                same += (s.remainingEnergy == named[s.name].remainingEnergy
                         and s.operationalUntil == named[s.name].operationalUntil
                         and s.cpuBusyUntil == named[s.name].cpuBusyUntil)
            else:
                how[batteries.at(s.name, starts[w])[1]] += 1
                extra.append(s.remainingEnergy)
        shared += [s.remainingEnergy for s in a.satellites]
        assert set(named) <= {s.name for s in b.satellites}, "a named satellite is not in the dome set"
    n_named = sum(len(s.satellites) for s in snaps["named"])
    print(f"  every named satellite is in the dome set, with the same battery, sunset and dome entry: "
          f"{same} of {n_named}")
    print(f"  satellites only in the dome set: {sum(how.values())}; battery from the log's timeline: "
          + ", ".join(f"{k} {v}" for k, v in sorted(how.items()))
          + " ('unknown' = no row of the run names it: it gets the largest battery the log shows for the run)")
    print(f"  battery at the start, median: named satellites {st.median(shared):.0f} J (below 5 kJ: "
          f"{sum(x < 5000 for x in shared) / len(shared):.3f}); satellites only in the dome set {st.median(extra):.0f} J "
          f"(below 5 kJ: {sum(x < 5000 for x in extra) / len(extra):.3f})")
    largest = sorted({round(batteries.largest(t), 1) for t in starts})
    print(f"  that largest battery, per run: {largest} J")
    print("  the link rate of a satellite is drawn again under 'dome' (one generator per satellite), so the "
          "two instances also differ in the rates of the satellites they share")

    # ── 2. Rules and bounds ─────────────────────────────────────────────────
    print("\n== 2. Hand-written rules: success rate C and response time R (ms), mean over worlds ==")
    C = {name: {} for name in SETS}
    R = {name: {} for name in SETS}
    placed_new = {}
    for name in SETS:
        for rule, tree in rx.ONLINE_BASELINES.items():
            P[0].tree = tree
            res = [fe.evaluate_single(P[0], s) for s in snaps[name]]
            C[name][rule] = [r[0] for r in res]
            R[name][rule] = [r[1] for r in res]
    for rule, tree in rx.ONLINE_BASELINES.items():      # jobs sent to a satellite the log does not name
        P[0].tree = tree
        new = tot = 0
        for a, b in zip(snaps["named"], snaps["dome"]):
            named = {s.name for s in a.satellites}
            for x in fe.schedule(P[0], b):
                tot += 1
                new += b.satellites[int(x[1])].name not in named
        placed_new[rule] = new / tot
    print(f"  {'rule':26s} {'C named':>8s} {'C dome':>8s} {'diff':>8s} {'median':>8s} {'+/0/-':>11s} "
          f"{'diff per run':>38s} {'R named':>8s} {'R dome':>8s} {'on unnamed':>11s}")
    for rule in rx.ONLINE_BASELINES:
        d = [b - a for a, b in zip(C["named"][rule], C["dome"][rule])]
        per_run = [st.fmean(x for x, r in zip(d, runs) if r == k) for k in sorted(set(runs))]
        signs = f"{sum(x > 0 for x in d)}/{sum(x == 0 for x in d)}/{sum(x < 0 for x in d)}"
        print(f"  {rule:26s} {st.fmean(C['named'][rule]):8.4f} {st.fmean(C['dome'][rule]):8.4f} "
              f"{st.fmean(d):+8.4f} {st.median(d):+8.4f} {signs:>11s} "
              f"{' '.join(f'{x:+.4f}' for x in per_run):>38s} "
              f"{st.fmean(R['named'][rule]):8.1f} {st.fmean(R['dome'][rule]):8.1f} {placed_new[rule]:11.3f}")
    for name in SETS:
        means = {rule: st.fmean(v) for rule, v in C[name].items()}
        order = sorted(means, key=means.get, reverse=True)
        print(f"  {name:6s} order by mean C: " + " > ".join(order)
              + f"; best minus worst {means[order[0]] - means[order[-1]]:.4f}")
    best = "Most energy left"
    for name in SETS:
        wins = collections.Counter()
        for w in range(n_worlds):
            top = max(C[name][rule][w] for rule in C[name])
            wins[sum(C[name][rule][w] == top for rule in C[name])] += 1
        tied_all = wins[len(C[name])]
        strict = sum(all(C[name][best][w] > C[name][rule][w] for rule in C[name] if rule != best)
                     for w in range(n_worlds))
        print(f"  {name:6s} worlds in which all five rules have the same C: {tied_all} of {n_worlds}; "
              f"'{best}' strictly above the four others: {strict}")

    # ── Control: the named satellites with the link rates of the dome instance ──
    # "dome" differs from "named" in two things: the added satellites, and the link rates of the
    # shared ones (drawn per satellite name).  The control has the second without the first.
    from scheduler import SimulationSnapshot
    rho = ru.estimate_cpu_power_w(paths)
    control = []
    for i, path in enumerate(paths):
        w = ru.load_real_world(path, limit=rx.ROW_LIMIT, cpu_power_w=rho, visibility=visibility,
                               seed=1000 + i, batteries=batteries, geometry=geometry, satellites="dome")
        full = snaps["dome"][i].satellites
        assert [s.linkRate for s in w.satellites] == [s.linkRate for s in full], "not the dome instance"
        named = {s.name for s in snaps["named"][i].satellites}
        keep = [k for k, s in enumerate(w.satellites) if s.name in named]
        sats = [w.satellites[k] for k in keep]
        for new, s in enumerate(sats):
            s.id = new
        for s in sats:
            s.neighbors = [o.id for o in sats if o.id != s.id]
        for job in w.jobs:
            delays = job.linkDelays
            job.linkDelays = [delays[k] for k in keep]
        control.append(SimulationSnapshot(w.minute, sats, w.jobs, w.energy_rate))
    print("\n== 2b. Control: the named satellites with the link rates of the dome instance ==")
    print(f"  {'rule':26s} {'C control':>10s} {'control - named (rates only)':>42s} {'dome - control (added satellites only)':>62s}")
    for rule, tree in rx.ONLINE_BASELINES.items():
        P[0].tree = tree
        c = [fe.evaluate_single(P[0], snap)[0] for snap in control]
        out = []
        for d in ([x - y for x, y in zip(c, C["named"][rule])], [x - y for x, y in zip(C["dome"][rule], c)]):
            per_run = [st.fmean(x for x, r in zip(d, runs) if r == k) for k in sorted(set(runs))]
            out.append(f"{st.fmean(d):+.4f}; {sum(x > 0 for x in d)}/{sum(x == 0 for x in d)}/{sum(x < 0 for x in d)}; "
                       f"per run {min(per_run):+.4f} to {max(per_run):+.4f}")
        print(f"  {rule:26s} {st.fmean(c):10.4f} {out[0]:>42s} {out[1]:>62s}")

    # ── Counterfactual: the battery of the added satellites ─────────────────
    # Why do the added satellites change so little?  Instances that differ from "dome" only in
    # the battery of the satellites the window's rows do not name.  "empty" is a CHECK of the
    # control, not a test: a satellite with 0 J can run nothing, so it must give the control's
    # C.  "full" (the largest battery the log shows for the run) and "refilled" (full only
    # for those below 5 kJ, the others as logged) are the counterfactuals.
    print("\n== 2c. Counterfactual: the dome set with another battery for the satellites the window does not name ==")
    extra_now = [s.remainingEnergy for i in range(n_worlds) for s in snaps["dome"][i].satellites
                 if s.name not in {t.name for t in snaps["named"][i].satellites}]
    print(f"  the {len(extra_now)} added satellites as logged: {sum(e < 5000 for e in extra_now)} below 5 kJ, "
          f"{sum(e >= 5000 for e in extra_now)} with 5 kJ or more, {sum(e > 50000 for e in extra_now)} above 50 kJ")
    battery_of = {"empty (0 J)": lambda e, top: 0.0,
                  "full (largest of the run)": lambda e, top: top,
                  "refilled (below 5 kJ only)": lambda e, top: top if e < 5000.0 else e}
    variants = {}
    for label in battery_of:
        worlds = []
        for i, path in enumerate(paths):
            w = ru.load_real_world(path, limit=rx.ROW_LIMIT, cpu_power_w=rho, visibility=visibility,
                                   seed=1000 + i, batteries=batteries, geometry=geometry, satellites="dome")
            named = {s.name for s in snaps["named"][i].satellites}
            sats = list(w.satellites)
            for s in sats:
                if s.name not in named:
                    s.remainingEnergy = battery_of[label](s.remainingEnergy, batteries.largest(starts[i]))
            worlds.append(SimulationSnapshot(w.minute, sats, w.jobs, w.energy_rate))
        variants[label] = worlds
    print(f"  {'rule':26s} {'C dome':>8s} {'C empty':>8s} {'worlds where empty differs from the control':>44s} {'C full':>8s} {'full - dome':>12s} {'C refilled':>11s} {'refilled - dome':>16s}")
    means = {label: {} for label in variants}
    for rule, tree in rx.ONLINE_BASELINES.items():
        P[0].tree = tree
        ctrl = [fe.evaluate_single(P[0], snap)[0] for snap in control]
        got = {label: [fe.evaluate_single(P[0], snap)[0] for snap in worlds] for label, worlds in variants.items()}
        for label in variants:
            means[label][rule] = st.fmean(got[label])
        empty, full = got["empty (0 J)"], got["full (largest of the run)"]
        refilled = got["refilled (below 5 kJ only)"]
        print(f"  {rule:26s} {st.fmean(C['dome'][rule]):8.4f} {st.fmean(empty):8.4f} "
              f"{sum(x != y for x, y in zip(empty, ctrl)):44d} {st.fmean(full):8.4f} "
              f"{st.fmean(full) - st.fmean(C['dome'][rule]):+12.4f} {st.fmean(refilled):11.4f} "
              f"{st.fmean(refilled) - st.fmean(C['dome'][rule]):+16.4f}")
    for label, by_rule in means.items():
        order = sorted(by_rule, key=by_rule.get, reverse=True)
        print(f"  {label:26s} order by mean C: " + " > ".join(order)
              + f"; best minus worst {by_rule[order[0]] - by_rule[order[-1]]:.4f}")

    print("\n== 3. Upper bounds on C for any rule (means over worlds) ==")
    print(f"  {'set':6s} {'feasible alone':>15s} {'pooled batteries':>17s} {'battery bound':>14s} "
          f"{'greedy packing':>15s} {'Most energy left':>17s} {'gap to the bound':>17s} {'gap below one job':>20s}")
    for name in SETS:
        pooled, alone = rx.online_ceiling(snaps[name])
        bounds, packs, at = [], [], 0
        for w, snap in enumerate(snaps[name]):
            bound, packed, n = diagnostic.battery_bound(snap, rx)
            bounds.append(bound / n)
            packs.append(packed / n)
            at += round(C[name][best][w] * n) >= int(bound + 1e-9)
        gap = st.fmean(bounds) - st.fmean(C[name][best])
        print(f"  {name:6s} {alone:15.4f} {pooled:17.4f} {st.fmean(bounds):14.4f} {st.fmean(packs):15.4f} "
              f"{st.fmean(C[name][best]):17.4f} {gap:17.4f} {at:20d}")
    print("  (battery bound and greedy packing: diagnostic.battery_bound; the packing ignores time and is "
          "not a schedule of the decoder; last column: worlds in which the rule is less than one job below the bound)")


if __name__ == "__main__":
    main()
