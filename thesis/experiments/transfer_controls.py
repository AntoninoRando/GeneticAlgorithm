"""Control worlds for the estimated transfer model (literature_notes.md section 15).

Added 2026-12-11 after the referee's review of the pairtransfer experiment, so
both controls are post hoc.  They separate "a transfer time known at decision
time" from "a transfer time on a different scale":

  zero           tau(j, s) = 0, so d = e (option (b) of section 15);
  logged_scaled  the LOGGED transfer time, in seconds, converted with the same
                 factor k_w as the estimate: d = e + k_w * t_seconds, the same
                 on every satellite.  Same scale as the estimate, but the
                 logged (leaking) value.

Both are run through the estimated decoder (FitnessEvaluator.estimatedTransfer)
by rewriting Job.payload and Job.linkDelay: d = e + payload / linkRate +
linkDelay with payload = 0.  The worlds are otherwise those of
run_experiments.load_all_worlds (same jobs, satellites and seeds).
"""
import os
import sys

sys.path.insert(0, os.getcwd())

from scheduler import Job, SimulationSnapshot                                   # noqa: E402
from data_processing.csv_preprocessing import load_world_paths            # noqa: E402
from data_processing.data_factory import _LINK_DELAY_S                    # noqa: E402
from utils import _load_csv_rows, _parse_csv_number                       # noqa: E402

MODES = ("zero", "logged_scaled")
def _job_fields():
    # Every read/write field the bindings expose on Job, so that fields added
    # later (e.g. the online decoder's) are copied too.
    return [n for n in dir(Job) if not n.startswith("_") and isinstance(getattr(Job, n), property)]


def _copy(job):
    # A NEW Job: the objects of Snapshot.jobs are shared with the snapshot, so
    # changing them in place would change the original world too (this bit the
    # first run of the controls; tests/test_transfer_controls.py checks it).
    new = Job()
    for f in _job_fields():
        setattr(new, f, getattr(job, f))
    return new


def override(snaps, paths, mode, row_limit):
    """New snapshots for `snaps` (worlds read from `paths`, first `row_limit`
    rows) whose jobs carry the transfer of `mode`.  The originals are not
    changed.  Only for worlds loaded with the default rescaling (not
    --real-units): the factor k_w is recovered as linkDelay / _LINK_DELAY_S."""
    if mode not in MODES:
        raise ValueError(f"unknown transfer control {mode!r}; choose from {MODES}")
    out = []
    for snap, path in zip(snaps, paths):
        jobs = [_copy(j) for j in snap.jobs]
        seconds = None
        if mode == "logged_scaled":
            rows = _load_csv_rows(str(path), row_limit, random_sample=False)
            if len(rows) != len(jobs):
                raise RuntimeError(f"{path}: {len(rows)} rows for {len(jobs)} jobs")
            seconds = [_parse_csv_number(r.get("transfer_time")) for r in rows]
            present = [s for s in seconds if s is not None]
            # A missing value gets the midpoint of the world's range, as the
            # loader does for transferTime (data_factory.create_jobs_from_csv).
            mid = (min(present) + max(present)) / 2.0 if present else 0.0
            seconds = [mid if s is None else s for s in seconds]
        for i, job in enumerate(jobs):
            if len(job.linkDelays):
                raise ValueError(f"{path}: job {i} has per-satellite delays (online decoder); "
                                 "the transfer controls only rewrite the batch model's linkDelay")
            k = job.linkDelay / _LINK_DELAY_S          # the world's factor k_w
            if mode == "logged_scaled" and not k > 0.0:
                raise ValueError(f"{path}: job {i} has no link delay, so k_w cannot be recovered")
            job.payload = 0.0
            job.linkDelay = 0.0 if mode == "zero" else k * seconds[i]
        out.append(SimulationSnapshot(snap.currentMinute, list(snap.satellites), jobs))
    return out


def world_paths():
    return [str(p) for p in load_world_paths(os.environ.get("GA_WORLDS_DIR", "data/worlds"))]
