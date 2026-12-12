"""Leakage audit of every input of the default loader on data/simulated (read-only).

Backs thesis/literature_notes.md section 25.  The same question, criterion and
measure as section 20 (thesis/experiments/results_noprofile_realistic/
leak_audit.py), applied to the third data source, data/simulated/worlds
(SIMULATOR/main.py, run by data_processing/simulator_runs):

  For each input a rule may read, as the default loader builds it
  (main.load_world: data_processing/data_factory.py, first ROW_LIMIT rows),
  how well does its value reveal the outcome of the simulator run that wrote
  the log?
    * job inputs: completed vs rejected task (Status of the row);
    * satellite inputs: satellite with at least one completed row in the
      world's first ROW_LIMIT rows vs a satellite with none.

Measure: AUC = P(value of a positive > value of a negative) + 0.5 P(=), the
positive being the completed task or the satellite with a completed row (the
direction of sections 12, 20 and 22; 0.5 = the value says nothing about the
outcome).  Reported pooled over all worlds (as section 20) and per world (a
rule ranks within one world): median, quartiles and the number of worlds that
have both kinds of item.  The AUC does not decide legitimacy; how the value is
built does (section 20).  The script therefore also measures the parts of the
construction that the text explains:

  * the CPU demand d_cpu of every row, rebuilt from the row (completed rows:
    logged execution time minus time in queue minus the downlink or NET time
    of SIMULATOR/simulation.py TaskAssignment; rejected rows: the logged
    execution time, which is d_cpu), checked against Energy_CPU = rho_run *
    d_cpu (one rho per run: C_sen is drawn once per process); and the AUC
    of the rebuilt demand, which is known on arrival;
  * the battery logged on rejected rows against the batteries the same
    server logs on its completed rows of the same run (the simulator never
    recharges, so the end-of-run battery is the run's lowest).

data/realistic/worlds is printed apart, as a reference with the same code
(per-world AUCs were not computed in section 20); the two sources are never
pooled.  Descriptive: no test, no interval.

    python3 thesis/experiments/leak_audit_simulated/leak_audit.py [--data-root DIR] \
        > thesis/experiments/leak_audit_simulated/leak_audit_output.txt

--data-root is the folder holding data/ (default: the repository root).
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import csv
import io
import json
import hashlib
import os
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "thesis" / "experiments"))

ROW_LIMIT = 100  # run_experiments.ROW_LIMIT and main.py's default --csv-row-limit

JOB = ["arrivalTime", "ram", "disk", "imageSize", "executionTime", "transferTime",
       "numberOfHops", "pair.transferEstimate"]
SAT = ["elevationAngle", "latency", "bandwidth", "cpuCapacity", "networkCapacity",
       "remainingEnergy", "loadRatio", "completedTasks", "cpuBusyUntil",
       "networkBusyUntil", "energyReserved"]
# SIMULATOR/config.json5 (the base config of data/simulated, report.json: no
# overrides): Bandwidth_to_GU_Bps and available_bandwidth.min (MB/s).
BANDWIDTH_TO_GU_BPS = 35_000_000.0
NET_MB_PER_S = 2150.0
NET_MB_PER_S_MAX = 3125.0  # available_bandwidth.max: the fastest link the topology draws


def auc(pos, neg):
    """P(p > n) + P(p = n) / 2 over all pairs, by ranks (ties averaged)."""
    n1, n0 = len(pos), len(neg)
    if not n1 or not n0:
        return None
    allv = sorted([(v, 1) for v in pos] + [(v, 0) for v in neg])
    r1, i = 0.0, 0
    while i < len(allv):
        j = i
        while j + 1 < len(allv) and allv[j + 1][0] == allv[i][0]:
            j += 1
        avg = (i + j) / 2 + 1
        r1 += avg * sum(1 for k in range(i, j + 1) if allv[k][1] == 1)
        i = j + 1
    return (r1 - n1 * (n1 + 1) / 2) / (n1 * n0)


def quartiles(values):
    if len(values) < 2:
        return (values[0], values[0], values[0]) if values else (None, None, None)
    q = statistics.quantiles(values, n=4, method="inclusive")
    return q[0], statistics.median(values), q[2]


def fmt(x, nd=3):
    return "  n/a" if x is None else f"{x:.{nd}f}"


def number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def read_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))[:ROW_LIMIT]


def pair_estimate_mean(job, sats):
    """pair.transferEstimate (registry.h) averaged over the world's satellites:
    payload / linkRate + linkDelay.  For one satellite it is an increasing
    affine function of the job's payload, so its within-world ranking of jobs
    is the same for every satellite."""
    vals = [job.payload / s.linkRate + max(0.0, job.linkDelay) for s in sats if s.linkRate > 0]
    return sum(vals) / len(vals) if vals else 0.0


def audit(label, folder, rebuild_demand):
    import main
    from data_processing.csv_preprocessing import load_world_paths
    import world_split

    paths = [str(p) for p in load_world_paths(folder)]
    print(f"\n== {label} ({folder})")
    if not paths:
        print("   not on this machine")
        return
    runs = world_split.world_runs(paths)
    jv = {f: {1: [], 0: []} for f in JOB}
    sv = {f: {1: [], 0: []} for f in SAT}
    jw = {f: [] for f in JOB}
    sw = {f: [] for f in SAT}
    raw_exec = {1: [], 0: []}
    raw_exec_w = []
    status = collections.Counter()
    nsat = {1: 0, 0: 0}
    sat_worlds = 0
    in_queue = 0
    # for the construction checks
    demand = {1: [], 0: []}
    demand_w = []
    ratio_by_run = collections.defaultdict(list)
    extra = []  # logged execution time minus rebuilt demand, completed rows
    extra_share = []  # same, as a share of the logged execution time
    batt_rows = []  # (run, server, status, battery)
    kept = []  # per world, for the counterfactuals below
    names_rejected_only = 0
    mid_marks = {1: 0, 0: 0}
    elev45 = {1: 0, 0: 0}
    zero_transfer = {1: 0, 0: 0}
    hops_one = {1: 0, 0: 0}
    for wi, path in enumerate(paths):
        rows = read_rows(path)
        with contextlib.redirect_stdout(io.StringIO()):  # the loader prints progress
            sats, jobs, _minute, _rate = main.load_world(path, ROW_LIMIT, wi, None)
        if len(jobs) != len(rows):
            raise SystemExit(f"{path}: {len(jobs)} jobs for {len(rows)} rows")
        labels = []
        for r in rows:
            s = r["Status"]
            status[s] += 1
            in_queue += s == "In Queue"
            labels.append(1 if s == "Completed" else 0)
        values = {}
        for f in JOB:
            if f == "pair.transferEstimate":
                values[f] = [round(pair_estimate_mean(j, sats), 9) for j in jobs]
            else:
                values[f] = [round(float(getattr(j, f)), 9) for j in jobs]
        for f in JOB:
            pos = [v for v, l in zip(values[f], labels) if l == 1]
            neg = [v for v, l in zip(values[f], labels) if l == 0]
            jv[f][1] += pos
            jv[f][0] += neg
            a = auc(pos, neg)
            if a is not None:
                jw[f].append(a)
        # markers on the loaded job values
        mids = {3.5, 8.0, 12.0}
        for j, l in zip(jobs, labels):
            mid_marks[l] += round(j.ram, 9) in mids
            zero_transfer[l] += j.transferTime == 1  # the bottom of the 1..8 rescaling
            hops_one[l] += j.numberOfHops == 1
        # raw logged execution time (source_profile.py's measure)
        rpos = [number(r["Execution time"]) for r, l in zip(rows, labels) if l == 1]
        rneg = [number(r["Execution time"]) for r, l in zip(rows, labels) if l == 0]
        raw_exec[1] += rpos
        raw_exec[0] += rneg
        a = auc(rpos, rneg)
        if a is not None:
            raw_exec_w.append(a)
        if rebuild_demand:
            dpos, dneg = [], []
            drows = []
            for r, l in zip(rows, labels):
                e = number(r["Execution time"])
                img = number(r["Image_Size_MB"]) or 0.0
                if l == 0:
                    drows.append(e)
                if l == 1:
                    tq = number(r["Time in queue"]) or 0.0
                    if r["Task Type"] == "CPU_and_Data_Intensive":
                        tail = img / NET_MB_PER_S
                    else:
                        tail = img * (1024 ** 2) / BANDWIDTH_TO_GU_BPS
                    d = e - tq - tail
                    drows.append(d)
                    dpos.append(d)
                    extra.append(e - d)
                    extra_share.append((e - d) / e if e > 0 else 0.0)
                    ecpu = number(r["Energy_CPU [J]"])
                    if ecpu and d > 0:
                        ratio_by_run[runs[wi]].append(ecpu / d)
                else:
                    dneg.append(e)
                bat = number(r["Remaining_energy [J]"])
                batt_rows.append((runs[wi], r["Server Name"].strip(), l, bat))
            demand[1] += dpos
            demand[0] += dneg
            a = auc(dpos, dneg)
            if a is not None:
                demand_w.append(a)
        # satellites
        comp = collections.Counter(r["Server Name"].strip() for r in rows if r["Status"] == "Completed")
        slab = [1 if comp[s.name] > 0 else 0 for s in sats]
        if rebuild_demand:
            kept.append({"path": path, "rows": rows, "labels": labels, "demand": drows,
                         "loaded_exec": [j.executionTime for j in jobs], "run": runs[wi],
                         "sats": [s.name for s in sats], "slab": slab})
        names_rejected_only += sum(1 for l in slab if l == 0)
        for l in slab:
            nsat[l] += 1
        if 0 < sum(slab) < len(slab):
            sat_worlds += 1
        for s, l in zip(sats, slab):
            elev45[l] += round(s.elevationAngle, 9) == 45.0
        for f in SAT:
            if f == "loadRatio":  # registry.h: tasks.size() / cpuCapacity
                vals = [round(len(s.tasks) / s.cpuCapacity, 9) if s.cpuCapacity > 0 else 0.0
                        for s in sats]
            else:
                vals = [round(float(getattr(s, f)), 9) for s in sats]
            pos = [v for v, l in zip(vals, slab) if l == 1]
            neg = [v for v, l in zip(vals, slab) if l == 0]
            sv[f][1] += pos
            sv[f][0] += neg
            a = auc(pos, neg)
            if a is not None:
                sw[f].append(a)

    nj1, nj0 = len(jv["ram"][1]), len(jv["ram"][0])
    print(f"   {len(paths)} worlds, first {ROW_LIMIT} rows each: {nj1 + nj0} tasks ({nj1} completed, "
          f"{nj0} rejected; statuses {dict(status)}); {nsat[1] + nsat[0]} satellites "
          f"({nsat[1]} with a completed row, {nsat[0]} without); worlds with both kinds of task "
          f"{len(jw['ram'])}, of satellite {sat_worlds}")
    print("   input                     pooled AUC   per world: median [Q1, Q3]   worlds   worlds AUC>0.5 / =0.5 / <0.5")

    def line(name, pooled, per):
        q1, med, q3 = quartiles(per)
        gt = sum(1 for a in per if a > 0.5 + 1e-12)
        eq = sum(1 for a in per if abs(a - 0.5) <= 1e-12)
        lt = len(per) - gt - eq
        print(f"   {name:25s} {fmt(pooled)}        {fmt(med)} [{fmt(q1)}, {fmt(q3)}]        "
              f"{len(per):3d}      {gt}/{eq}/{lt}")

    for f in JOB:
        line(f if f.startswith("pair.") else f"job.{f}", auc(jv[f][1], jv[f][0]), jw[f])
    line("(logged Execution time)", auc(raw_exec[1], raw_exec[0]), raw_exec_w)
    for f in SAT:
        line(f"sat.{f}", auc(sv[f][1], sv[f][0]), sw[f])

    print("   markers on the loaded values:")
    print(f"     job.ram at its type's midpoint (3.5, 8, 12): {mid_marks[0]}/{nj0} rejected, "
          f"{mid_marks[1]}/{nj1} completed")
    print(f"     job.transferTime at the bottom of its range (1): {zero_transfer[0]}/{nj0} rejected, "
          f"{zero_transfer[1]}/{nj1} completed")
    print(f"     job.numberOfHops = 1: {hops_one[0]}/{nj0} rejected, {hops_one[1]}/{nj1} completed")
    print(f"     sat.elevationAngle = 45.0: {elev45[0]}/{nsat[0]} satellites without a completed row, "
          f"{elev45[1]}/{nsat[1]} with one")
    const = [f for f in SAT if len(set(sv[f][1] + sv[f][0])) == 1]
    print(f"     satellite inputs with one value in every world: "
          f"{', '.join(f'sat.{f} = {sv[f][1][0] if sv[f][1] else sv[f][0][0]:g}' for f in const)}")
    print(f"     rows with status 'In Queue': {in_queue}")

    if not rebuild_demand:
        return
    print("   construction checks (SIMULATOR/simulation.py TaskAssignment, SIMULATOR/main.py log writer):")
    for run in sorted(ratio_by_run):
        rs = ratio_by_run[run]
        print(f"     run {run}: Energy_CPU / rebuilt demand on {len(rs)} completed rows: "
              f"min {min(rs):.6g}, max {max(rs):.6g} (relative spread {(max(rs) - min(rs)) / max(rs):.2e})")
    q1, med, q3 = quartiles(extra)
    s1, smed, s3 = quartiles(extra_share)
    print(f"     completed rows, logged execution time minus demand (queue wait + downlink/NET): "
          f"median {med:.4g} s [Q1 {q1:.4g}, Q3 {q3:.4g}]; as a share of the logged value "
          f"median {smed:.3f} [{s1:.3f}, {s3:.3f}]")
    print(f"     demand median: completed {statistics.median(demand[1]):.4g} s, rejected "
          f"{statistics.median(demand[0]):.4g} s; logged execution time median: completed "
          f"{statistics.median(raw_exec[1]):.4g} s, rejected {statistics.median(raw_exec[0]):.4g} s")
    q1, med, q3 = quartiles(demand_w)
    print(f"     AUC of the rebuilt demand (known on arrival): pooled {fmt(auc(demand[1], demand[0]))}, "
          f"per world median {fmt(med)} [{fmt(q1)}, {fmt(q3)}] over {len(demand_w)} worlds")
    # battery on rejected rows vs the same server's completed rows in the same run
    by_server = collections.defaultdict(list)
    for run, srv, l, bat in batt_rows:
        if l == 1 and bat is not None:
            by_server[(run, srv)].append(bat)
    below = equal_or_below = with_completed = 0
    rej_bats, comp_bats = [], []
    for run, srv, l, bat in batt_rows:
        if bat is None:
            continue
        (comp_bats if l == 1 else rej_bats).append(bat)
        if l == 0 and (run, srv) in by_server:
            with_completed += 1
            equal_or_below += bat <= min(by_server[(run, srv)]) + 1e-9
    print(f"     rejected rows whose server also has completed rows in the run (audited rows): "
          f"{with_completed} of {len(rej_bats)}; of these, battery <= every battery the server logs "
          f"on its completed rows: {equal_or_below}")
    print(f"     logged battery median: completed rows {statistics.median(comp_bats):.1f} J, "
          f"rejected rows {statistics.median(rej_bats):.1f} J")
    sat_e = {1: [], 0: []}
    for wi, path in enumerate(paths):
        rows = read_rows(path)
        per = collections.defaultdict(list)
        comp = set()
        for r in rows:
            b = number(r["Remaining_energy [J]"])
            if b is not None:
                per[r["Server Name"].strip()].append(b)
            if r["Status"] == "Completed":
                comp.add(r["Server Name"].strip())
        for srv, bs in per.items():
            sat_e[1 if srv in comp else 0].append(sum(bs) / len(bs))
    print(f"     mean logged battery per satellite and world (what sat.remainingEnergy rescales): "
          f"median {statistics.median(sat_e[1]):.1f} J with a completed row, "
          f"{statistics.median(sat_e[0]):.1f} J without")
    counterfactuals(kept)


def counterfactuals(kept):
    """What the leaky inputs would read if the log held only decision-time values."""
    from data_processing.data_factory import create_jobs_from_csv
    import tempfile

    print("   counterfactuals (no GP run; values only):")
    # (E) Execution time := the rebuilt CPU demand on every row, through the loader.
    changed = total = 0
    cf_w, cf_pos, cf_neg = [], [], []
    with tempfile.TemporaryDirectory() as tmp:
        for k, world in enumerate(kept):
            out = Path(tmp) / f"w{k}.csv"
            with open(world["path"], newline="", encoding="utf-8-sig") as handle:
                header = next(csv.reader(handle))
            with open(out, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=header)
                writer.writeheader()
                for r, d in zip(world["rows"], world["demand"]):
                    row = dict(r)
                    row["Execution time"] = repr(d)
                    writer.writerow(row)
            with contextlib.redirect_stdout(io.StringIO()):
                jobs = create_jobs_from_csv(str(out), limit=ROW_LIMIT, random_sample=False)
            new = [j.executionTime for j in jobs]
            changed += sum(a != b for a, b in zip(new, world["loaded_exec"]))
            total += len(new)
            pos = [v for v, l in zip(new, world["labels"]) if l == 1]
            neg = [v for v, l in zip(new, world["labels"]) if l == 0]
            cf_pos += pos
            cf_neg += neg
            a = auc(pos, neg)
            if a is not None:
                cf_w.append(a)
    q1, med, q3 = quartiles(cf_w)
    print(f"     (E) Execution time := CPU demand: job.executionTime changes for {changed} of {total} "
          f"jobs; AUC pooled {fmt(auc(cf_pos, cf_neg))}, per world median {fmt(med)} "
          f"[{fmt(q1)}, {fmt(q3)}] over {len(cf_w)} worlds")
    # Demand and image size within task type (pooled; the type mix differs by status).
    by_type = collections.defaultdict(lambda: {"d": {1: [], 0: []}, "img": {1: [], 0: []}})
    for world in kept:
        for r, l, d in zip(world["rows"], world["labels"], world["demand"]):
            t = r["Task Type"]
            by_type[t]["d"][l].append(d)
            by_type[t]["img"][l].append(number(r["Image_Size_MB"]))
    for t in sorted(by_type):
        v = by_type[t]
        print(f"     {t}: {len(v['d'][1])} completed, {len(v['d'][0])} rejected; within-type pooled AUC "
              f"of the demand {fmt(auc(v['d'][1], v['d'][0]))}, of the logged image size "
              f"{fmt(auc(v['img'][1], v['img'][0]))}; median demand {statistics.median(v['d'][1]):.4g} s "
              f"completed, {statistics.median(v['d'][0]) if v['d'][0] else float('nan'):.4g} s rejected")
    # Slack of the simulator's deadline D_r = 1.1 (d_cpu + size / 2150 MB/s)
    # (SIMULATOR/simulation.py generate_tasks), the deadline its filter tests.
    slack = {1: [], 0: []}
    for world in kept:
        for r, l, d in zip(world["rows"], world["labels"], world["demand"]):
            img = number(r["Image_Size_MB"]) or 0.0
            slack[l].append(0.1 * (d + img / NET_MB_PER_S))
    print(f"     slack 0.1 (d_cpu + size/2150) of the simulator's deadline: median "
          f"{statistics.median(slack[1]) * 1e3:.3g} ms completed, {statistics.median(slack[0]) * 1e3:.3g} ms "
          f"rejected; AUC {fmt(auc(slack[1], slack[0]))}")
    # The filter's own margin (simulation.py lines 330-362, 593): a neighbour passes
    # if waits + d + size/bw + (size/bw + latency) < 1.1 (d + size/2150), so the
    # margin is 0.1 d + 1.1 size/2150 - 2 size/bw - latency - waits.  Best case for
    # the task: bw = 3125 MB/s (available_bandwidth.max), no wait, no latency.  A
    # negative best-case margin means no neighbour can pass, whatever the state.
    margin = collections.defaultdict(lambda: {1: [], 0: []})
    for world in kept:
        for r, l, d in zip(world["rows"], world["labels"], world["demand"]):
            img = number(r["Image_Size_MB"]) or 0.0
            margin[r["Task Type"]][l].append(0.1 * d + 1.1 * img / NET_MB_PER_S - 2.0 * img / NET_MB_PER_S_MAX)
    for t in sorted(margin):
        m = margin[t]
        neg1 = sum(1 for v in m[1] if v < 0)
        neg0 = sum(1 for v in m[0] if v < 0)
        med0 = f"{statistics.median(m[0]) * 1e3:.3g}" if m[0] else "n/a"
        print(f"     {t}: best-case margin of the filter < 0 for {neg0}/{len(m[0])} rejected, "
              f"{neg1}/{len(m[1])} completed; median {med0} ms rejected, "
              f"{statistics.median(m[1]) * 1e3:.3g} ms completed")
    # (B) Battery at the window's start, from the past only: the lowest battery the
    # satellite logged on a completed row of the same run that ended before the
    # world's first arrival (the simulator never recharges), else the run's
    # initial energy (report.json scenario.initial_energy).
    report = json.loads((Path(kept[0]["path"]).parent.parent / "report.json").read_text(encoding="utf-8"))
    initial = float(report["scenario"]["initial_energy"])
    done = collections.defaultdict(list)  # (run, server) -> [(end time, battery)]
    for world in kept:
        for r, l in zip(world["rows"], world["labels"]):
            if l == 1:
                done[(world["run"], r["Server Name"].strip())].append(
                    (number(r["End Time"]), number(r["Remaining_energy [J]"])))
    b_w, b_pos, b_neg, fallback = [], [], [], 0
    h_w, h_pos, h_neg = [], [], []  # satellites with an earlier completion only
    fb = {1: 0, 0: 0}
    one_negative = 0
    for world in kept:
        t0 = min(number(r["Arrival Time (System)"]) for r in world["rows"])
        vals = []
        for name in world["sats"]:
            past = [b for end, b in done[(world["run"], name)] if end is not None and end < t0]
            if past:
                vals.append(min(past))
            else:
                vals.append(initial)
                fallback += 1
        hist = [bool([1 for end, _ in done[(world["run"], name)] if end is not None and end < t0])
                for name in world["sats"]]
        for hst, l in zip(hist, world["slab"]):
            fb[l] += not hst
        one_negative += sum(1 for l in world["slab"] if l == 0) == 1 and 1 in world["slab"]
        hp = [v for v, l, hst in zip(vals, world["slab"], hist) if l == 1 and hst]
        hn = [v for v, l, hst in zip(vals, world["slab"], hist) if l == 0 and hst]
        h_pos += hp
        h_neg += hn
        a = auc(hp, hn)
        if a is not None:
            h_w.append(a)
        pos = [v for v, l in zip(vals, world["slab"]) if l == 1]
        neg = [v for v, l in zip(vals, world["slab"]) if l == 0]
        b_pos += pos
        b_neg += neg
        a = auc(pos, neg)
        if a is not None:
            b_w.append(a)
        world["battery"] = dict(zip(world["sats"], vals))
    q1, med, q3 = quartiles(b_w)
    print(f"     (B) battery at the window's start, rebuilt from earlier completions ({fallback} satellites "
          f"with none get the initial {initial:g} J): AUC with vs without a completed row pooled "
          f"{fmt(auc(b_pos, b_neg))}, per world median {fmt(med)} [{fmt(q1)}, {fmt(q3)}] over "
          f"{len(b_w)} worlds; median {statistics.median(b_pos):.1f} J with, {statistics.median(b_neg):.1f} J without")
    print(f"       fall-back (no earlier completion) for {fb[0]} of the satellites without a completed row "
          f"and {fb[1]} of those with one; worlds with exactly one satellite without a completed row: "
          f"{one_negative} of {len(b_w)}")
    q1, med, q3 = quartiles(h_w)
    print(f"       satellites with an earlier completion only: AUC pooled {fmt(auc(h_pos, h_neg))} "
          f"({len(h_pos)} with, {len(h_neg)} without), per world median {fmt(med)} [{fmt(q1)}, {fmt(q3)}] "
          f"over {len(h_w)} worlds")
    rule_scores(kept)


def rule_scores(kept):
    """The hand-written rules (run_experiments.BASELINES and formula_test.FAIR_BASELINES)
    on every world as logged (O) and with the marks removed: E (Execution time :=
    CPU demand), B (every row of a satellite logs its battery at the window's
    start, so the loader's mean is that value), T (every row's transfer time :=
    0, the rejected-row value: the decoder's duration then carries no logged
    transfer; a change of distribution for every rule, like the control of
    literature_notes.md section 20), EBT (all three).  Default loader and
    the decoder options of main.default_config(); world seed 1000 + index, the
    same in every variant, so the variants differ only in the rewritten columns.
    Descriptive: one data set, no test.  B also changes the decoder's energy
    budget, for every rule, and T every job's duration."""
    import scheduler
    import main
    import formula_io
    import formula_test
    import run_experiments as rx
    import tempfile

    names = [t.name for t in scheduler.buildTerminalRegistry()]
    rules = {name: formula_io.from_node(node, names) for name, node in rx.BASELINES.items()}
    rules.update(formula_test.FAIR_BASELINES)
    config = main.default_config()
    evaluator = main.make_fitness_evaluator(
        track_busy_until=bool(config.get("track_busy_until")),
        earliest_free_tie_break=bool(config.get("earliest_free_tie_break")),
        estimated_transfer=bool(config.get("estimated_transfer")))
    gp = scheduler.SchedulerGP([], [], seed=1)
    gp.initialize(populationSize=2, maxDepth=2)
    holder = gp.getPopulation()[0]
    variants = ("O", "E", "B", "T", "EBT")
    scores = {v: {name: [] for name in rules} for v in variants}
    others = {v: {name: [] for name in rules} for v in variants}  # (R, E) per world
    with tempfile.TemporaryDirectory() as tmp:
        for k, world in enumerate(kept):
            with open(world["path"], newline="", encoding="utf-8-sig") as handle:
                header = next(csv.reader(handle))
            for v in variants:
                out = Path(tmp) / f"w{k}_{v}.csv"
                with open(out, "w", newline="", encoding="utf-8") as handle:
                    writer = csv.DictWriter(handle, fieldnames=header)
                    writer.writeheader()
                    for r, d in zip(world["rows"], world["demand"]):
                        row = dict(r)
                        if "E" in v:
                            row["Execution time"] = repr(d)
                        if "B" in v:
                            row["Remaining_energy [J]"] = repr(world["battery"][r["Server Name"].strip()])
                        if "T" in v:
                            row["transfer_time"] = "0.0"
                        writer.writerow(row)
                with contextlib.redirect_stdout(io.StringIO()):
                    sats, jobs, minute, rate = main.load_world(str(out), ROW_LIMIT, 1000 + k, None)
                snap = scheduler.SimulationSnapshot(minute, sats, jobs, rate)
                for name, tree in rules.items():
                    holder.tree = formula_io.to_node(tree, scheduler, names)
                    c, r_, e_ = evaluator.evaluate_single(holder, snap)[:3]
                    scores[v][name].append(c)
                    others[v][name].append((r_, e_))
    print(f"   hand-written rules, mean C over {len(kept)} worlds (O as logged; E execution time := "
          f"demand; B battery := window start; T every transfer time := 0, the rejected-row value, "
          f"so every job loads the same transfer time; EBT all three):")
    print("     rule                        O        E        B        T        EBT      B-O (worlds +/0/-)")
    for name in rules:
        o = scores["O"][name]
        b = scores["B"][name]
        diff = [y - x for x, y in zip(o, b)]
        plus = sum(1 for d in diff if d > 1e-12)
        minus = sum(1 for d in diff if d < -1e-12)
        print(f"     {name:27s} " + "  ".join(f"{statistics.fmean(scores[v][name]):.4f}" for v in variants)
              + f"  {statistics.fmean(diff):+.4f} ({plus}/{len(diff) - plus - minus}/{minus})")
    print("     mean R / mean E over the worlds (R averages the scheduled tasks only):")
    print("     rule                        " + "  ".join(f"{v:>15s}" for v in variants))
    for name in rules:
        cells = []
        for v in variants:
            rs = [x for x, _ in others[v][name]]
            es = [y for _, y in others[v][name]]
            cells.append(f"{statistics.fmean(rs):6.2f} / {statistics.fmean(es):6.1f}")
        print(f"     {name:27s} " + "  ".join(f"{c:>15s}" for c in cells))
    for v in variants:
        order = sorted(rules, key=lambda n: -statistics.fmean(scores[v][n]))
        print(f"     order {v:2s}: " + " > ".join(order))


def fingerprint(folder):
    h = hashlib.sha256()
    for p in sorted(Path(folder).glob("world_*.csv")):
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def main_cli():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--data-root", default=str(ROOT),
                        help="folder holding data/ (default: the repository root)")
    args = parser.parse_args()
    import scheduler
    os.chdir(ROOT)
    commit = os.environ.get("AUDIT_COMMIT")  # WSL git cannot read a worktree made on Windows
    if not commit:
        try:
            commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                                    text=True, cwd=ROOT).stdout.strip() or "unknown"
        except OSError:
            commit = "unknown"
    print(f"leak_audit.py at commit {commit} (plus uncommitted changes, if any); "
          f"module optimized={getattr(scheduler, 'optimized', None)}; default loader "
          f"(main.load_world, real units off), first {ROW_LIMIT} rows, satellite seed = world index")
    for label, sub, rebuild in (("simulated", "data/simulated/worlds", True),
                                ("realistic, reference only (never pooled)", "data/realistic/worlds", False)):
        folder = str(Path(args.data_root) / sub)
        if Path(folder).is_dir():
            print(f"\n   data fingerprint {sub}: sha256 of world files {fingerprint(folder)}")
        audit(label, folder, rebuild)


if __name__ == "__main__":
    main_cli()
