"""Load a world with the values the trace really contains.

``data_factory.py`` rescales every world to made-up ranges: durations to 5-30
units, batteries to 14-26 units, a random sunset 300-600 units away.  That makes
energy about fifteen times scarcer than in the trace and the sunset irrelevant
(thesis/literature_notes.md section 17).  This module reads the physical values
instead.  A field is read from the trace, from the visibility file written
next to it, or from the settings of the simulator that produced it; three
quantities the log does not state directly are ESTIMATED from it (CPU demand,
CPU power, battery at the start of a window; see below; the three estimators
are this project's own, a NOVEL / HEURISTIC CHOICE recorded in section 17 of
the notes, not taken from a paper); the link rate is MODELLED as in the
estimated transfer model; the propagation delay is COMPUTED per (task,
satellite) pair from the satellites' positions when the data set has them (see
"Propagation delay" below), else it is that model's constant; the rest is 0
and listed as "not in the log".

Sources of the constants, as in ``realistic_trace/scenario.py``:
``[T]`` Magliarisi's PhD thesis [magliarisi2026thesis], Chapter 6;
``[C]`` ``config.json5`` in the repository root.

Units
-----
* **Time: milliseconds**, counted from the first arrival of the world.  The
  trace is in seconds, but ``Job.arrivalTime`` and ``Job.executionTime`` are
  integers in the C++ core and a typical task lasts 0.13 s.  Durations are
  therefore ROUNDED to whole milliseconds, at least 1, and the deadline is
  computed from the rounded duration so that the two stay consistent.
* **Energy: joules.**  The batch decoder charges ``rate * duration``; the rate
  returned here is ``rho / 1000`` joules per millisecond.  The online decoder
  charges ``Job.energy``, the logged joules.

What is read, and from where
----------------------------
Per task (one row of the world file):

* CPU demand ``c``.  The column "Execution time" is NOT one quantity: for a
  completed task it is queue wait + CPU + network on the node the original run
  chose, for a rejected task it is the bare CPU demand.  A completed task's
  demand is therefore recovered from its logged energy, ``c = Energy_CPU /
  rho``, where ``rho = e C^3`` joules per second of CPU is the same for every
  node of a run ([T] Eq. 6.3; see :func:`estimate_cpu_power_w`).
* Network demand ``c_net = size / b_isl`` at the nominal link rate ([T] Eq. 6.1).
* Deadline ``D = (1 + delta)(c + c_net)``, relative to arrival ([T] Eq. 6.2).
* Energy: the logged ``Energy_TOTAL [J]`` of a completed task, and
  ``rho c + P_net c_net`` for the others ([T] Eq. 6.3).
* The logged transfer time and hop count are kept in ``transferTime`` and
  ``numberOfHops`` for the logged transfer model, but they are outcomes of the
  original run [kaufman2011leakage]: use ``--estimated-transfer``.

Per satellite (every server named in the rows; for another set of satellites see
"Which satellites a world has" below):

* Battery at the start of the world, reconstructed from the WHOLE run by
  :class:`BatteryTimeline`.  The simulator draws a task's CPU energy when its
  CPU stage ends and its network energy when its transfer ends (the other
  draws are below a joule), and a completed row logs the battery at the end
  of the task.  So the battery at time t is taken as the value logged by
  the server's last completion before t in the same run; with none, the value
  just before its first completion of the run (``Remaining_energy`` +
  ``Energy_TOTAL``); and for a server that completes nothing in the whole run,
  the value on its rejected rows, which is then the same at any time of the
  run.  With a data-set timeline (``batteries``, as main.py and the experiment
  scripts pass) a value from the end of the run is never used for a server
  whose battery changed; a single file loaded on its own has only its own
  rows, and falls back on them.  This is an UPPER estimate: energy that tasks
  in progress at t have drawn since the server's last logged completion, or
  will draw, is not subtracted.  :meth:`BatteryTimeline.in_progress` gives
  that energy; on the generated data 15% of the satellites have some (median
  4.9 kJ), and subtracting all of it lowers the success rate of the
  hand-written rules by about 0.006 (online_posthoc.py, section 8).
* Sunset and dome entry: with a visibility file (``visibility.csv`` next to
  the worlds directory, written by ``data_processing.realistic_trace``) the
  time at which the satellite leaves the listening dome; 0 if it is never in
  the dome during the window.  A satellite that enters the dome during the
  window cannot run anything before: its ``cpuBusyUntil`` is its entry time,
  which the online decoder uses as the time from which its slots are free.
  Without a visibility file neither is modelled (sunset infinite): the
  original log has no such column.
* Elevation and access-point flag: from the visibility file, else 0 / False.
* Parallel slots: 5 ([C] ``cpu_capacity_queue``).
* Link rate: drawn per satellite from the simulator's range, as
  ``data_factory`` does (in name order from one generator per world; per
  satellite name under ``satellites="dome"``); ``bandwidth`` repeats it.

Propagation delay
-----------------
A request enters the network at an *access point* (AP), which hands it to one
of its neighbours; the simulator charges that hop ``distance / c``
(``realistic_trace/simulator.py``, ``_on_arrive``).  With ``positions.csv`` and
``entry_points.csv`` next to the worlds directory (:class:`Geometry`; the
generator writes them) the loader does the same for EVERY satellite of the
world: the delay of the pair (task j, satellite s) is the straight-line
distance between j's access point and s, at the topology update in force when
j arrives, over the speed of light.  It is stored in ``Job.linkDelays``.
Which pairs get a link at all is the argument ``reach``:

* ``"neighbours"`` (default): only satellites less than 659 km from the access
  point, and not the access point itself.  These are the pairs the simulator
  has a distance for, and the only ones it offers a request to.  Any other
  satellite gets a negative entry, "no link", and the decoder skips it.
* ``"with_access_point"``: the same, plus the access point itself at delay 0
  (it runs the request without forwarding it).  The simulator never ends up
  doing that, as a side effect of its code and not as a stated rule (the AP is
  in its own candidate list but has no link rate to itself), so whether it is
  intended is not known; the variant measures how much it matters (C 0.87 against
  0.98 on the generated worlds).  The AP was chosen by the original run among
  nodes that could serve the request themselves, which favours this variant.
* ``"all"``: every satellite, at its straight-line distance, the access point
  itself at delay 0.  Beyond 659 km that is a lower bound on any relayed path,
  not a link the simulated system has.

The access point of a request is taken from the original run, like its arrival
time: the simulated system chooses it (step 1 of its policy, by battery and
load), and a rule evolved here chooses only the executing satellite (step 2).
Without the two files, or with an explicit ``link_delay_s``, every pair gets one
constant delay (default: 659 km, the upper value of one hop).  The decoders
read ``Job.linkDelays`` only under the estimated transfer model.
NOVEL / HEURISTIC CHOICE in its use inside this decoder; the formula is the
simulator's.  The default ``reach`` was confirmed by the user on 2026-12-11.
thesis/literature_notes.md section 18.

Not in the log, set to 0: ``Job.ram``, ``Job.disk``, ``Satellite.latency``,
``Satellite.networkCapacity``.  ``Satellite.cpuCapacity`` is the slot count.

Which satellites a world has
---------------------------
The argument ``satellites`` (one of :data:`SATELLITE_SETS`):

* ``"named"`` (default): the servers named in the world's rows, as in
  ``data_factory``.  A dome satellite the original run never named is absent,
  and a fifth of the set is satellites named only by a rejection, so the
  candidate set is an OUTCOME of the original run in that very window (on the
  generated data it holds 82% of the neighbours the simulator offers a
  request; thesis/literature_notes.md section 22).
* ``"dome"``: every satellite of the visibility file that is in the listening
  dome at some sample of the window, whether a row names it or not.  Needs a
  visibility file; only the samples of the world's own simulation run are read
  (:class:`Visibility`).  The battery of a satellite that some row of the run
  names is the timeline's, as for ``"named"``: a satellite the logged run
  drained in an earlier window is in the set with its drained battery.  The
  battery of a satellite NO row of the run names is the largest battery the
  log shows for that run (:meth:`BatteryTimeline.largest`).  That is an upper
  value under two assumptions: every satellite of a run starts with the same
  budget, and the log shows a battery that is still (almost) untouched.  Such
  a satellite completed and rejected nothing; what it may have drawn and the
  log does not show is the link of an access point, a relayed hop and the
  transfers of unlogged batch requests, each at most 500 MB / 2150 MB/s x 1 W
  = 0.23 J (``realistic_trace/simulator.py``), and the CPU energy of a
  request still in service when the run ends (it has no row; it is served
  within its deadline, so that draw comes after the start of the run's last
  window).  Pass the data set's timeline
  (``batteries``): with the rows of one file only, every satellite that file
  does not name would get the largest battery, and a warning is raised.  The
  link rate is drawn per satellite from a generator seeded with the world's
  seed AND the satellite's name (with a seed; without one the draws are not
  reproducible, as for ``"named"``), so it does not depend on which other
  satellites are in the set (under ``"named"`` the draws are in name order,
  as before).  What the instance still takes from the logged run: the
  batteries, the access point and the arrival of each request, and which
  requests are in the log at all.
  NOVEL / HEURISTIC CHOICE: it follows from the legitimacy criterion
  [kaufman2011leakage], not from a paper on scheduling.  Chosen by the user on
  2026-12-11 as an opt-in; another problem than ``"named"``: never pool the two.

Either way the satellites are ordered by name (``data_factory`` orders them by
how often the original run used them, which would make "the first satellite"
mean "the original run's favourite").
"""

from __future__ import annotations

import bisect
import csv
import math
import random
import warnings
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from scheduler import Job, Satellite

from data_processing.data_factory import (_LINK_DELAY_S, _LINK_RATE_MB_PER_S,
                                          _NORMALIZED_ARRIVAL_COLUMN, _SYSTEM_ARRIVAL_COLUMN)
from utils import _load_csv_rows, _parse_csv_number

MS_PER_S = 1000.0                   # decoder time unit of a real-units world
CPU_SLOTS = 5                       # [C] cpu_capacity_queue: tasks served in parallel
DEADLINE_FACTOR = 0.1               # [T] Eq. 6.2 delta_D, [C] deadline: 10 (percent)
NOMINAL_ISL_MB_PER_S = 2150.0       # [T] Table 6.3 b_isl, used for c_net and deadlines
TX_POWER_W = 1.0                    # [T] Table 6.3 P_net, [C] Ptrasm
TOPOLOGY_STEP_S = 2.0               # [T] Table 6.3: the visibility file has one sample per step
ISL_RANGE_KM = 659.0                # [T] Table 6.3, [C] Laser_Communication_Range
SPEED_OF_LIGHT_KM_S = 299792.458    # as in realistic_trace/scenario.py
REACH = ("neighbours", "with_access_point", "all")   # which satellites a task can go to
SATELLITE_SETS = ("named", "dome")  # which satellites a world has (module docstring)

_REQUIRED = ("Execution time", "End Time", "Image_Size_MB", "Energy_CPU [J]", "Energy_TOTAL [J]",
             "Remaining_energy [J]", "Server Name", "Status")


class RealUnitsError(ValueError):
    """The file lacks what a real-units world needs."""


def _completed(row: dict) -> bool:
    return (row.get("Status") or "").strip() == "Completed"


# ─────────────────────────────────────────────────────────────────────────────
# rho: joules per second of CPU
# ─────────────────────────────────────────────────────────────────────────────
def estimate_cpu_power_w(world_paths: Iterable[str]) -> float:
    """``rho = e C^3`` in joules per second of CPU, estimated from the log.

    A completed row has ``Energy_CPU = rho * c`` and ``Execution time = wait +
    c + network >= c``, so ``Energy_CPU / Execution time <= rho`` with equality
    for a task that did not wait and had a negligible payload.  The largest
    ratio over all rows therefore approaches rho from below.  On the generated
    data it gives 4999.9 against the true 5000.0 J/s (150 worlds).

    One value for the whole data set, because the simulator charges every node
    of a run with the same frequency ([T] Eq. 6.3 and the public code).  If a
    data set joins runs with different frequencies this is the largest one.
    """
    best = 0.0
    for path in world_paths:
        for row in _load_csv_rows(str(path)):
            if not _completed(row):
                continue
            energy = _parse_csv_number(row.get("Energy_CPU [J]"))
            execution = _parse_csv_number(row.get("Execution time"))
            if energy and execution and execution > 0:
                best = max(best, energy / execution)
    if best <= 0.0:
        raise RealUnitsError(
            "cannot estimate the CPU power: no completed row has both 'Energy_CPU [J]' and "
            "'Execution time'. Real units need the energy columns of the simulator's log.")
    return best


# ─────────────────────────────────────────────────────────────────────────────
# Visibility: real sunsets
# ─────────────────────────────────────────────────────────────────────────────
class Visibility:
    """Elevation, dome membership and sunset of every satellite over time, as
    written by ``data_processing.realistic_trace`` (``visibility.csv``).  Times
    are those of the trace (the offset of each run included).

    A data set joins several simulation runs, and the last sample of a run has
    the same trace time as the first sample of the next one.  Every query
    therefore reads only the samples of ONE run: the run that contains the
    time asked for (a time equal to a run's start belongs to that run, as in
    :class:`BatteryTimeline`).  ``sample_runs`` gives, for each sample of
    ``samples``, the trace time at which its run begins; without it the file
    is taken as one run."""

    def __init__(self, samples: Dict[str, List[Tuple[float, bool, float, float, bool]]],
                 run_starts: Optional[List[float]] = None,
                 sample_runs: Optional[Dict[str, List[float]]] = None):
        self.run_starts = sorted(run_starts or [])  # trace time at which each run begins
        # server -> {start of the run, None for "one run": (times, [(time, in dome, sunset s, elevation, AP)])}
        self._by_run: Dict[str, Dict[Optional[float], Tuple[list, list]]] = {}
        self._split = sample_runs is not None and bool(self.run_starts)
        for name, rows in samples.items():
            per: Dict[Optional[float], list] = defaultdict(list)
            for i, row in enumerate(rows):
                per[sample_runs[name][i] if self._split else None].append(row)
            self._by_run[name] = {run: ([r[0] for r in sorted(group)], sorted(group))
                                  for run, group in per.items()}

    @classmethod
    def load(cls, path) -> "Visibility":
        raw: Dict[str, list] = defaultdict(list)
        run_start: Dict[str, float] = {}
        with Path(path).open(newline="", encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                run, time = row.get("Run", "0"), float(row["Time"])
                run_start[run] = min(time, run_start.get(run, time))
                raw[row["Server Name"].strip()].append((run, (
                    time, row["In dome"].strip() == "True",
                    float(row["Sunset [s]"]), float(row["Elevation [deg]"]),
                    row["Access point"].strip() == "True")))
        if len(set(run_start.values())) != len(run_start):
            raise RealUnitsError(f"{path}: two simulation runs begin at the same trace time, so "
                                 "a world cannot be matched to its run")
        samples = {name: [sample for _, sample in rows] for name, rows in raw.items()}
        runs = {name: [run_start[run] for run, _ in rows] for name, rows in raw.items()}
        return cls(samples, list(run_start.values()), runs)

    def _of(self, server: str, when_s: float) -> Tuple[list, list]:
        """``(times, samples)`` of ``server`` in the run that contains trace
        time ``when_s``; two empty lists if it is not in that run."""
        runs = self._by_run.get(server)
        if not runs:
            return [], []
        if not self._split:
            return runs[None]
        i = bisect.bisect_right(self.run_starts, when_s)
        return runs.get(self.run_starts[max(i - 1, 0)], ([], []))

    @classmethod
    def for_worlds_dir(cls, worlds_dir) -> Optional["Visibility"]:
        """The visibility file that belongs to ``worlds_dir`` (its sibling
        ``visibility.csv``), or None if there is none."""
        candidate = Path(worlds_dir).resolve().parent / "visibility.csv"
        if not candidate.is_file():
            repo_relative = Path(__file__).resolve().parent.parent / worlds_dir
            candidate = repo_relative.resolve().parent / "visibility.csv"
        return cls.load(candidate) if candidate.is_file() else None

    def in_dome(self, server: str, time_s: float, when_s: Optional[float] = None) -> bool:
        """True if ``server`` is in the listening dome, with time left before
        its sunset, at the sample taken exactly at ``time_s`` (a topology
        update): the simulator's condition for a candidate (for diagnostics).
        ``when_s`` is a trace time inside the run that is meant (default
        ``time_s``); pass the arrival of the request, because an update at a run
        boundary is in the file once for each of the two runs."""
        times, rows = self._of(server, time_s if when_s is None else when_s)
        i = bisect.bisect_left(times, time_s)
        if i == len(times) or times[i] != time_s:
            return False
        _, dome, sunset, _, _ = rows[i]
        return bool(dome and sunset > 0)

    def window(self, server: str, start_s: float, end_s: float):
        """``(dome entry, loss of signal, elevation, access point)`` of
        ``server`` for a world that runs from ``start_s`` to ``end_s`` (trace
        seconds), read from the samples of the run that contains ``start_s``.

        Loss of signal is the trace time at which the satellite leaves the
        dome, taken from the first sample of the window at which it is inside;
        None if it is never inside.  Dome entry is the time of that sample, or
        ``start_s`` if the satellite is already inside at the sample in force
        at ``start_s`` (samples are 2 s apart, so an entry is known to 2 s).
        Elevation and the AP flag are those of the sample in force at
        ``start_s``.

        The sample in force at ``start_s`` is the satellite's last sample at or
        before it, if it is less than one step (2 s) old.  It is read from the
        file, as :meth:`Geometry.update_time` does, and not computed as a
        multiple of 2 s, so a run that does not start on an even second is
        read correctly.
        """
        times, rows = self._of(server, start_s)
        if not rows:
            return None, None, 0.0, False
        i = bisect.bisect_right(times, start_s) - 1
        elevation, access_point, los, entry = 0.0, False, None, None
        if i >= 0 and times[i] > start_s - TOPOLOGY_STEP_S:
            elevation, access_point = rows[i][3], rows[i][4]
        else:
            i += 1                                  # no sample in force: start at the next one
        while i < len(rows) and rows[i][0] <= end_s:
            time, in_dome, sunset, _, _ = rows[i]
            if in_dome:
                los, entry = time + sunset, max(start_s, time)
                break
            i += 1
        return entry, los, elevation, access_point

    def in_view(self, start_s: float, end_s: float) -> List[str]:
        """Names, sorted, of the satellites that are in the dome at some sample
        of a world that runs from ``start_s`` to ``end_s``, among the samples of
        the run that contains ``start_s``: those for which :meth:`window` gives
        a loss of signal."""
        return sorted(name for name in self._by_run
                      if self.window(name, start_s, end_s)[1] is not None)

# ─────────────────────────────────────────────────────────────────────────────
# Geometry: where a request enters, and how far every satellite is from there
# ─────────────────────────────────────────────────────────────────────────────
class Geometry:
    """Satellite positions over time and the access point of every request, as
    written by ``data_processing.realistic_trace`` (``positions.csv`` and
    ``entry_points.csv``).  Times are those of the trace; positions are
    Earth-fixed, in km, one per topology update (every 2 s) and satellite of
    the network, and are held until the next update, as the simulator does."""

    def __init__(self, positions: Dict[str, Dict[float, Tuple[float, float, float]]],
                 entries: Dict[int, str],
                 by_run: Optional[List[Tuple[float, Dict[str, Dict[float, tuple]]]]] = None):
        # One table per simulation run: the last update of a run has the same
        # trace time as the first update of the next one, so a query reads only
        # the run that contains its time (as Visibility does).  ``by_run`` is
        # [(trace time at which the run begins, server -> {update time: (x, y, z)})];
        # without it ``positions`` is taken as one run.
        runs = by_run if by_run else [(-math.inf, positions)]
        self._runs = sorted(((start, table, sorted({t for by_time in table.values() for t in by_time}))
                             for start, table in runs), key=lambda run: run[0])
        self._starts = [run[0] for run in self._runs]
        self._entries = entries                     # task id -> access point

    def _run(self, time_s: float):
        """``(positions, update times)`` of the run that contains ``time_s``."""
        i = bisect.bisect_right(self._starts, time_s)
        _, table, updates = self._runs[max(i - 1, 0)]
        return table, updates

    @classmethod
    def load(cls, positions_path, entries_path) -> "Geometry":
        tables: Dict[str, Dict[str, dict]] = defaultdict(lambda: defaultdict(dict))
        start: Dict[str, float] = {}
        with Path(positions_path).open(newline="", encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                run, time = row.get("Run", "0"), float(row["Time"])
                start[run] = min(time, start.get(run, time))
                tables[run][row["Server Name"].strip()][time] = (
                    float(row["X [km]"]), float(row["Y [km]"]), float(row["Z [km]"]))
        with Path(entries_path).open(newline="", encoding="utf-8-sig") as handle:
            entries = {int(row["Task ID"]): row["Entry Server"].strip()
                       for row in csv.DictReader(handle)}
        if len(set(start.values())) != len(start):
            raise RealUnitsError(f"{positions_path}: two simulation runs begin at the same trace "
                                 "time, so a request cannot be matched to its run")
        return cls({}, entries, [(start[run], dict(table)) for run, table in tables.items()])

    @classmethod
    def for_worlds_dir(cls, worlds_dir) -> Optional["Geometry"]:
        """The geometry that belongs to ``worlds_dir`` (the two files next to
        it), or None if either is missing."""
        for base in (Path(worlds_dir).resolve().parent,
                     (Path(__file__).resolve().parent.parent / worlds_dir).resolve().parent):
            positions, entries = base / "positions.csv", base / "entry_points.csv"
            if positions.is_file() and entries.is_file():
                return cls.load(positions, entries)
        return None

    def entry(self, task_id) -> Optional[str]:
        """The access point request ``task_id`` entered through, or None."""
        try:
            return self._entries.get(int(task_id))
        except (TypeError, ValueError):
            return None

    def update_time(self, time_s: float) -> Optional[float]:
        """The topology update in force at trace time ``time_s``: the last one
        of the run that contains ``time_s``, at or before it (None before the
        first).  Taken from the file, not computed as a multiple of the step,
        so a run that does not start on a multiple of 2 s is read correctly."""
        _, updates = self._run(time_s)
        i = bisect.bisect_right(updates, time_s)
        return updates[i - 1] if i else None

    def positions_at(self, time_s: float) -> Dict[str, Tuple[float, float, float]]:
        """Position of every satellite of the network at the update in force at
        ``time_s``, in the run that contains ``time_s`` (for diagnostics)."""
        step = self.update_time(time_s)
        return {name: by_time[step] for name, by_time in self._run(time_s)[0].items()
                if step in by_time}

    def distance_km(self, a: str, b: str, time_s: float) -> Optional[float]:
        """Straight-line distance between satellites ``a`` and ``b`` at the
        topology update in force at trace time ``time_s``; None if either is
        not in the network then."""
        step = self.update_time(time_s)
        table, _ = self._run(time_s)
        pa = table.get(a, {}).get(step)
        pb = table.get(b, {}).get(step)
        if pa is None or pb is None:
            return None
        return math.dist(pa, pb)

    def link_delays_ms(self, task_id, time_s: float, satellites: Sequence[str],
                       reach: str = "neighbours") -> Optional[List[float]]:
        """Propagation delay in ms from the access point of ``task_id`` to each
        of ``satellites`` (module docstring, "Propagation delay"); -1.0 where
        there is no link.  None if the request's access point is unknown."""
        if reach not in REACH:
            raise ValueError(f"reach must be one of {REACH}, not {reach!r}")
        entry = self.entry(task_id)
        if entry is None:
            return None
        if self.update_time(time_s) not in self._run(time_s)[0].get(entry, {}):
            # A request enters through a satellite of the network.  Without this
            # test a positions file that does not belong to the worlds would
            # silently leave every task without a link.
            raise RealUnitsError(
                f"positions.csv has no position for access point {entry!r} of task {task_id!r} "
                f"at trace time {time_s:g} s: the file does not belong to these worlds.")
        delays = []
        for name in satellites:
            if name == entry:
                delays.append(-1.0 if reach == "neighbours" else 0.0)
                continue
            distance = self.distance_km(entry, name, time_s)
            if distance is None or (reach != "all" and not distance < ISL_RANGE_KM):
                delays.append(-1.0)                 # not in the network, or out of range
            else:
                delays.append(distance / SPEED_OF_LIGHT_KM_S * MS_PER_S)
        return delays


def pair_delay(job, sat) -> Optional[float]:
    """Propagation delay of the pair in the decoder's unit, or None when the
    satellite has no link to the job: what ``pairLinkDelay`` is in the core."""
    delays = job.linkDelays
    if not delays:
        return job.linkDelay
    delay = delays[sat.id] if 0 <= sat.id < len(delays) else -1.0
    return delay if delay >= 0.0 else None


# ─────────────────────────────────────────────────────────────────────────────
# Batteries: the state at the start of a window, from the whole run
# ─────────────────────────────────────────────────────────────────────────────
class BatteryTimeline:
    """Battery of every server over time, reconstructed from the completed rows
    of a whole data set (module docstring, "Battery").

    ``run_starts`` are the trace times at which a new run begins (batteries
    are reset there); the visibility file knows them.  Without them a run
    boundary is assumed wherever some server's battery goes UP between two of
    its completions, placed just after the earlier of the two; a window that
    starts in the last instants of a run, after that completion, is then read
    as belonging to the next run.
    """

    _RISE_J = 1.0       # a battery that rises by more than this was reset

    def __init__(self, completed: Dict[str, list], idle: Dict[str, list],
                 run_starts: Optional[Sequence[float]] = None):
        # (end, battery before, battery after, arrival, energy of the task)
        self._completed = {n: sorted(rows) for n, rows in completed.items()}
        self._ends = {n: [r[0] for r in rows] for n, rows in self._completed.items()}
        self._idle = {n: sorted(rows) for n, rows in idle.items()}             # (arrival, value)
        if run_starts:
            self.run_starts = sorted(run_starts)
        else:
            rises = sorted((rows[i - 1][0], rows[i][0]) for rows in self._completed.values()
                           for i in range(1, len(rows)) if rows[i][1] > rows[i - 1][2] + self._RISE_J)
            self.run_starts, hi = [], None
            for lo, upper in rises:                 # cluster overlapping (lo, upper] intervals
                if hi is not None and lo < hi:
                    self.run_starts[-1], hi = max(self.run_starts[-1], lo), min(hi, upper)
                else:
                    self.run_starts.append(lo)
                    hi = upper
            self.run_starts = [math.nextafter(t, math.inf) for t in self.run_starts]

    @classmethod
    def from_worlds(cls, world_paths: Iterable[str],
                    run_starts: Optional[Sequence[float]] = None) -> "BatteryTimeline":
        completed: Dict[str, list] = defaultdict(list)
        idle: Dict[str, list] = defaultdict(list)
        for path in world_paths:
            for row in _load_csv_rows(str(path)):
                name = (row.get("Server Name") or "").strip()
                remaining = _parse_csv_number(row.get("Remaining_energy [J]"))
                if not name or remaining is None:
                    continue
                if _completed(row):
                    end = _parse_csv_number(row.get("End Time"))
                    if end is None:
                        continue
                    total = _parse_csv_number(row.get("Energy_TOTAL [J]")) or 0.0
                    arrival = _parse_csv_number(row.get(_SYSTEM_ARRIVAL_COLUMN))
                    completed[name].append((end, remaining + total, remaining,
                                            arrival if arrival is not None else end, total))
                else:
                    arrival = _parse_csv_number(row.get(_SYSTEM_ARRIVAL_COLUMN))
                    idle[name].append((arrival if arrival is not None else 0.0, remaining))
        return cls(completed, idle, run_starts)

    def _run(self, time_s: float) -> Tuple[float, float]:
        i = bisect.bisect_right(self.run_starts, time_s)
        return (self.run_starts[i - 1] if i > 0 else -math.inf,
                self.run_starts[i] if i < len(self.run_starts) else math.inf)

    def at(self, server: str, time_s: float) -> Tuple[Optional[float], str]:
        """``(battery in joules, how it was obtained)`` of ``server`` at trace
        time ``time_s``.  The second value is "after" (logged by its last
        completion before ``time_s``), "before" (the value just before its
        first completion of the run), "idle" (it completes nothing in the run;
        from its rejected rows) or "unknown" (None: no row of the run names it).
        """
        begin, end = self._run(time_s)
        rows, ends = self._completed.get(server, []), self._ends.get(server, [])
        i = bisect.bisect_right(ends, time_s)
        if i > 0 and rows[i - 1][0] >= begin:
            return rows[i - 1][2], "after"
        if i < len(rows) and rows[i][0] < end:
            return rows[i][1], "before"
        values = [v for t, v in self._idle.get(server, []) if begin <= t < end]
        if values:
            return max(values), "idle"
        return None, "unknown"

    def largest(self, time_s: float) -> Optional[float]:
        """The largest battery the log shows for any server in the run that
        contains ``time_s`` (before a completion, or on a rejected row); None
        if the run has no row.  Used for a satellite no row of the run names
        (module docstring, "Which satellites a world has"): an upper value."""
        begin, end = self._run(time_s)
        values = [r[1] for rows in self._completed.values() for r in rows if begin <= r[0] < end]
        values += [v for rows in self._idle.values() for t, v in rows if begin <= t < end]
        return max(values) if values else None

    def in_progress(self, server: str, time_s: float) -> float:
        """Joules of the tasks ``server`` completed in this run that had arrived
        BEFORE and not ended at ``time_s``.  :meth:`at` does not subtract them, so
        ``at - in_progress`` is a lower bracket of the usable battery."""
        _, end = self._run(time_s)
        rows = self._completed.get(server, [])
        i = bisect.bisect_right(self._ends.get(server, []), time_s)
        return sum(r[4] for r in rows[i:] if r[0] < end and r[3] < time_s)


# ─────────────────────────────────────────────────────────────────────────────
# The loader
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class RealWorld:
    satellites: list
    jobs: list
    minute: float               # snapshot instant: the last arrival, ms
    energy_rate: float          # joules per ms of duration, for the batch decoder
    cpu_power_w: float          # rho, joules per second of CPU
    start_s: float              # trace time of the world's first arrival
    delay_model: str = "constant"   # "geometry/<reach>" or "constant"
    satellite_set: str = "named"    # one of SATELLITE_SETS


def load_real_world(world_path: str, limit: Optional[int] = None,
                    cpu_power_w: Optional[float] = None,
                    visibility: Optional[Visibility] = None,
                    seed: Optional[int] = None,
                    batteries: Optional[BatteryTimeline] = None,
                    link_delay_s: Optional[float] = None,
                    geometry: Optional[Geometry] = None,
                    reach: str = "neighbours",
                    satellites: str = "named") -> RealWorld:
    """Jobs and satellites of one world in real units (module docstring).

    ``limit`` keeps the first rows, as ``data_factory`` does.  ``cpu_power_w``
    is rho and ``batteries`` the battery timeline; None computes them from
    this file alone (pass the data set's, from :func:`estimate_cpu_power_w` and
    :meth:`BatteryTimeline.from_worlds`, so that a battery is read from the
    whole run).  ``seed`` only seeds the per-satellite link rate.
    Propagation delay (module docstring): with ``geometry`` and no
    ``link_delay_s``, one delay per (job, satellite) pair from the positions,
    for the pairs ``reach`` allows.  A number in ``link_delay_s`` gives every
    pair that constant instead (seconds); with neither, the constant is the
    659 km of the estimated transfer model, an upper value (the results are
    sensitive to it, see literature_notes.md sections 17 and 18).
    ``satellites`` (module docstring, "Which satellites a world has"): "named",
    the servers the rows name, or "dome", every satellite in the dome during
    the window according to ``visibility``.
    """
    if reach not in REACH:
        raise RealUnitsError(f"reach must be one of {REACH}, not {reach!r}")
    if satellites not in SATELLITE_SETS:
        raise RealUnitsError(f"satellites must be one of {SATELLITE_SETS}, not {satellites!r}")
    if satellites == "dome" and visibility is None:
        raise RealUnitsError(
            "satellites='dome' takes the satellites of a world from visibility.csv, and there "
            "is none next to the worlds directory (data_processing.realistic_trace writes it).")
    per_pair = geometry is not None and link_delay_s is None
    constant_s = _LINK_DELAY_S if link_delay_s is None else float(link_delay_s)
    rows = _load_csv_rows(world_path, limit)
    if not rows:
        raise RealUnitsError(f"{world_path}: no rows")
    missing = [c for c in _REQUIRED if c not in rows[0]]
    if missing:
        raise RealUnitsError(
            f"{world_path}: real units need the column(s) {', '.join(missing)}. "
            "They are in the simulator's log and in the worlds of "
            "data_processing.realistic_trace, not in the demo data.")
    rho = cpu_power_w if cpu_power_w is not None else estimate_cpu_power_w([world_path])
    if not rho > 0.0:
        raise RealUnitsError("cpu_power_w must be positive")
    if batteries is None:
        if satellites == "dome":
            warnings.warn(
                "satellites='dome' without the data set's battery timeline: every satellite this "
                "file does not name gets the largest battery of the file. Pass batteries= "
                "(BatteryTimeline.from_worlds over all worlds), as load_real_worlds does.",
                RuntimeWarning, stacklevel=2)
        batteries = BatteryTimeline.from_worlds(
            [world_path], visibility.run_starts if visibility is not None else None)

    # ── clock: milliseconds since the first arrival ───────────────────────────
    system = [_parse_csv_number(r.get(_SYSTEM_ARRIVAL_COLUMN)) for r in rows]
    normalized = [_parse_csv_number(r.get(_NORMALIZED_ARRIVAL_COLUMN)) for r in rows]
    # Trace time of the world's origin: where the "(Normalized)" column is 0
    # (the world splitter shifts the earliest task there), else the earliest
    # raw arrival.
    start_s = next((s - n for s, n in zip(system, normalized) if s is not None and n is not None),
                   None)
    if start_s is None:
        known = [s for s in system if s is not None]
        start_s = min(known) if known else 0.0
    arrival_s = [n if n is not None else (s - start_s if s is not None else 0.0)
                 for s, n in zip(system, normalized)]
    end_s = start_s + max(arrival_s)
    if visibility is not None and any(start_s < begin <= end_s for begin in visibility.run_starts[1:]):
        # Visibility and Geometry read one run per query (the run of the time asked for).
        raise RealUnitsError(f"{world_path}: the world runs from trace second {start_s:g} to "
                             f"{end_s:g}, across the start of a simulation run; a world must lie "
                             "inside one run")

    # ── jobs ──────────────────────────────────────────────────────────────────
    jobs = []
    for idx, row in enumerate(rows):
        size_mb = _parse_csv_number(row.get("Image_Size_MB")) or 0.0
        execution = _parse_csv_number(row.get("Execution time")) or 0.0
        energy_cpu = _parse_csv_number(row.get("Energy_CPU [J]")) or 0.0
        energy_total = _parse_csv_number(row.get("Energy_TOTAL [J]")) or 0.0
        net_s = size_mb / NOMINAL_ISL_MB_PER_S
        if _completed(row) and energy_cpu > 0.0:
            cpu_s = energy_cpu / rho
            energy = energy_total if energy_total > 0.0 else energy_cpu
        else:
            cpu_s = execution
            energy = rho * cpu_s + TX_POWER_W * net_s
        hops = _parse_csv_number(row.get("Num Hops Routing")) or _parse_csv_number(row.get("Num Hops"))
        transfer = _parse_csv_number(row.get("transfer_time")) or 0.0

        job = Job()
        job.id = idx
        job.arrivalTime = int(round(arrival_s[idx] * MS_PER_S))
        job.type = (row.get("Task Type") or "Generic_Service").strip() or "Generic_Service"
        job.executionTime = max(1, int(round(cpu_s * MS_PER_S)))   # whole ms, see "Units"
        job.transferTime = max(0, int(round(transfer * MS_PER_S)))        # logged outcome
        job.numberOfHops = max(1, min(5, int(round(hops)))) if hops is not None else 1
        job.executionServerName = (row.get("Server Name") or "").strip()
        job.imageSize = size_mb
        job.ram = 0.0                                                       # not in the log
        job.disk = 0.0                                                      # not in the log
        job.payload = size_mb * MS_PER_S            # payload / linkRate [MB/s] is in ms
        job.linkDelay = constant_s * MS_PER_S       # replaced below when per pair
        # From the rounded duration, so that deadline and duration agree.
        job.deadline = (1.0 + DEADLINE_FACTOR) * (job.executionTime + net_s * MS_PER_S)
        job.energy = energy
        jobs.append(job)

    # ── satellites ────────────────────────────────────────────────────────────
    dome = satellites == "dome"
    if dome:
        # Every satellite in view during the window, named by a row or not: the
        # set no longer depends on what the original run did in the window
        # [kaufman2011leakage]; NOVEL / HEURISTIC CHOICE, literature_notes.md section 22.
        names = visibility.in_view(start_s, end_s)                                    # by name
        if not names:
            raise RealUnitsError(f"{world_path}: visibility.csv has no satellite in the dome "
                                 "during this world. The file does not belong to these worlds.")
    else:
        names = sorted({(row.get("Server Name") or "").strip() for row in rows} - {""})   # by name
        if not names:
            raise RealUnitsError(f"{world_path}: no row names a server")
    link_rng = random.Random(None if seed is None else f"link-rate:{seed}")
    sats = []
    for idx, name in enumerate(names):
        battery, how = batteries.at(name, start_s)
        if how == "unknown" and dome:               # no row of the run names it: it ran nothing
            battery = batteries.largest(start_s)
        battery = battery or 0.0
        if dome and seed is not None:               # one generator per satellite: the rate of a
            link_rng = random.Random(f"link-rate:{seed}:{name}")    # satellite ignores the others

        sat = Satellite()
        sat.id = idx
        sat.name = name
        sat.remainingEnergy = battery
        sat.cpuSlots = CPU_SLOTS
        sat.cpuCapacity = float(CPU_SLOTS)
        sat.linkRate = link_rng.uniform(*_LINK_RATE_MB_PER_S)
        sat.bandwidth = sat.linkRate
        sat.latency = 0.0                                                   # not in the log
        sat.networkCapacity = 0.0                                           # not in the log
        sat.cpuBusyUntil = 0.0
        if visibility is None:
            sat.operationalUntil = math.inf                                 # sunset not modelled
            sat.elevationAngle = 0.0
            sat.isAccessPoint = False
        else:
            entry, los, elevation, access_point = visibility.window(name, start_s, end_s)
            sat.operationalUntil = max(0.0, (los - start_s) * MS_PER_S) if los is not None else 0.0
            if entry is not None:                # not in the dome before: no slot is free before
                sat.cpuBusyUntil = max(0.0, (entry - start_s) * MS_PER_S)
            sat.elevationAngle = elevation
            sat.isAccessPoint = access_point
        sat.completedTasks = 0
        sat.networkBusyUntil = 0
        sat.energyReserved = 0.0
        sat.rejectedTasks = []
        sat.tasks = []
        sat.deadTasks = []
        sats.append(sat)
    for sat in sats:
        sat.neighbors = [other.id for other in sats if other.id != sat.id]

    # ── propagation delay per pair, from the positions ───────────────────────
    if per_pair:
        for idx, (job, row) in enumerate(zip(jobs, rows)):
            arrival = system[idx] if system[idx] is not None else start_s + arrival_s[idx]
            delays = geometry.link_delays_ms(_parse_csv_number(row.get("Task ID")), arrival,
                                             names, reach)
            if delays is None:
                raise RealUnitsError(
                    f"{world_path}: entry_points.csv has no access point for task "
                    f"{row.get('Task ID')!r}. The file does not belong to these worlds; "
                    "generate the data again, or pass link_delay_s for a constant delay.")
            job.linkDelays = delays                 # entry i: the satellite with id i
            job.linkDelay = 0.0                     # not read when linkDelays is set

    minute = float(max((job.arrivalTime for job in jobs), default=0))
    return RealWorld(satellites=sats, jobs=jobs, minute=minute,
                     energy_rate=rho / MS_PER_S, cpu_power_w=rho, start_s=start_s,
                     delay_model=f"geometry/{reach}" if per_pair else "constant",
                     satellite_set=satellites)


def load_real_worlds(world_paths: Sequence[str], limit: Optional[int] = None,
                     worlds_dir: Optional[str] = None, seeds: Optional[Sequence[int]] = None,
                     link_delay_s: Optional[float] = None,
                     reach: str = "neighbours",
                     satellites: str = "named") -> List[RealWorld]:
    """Every world of a data set, with one rho, one battery timeline, one
    visibility file and one geometry for all.  rho and the timeline are read
    from ALL the given worlds (training and test alike): they describe the
    system, not a rule.  The propagation delay is per pair when the data set
    has its geometry files and ``link_delay_s`` is None (:func:`load_real_world`)."""
    rho = estimate_cpu_power_w(world_paths)
    visibility = Visibility.for_worlds_dir(worlds_dir) if worlds_dir else None
    geometry = (Geometry.for_worlds_dir(worlds_dir)
                if worlds_dir and link_delay_s is None else None)
    batteries = BatteryTimeline.from_worlds(
        world_paths, visibility.run_starts if visibility is not None else None)
    return [load_real_world(path, limit=limit, cpu_power_w=rho, visibility=visibility,
                            seed=None if seeds is None else seeds[i], batteries=batteries,
                            link_delay_s=link_delay_s, geometry=geometry, reach=reach,
                            satellites=satellites)
            for i, path in enumerate(world_paths)]
