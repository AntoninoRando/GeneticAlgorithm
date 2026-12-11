"""POST HOC (after the run, after the referee review): how many stored winning rules
read the seven inputs main.py now leaves out by default (PROFILE_INPUTS,
literature_notes.md section 20). Not part of the pre-registered analysis (Deviation 8).

    python3 thesis/experiments/results_runfolds_confirm/posthoc_inputs.py | tee \
        thesis/experiments/results_runfolds_confirm/posthoc_inputs_output.txt
"""
import json, re
import os
F = os.path.dirname(os.path.abspath(__file__))
PROFILE = ("job.ram", "sat.elevationAngle", "sat.latency", "sat.bandwidth",
           "sat.networkCapacity", "sat.cpuCapacity", "sat.loadRatio")
OTHER = ("job.executionTime", "sat.remainingEnergy")
names = lambda t: set(re.findall(r"(?:job|sat)\.[A-Za-z]+", t))
count = {}
for b in range(20):
    for r in json.load(open(f"{F}/b{b:02d}/ablation.json")):
        n = names(r["tree"]); c = count.setdefault(r["config"], [0, 0, 0])
        c[0] += 1; c[1] += bool(n & set(PROFILE)); c[2] += bool(n & set(PROFILE + OTHER))
for k, (n, p, po) in count.items():
    print(f"{k}: {n} rules; read a profile input: {p}; profile or executionTime/remainingEnergy: {po}")
