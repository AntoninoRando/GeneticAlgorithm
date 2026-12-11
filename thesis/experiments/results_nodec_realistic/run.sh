#!/usr/bin/env bash
cd /mnt/c/Users/anton/Documents/Projects/GeneticAlgorithm
export PYTHONPATH=$HOME/.cache/ga-scheduler-env/build
PY=$HOME/.cache/ga-scheduler-env/venv/bin/python
OUT=thesis/experiments/results_nodec_realistic
{ date -u +"hashes taken %Y-%m-%dT%H:%M:%SZ, before training"; sha256sum $OUT/README.md $OUT/posthoc.py thesis/experiments/run_ablation.py; } > $OUT/plan_hashes.txt
$PY -c "import scheduler; print('build_type', scheduler.build_type, 'optimized', scheduler.optimized)" > $OUT/build.txt
uptime >> $OUT/build.txt
git rev-parse HEAD > $OUT/commit.txt
git status --short >> $OUT/commit.txt
git diff HEAD > $OUT/working_tree.patch
start=$(date +%s)
$PY thesis/experiments/run_ablation.py --seeds 20 --seed-start 0 \
    --configs noprofile,noprofile_nodec --reference noprofile \
    --worlds-dir data/realistic/worlds --split runfolds \
    --out $OUT > $OUT/run_output.txt 2>&1
echo "rc=$? seconds=$(( $(date +%s) - start ))"
grep -v -e '^Extracting' -e '^Found' $OUT/run_output.txt | tail -6
$PY -I $OUT/posthoc.py > $OUT/posthoc_output.txt 2>&1
echo "posthoc rc=$?"
cat $OUT/posthoc_output.txt
