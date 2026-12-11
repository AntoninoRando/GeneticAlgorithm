"""Exploratory: do the candidate new inputs (Job.deadline, Job.energy) carry
information the present inputs do not, and do they reveal the logged outcome?

    python3 thesis/experiments/results_online_inputs_realistic/candidate_inputs.py

GENERATED data, real units.  The logged outcome of a job is the "Status" column
of its row (real_units._completed).  The AUC is P(value of a completed job is
larger) + P(equal)/2, as in literature_notes.md section 20: 0.5 means that the
value says nothing about the logged outcome.  Section 20 also says that the AUC
does not decide whether an input is legitimate: how the value is built does.

"No new information" is not "a tree can compute it": the trees of this project
have no numeric constants (ephemeral constants are disabled, method.tex), so a
tree cannot multiply by 1.1 or by 5 J per ms.  Needs numpy.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))


def auc(pos, neg):
    """P(pos > neg) + P(pos = neg)/2, by ranks."""
    allv = np.concatenate([pos, neg])
    order = allv.argsort(kind="stable")
    ranks = np.empty(len(allv))
    sorted_v = allv[order]
    i = 0
    while i < len(allv):
        j = i
        while j + 1 < len(allv) and sorted_v[j + 1] == sorted_v[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    return (ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def main():
    import run_experiments as rx
    os.environ[rx.WORLDS_DIR_ENV] = "data/realistic/worlds"
    os.environ[rx.REAL_UNITS_ENV] = "1"
    from data_processing import real_units as ru
    from data_processing.csv_preprocessing import load_world_paths
    from utils import _load_csv_rows
    snaps = rx.load_all_worlds()[0]
    paths = [str(p) for p in load_world_paths(os.environ[rx.WORLDS_DIR_ENV])]
    assert len(paths) == len(snaps)
    jobs, done = [], []
    for path, snap in zip(paths, snaps):
        rows = _load_csv_rows(path, rx.ROW_LIMIT)
        assert len(rows) == len(snap.jobs), f"{path}: rows and jobs differ"
        for row, job in zip(rows, snap.jobs):            # job.id is the row index
            if job.arrivalTime <= snap.currentMinute:
                jobs.append(job)
                done.append(ru._completed(row))
    done = np.array(done)
    e = np.array([j.executionTime for j in jobs], float)
    size = np.array([j.imageSize for j in jobs], float)
    dl = np.array([j.deadline for j in jobs], float)
    en = np.array([j.energy for j in jobs], float)
    print(f"GENERATED data, real units; {len(jobs)} jobs, {int(done.sum())} completed in the log, "
          f"{int((~done).sum())} rejected (Status column)\n")

    rebuilt = (1.0 + ru.DEADLINE_FACTOR) * (e + size / ru.NOMINAL_ISL_MB_PER_S * ru.MS_PER_S)
    print("Job.deadline against (1 + delta) * (job.executionTime + job.imageSize / b_isl), "
          f"delta = {ru.DEADLINE_FACTOR}, b_isl = {ru.NOMINAL_ISL_MB_PER_S:g} MB/s (the nominal rate, "
          "not the satellite's):")
    print(f"  largest absolute difference {np.abs(dl - rebuilt).max():.3e} ms: the deadline is determined "
          "by two inputs a rule reads (no new information)")
    print(f"  AUC of the deadline against the logged outcome: {auc(dl[done], dl[~done]):.3f}")

    X = np.column_stack([e, size])
    coef, *_ = np.linalg.lstsq(X, en, rcond=None)
    fit = X @ coef
    rel = (en - fit) / en
    r2 = 1 - ((en - fit) ** 2).sum() / ((en - en.mean()) ** 2).sum()
    print("\nJob.energy against a linear function of job.executionTime and job.imageSize (least squares, "
          "no intercept):")
    print(f"  coefficients {coef[0]:.6g} J per ms and {coef[1]:.6g} J per MB; R^2 = {r2:.6f} (pooled, "
          "dominated by the long jobs)")
    gap = np.abs(en / coef[0] - e)
    for label, m in (("completed in the log", done), ("rejected in the log", ~done)):
        q = np.quantile(rel[m], [0.0, 0.25, 0.5, 0.75, 1.0])
        print(f"  {label:21s}: |energy / {coef[0]:.3g} - executionTime| at most {gap[m].max():.2f} ms "
              f"(executionTime is rounded to whole ms, at least 1); relative residual min {q[0]:+.4f}, "
              f"quartiles {q[1]:+.4f} {q[2]:+.4f} {q[3]:+.4f}, max {q[4]:+.4f}; above 5% in absolute "
              f"value for {np.mean(np.abs(rel[m]) > 0.05):.3f} of them")
    print(f"  AUC against the logged outcome: energy {auc(en[done], en[~done]):.3f}, its relative residual "
          f"{auc(rel[done], rel[~done]):.3f}, the absolute value of that residual "
          f"{auc(np.abs(rel[done]), np.abs(rel[~done])):.3f}; for comparison job.executionTime "
          f"{auc(e[done], e[~done]):.3f}, job.imageSize {auc(size[done], size[~done]):.3f}")
    print("  how the values are built (real_units.load_real_world): for a job completed in the log, "
          "executionTime is the logged CPU energy over rho and energy the logged total; for a rejected "
          "one, executionTime is the logged 'Execution time' and energy a formula of it and the size. "
          "Both depend on the logged status, so both need the legitimacy check of section 20; it has not "
          "been made for the real-units loader.")


if __name__ == "__main__":
    main()
