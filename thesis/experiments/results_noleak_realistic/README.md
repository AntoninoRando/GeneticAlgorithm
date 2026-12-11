# nohops vs noleak (generated data)

Command (2026-12-11, uncommitted working tree on top of commit 61549b7):

    python3 thesis/experiments/run_ablation.py --seeds 20 --configs nohops,noleak \
        --reference nohops --worlds-dir data/realistic/worlds --split first20 \
        --out thesis/experiments/results_noleak_realistic

(`--split first20` was added on 2026-12-11, when the default split on multi-run
worlds became folds over runs; this run used worlds 0-19 / 20-149, the only
split then. See `thesis/literature_notes.md` section 16.)

Seeds 0 to 19 for both configurations. `nohops` leaves out `job.numberOfHops`;
`noleak` also leaves out `job.transferTime`. Generated worlds
(`data/realistic/worlds`): never pool these results with `data/worlds`.
Analysis and decision: `thesis/literature_notes.md`, section 14.

Post-hoc checks (leak counts, fixed rules on the test worlds, statistics with
the bootstrap interval, per-seed collapses), reproducible from `ablation.json`
and the worlds:

    python3 thesis/experiments/results_noleak_realistic/posthoc.py
