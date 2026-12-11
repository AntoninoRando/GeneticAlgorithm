#!/usr/bin/env bash
# The script that ran the analysis (from the repository root, in WSL).
cd /mnt/c/Users/anton/Documents/Projects/GeneticAlgorithm
export PYTHONPATH=$HOME/.cache/ga-scheduler-env/build
export GA_WORLDS_DIR=data/realistic/worlds
PY=$HOME/.cache/ga-scheduler-env/venv/bin/python
OUT=thesis/experiments/results_nodec_cause_realistic
cp $OUT/README.md $OUT/plan_prerun.md
{ date -u +"hashes taken %Y-%m-%dT%H:%M:%SZ, before scoring"
  sha256sum $OUT/plan_prerun.md $OUT/cause.py $OUT/run.sh \
            thesis/experiments/results_noprofile_realistic/posthoc.py \
            thesis/experiments/results_nodec_realistic/ablation.json; } > $OUT/plan_hashes.txt
$PY -c "import scheduler; print('build_type', scheduler.build_type, 'optimized', scheduler.optimized)" > $OUT/build.txt
git rev-parse HEAD > $OUT/commit.txt
git status --short >> $OUT/commit.txt
start=$(date +%s)
$PY $OUT/cause.py 2>&1 | grep -v -e '^Extracting' -e '^Found' > $OUT/cause_output.txt
echo "rc=${PIPESTATUS[0]} seconds=$(( $(date +%s) - start ))"
cat $OUT/cause_output.txt
