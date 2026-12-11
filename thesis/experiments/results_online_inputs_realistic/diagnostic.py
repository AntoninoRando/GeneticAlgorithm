"""Exploratory diagnostic for the decision "which inputs may a rule read under the
online decoder" (thesis/literature_notes.md, section 21).  No GP run, no test.

    python3 thesis/experiments/results_online_inputs_realistic/diagnostic.py

GENERATED data (data/realistic/worlds), real units, online decoder, estimated
transfer: never mix with other results.  All 150 worlds are used, and they are
the worlds every later experiment would use too, so nothing here is a
confirmation; hand-written rules tried here were chosen before looking at
their result, and all of them are reported.

1. Which of the 17 inputs of the planned terminal set vary at all.
2. A Python replica of detail::onlineDecode, checked against the C++ decoder
   (FitnessEvaluator.schedule) for the five hand-written rules on every world.
3. Why the best hand-written rule ("most energy left") rejects jobs:
   unavoidable for any rule, or caused by the state its earlier choices left.
4. A tighter upper bound on C for ANY rule, from the batteries of the satellites
   a job is linked to (derived here, proof in the docstring of battery_bound).
5. Hand-written rules run with the Python replica.  Only the three that read
   the time left in view use information no input carries; the others are
   controls (for one job they order the satellites as an existing rule does).
   Parameter-free rules only: nothing that switches with the size of a job.

Needs numpy and the scheduler module.
"""
import os
import statistics as st
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))

INPUTS = ["job.arrivalTime", "job.ram", "job.disk", "job.imageSize", "job.executionTime",
          "sat.elevationAngle", "sat.latency", "sat.bandwidth", "sat.completedTasks",
          "sat.cpuBusyUntil", "sat.networkBusyUntil", "sat.cpuCapacity", "sat.networkCapacity",
          "sat.energyReserved", "sat.remainingEnergy", "sat.loadRatio", "pair.transferEstimate"]
# Updated by detail::onlineDecode while it runs (fitness_evaluator.h).
LIVE = {"sat.completedTasks", "sat.cpuBusyUntil", "sat.remainingEnergy"}


def available(snap):
    """Indices of the jobs the decoder dispatches, in its order (stable by arrival)."""
    idx = [j for j, job in enumerate(snap.jobs) if job.arrivalTime <= snap.currentMinute]
    return sorted(idx, key=lambda j: snap.jobs[j].arrivalTime)


def decode(snap, score, rx, on_reject=None):
    """Python replica of detail::onlineDecode with the estimated transfer model.

    score(ctx) -> float, ctx a dict with the quantities of the pair; the job goes
    to the feasible satellite with the highest score, ties to the lowest index.
    Returns the accepted jobs as (job, satellite, start, end)."""
    sats, jobs = snap.satellites, snap.jobs
    rate = list(snap.energyPerMinute)
    battery = [s.remainingEnergy for s in sats]
    slots = [[s.cpuBusyUntil] * max(1, s.cpuSlots) for s in sats]
    done = [0] * len(sats)
    accepted = []
    for j in available(snap):
        job, now, delays = jobs[j], float(jobs[j].arrivalTime), jobs[j].linkDelays
        best, state = None, []
        for k, s in enumerate(sats):
            d = rx.pair_duration(job, s, delays)
            if d is None:
                continue
            slot = min(range(len(slots[k])), key=lambda i: slots[k][i])   # first minimum
            start = max(now, slots[k][slot])
            end = start + d
            cost = job.energy if job.energy > 0 else (rate[k] if rate else 1.0) * d
            ok_sunset = end <= s.operationalUntil
            ok_deadline = not (job.deadline > 0 and end - now > job.deadline)
            ok_energy = cost <= battery[k]
            state.append((k, d, start, cost, ok_sunset, ok_deadline, ok_energy))
            if not (ok_sunset and ok_deadline and ok_energy):
                continue
            v = score(dict(job=job, sat=s, k=k, now=now, start=start, end=end, d=d, cost=cost,
                           battery=battery[k], done=done[k],
                           slack=(job.deadline - (end - now)) if job.deadline > 0 else float("inf"),
                           view_left=s.operationalUntil - end))
            v = float("-inf") if v != v else v
            if best is None or v > best[0]:
                best = (v, k, slot, start, end, cost)
        if best is None:
            if on_reject:
                on_reject(j, state)
            continue
        _, k, slot, start, end, cost = best
        accepted.append((j, k, start, end))
        slots[k][slot] = end
        battery[k] -= cost
        done[k] += 1
    return accepted


def alone(snap, job, s, k, rx):
    """(duration, cost, feasible) of the pair on the IDLE satellite with its initial
    battery: the test of rx.online_ceiling."""
    d = rx.pair_duration(job, s, job.linkDelays)
    if d is None:
        return None
    rate = list(snap.energyPerMinute)
    cost = job.energy if job.energy > 0 else (rate[k] if rate else 1.0) * d
    end = max(job.arrivalTime, s.cpuBusyUntil) + d
    sunset = end <= s.operationalUntil
    deadline = job.deadline <= 0 or end - job.arrivalTime <= job.deadline
    energy = cost <= s.remainingEnergy
    return d, cost, sunset, deadline, energy


def battery_bound(snap, rx):
    """Upper bound on the number of jobs ANY schedule of the online decoder accepts.

    Let N(j) be the satellites that could run job j alone (alone()), eps_j its
    energy there (the smallest over N(j) if it depends on the satellite; in this
    data it does not) and B_s the initial battery.  Take any v_s >= 0.  A schedule
    accepts job j on some s in N(j) (a job accepted on a busier satellite is also
    feasible alone there), and 1 <= max(0, 1 - eps_j v_s) + eps_j v_s.  Summing
    over the accepted jobs, with sum of eps_j on s at most B_s:

        accepted <= sum_j max(0, 1 - eps_j * min_{s in N(j)} v_s) + sum_s B_s v_s.

    Every v gives a valid bound; this function lowers it by a search (uniform v,
    then one coordinate at a time), so the result is valid but not necessarily
    the best such bound.  Time contention is ignored.  The argument never uses
    that the decoder accepts every feasible job, so the bound also holds for a
    scheduler that may refuse jobs.  Derived here, not from a paper (it is weak
    duality for the fractional packing problem).
    Also returns a time-free greedy packing (smallest job first, to the linked
    satellite with most battery left that fits): not a schedule of the decoder,
    only a sign of how tight the bound is for the time-free problem."""
    sats = snap.satellites
    idx = available(snap)
    eps, mask = [], []
    for j in idx:
        row, cost = [False] * len(sats), None
        for k, s in enumerate(sats):
            a = alone(snap, snap.jobs[j], s, k, rx)
            if a and a[2] and a[3] and a[4]:
                row[k], cost = True, a[1] if cost is None else min(cost, a[1])
        if cost is not None:
            eps.append(cost)
            mask.append(row)
    if not eps:
        return 0.0, 0, len(idx)
    eps, mask = np.array(eps), np.array(mask)
    cap = np.array([max(s.remainingEnergy, 0.0) for s in sats])

    def value(v):
        low = np.where(mask, v[None, :], np.inf).min(axis=1)
        return np.maximum(0.0, 1.0 - eps * low).sum() + float(cap @ v)

    points = np.concatenate(([0.0], 1.0 / eps))
    v = np.full(len(sats), min(points, key=lambda x: value(np.full(len(sats), x))))
    best = value(v)
    for _ in range(6):
        improved = False
        for k in range(len(sats)):
            for x in points:
                trial = v.copy()
                trial[k] = x
                t = value(trial)
                if t < best - 1e-9:
                    best, v, improved = t, trial, True
        if not improved:
            break
    left, packed = cap.copy(), 0
    for i in np.argsort(eps, kind="stable"):
        fits = [k for k in range(len(sats)) if mask[i, k] and eps[i] <= left[k]]
        if fits:
            k = max(fits, key=lambda q: left[q])
            left[k] -= eps[i]
            packed += 1
    return min(best, float(len(eps))), packed, len(idx)


def main():
    import run_experiments as rx
    os.environ[rx.WORLDS_DIR_ENV] = "data/realistic/worlds"
    os.environ[rx.REAL_UNITS_ENV] = "1"
    os.environ[rx.SATELLITES_ENV] = "named"     # this script is about the default set
    import scheduler
    from scheduler import FitnessEvaluator, SchedulerGP

    snaps = rx.load_all_worlds()[0]
    print(f"GENERATED data, real units, online decoder, estimated transfer; {len(snaps)} worlds; "
          f"scheduler build {scheduler.build_type}\n")

    # ── 1. Which inputs vary ────────────────────────────────────────────────
    print("== 1. Inputs of the planned terminal set (17): in how many worlds does the value differ "
          "between jobs / between satellites at the start ==")

    def static(name, snap):
        kind, field = name.split(".")
        if kind == "job":
            return {getattr(snap.jobs[j], field) for j in available(snap)}
        if name == "sat.loadRatio":
            return {(len(s.tasks) / s.cpuCapacity) if s.cpuCapacity else 0.0 for s in snap.satellites}
        if kind == "sat":
            return {getattr(s, field) for s in snap.satellites}
        return {rx.pair_duration(snap.jobs[j], s) for j in available(snap) for s in snap.satellites}
    dead = []
    for name in INPUTS:
        varies = sum(len(static(name, snap)) > 1 for snap in snaps)
        live = name in LIVE
        if varies == 0 and not live:
            dead.append(name)
        print(f"  {name:24s} varies in {varies:3d} of {len(snaps)} worlds"
              + ("; updated while decoding" if live else "")
              + ("   <- constant: carries no information" if varies == 0 and not live else ""))
    print(f"  constant inputs: {len(dead)} of {len(INPUTS)} ({', '.join(dead)})")
    print("  not exposed by any input: Job.deadline, Job.energy, Satellite.operationalUntil (sunset), "
          "Satellite.cpuSlots")

    # ── 2. The replica against the C++ decoder ──────────────────────────────
    fe = FitnessEvaluator(rx.REG)
    fe.estimatedTransfer, fe.onlineDecoder = True, True
    holder = SchedulerGP([], [], seed=0)
    holder.initialize(populationSize=2, maxDepth=3, hoistRate=0.0)
    P = holder.getPopulation()
    replicas = {
        "First feasible satellite": lambda c: 0.0,
        "Earliest start": lambda c: -c["start"],
        "Least-loaded satellite": lambda c: -c["done"],
        "Most energy left": lambda c: c["battery"],
        "Fastest link": lambda c: -c["d"],
    }
    print("\n== 2. Python replica of the online decoder against the C++ one ==")
    worst = 0.0
    for name, tree in rx.ONLINE_BASELINES.items():
        P[0].tree = tree
        same = 0
        for snap in snaps:
            ref = [(int(a), int(b), float(c), float(d)) for a, b, c, d in fe.schedule(P[0], snap)]
            got = decode(snap, replicas[name], rx)
            if [(a, b) for a, b, _, _ in ref] == [(a, b) for a, b, _, _ in got]:
                same += 1
                worst = max([worst] + [abs(x[2] - y[2]) + abs(x[3] - y[3]) for x, y in zip(ref, got)])
        print(f"  {name:26s} same jobs on the same satellites in {same} of {len(snaps)} worlds")
        assert same == len(snaps), f"the replica differs from the C++ decoder for {name}"
    print(f"  largest difference in a start or end time: {worst:.2e}")

    # ── 3. Why "most energy left" rejects jobs ──────────────────────────────
    print("\n== 3. Rejections of 'Most energy left' (the best hand-written rule), all worlds ==")
    tally, total, n_acc = {}, 0, 0
    for snap in snaps:
        def on_reject(j, state, snap=snap):
            job = snap.jobs[j]
            if not state:
                tally["no satellite with a link"] = tally.get("no satellite with a link", 0) + 1
                return
            idle = {k: alone(snap, job, snap.satellites[k], k, rx) for k, *_ in state}
            ok = [k for k, a in idle.items() if a[2] and a[3] and a[4]]
            if not ok:
                fails = [("deadline" if not a[3] else "battery" if not a[4] else "sunset or entry")
                         for a in idle.values()]
                key = ("unavoidable: " + fails[0] + " on every linked satellite"
                       if len(set(fails)) == 1 else "unavoidable: several causes")
            else:
                energy = wait = 0
                for k, d, start, cost, ok_s, ok_d, ok_e in state:
                    if k in ok:
                        energy += not ok_e
                        wait += not (ok_s and ok_d)
                key = ("avoidable in principle: battery used up by earlier jobs" if wait == 0 else
                       "avoidable in principle: waiting for a slot" if energy == 0 else
                       "avoidable in principle: both")
            tally[key] = tally.get(key, 0) + 1
        n_acc += len(decode(snap, replicas["Most energy left"], rx, on_reject))
        total += len(available(snap))
    print(f"  jobs {total}; accepted {n_acc} ({n_acc / total:.4f} pooled); rejected {total - n_acc}")
    for key in sorted(tally):
        print(f"  {key:58s} {tally[key]:5d}  {tally[key] / total:.4f} of the jobs")
    print("  ('unavoidable': no satellite could run the job even idle and with its initial battery; "
          "'avoidable in principle': some satellite could have, alone)")

    # ── 4. A tighter upper bound ────────────────────────────────────────────
    print("\n== 4. Upper bounds on C for any rule (mean over worlds of each world's value) ==")
    bound, packed, rule_c = [], [], []
    for snap in snaps:
        b, p, n = battery_bound(snap, rx)
        bound.append(b / n)
        packed.append(p / n)
        rule_c.append(len(decode(snap, replicas["Most energy left"], rx)) / n)
    pooled, alone_share = rx.online_ceiling(snaps)
    print(f"  feasible on some satellite alone                              {alone_share:.4f}")
    print(f"  pooled batteries (rx.online_ceiling, the thesis table)         {pooled:.4f}")
    print(f"  batteries of the satellites each job is linked to (new)       {st.fmean(bound):.4f}")
    print(f"  time-free greedy packing (not a schedule; tightness check)    {st.fmean(packed):.4f}")
    print(f"  'Most energy left'                                            {st.fmean(rule_c):.4f}")
    gap = [b - c for b, c in zip(bound, rule_c)]
    print(f"  new bound minus 'Most energy left': mean {st.fmean(gap):.4f}, median {st.median(gap):.4f}, "
          f"max {max(gap):.4f}; worlds where the rule reaches the new bound (within 1e-9): "
          f"{sum(g < 1e-9 for g in gap)} of {len(gap)}; worlds with a gap of at least one job: "
          f"{sum(g * len(available(s)) >= 1 - 1e-9 for g, s in zip(gap, snaps))}")

    # ── 5. Hand-written rules reading quantities no input exposes ───────────
    print("\n== 5. Hand-written rules, Python replica (exploratory; all rules tried are listed; "
          "parameter-free rules only) ==")
    candidates = {
        "Most energy left (reference, expressible today)": replicas["Most energy left"],
        "Least energy left that fits (control, expressible today)": lambda c: -c["battery"],
        "Largest slack (control: = earliest completion)": lambda c: c["slack"],
        "NEW INFO: least time left in view first": lambda c: -c["view_left"],
        "NEW INFO: most time left in view first": lambda c: c["view_left"],
        "NEW INFO: most energy per time left in view": lambda c: c["battery"] / max(c["view_left"] + c["d"], 1e-9),
        "Energy left after the job / job energy (control: = most energy left)": lambda c: (c["battery"] - c["cost"]) / c["cost"],
    }
    ref = None
    print(f"  {'rule':68s} {'mean C':>7s}  worlds above / equal / below the reference   mean diff")
    for name, score in candidates.items():
        cs = [len(decode(snap, score, rx)) / len(available(snap)) for snap in snaps]
        if ref is None:
            ref = cs
        diffs = [a - b for a, b in zip(cs, ref)]
        print(f"  {name:68s} {st.fmean(cs):7.4f}  {sum(d > 1e-12 for d in diffs):5d} / "
              f"{sum(abs(d) <= 1e-12 for d in diffs):3d} / {sum(d < -1e-12 for d in diffs):3d}"
              f"                     {st.fmean(diffs):+.4f}")
    sets = 0
    for snap in snaps:
        horizon = max(snap.jobs[j].arrivalTime for j in available(snap))
        sets += sum(s.operationalUntil <= horizon for s in snap.satellites)
    print(f"  satellites that leave the view before the last arrival of their world: {sets} of "
          f"{sum(len(s.satellites) for s in snaps)}")


if __name__ == "__main__":
    main()
