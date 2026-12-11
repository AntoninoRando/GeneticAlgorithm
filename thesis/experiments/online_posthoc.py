"""Diagnostics of the real-units / online-decoder setting (literature_notes.md sections 17, 18).

Every figure quoted for that setting in the notes, the thesis and the guide is
printed by this script.  It trains nothing: hand-written rules and untrained random
trees only, so it is deterministic and takes a few minutes.

    python3 thesis/experiments/online_posthoc.py --worlds-dir data/realistic/worlds

writes results_online_realistic/posthoc.txt next to this file.  Nothing is
trained, so there is no train/test split: every world is scored once and the
runs are shown one by one (the test sets of the folds over runs, world_split.py).
EXPLORATORY: the analyses were chosen after looking at the data, and the windows
come from 5 simulated runs, so they are not independent replications.  No claim
that one rule is better than another rests on it.
"""
import argparse, hashlib, io, math, os, statistics as st, subprocess, sys
from collections import Counter

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_experiments as rx                                              # noqa: E402
from scheduler import FitnessEvaluator, SchedulerGP, SimulationSnapshot   # noqa: E402
from data_processing import real_units as ru                              # noqa: E402
from data_processing.csv_preprocessing import load_world_paths            # noqa: E402
from data_processing.data_factory import (create_jobs_from_csv,           # noqa: E402
                                          create_satellites_from_csv)
from utils import _load_csv_rows, _parse_csv_number                       # noqa: E402

OUT = io.StringIO()


def say(text=""):
    print(text, flush=True)
    OUT.write(text + "\n")


def quantiles(values):
    v = sorted(values)
    return f"median {st.median(v):.4g}, mean {st.fmean(v):.4g}, min {v[0]:.4g}, max {v[-1]:.4g}"


# The settings compared in section 3: (label, constant delay in s or None for
# the per-pair delay from the geometry, which satellites have a link).  The
# first is the default of the loader and the one every later section uses.
def variants(full_delay):
    return (("per pair from geometry, neighbours of the access point (default)", None, "neighbours"),
            ("per pair from geometry, neighbours and the access point itself", None, "with_access_point"),
            ("per pair from geometry, every satellite", None, "all"),
            ("constant 659 km", full_delay, "neighbours"),
            ("constant 330 km", full_delay / 2, "neighbours"),
            ("constant 0", 0.0, "neighbours"))


def provenance(worlds_dir):
    """Commit of the code and a fingerprint of the data, for the stored output."""
    try:
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                              text=True, timeout=20).stdout.strip() or "unknown"
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                               capture_output=True, text=True, timeout=60).stdout.strip()
        code = head + (" + uncommitted changes" if dirty else "")
    except Exception:                                   # no git here
        code = "unknown"
    digest = hashlib.sha256()
    parent = os.path.dirname(os.path.abspath(worlds_dir))
    for path in (os.path.join(worlds_dir, "manifest.json"), os.path.join(parent, "report.json")):
        if os.path.isfile(path):
            with open(path, "rb") as handle:
                digest.update(handle.read().replace(b"\r\n", b"\n"))
    return code, digest.hexdigest()[:16]


def holm(p_values):
    """Holm's step-down adjustment, in the order given."""
    m, order = len(p_values), sorted(range(len(p_values)), key=lambda i: p_values[i])
    adjusted, running = [0.0] * m, 0.0
    for rank, i in enumerate(order):
        running = max(running, (m - rank) * p_values[i])
        adjusted[i] = min(1.0, running)
    return adjusted


def wilcoxon_signed_rank(diff):
    """Two-sided p (normal approximation, tie-corrected) and matched-pairs rank-biserial r."""
    nz = [d for d in diff if d != 0]
    if not nz:
        return 1.0, 0.0
    order = sorted(range(len(nz)), key=lambda i: abs(nz[i]))
    ranks, ties, i = [0.0] * len(nz), 0.0, 0
    while i < len(order):
        k = i
        while k + 1 < len(order) and abs(nz[order[k + 1]]) == abs(nz[order[i]]):
            k += 1
        for t in range(i, k + 1):
            ranks[order[t]] = (i + k) / 2 + 1
        ties += (k - i + 1) ** 3 - (k - i + 1)
        i = k + 1
    m = len(nz)
    plus = sum(r for r, d in zip(ranks, nz) if d > 0)
    minus = sum(r for r, d in zip(ranks, nz) if d < 0)
    sd = math.sqrt(m * (m + 1) * (2 * m + 1) / 24 - ties / 48)
    z = (plus - m * (m + 1) / 4) / sd if sd > 0 else 0.0
    return math.erfc(abs(z) / math.sqrt(2)), (plus - minus) / (plus + minus)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--worlds-dir", default="data/realistic/worlds")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                  "results_online_realistic"))
    ap.add_argument("--delay-model", choices=("geometry", "constant"), default="geometry",
                    help="geometry (default): the loader's default, a delay per pair, written to "
                         "posthoc.txt. constant: the model of literature_notes.md section 17 "
                         "(659 km for every pair, every satellite of the world a candidate) in "
                         "sections 4-10, written to posthoc_constant.txt")
    a = ap.parse_args()
    constant_model = a.delay_model == "constant"
    out_name = "posthoc_constant.txt" if constant_model else "posthoc.txt"
    paths = [str(p) for p in load_world_paths(a.worlds_dir)]
    limit = rx.ROW_LIMIT
    seeds = [1000 + i for i in range(len(paths))]
    visibility = ru.Visibility.for_worlds_dir(a.worlds_dir)
    rho = ru.estimate_cpu_power_w(paths)
    batteries = ru.BatteryTimeline.from_worlds(paths, visibility.run_starts if visibility else None)
    full_delay = ru._LINK_DELAY_S
    geometry = ru.Geometry.for_worlds_dir(a.worlds_dir)
    if geometry is None:
        raise SystemExit(f"{a.worlds_dir}: no positions.csv / entry_points.csv next to it. Generate "
                         "the data again (python3 -m data_processing.realistic_trace): the same "
                         "orbit file and seed give the same log, plus these two files.")

    base_delay = full_delay if constant_model else None
    BASE = object()

    def load(delay=BASE, draw=0, reach="neighbours"):
        # delay None: per pair from the geometry; not given: the model of this
        # run (--delay-model).  draw: another draw of the link rates (the one
        # random element of a world).
        if delay is BASE:
            delay = base_delay
        return ru.load_real_worlds(paths, limit=limit, worlds_dir=a.worlds_dir,
                                   seeds=[s + 100000 * draw for s in seeds], link_delay_s=delay,
                                   reach=reach)

    worlds = load()
    test = worlds                             # nothing is trained: every world is scored
    runs = rx.world_runs(paths)               # simulation run of each world (world_split.py)
    rows = [_load_csv_rows(p, limit) for p in paths]
    say(f"Worlds: {a.worlds_dir}, {len(paths)} worlds from {len(set(runs))} simulation run(s), all "
        f"scored (nothing is trained), first {limit} rows of each. GENERATED data: never mix "
        "with the original log.")
    code, data = provenance(a.worlds_dir)
    say(f"Code: commit {code}. Data fingerprint (sha256 of manifest.json and report.json): {data}.")
    if constant_model:
        say("THIS FILE: the CONSTANT-delay model of literature_notes.md section 17 (659 km for every "
            "pair, every satellite of the world a candidate). 'default delay' in the titles of "
            "sections 4-10 means that model here. It is NOT the loader's default: see posthoc.txt.")
    else:
        say("Propagation delay: per (job, satellite) pair from positions.csv and entry_points.csv "
            "(sections G and 3); 'default' below means that, with the neighbours of the access point.")
    say("The only random element of a world is the link rate drawn per satellite (seed 1000 + world "
        "index, as in run_experiments.py); section 9 repeats the rules with other draws.")
    say(f"CPU power rho = {rho:.3f} J/s; visibility file: {visibility is not None}; "
        f"runs: {len(batteries.run_starts)} (starts {[round(t, 1) for t in batteries.run_starts]})")

    # ── 1. what the two loaders give the decoder (all worlds) ────────────────
    say("\n== 1. Default loader against real units (all worlds) ==")
    d_dur, d_batt, d_sun, d_fit = [], [], [], []
    for i, p in enumerate(paths):
        jobs = create_jobs_from_csv(p, limit=limit, random_sample=False, sample_seed=seeds[i])
        minute = float(max(j.arrivalTime for j in jobs))
        sats = create_satellites_from_csv(p, limit=limit, seed=seeds[i], random_sample=False,
                                          sample_seed=seeds[i], snapshot_minute=minute)
        durs = [j.executionTime + j.transferTime for j in jobs]
        d_dur += durs
        d_batt += [s.remainingEnergy for s in sats]
        d_sun += [s.operationalUntil - minute for s in sats]
        d_fit.append(sum(s.remainingEnergy for s in sats) / sum(durs))
    r_dur = [j.executionTime for w in worlds for j in w.jobs]
    r_batt = [s.remainingEnergy for w in worlds for s in w.satellites]
    r_sun = [s.operationalUntil for w in worlds for s in w.satellites]
    r_fit = [sum(s.remainingEnergy for s in w.satellites) / sum(j.energy for j in w.jobs) for w in worlds]
    say(f"default: job duration (units)      {quantiles(d_dur)}")
    say(f"default: battery (units)           {quantiles(d_batt)}")
    say(f"default: sunset after snapshot     {quantiles(d_sun)}")
    say(f"default: batteries / total demand  {quantiles(d_fit)}   (below 1: energy cannot pay all jobs)")
    say(f"real:    CPU demand (ms)           {quantiles(r_dur)}")
    say(f"real:    battery (J)               {quantiles(r_batt)}")
    say(f"real:    sunset after window start (ms)  {quantiles(r_sun)}")
    say(f"real:    batteries / total demand  {quantiles(r_fit)}")
    say(f"real:    batteries below 1 kJ: {sum(b < 1000 for b in r_batt)} of {len(r_batt)}")
    say(f"real:    deadline (ms)             {quantiles([j.deadline for w in worlds for j in w.jobs])}")
    forced = sum(1 for w in worlds for j in w.jobs if j.executionTime == 1)
    say(f"real:    jobs whose CPU demand is at the 1 ms floor: {forced} of {len(r_dur)}")

    # ── 2. where each battery value comes from (all worlds) ─────────────────
    say("\n== 2. Battery at window start: provenance (all worlds) ==")
    kinds = Counter(batteries.at(s.name, w.start_s)[1] for w in test for s in w.satellites)
    total = sum(kinds.values())
    for kind in ("after", "before", "idle", "unknown"):
        say(f"{kind:8s} {kinds.get(kind, 0):5d}  ({kinds.get(kind, 0) / total:.1%})")
    entering = sum(1 for w in test for s in w.satellites if s.cpuBusyUntil > 0)
    never = sum(1 for w in test for s in w.satellites if s.operationalUntil == 0)
    say(f"satellites entering the dome during the window: {entering} of {total}; never in the dome: {never}")

    # ── G. the geometry behind the per-pair delay ────────────────────────────
    say("\n== G. Geometry: from each request's access point to the satellites of its world ==")
    kinds, dist_all, chosen, consistent, completed_rows = Counter(), [], [], 0, 0
    per_job_links, ap_in_world, n_jobs = [], 0, 0
    net_nb, dome_nb, dome_in_world, all_dome_in_world = [], [], [], 0
    links_by_status, executor_linked, width_ms = {"Completed": [], "Rejected": []}, 0, []
    control = Counter()                       # negative controls of the transfer-time check

    def in_interval(d, transfer, size):
        delay = d / ru.SPEED_OF_LIGHT_KM_S
        return size / 3125.0 + delay - 1e-9 <= transfer <= size / 2150.0 + delay + 1e-9

    for w, world_rows in zip(worlds, rows):
        names = [s.name for s in w.satellites]
        done = [r for r in world_rows[:len(w.jobs)] if (r.get("Status") or "").strip() == "Completed"]
        for k, row in enumerate(done):
            # Control 1: the access point of ANOTHER completed request of the window.
            # Controls 2, 3: the right access point, one topology update later / earlier.
            arrival = _parse_csv_number(row.get("Arrival Time (System)"))
            server = (row.get("Server Name") or "").strip()
            transfer = _parse_csv_number(row.get("transfer_time"))
            size = _parse_csv_number(row.get("Image_Size_MB")) or 0.0
            own = geometry.entry(_parse_csv_number(row.get("Task ID")))
            other = geometry.entry(_parse_csv_number(done[(k + 1) % len(done)].get("Task ID")))
            for label, entry, time in (("another request's access point", other, arrival),
                                       ("one update later", own, arrival + ru.TOPOLOGY_STEP_S),
                                       ("one update earlier", own, arrival - ru.TOPOLOGY_STEP_S)):
                if label.startswith("another") and (other == own or other == server):
                    continue
                d = geometry.distance_km(entry, server, time)
                if d is None:
                    continue
                control[label, "n"] += 1
                control[label, "pass"] += in_interval(d, transfer, size)
        for j in w.jobs:
            row = world_rows[j.id]
            arrival = _parse_csv_number(row.get("Arrival Time (System)"))
            entry = geometry.entry(_parse_csv_number(row.get("Task ID")))
            n_jobs += 1
            ap_in_world += entry in names
            links = 0
            # The neighbours of the access point in the whole network, and those
            # in the dome (the simulated system's candidates), against the
            # satellites the window's rows name (the loader's candidates).
            step = geometry.update_time(arrival)
            where = geometry.positions_at(arrival)
            near = [n for n, p in where.items()
                    if n != entry and math.dist(p, where[entry]) < ru.ISL_RANGE_KM]
            in_dome = [n for n in near if visibility is not None and visibility.in_dome(n, step)]
            net_nb.append(len(near))
            dome_nb.append(len(in_dome))
            dome_in_world.append(sum(n in names for n in in_dome))
            all_dome_in_world += all(n in names for n in in_dome)
            for name in names:
                if name == entry:
                    kinds["the access point itself"] += 1
                    continue
                d = geometry.distance_km(entry, name, arrival)
                if d is None:
                    kinds["not in the network at that update"] += 1
                elif d < ru.ISL_RANGE_KM:
                    kinds["within 659 km"] += 1
                    links += 1
                    dist_all.append(d)
                else:
                    kinds["659 km or more"] += 1
                    dist_all.append(d)
            per_job_links.append(links)
            status = (row.get("Status") or "").strip()
            links_by_status.setdefault(status, []).append(links)
            if status == "Completed":
                completed_rows += 1
                d = geometry.distance_km(entry, (row.get("Server Name") or "").strip(), arrival)
                chosen.append(d)
                transfer = _parse_csv_number(row.get("transfer_time"))
                size = _parse_csv_number(row.get("Image_Size_MB")) or 0.0
                consistent += in_interval(d, transfer, size)
                executor_linked += d < ru.ISL_RANGE_KM
                width_ms.append(size * (1 / 2150.0 - 1 / 3125.0) * 1000)
    total_pairs = sum(kinds.values())
    say(f"(job, satellite) pairs: {total_pairs}; " + "; ".join(
        f"{k} {v} ({v / total_pairs:.1%})" for k, v in kinds.most_common()))
    say(f"jobs whose access point is one of the world's satellites: {ap_in_world} of {n_jobs}")
    say(f"distance access point -> other satellite (km):   {quantiles(dist_all)}")
    say(f"satellites within range, per job:                {quantiles(per_job_links)}; "
        f"jobs with none: {sum(x == 0 for x in per_job_links)}")
    say(f"distance to the node the ORIGINAL run chose (km): {quantiles(chosen)}")
    say(f"  as a delay (ms):                               "
        f"{quantiles([d / ru.SPEED_OF_LIGHT_KM_S * 1000 for d in chosen])}")
    say(f"check: logged transfer time lies in [size/3125, size/2150] + distance/c for "
        f"{consistent} of {completed_rows} completed rows (the simulator's own formula)")
    say(f"  width of that interval (ms): {quantiles(width_ms)}  "
        f"(as a distance, km: median {st.median(width_ms) / 1000 * ru.SPEED_OF_LIGHT_KM_S:.0f})")
    say("  negative controls, same check with one thing wrong (rows passing of rows tested): "
        + "; ".join(f"{label}: {control[label, 'pass']} of {control[label, 'n']}"
                    for label in ("another request's access point", "one update later",
                                  "one update earlier")))
    say("  (the generator writes both the log and the geometry files, so this checks that the "
        "loader reads them consistently, not the generator)")
    say(f"completed rows whose logged executor is within range of the access point: "
        f"{executor_linked} of {completed_rows}")
    say("satellites within range, per job, by the job's status in the log: " + "; ".join(
        f"{k}: {quantiles(v)}" for k, v in sorted(links_by_status.items()) if v))
    say(f"neighbours of the access point in the WHOLE network, per job: {quantiles(net_nb)}")
    say(f"  of which in the dome (the simulated system's candidates): {quantiles(dome_nb)}")
    say(f"  of which among the world's satellites (what the loader can link): "
        f"{quantiles(dome_in_world)}; jobs for which all of them are: {all_dome_in_world} of {n_jobs}")
    linked_ms = [d for w in load(None) for j in w.jobs for d in j.linkDelays if d >= 0]
    say(f"delay of the pairs the default loader links (ms): {quantiles(linked_ms)}  "
        f"(constant model: {full_delay * 1000:.2f})")

    # ── 3. rules, ceiling and causes, for each delay model ───────────────────
    ga = SchedulerGP([], [], seed=0)
    ga.initialize(populationSize=2, maxDepth=3, hoistRate=0.0)
    P = ga.getPopulation()

    def evaluator(estimated=True, online=True):
        fe = FitnessEvaluator(rx.REG)
        fe.onlineDecoder, fe.estimatedTransfer = online, estimated
        return fe

    def snaps_of(ws):
        return [SimulationSnapshot(w.minute, w.satellites, w.jobs, w.energy_rate) for w in ws]

    per_world = {}
    settings = list(variants(full_delay))
    if constant_model:                        # this run's model first (stable sort)
        settings.sort(key=lambda v: v[0] != "constant 659 km")
    for number, (label, delay, reach) in enumerate(settings):
        is_default = number == 0
        ws = worlds if is_default else load(delay, reach=reach)
        snaps = snaps_of(ws)
        fe = evaluator()
        say(f"\n== 3.{number + 1} Online decoder, estimated transfer, propagation delay: {label}"
            + (f" ({delay * 1000:.2f} ms for every pair)" if delay is not None else "")
            + ", all worlds ==")
        say(f"{'rule':26s} {'C':>7s} {'R ms':>8s} {'E kJ':>8s}")
        here = {}
        for name, tree in rx.ONLINE_BASELINES.items():
            P[0].tree = tree
            r = [fe.evaluate_single(P[0], s) for s in snaps]
            here[name] = [x[0] for x in r]
            if is_default:
                per_world[name] = here[name]
            say(f"{name:26s} {st.fmean(x[0] for x in r):7.3f} {st.fmean(x[1] for x in r):8.1f} "
                f"{st.fmean(x[2] for x in r) / 1000:8.1f}")
        upper, alone = rx.online_ceiling(snaps)
        say(f"ceiling on C for any rule {upper:.3f}; feasible on some satellite alone {alone:.3f}")
        n = nolink = dead = sun = batt = 0
        logged, choice = Counter(), []
        for w, world_rows in zip(ws, rows):
            for j in w.jobs:
                n += 1
                delays = j.linkDelays
                linked = [(s, rx.pair_duration(j, s, delays)) for s in w.satellites]
                linked = [(s, d) for s, d in linked if d is not None]
                if not linked:
                    nolink += 1
                    choice.append(0)
                    continue
                ok_deadline = [(s, d) for s, d in linked if d <= j.deadline]
                if not ok_deadline:
                    dead += 1
                    choice.append(0)
                    logged[(world_rows[j.id].get("Status") or "").strip()] += 1
                    continue
                ok_sun = [s for s, d in ok_deadline
                          if max(j.arrivalTime, s.cpuBusyUntil) + d <= s.operationalUntil
                          and max(j.arrivalTime, s.cpuBusyUntil) + d - j.arrivalTime <= j.deadline]
                ok_all = [s for s in ok_sun if j.energy <= s.remainingEnergy]
                choice.append(len(ok_all))
                if not ok_sun:
                    sun += 1
                elif not ok_all:
                    batt += 1
        say(f"jobs {n}; infeasible on every idle satellite: no satellite with a link {nolink / n:.4f}, "
            f"deadline {dead / n:.4f}, dome (entry or sunset) {sun / n:.4f}, battery {batt / n:.4f}")
        say(f"  of the {dead} deadline cases, status in the log: {dict(logged)}")
        say(f"  satellites that could run a job alone, per job: {quantiles(choice)}; "
            f"exactly one: {sum(c == 1 for c in choice)}")
        bound = [rx.online_ceiling([s])[0] for s in snaps]
        say("worlds (of %d) in which the rule reaches that world's upper bound: " % len(snaps)
            + ", ".join(f"{name} {sum(c >= b - 1e-12 for c, b in zip(here[name], bound))}"
                        for name in rx.ONLINE_BASELINES))
        if is_default:
            default_snaps, default_worlds = snaps, ws

    # ── 4. what R and E measure under this decoder ───────────────────────────
    say("\n== 4. Waiting, response and energy of accepted jobs (default delay, 'First feasible satellite') ==")
    fe = evaluator()
    P[0].tree = rx.ONLINE_BASELINES["First feasible satellite"]
    waits, ratio, n_acc, against_log = [], [], 0, Counter()
    for w, s, world_rows in zip(default_worlds, default_snaps, rows):
        accepted = set()
        for j, sat, start, end in fe.schedule(P[0], s):
            n_acc += 1
            accepted.add(j)
            waits.append(start - w.jobs[j].arrivalTime)
            ratio.append((end - w.jobs[j].arrivalTime) / w.jobs[j].deadline)
        for index, job in enumerate(w.jobs):
            status = (world_rows[job.id].get("Status") or "").strip()
            against_log[status, index in accepted] += 1
    say(f"accepted jobs {n_acc}; waiting at all: {sum(x > 0 for x in waits)}; mean wait {st.fmean(waits):.3f} ms")
    n_all = sum(against_log.values())
    say(f"C pooled over all jobs: {n_acc / n_all:.4f} (the tables give the mean over worlds of each "
        f"world's C: {st.fmean(per_world['First feasible satellite']):.4f})")
    say("this decoder against the log, jobs (status in the log / accepted here / rejected here): "
        + "; ".join(f"{status}: {against_log[status, True]} / {against_log[status, False]}"
                    for status in sorted({k[0] for k in against_log})))
    say("  (the logged run and this decoder are different systems: other queues, the access point's "
        "choice, a tighter deadline test in the simulator; agreement is not expected)")
    say(f"response / own deadline: {quantiles(ratio)}")
    load_ratio = [sum(j.executionTime for j in w.jobs) / (max(1.0, w.minute) * sum(s.cpuSlots for s in w.satellites))
                  for w in default_worlds]
    say(f"CPU load (work / slot-time) per world: {quantiles(load_ratio)}")
    say("Job.energy does not depend on the satellite, so E is the summed energy of the accepted jobs.")

    # ── 5. the rules against each other, per world and per run ───────────────
    say(f"\n== 5. Rules against each other: C per world, {len(test)} paired worlds (default delay) ==")
    say("Exploratory. The worlds are consecutive windows of a few runs, not independent pairs.")
    names = list(rx.ONLINE_BASELINES)
    pairs = [(x, y) for i, x in enumerate(names) for y in names[i + 1:]]
    say(f"{'pair':52s} {'W':>3s} {'L':>3s} {'T':>4s} {'mean diff':>9s} {'p':>7s} {'Holm':>7s} {'r':>6s}")
    tests = []
    for x, y in pairs:
        diff = [u - v for u, v in zip(per_world[x], per_world[y])]
        tests.append((x, y, diff) + wilcoxon_signed_rank(diff))
    for (x, y, diff, p, r), adjusted in zip(tests, holm([t[3] for t in tests])):
        say(f"{(x + ' vs ' + y):52s} {sum(d > 0 for d in diff):3d} {sum(d < 0 for d in diff):3d} "
            f"{sum(d == 0 for d in diff):4d} {st.fmean(diff):+9.4f} {p:7.4f} {adjusted:7.4f} {r:+6.2f}")
    say("(W, L, T: worlds won, lost, tied. p: two-sided Wilcoxon signed-rank on the non-tied worlds, "
        "normal approximation with tie correction, a rough value with so few non-tied worlds. "
        "Holm: adjusted over the 10 pairs. r: matched-pairs rank-biserial, (R+ - R-)/(R+ + R-).)")
    by_run = Counter(runs)
    say("mean C per simulation run (number of worlds): " + ", ".join(
        f"run {k}: n={by_run[k]}" for k in sorted(by_run)))
    for name in names:
        say(f"  {name:26s} " + "  ".join(
            f"{st.fmean(c for c, r in zip(per_world[name], runs) if r == k):.4f}"
            for k in sorted(by_run)))
    say(f"  {'upper bound':26s} " + "  ".join(
        f"{rx.online_ceiling([s for s, r in zip(default_snaps, runs) if r == k])[0]:.4f}"
        for k in sorted(by_run)))
    run_mean = {name: [st.fmean(c for c, r in zip(per_world[name], runs) if r == k)
                       for k in sorted(by_run)] for name in names}
    say(f"runs (of {len(by_run)}) in which the first rule of the pair has the higher mean C: "
        + "; ".join(f"{x} vs {y}: {sum(u > v for u, v in zip(run_mean[x], run_mean[y]))}"
                    for x, y in pairs))
    say(f"(the runs are the independent units. A two-sided sign test on {len(by_run)} runs cannot "
        f"give a p below {2 * 0.5 ** len(by_run):.4f}.)")

    # ── 6. other decoders and transfer models on the same worlds ─────────────
    say("\n== 6. Same worlds, other settings (default delay) ==")
    fe = evaluator(estimated=False)
    P[0].tree = rx.ONLINE_BASELINES["First feasible satellite"]
    r = [fe.evaluate_single(P[0], s) for s in default_snaps]
    say(f"online decoder, LOGGED transfer time, first feasible: C {st.fmean(x[0] for x in r):.4f}, "
        f"R {st.fmean(x[1] for x in r):.1f} ms")
    fe = evaluator(online=False)
    for name, tree in rx.BASELINES.items():
        P[0].tree = tree
        r = [fe.evaluate_single(P[0], s) for s in default_snaps]
        say(f"BATCH decoder, estimated transfer, {name:24s} C {st.fmean(x[0] for x in r):.4f}, "
            f"R {st.fmean(x[1] for x in r):.0f} ms")

    # ── 7. the propagation delay the log itself shows ────────────────────────
    say("\n== 7. Propagation delay seen in the log (completed rows, all worlds) ==")
    low, high = [], []
    for world_rows in rows:
        for row in world_rows:
            if (row.get("Status") or "").strip() != "Completed":
                continue
            transfer = _parse_csv_number(row.get("transfer_time"))
            size = _parse_csv_number(row.get("Image_Size_MB")) or 0.0
            if transfer is None:
                continue
            low.append((transfer - size / 2150.0) * 1000)       # slowest link: smallest delay
            high.append((transfer - size / 3125.0) * 1000)      # fastest link: largest delay
    say("logged transfer time minus payload / link rate, ms (the rate is not logged, so two bounds):")
    say(f"  with 2150 MB/s: {quantiles(low)}")
    say(f"  with 3125 MB/s: {quantiles(high)}")
    say(f"  the constant model charges every pair {full_delay * 1000:.2f} ms (659 km); the per-pair "
        "model reproduces the logged value (section G)")
    say("  (the log only has the delay to the node its own policy chose, for requests it completed)")

    # ── 8. the battery estimate is an upper one: the lower bracket ───────────
    say("\n== 8. Battery bracket: minus the energy of requests in progress at the window start ==")
    pending = [batteries.in_progress(s.name, w.start_s) for w in default_worlds for s in w.satellites]
    some = [x for x in pending if x > 0]
    say(f"satellites with a request in progress at the window start: {len(some)} of {len(pending)}; "
        f"its energy (J): {quantiles(some) if some else 'none'}")
    low_worlds = load()
    for w in low_worlds:
        for s in w.satellites:
            s.remainingEnergy = max(0.0, s.remainingEnergy - batteries.in_progress(s.name, w.start_s))
    low_snaps = snaps_of(low_worlds)
    fe = evaluator()
    say(f"{'rule':26s} {'C upper':>8s} {'C lower':>8s}")
    for name, tree in rx.ONLINE_BASELINES.items():
        P[0].tree = tree
        say(f"{name:26s} {st.fmean(per_world[name]):8.4f} "
            f"{st.fmean(fe.evaluate_single(P[0], s)[0] for s in low_snaps):8.4f}")
    say(f"{'upper bound for any rule':26s} {rx.online_ceiling(default_snaps)[0]:8.4f} "
        f"{rx.online_ceiling(low_snaps)[0]:8.4f}")
    say("(upper: the battery of BatteryTimeline.at; lower: minus all energy of the requests the "
        "original run had in progress on that satellite. The true usable battery lies between.)")

    # ── 9. other draws of the link rates ─────────────────────────────────────
    say("\n== 9. Other draws of the link rates (default delay): C over all worlds ==")
    draws = {name: [st.fmean(per_world[name])] for name in rx.ONLINE_BASELINES}
    pair_p = []
    for draw in range(1, 6):
        d_snaps = snaps_of(load(draw=draw))
        per = {}
        for name, tree in rx.ONLINE_BASELINES.items():
            P[0].tree = tree
            per[name] = [fe.evaluate_single(P[0], s)[0] for s in d_snaps]
            draws[name].append(st.fmean(per[name]))
        diff = [u - v for u, v in zip(per["Most energy left"], per["Fastest link"])]
        pair_p.append((sum(d > 0 for d in diff), sum(d < 0 for d in diff), wilcoxon_signed_rank(diff)[0]))
    for name, values in draws.items():
        say(f"{name:26s} draw 0 (the tables) {values[0]:.4f}; 6 draws: min {min(values):.4f}, max {max(values):.4f}")
    say("Most energy left vs Fastest link in draws 1-5 (won, lost, unadjusted p): "
        + "; ".join(f"{w_}/{l_}, p={p_:.3f}" for w_, l_, p_ in pair_p))

    # ── 10. how much a rule can matter: random trees ─────────────────────────
    say("\n== 10. Random trees (default delay, all worlds) ==")
    pop_ga = SchedulerGP([], [], seed=0)
    pop_ga.initialize(populationSize=120, maxDepth=4, hoistRate=0.0)
    random_c = [st.fmean(fe.evaluate_single(ind, s)[0] for s in default_snaps)
                for ind in pop_ga.getPopulation()]
    say(f"mean C of 120 random trees (SchedulerGP seed 0, ramped half-and-half, depth <= 4): "
        f"{quantiles(random_c)}")
    best = max(st.fmean(v) for v in per_world.values())
    say(f"best hand-written rule {best:.4f}; upper bound {rx.online_ceiling(default_snaps)[0]:.4f}; "
        f"first feasible satellite {st.fmean(per_world['First feasible satellite']):.4f}")
    constant = []
    for kind, objects in (("job", [j for w in default_worlds for j in w.jobs]),
                          ("sat", [s for w in default_worlds for s in w.satellites])):
        for attr in sorted(dir(objects[0])):
            if attr.startswith("_"):
                continue
            values = set()
            for o in objects:
                v = getattr(o, attr)
                if isinstance(v, bool) or not isinstance(v, (int, float)):
                    values = None
                    break
                values.add(v)
                if len(values) > 1:
                    break
            if values is not None and len(values) == 1:
                constant.append(f"{kind}.{attr}={next(iter(values)):g}")
    say("numeric fields with one value in every real-unit world as loaded (a terminal that only reads "
        "one of them carries no information; sat.completedTasks and sat.cpuBusyUntil change while "
        "decoding): " + ", ".join(constant))

    # ── 11. what each candidate fitness would select ─────────────────────────
    TREE_SEEDS = range(5)
    DROPPED = ("job.numberOfHops", "job.transferTime")       # as run_ablation.py, configuration "online"
    say("\n== 11. Candidate objectives: what each fitness would select among random trees (default delay) ==")
    say(f"Exploratory, no evolution. {len(TREE_SEEDS)} populations of 120 random trees (SchedulerGP seeds "
        f"{TREE_SEEDS[0]} to {TREE_SEEDS[-1]}, ramped half-and-half, depth <= 4) from the search space a run "
        f"would use (without {' and '.join(DROPPED)}, as the configuration 'online' of run_ablation.py), scored "
        "by the project's own evaluator (FitnessEvaluator.evaluate_many: objectives pooled over the worlds, "
        "cost terms normalised over the 120 trees or by the fixed bounds). World sets: the training set of "
        "each fold of the folds over runs (world_split.py: 20 worlds, 5 from each of the other runs) and all "
        "worlds. In a GP run the population changes every generation, so this shows the direction a fitness "
        "pulls in, not a result.")
    import world_split
    excluded = sorted(rx.TERM[n] for n in DROPPED)
    populations = []
    for seed in TREE_SEEDS:
        ga11 = SchedulerGP([], [], seed=seed)
        ga11.initialize(populationSize=120, maxDepth=4, hoistRate=0.0, excludedTerminals=excluded)
        populations.append((ga11, ga11.getPopulation()))

    def ranks(values):
        order = sorted(range(len(values)), key=lambda i: values[i])
        out, i = [0.0] * len(values), 0
        while i < len(order):
            k = i
            while k + 1 < len(order) and values[order[k + 1]] == values[order[i]]:
                k += 1
            for t in range(i, k + 1):
                out[order[t]] = (i + k) / 2 + 1
            i = k + 1
        return out

    def spearman(x, y):
        u, v = ranks(x), ranks(y)
        mu, mv = st.fmean(u), st.fmean(v)
        suu, svv = sum((a_ - mu) ** 2 for a_ in u), sum((b_ - mv) ** 2 for b_ in v)
        if suu == 0 or svv == 0:
            return float("nan")
        return sum((a_ - mu) * (b_ - mv) for a_, b_ in zip(u, v)) / math.sqrt(suu * svv)

    def pooled(pop, ws, ss):
        """Per tree, over the given worlds: accepted jobs, mean response, energy, mean wait
        and mean overhead (response minus the job's CPU time) of the accepted jobs."""
        decoder, out = evaluator(), []
        for ind in pop:
            acc, resp, wait, over, energy = 0, 0.0, 0.0, 0.0, 0.0
            for w, snap in zip(ws, ss):
                for j, sat, start, end in decoder.schedule(ind, snap):
                    job = w.jobs[j]
                    acc += 1
                    resp += end - job.arrivalTime
                    wait += start - job.arrivalTime
                    over += end - job.arrivalTime - job.executionTime
                    energy += job.energy
            out.append((acc, resp / max(acc, 1), energy, wait / max(acc, 1), over / max(acc, 1)))
        return out

    def fitness(pop, weights, fixed, ss):
        scorer = evaluator()
        scorer.weightJobs, scorer.weightTime, scorer.weightEnergy = weights
        scorer.fixedBounds = fixed
        scorer.evaluate_many(pop, ss)
        return [ind.fitness for ind in pop]

    def span(values, fmt="{:+.2f}"):
        values = [v for v in values if not math.isnan(v)]
        if not values:
            return "n/a"
        return fmt.format(min(values)) if min(values) == max(values) else f"{fmt.format(min(values))} to {fmt.format(max(values))}"

    NAMES = ("weighted sum 0.60/0.25/0.15, population-relative (current default)",
             "  control: the same without the energy term (0.60/0.25/0)",
             "  control: the same without the response term (0.60/0/0.15)",
             "weighted sum 0.60/0.25/0.15, fixed bounds",
             "  the same without the energy term (0.60/0.25/0)",
             "C alone (weights 1/0/0)",
             "lexicographic: C, then lower mean overhead",
             "lexicographic: C, then smaller tree")
    n_runs = len(set(runs))
    sets = []
    if n_runs >= 2:
        for fold in range(n_runs):
            split = world_split.split_indices(runs, "runfolds", seed=fold)
            sets.append((f"training set of fold {fold} (test run {split['fold']}; {len(split['train'])} worlds "
                         f"from runs {split['train_runs']})", split["train"]))
    else:
        sets.append(("worlds 0-19 (one simulation run: no folds)", list(range(min(20, len(default_worlds))))))
    sets.append((f"all {len(default_worlds)} worlds", list(range(len(default_worlds)))))
    checked = False
    for title, members in sets:
        ws, ss = [default_worlds[i] for i in members], [default_snaps[i] for i in members]
        n_jobs = sum(len(w.jobs) for w in ws)
        rows = {name: [] for name in NAMES}
        facts = {k: [] for k in ("cmin", "cmax", "behaviours", "cvalues", "top", "rho_r", "rho_e", "rho_wait",
                                 "rho_over", "e_spread", "c_scale")}
        for _, pop in populations:
            stats = pooled(pop, ws, ss)
            acc, r, e, wt, ov = (list(col) for col in zip(*stats))
            c = [x / n_jobs for x in acc]
            sizes = [ind.tree.size() for ind in pop]
            first = {}                                   # one tree per distinct behaviour (C, R, E)
            for i in range(len(pop)):
                first.setdefault((acc[i], r[i], e[i]), i)
            rep = sorted(first.values())
            pick = lambda values: [values[i] for i in rep]
            current = fitness(pop, (0.60, 0.25, 0.15), False, ss)
            c_only = fitness(pop, (1.0, 0.0, 0.0), False, ss)
            if not checked:
                checked = True
                lo_r, hi_r, lo_e, hi_e = min(r), max(r), min(e), max(e)
                again = [0.60 * c[i] - 0.25 * (r[i] - lo_r) / (hi_r - lo_r) - 0.15 * (e[i] - lo_e) / (hi_e - lo_e)
                         for i in range(len(pop))]
                say(f"self-check ({title.split(' (')[0]}, tree seed {TREE_SEEDS[0]}): the evaluator's fitness with "
                    f"weights (1, 0, 0) equals the pooled C computed here to within "
                    f"{max(abs(x - y) for x, y in zip(c_only, c)):.1e}; its default fitness equals "
                    f"0.60 C - 0.25 (R - min R)/(max R - min R) - 0.15 (E - min E)/(max E - min E), "
                    f"recomputed here from the schedules, to within "
                    f"{max(abs(x - y) for x, y in zip(current, again)):.1e}")
            order = {t: k for k, t in enumerate(sorted(set(zip(acc, (-x for x in ov)))))}
            order_size = {t: k for k, t in enumerate(sorted(set(zip(acc, (-x for x in sizes)))))}
            values = (current,
                      fitness(pop, (0.60, 0.25, 0.0), False, ss),
                      fitness(pop, (0.60, 0.0, 0.15), False, ss),
                      fitness(pop, (0.60, 0.25, 0.15), True, ss),
                      fitness(pop, (0.60, 0.25, 0.0), True, ss),
                      c_only,
                      [order[(acc[i], -ov[i])] for i in range(len(pop))],
                      [order_size[(acc[i], -sizes[i])] for i in range(len(pop))])
            for name, v in zip(NAMES, values):
                top = max(v)
                worst = min(acc[i] for i in range(len(pop)) if v[i] == top)
                rows[name].append((max(acc) - worst, spearman(pick(v), pick(c))))
            facts["cmin"].append(min(c)); facts["cmax"].append(max(c))
            facts["behaviours"].append(len(rep)); facts["cvalues"].append(len(set(pick(acc))))
            facts["top"].append(sum(acc[i] == max(acc) for i in rep))
            facts["rho_r"].append(spearman(pick(c), pick(r))); facts["rho_e"].append(spearman(pick(c), pick(e)))
            facts["rho_wait"].append(spearman(pick(c), pick(wt))); facts["rho_over"].append(spearman(pick(c), pick(ov)))
            facts["e_spread"].append(100 * (max(e) - min(e)) / max(e))
            facts["c_scale"].append(0.60 * (max(c) - min(c)))
        say(f"-- {title}, {n_jobs} jobs --")
        say(f"C over the trees {min(facts['cmin']):.4f} to {max(facts['cmax']):.4f}; distinct behaviours (C, R, E) "
            f"among 120 trees {span(facts['behaviours'], '{:d}')}; distinct values of C among them "
            f"{span(facts['cvalues'], '{:d}')}; behaviours sharing the highest C {span(facts['top'], '{:d}')}")
        say(f"Spearman with C over the distinct behaviours (range over the tree seeds): R {span(facts['rho_r'])}; "
            f"E {span(facts['rho_e'])}; mean wait {span(facts['rho_wait'])}; mean overhead {span(facts['rho_over'])}")
        say(f"scale: E differs by {span(facts['e_spread'], '{:.2f}')} % between trees; the whole range of C is worth "
            f"{span(facts['c_scale'], '{:.3f}')} of fitness (0.60 x range), against 0.25 and 0.15 for the ranges of "
            f"R and E after the population-relative normalisation")
        say(f"{'fitness':68s} {'seeds with a lower-C choice':>28s} {'largest shortfall (jobs)':>25s} {'Spearman with C':>18s}")
        for name in NAMES:
            short = [x for x, _ in rows[name]]
            say(f"{name:68s} {sum(x > 0 for x in short):>24d} / {len(short)} {max(short):>25d} "
                f"{span([rho_ for _, rho_ in rows[name]]):>18s}")
    say("(seeds with a lower-C choice: tree seeds in which a tree ranked first by the fitness accepts fewer jobs "
        "than the best tree of that population. largest shortfall: by how many jobs, at most. Spearman: over the "
        "distinct behaviours, range over the tree seeds. With fixed bounds the response term is "
        "R~ = 1 - C (1 - Rbar/Rmax) for one world, so it mostly restates C. The lexicographic rows are ranked "
        "by C by construction.)")

    say("-- the energy term works against C by construction --")
    say("E is the sum of the accepted jobs' energies, so accepting one more job always raises it. With fixed "
        "bounds and one world, accepting job j, everything else unchanged, changes the fitness by "
        "[w_C + w_R (1 - r_j/Rmax)]/J - w_E e_j/Emax: negative for certain when e_j > 5.67 Emax/J and never when "
        "e_j < 4 Emax/J (default weights; derived here from the definition).")
    over_low = over_high = total = sums_bound = 0
    ratios = []
    for w, snap in zip(default_worlds, default_snaps):
        _, e_max = FitnessEvaluator.world_bounds(snap, True, True)
        unit = e_max / len(w.jobs)
        sums_bound += abs(e_max - sum(j.energy for j in w.jobs)) <= 1e-9 * e_max
        for j in w.jobs:
            ratios.append(j.energy / unit)
            total += 1
            over_low += j.energy > 4 * unit
            over_high += j.energy > (0.85 / 0.15) * unit
    say(f"e_j / (Emax/J) over the {total} jobs of all worlds: {quantiles(ratios)}; above 4: {over_low} jobs; "
        f"above 5.67: {over_high} jobs. Emax equals the summed energy of the world's jobs in {sums_bound} of "
        f"{len(default_worlds)} worlds.")

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, out_name), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("Command: python3 thesis/experiments/online_posthoc.py --worlds-dir "
                     + a.worlds_dir.replace("\\", "/")
                     + (" --delay-model constant" if constant_model else "")
                     + "\n\n" + OUT.getvalue())
    print(f"\nwritten: {os.path.join(a.out, out_name)}")


if __name__ == "__main__":
    main()
