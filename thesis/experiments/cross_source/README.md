# Cross-source formula test: source profile

Backs the numbers of `thesis/literature_notes.md` section 24 and of
`thesis/chapters/method.tex`, Section "Testing on another data source"
(`sec:cross-source`). Descriptive, no test; nothing here is an experiment.

- `source_profile.py`: per data source (each printed apart, never pooled),
  the load (tasks per world, satellites named per world, share of logged tasks
  rejected, worlds above the default row limit of 100), how strongly the logged
  execution time and remaining energy tell rejected from completed tasks (AUC
  per world, completed against rejected, median over worlds; only the
  execution-time figure is quoted in the thesis: the remaining energy was
  audited per satellite in literature_notes.md section 20, and its row-level
  figure is not what a rule reads), and the mean C of the
  hand-written rules (`run_experiments.BASELINES` plus "shortest execution
  first") on 20 evenly spaced worlds, seed 1000 + index, default loader and
  the decoder options of `main.default_config()`.
- `source_profile_output.txt`: its output, run on 2026-12-12 in WSL with the
  optimised module built with `g++ -O3 -DNDEBUG` (it reports
  `build_type=unknown`, as a module built without CMake does), on the working
  tree of branch `tmp/refactor` (uncommitted cross-source change on top of
  4c70ee5). `data/worlds` (the original log) is not on that machine.

Command (from the repository root, module on `PYTHONPATH`):

```
python3 thesis/experiments/cross_source/source_profile.py > thesis/experiments/cross_source/source_profile_output.txt
```

The loader prints progress lines; they were filtered out of the stored output.
