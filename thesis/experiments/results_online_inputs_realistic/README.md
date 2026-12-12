# Which inputs a rule may read under the online decoder: diagnostic (generated data)

Exploratory. No GP run, no hypothesis test. Generated worlds (`data/realistic/worlds`, 150
worlds), real units, online decoder, estimated transfer: never pool with results of the default
loader, the batch decoder or `data/worlds`. All 150 worlds are used, and they are the worlds a
later experiment would use, so nothing here is a confirmation. Decision record:
`thesis/literature_notes.md`, section 21 (decided on 2026-12-11: the inputs stay as they are) and section 22 (the leakage
audit, last part of this file).

Written on 2026-12-11, after the fitness experiment
(`../results_online_fitness_realistic/`) found that no fitness gave a rule better on average
than the hand-written "most energy left" and that the sampled search space holds almost nothing
better. Corrected the same day after an independent review (see "Corrections" below).

```
python3 thesis/experiments/results_online_inputs_realistic/diagnostic.py
python3 thesis/experiments/results_online_inputs_realistic/candidate_inputs.py
python3 thesis/experiments/results_online_inputs_realistic/leak_audit.py          # audit
python3 thesis/experiments/results_online_inputs_realistic/leak_audit_causes.py   # audit
python3 thesis/experiments/results_online_inputs_realistic/candidate_set.py       # the two satellite sets, last section
```

Outputs: `diagnostic_output.txt`, `candidate_inputs_output.txt`. Both scripts are deterministic.
Build `RelWithDebInfo`.

## What was measured

1. **8 of the 17 inputs are constant** in all 150 worlds and are never updated by the decoder:
   `job.ram`, `job.disk`, `sat.latency`, `sat.networkBusyUntil`, `sat.cpuCapacity`,
   `sat.networkCapacity`, `sat.energyReserved`, `sat.loadRatio`. Nine carry information. Seven
   of the eight are 0 and `sat.cpuCapacity` is 5. The trees of this project have no numeric
   constants (ephemeral constants are disabled, `method.tex`), so these eight are also the only
   constants a tree can use.
2. **A Python replica of the online decoder** gives the same schedule as the C++ decoder for
   the five hand-written rules in 150 of 150 worlds (same jobs on the same satellites, start
   and end times equal). Sections 3 and 5 rest on it.
3. **Why "most energy left" rejects jobs** (1719 of 14359, pooled C 0.8803). "Alone" means on
   the idle satellite with its initial battery, the one reconstructed for the start of the
   world:

   | Cause | Jobs | Share of all jobs |
   |---|---|---|
   | No linked satellite could run the job alone | 981 | 0.068 |
   | ... of which the deadline on every linked satellite | 636 | 0.044 |
   | ... of which the battery on every linked satellite | 123 | 0.009 |
   | ... of which several causes | 222 | 0.015 |
   | Some satellite could alone, but earlier jobs used up the batteries | 689 | 0.048 |
   | Some satellite could alone, but the job would wait for a slot | 31 | 0.002 |
   | Some satellite could alone; both | 18 | 0.001 |

   The last three rows (738 jobs, 0.051) are **not** "jobs some schedule would accept": each
   could be served by itself, not all of them together. The bound of point 4 allows at most
   0.034 more on average.
4. **A tighter upper bound on C**, from the batteries of the satellites each job is linked to:
   0.9145, against 0.9295 for the pooled-battery ceiling used so far (`rx.online_ceiling`).
   Statement and proof: docstring of `battery_bound`, and `experiments.tex`. It holds for
   **any** scheduler, including one that may refuse jobs, because the proof never uses that
   the decoder accepts every feasible job. It ignores time, so it need not be reachable.
   "Most energy left" (0.8809; all three figures are means over worlds of each world's ratio)
   equals the bound in 109 of 150 worlds and is at least one job below it in 39. Mean gap
   0.034, median 0, largest 0.38. A time-free greedy packing (not a schedule) gives 0.9001.
5. **Hand-written rules with the replica.** Six rules besides the reference; all are listed.
   That they were fixed before their results were seen is asserted, not recorded. Only the
   three marked "new information" read something no input carries; the other three are
   controls, which for one job order the satellites as an existing rule does. All are
   parameter-free: no rule that switches behaviour with the size of the job was tried.

   | Rule | mean C | worlds above / equal / below |
   |---|---|---|
   | Most energy left (reference) | 0.8809 | |
   | Least energy left that fits (control, expressible today) | 0.8548 | 3 / 77 / 70 |
   | Largest slack (control: the same as earliest completion) | 0.8609 | 2 / 76 / 72 |
   | New information: least time left in view first | 0.8670 | 7 / 90 / 53 |
   | New information: most time left in view first | 0.8703 | 3 / 116 / 31 |
   | New information: most energy per time left in view | 0.8804 | 8 / 135 / 7 |
   | Energy left after the job over job energy (control: the same as the reference) | 0.8809 | 0 / 150 / 0 |

   Only 31 of 1484 satellites leave the view before the last arrival of their world.
6. **The candidate inputs carry no new information, but a tree cannot build them**
   (`candidate_inputs.py`).
   - `Job.deadline` equals `(1 + delta)(job.executionTime + job.imageSize / b_isl)` exactly
     (delta 0.1; b_isl the nominal 2150 MB/s, not the satellite's rate).
   - `Job.energy` is 5.0 J per ms of `job.executionTime` plus a negligible term for the size:
     `|energy / 5 - executionTime|` is at most 0.52 ms for jobs completed in the log and 1.00 ms
     for rejected ones, the rounding of the execution time to whole milliseconds. The relative
     residual is above 5% for 1.1% of the completed and 13.6% of the rejected jobs (very short
     ones).
   - So both are determined by inputs a rule reads. A tree still cannot compute them: it has
     no 1.1, no 1/2150 and no 5 (except `sat.cpuCapacity`, which happens to be 5). For one job
     the *ordering* of the satellites by slack needs no constant (it is the ordering by
     completion time), but any use of the size of the deadline or of the energy does.
   - Legitimacy [kaufman2011leakage, section 20 of the notes]: AUC against the logged outcome
     0.573 for `Job.energy`, 0.573 for `job.executionTime`, 0.554 for the deadline, 0.512 for
     the residual of the energy. The AUC does not settle it. Both `job.executionTime` and
     `Job.energy` are built differently for completed and for rejected rows
     (`real_units.load_real_world`), and `job.executionTime` is already an input. The
     legitimacy check was made afterwards: "Leakage audit" below.

## Reading

- For the success rate, this setting leaves little to any scheduler: at most 0.034 on average
  above the best hand-written rule, nothing in 109 of the 150 worlds. That says nothing about
  the response time.
- What a rule could still affect is which batteries are emptied. Whether choosing differently,
  or refusing jobs, recovers any of the 0.034 was not measured.
- Deadline and energy inputs would add expressiveness (ready-made scaled quantities), not
  information. The diagnostic has no evidence that this helps or that it does not.

## Corrections after review (2026-12-11)

- The first version said a rule "can already compute" the deadline, the slack and the energy.
  It cannot: the trees have no constants. The information is there; the expression is not.
- The first version called three rules "avoidable" rejections and said an admission decision
  "is where the measured room is". The bound covers refusing schedulers too, and nothing
  measured shows that refusing gains anything.
- The pooled ceiling was called "Proposition 4"; Proposition 4 of `method.tex` bounds the
  response time and the energy, not C.
- The logged outcome is now read from the Status column, not from "transfer time > 0".

## Not covered

- The optimum of the online problem: the bound is a relaxation.
- Rules that switch behaviour with the size of the job; any rule with constants.
- Whether dropping the constant inputs, or adding the deadline and the energy, helps the
  search: no GP run was made.
- A decoder in which the rule may refuse a job.
- The response time.

## Leakage audit of the real-units loader (2026-12-11)

Asked for by the user after the diagnostic above ("keep the inputs, audit first"). Read-only,
exploratory: no GP run, no test, no interval (jobs and satellites are clustered in 150 worlds
from 5 runs). Generated data (seed 2026, 5 runs), build `RelWithDebInfo`, nothing committed.
Scripts and outputs: `leak_audit.py` -> `leak_audit_output.txt` (associations), and
`leak_audit_causes.py` -> `leak_audit_causes_output.txt` (where they come from; written after
an independent review found the first explanations asserted, not measured). Both are
deterministic. Decision record: `thesis/literature_notes.md`, section 22.

**Criterion** (`method.tex`, Section "legitimate inputs", transferred from
[kaufman2011leakage]): a value is legitimate if it is available when the decision is taken.
How the value is built decides. The AUCs below do not decide anything; no threshold was fixed
before looking at them. They show where a construction leaves a trace.

**Scope.** The online decoder with the estimated transfer model, and the 17 inputs of the
online configurations: `job.transferTime` and `job.numberOfHops` are excluded. The loader still
fills both with the logged outcome; a configuration that reads them is not covered.

**How each value is built** (from `data_processing/real_units.py` and
`data_processing/realistic_trace/simulator.py`):

| Value | Read by | Built from | Available at decision time? |
|---|---|---|---|
| `job.arrivalTime` | rule, decoder | the arrival column | yes |
| `job.imageSize` | rule | the task's size | yes |
| `job.executionTime` | rule, decoder | the task's CPU demand: on a rejected row the logged "Execution time"; on a completed row `Energy_CPU / rho`, with `rho` estimated from all worlds | yes, **if** the CPU energy is `rho` times the demand with one `rho` for the data set. True here: the generator charges `e c C^3` with one frequency for all five runs (`report.json`: `e C^3` = 5000.0000 J/s, the loader's estimate 4999.9493). It fails for a data set that joins runs with different frequencies, and is an assumption for the original log |
| `Job.deadline` | decoder | 1.1 x (CPU demand + size / nominal rate) | yes; it is the simulator's own admission test |
| `Job.energy` | decoder | completed row: the logged total = CPU energy + network energy, and the logged network energy is `P_net` x size / nominal rate for the CPU-and-data type and 0 for the others (`simulator.py`, lines 459 and 479); rejected row: `rho c + P_net` x size / nominal rate for every type | yes: a function of the demand, the size and the type. The two branches differ by the network term of the small payloads, far below a joule |
| `sat.remainingEnergy` (start) | rule, decoder | the battery logged by the satellite's last completion before the world starts (1182 satellites, 79.6%); else the value just before its first completion of the run, read from a later row (291, 19.6%); else from its rejected rows (11, 0.7%) | a state before the world. The 291 values read from a later row are within 2.2 J of the initial 100 kJ (in 208 cases the row is one of the world's own). An upper estimate: requests in progress are ignored |
| `sat.elevationAngle`, `sat.cpuBusyUntil` (dome entry), sunset | rule / decoder | `visibility.csv`: orbital geometry | yes |
| `sat.bandwidth` (link rate) | rule, decoder | a random draw per satellite, seeded per world | yes; it is not the log's rate |
| `pair.transferEstimate` | rule, decoder | size / link rate + distance from the job's access point | the access point is the logged run's own first step, taken as part of the arrival |
| `sat.completedTasks`, `sat.cpuBusyUntil`, `sat.remainingEnergy` while decoding | rule | the decoder's own state | yes |
| **the set of satellites of a world** | decoder | **the servers named in the world's first 100 rows** (67 of the 150 world files have more) | **no: it is built from what the logged run did in the window** |
| the set of jobs | decoder | the logged rows | 57 of 15034 generated requests have no row: 37 dropped at the access-point step, 20 still in service when their run ended (`report.json`) |

`rho` and the battery timeline are computed from all worlds, training and test: they describe
the system. Not read by a rule or by the online decoder: the access-point flag, `cpuSlots`
(5 everywhere), the energy rate (unused when `Job.energy` is set).

**Measured: associations** (`leak_audit_output.txt`; AUC = P(larger for the positive class) +
P(equal)/2; "pooled" over the 150 worlds, "per world" = median of the worlds' own AUCs):

| Value | Against | Pooled | Per world |
|---|---|---|---|
| `job.arrivalTime` | logged status of the job (10326 completed, 4033 rejected) | 0.493 | 0.466 |
| `job.imageSize` | same | 0.433 | 0.406 |
| `job.executionTime` | same | 0.573 | 0.656 |
| `Job.deadline` (decoder) | same | 0.554 | 0.612 |
| `Job.energy` (decoder) | same | 0.573 | 0.657 |
| number of linked candidates (not a value a rule reads) | same | 0.705 | 0.500 |
| `sat.remainingEnergy` at the start | the satellite has a completed row in the world (1194) or not (290) | 0.633 | 0.571 (quartiles 0.154 to 0.750) |
| `sat.elevationAngle` | same | 0.434 | 0.389 |
| `sat.bandwidth` (random draw, the control) | same | 0.481 | 0.500 |
| `sat.cpuBusyUntil` at the start | same | 0.501 | 0.500 |
| sunset (decoder) | same | 0.518 | 0.571 |
| access-point flag (not read) | same | 0.384 | 0.286 |

Does a value single out the satellite the logged run chose among a job's linked candidates
(10318 completed jobs, chance 0.126)? P(the logged choice has the larger value than another
candidate): `sat.remainingEnergy` 0.657 (strictly the largest for 16.3% of the jobs), sunset
0.580, `sat.bandwidth` 0.500, `sat.cpuBusyUntil` 0.499, `pair.transferEstimate` 0.479,
`sat.elevationAngle` 0.410 (strictly the smallest for 16.3%). No value identifies the logged
choice exactly. The rule "most energy left" sends 28.9% of the accepted jobs that the log
completed to the logged satellite, 2.3 times the chance among linked candidates (the chance
among feasible candidates is higher and was not computed).

**Measured: where the associations come from** (`leak_audit_causes_output.txt`; decoder
figures are for the rule "most energy left"):

| Logged outcome | Jobs | Median execution time | AUC execution time, completed against this class | AUC size | The decoder rejects |
|---|---|---|---|---|---|
| completed | 10326 | 128 ms | | | 1.6% |
| not enough energy for CPU, at the chosen node | 1849 | 118 ms | 0.503 | 0.605 | 34.8% |
| no suitable server, at the access point | 1424 | 7 ms | 0.804 | 0.375 | 48.2% |
| not enough energy for CPU+NET, at the chosen node | 687 | 403 ms | 0.298 | 0.102 | 33.2% |
| deadline exceeded, at the node | 73 | 157 ms | 0.436 | 0.295 | 0.0% |

| AUC against | execution time: logged outcome | execution time: decoder's outcome | size: logged outcome | size: decoder's outcome |
|---|---|---|---|---|
| all jobs | 0.573 | 0.638 | 0.433 | 0.539 |
| CPU-intensive | 0.523 | 0.506 | 0.493 | 0.500 |
| CPU-and-data | 0.613 | 0.445 | 0.306 | 0.525 |
| generic service | 0.673 | 0.809 | 0.503 | 0.512 |

- *Execution time.* The pooled 0.573 is the net of two opposite parts. 35% of the logged
  rejections are "no suitable server": very short requests (median 7 ms; all 206 jobs at the
  1 ms floor are in this class), which have almost no slack because the deadline is 1.1 times
  the demand. The decoder shares this mechanism for them: it rejects 48% of the class, 198 of
  the 206 floor jobs, and against its own outcome the execution time of the generic service has
  AUC 0.809. The other 63% are battery rejections at the node the logged run chose; there the
  rejected requests are not shorter (0.503) or are longer (0.298), and the decoder accepts two
  thirds of them. Among the 12640 jobs the decoder accepts, the execution time against the
  logged status is 0.520.
- *Size.* The association (0.433; 0.306 within the CPU-and-data type) comes from the logged
  system, not from anything the decoder shares: the simulator counts the payload's time on the
  link twice in its completion estimate, so a megabyte costs it 0.13 to 0.42 ms of slack, while
  in the decoder a megabyte gains 0.05 to 0.19 ms; and the CPU+NET battery rejections are large
  payloads (median 8.5 MB). Against the decoder's outcome the sign is reversed (0.539; 0.525).
- *Battery of a satellite against "has a completed row"* (0.633) is a mixture and says nothing
  about the logged policy: the 290 satellites without a completed row are 149 named only by
  battery rejections (median battery 36 J, all below 5 kJ; AUC against the others 0.991), 138
  named only by "no suitable server", which is logged at the access point (median 99998 J; AUC
  0.240), and 3 mixed. The figure for the policy's choice is the 0.657 above; the logged policy
  scores a node by its battery share (weight 0.7) and its waiting time (`simulator._score`).
- *Elevation* (0.410 for the logged choice, 0.434 for satellites with a completed row): no
  cause was established.
- *Number of linked candidates* (0.705 pooled, 0.500 per world) and the number of true
  neighbours (0.693 pooled): differences between worlds, which a rule cannot read.

**Measured: the candidate set.**

- The simulator offers a request the neighbours of its access point that are in the dome: 9.70
  per job on average. Self-check of that reconstruction: the node a row names is among them in
  12935 of 12935 rows whose node is not the access point (this cannot see a satellite listed in
  excess; the first version did list some, see the correction in the next section).
- 81.7% of the offered neighbours are in the world's set (7.93 per job; 6.53 with a starting
  battery that covers the job's energy); for 5688 of 14359 jobs all of them are. 2.19 offered
  satellites are missing per world (none in 49 worlds). The satellite the logged run chose is
  always in the set, by construction. 4.8% of the linked candidates the decoder offers are not
  in-dome neighbours at the job's arrival (the decoder tests entry and sunset by time).
- The set is "the servers the rows name", not "the satellites the logged run used": 290 of its
  1484 members (19.5%) ran nothing in the window. They are the 149 drained satellites and 138
  access points above, present only because the logged run failed at them. The set is selected
  on rejections as well as on completions.
- Alternatives: the visibility file has 14.11 satellites in the dome at some sample of a window,
  against 9.89 in the set; 4.21 per world are in the dome and not in the set (632 in all; the
  battery timeline knows 622 of them and not 10, which no row of the run names).

**Reading.**

- *The values a rule reads are available at decision time, by construction, on this data and
  in the scope above.* No exact marker of the logged outcome or of the logged choice was found.
  This is weaker than "no association": several values are associated with the logged outcome.
- *Not every association has a cause the decoder shares.* The deadline mechanism for very short
  requests is shared. The size association comes from a simulator rule the decoder does not
  have, and most logged rejections are battery rejections that the decoder mostly accepts. So
  the associations are not evidence for or against legitimacy; the construction is.
- *The set of satellites does not meet the criterion.* It is built from the outcome of the
  window itself, rejections included, and every result of this setting is conditional on it.
  Its effect on C and on the differences between rules was not measured by the audit; for the
  hand-written rules it is measured in the next section.

**Not covered.** The original log (`data/worlds`, absent here); the effect of the candidate
set on any result; the chance level among feasible candidates; the cause of the elevation
association; intervals for the AUCs; the access-point choice, taken as given; a search for a
rule that exploits a leak; rules other than "most energy left" in the decoder figures.

**Corrections after review (2026-12-11).** The first write-up said that the associations "have
a cause that also acts in this decoder": measured, that holds only for the very short requests.
It quoted 0.633 as evidence about the logged policy (it is a mixture; the policy figure is
0.657), described the set as the satellites the logged run "used" (a fifth of them ran
nothing), said that `Job.energy` of a completed row contains the network energy of the logged
route (it does not: the logged network energy depends on the size and the type only), and
offered as a consistency check a comparison that holds on any data (`rho` is the largest ratio
of CPU energy to execution time, so `Energy_CPU / rho` can never exceed the execution time);
the check was removed and replaced by the generator's report.

## The satellite set "dome" against "named" (2026-12-11)

After the audit the user chose to add an opt-in satellite set (`thesis/literature_notes.md`,
section 22, option (b)): `load_real_world(..., satellites="dome")`, `main.py --dome-satellites`,
`run_ablation.py --dome-satellites`, `GA_SATELLITES=dome` for the experiment scripts. A world
then has every satellite that is in the listening dome at some visibility sample of its window,
whether a row names it or not. The default ("named": the servers the rows name) is unchanged,
and so is every earlier result.

`candidate_set.py` -> `candidate_set_output.txt`. Descriptive: the rules are deterministic,
there is no GP run and no test. **The two sets are two problems, not two methods: nothing here
says one is better, and their results must never be pooled.** Same 150 generated worlds (5
runs), online decoder, estimated transfer, link rule "neighbours".

**Correction after review (same day).** The first version read, at the boundary between two
simulation runs, the visibility samples of the previous run as well: the last sample of a run
and the first sample of the next one have the same trace time. Four worlds (the first of runs
1 to 4) then held 14 to 20 satellites of another run, each with a full battery. `Visibility`
and `Geometry` now read one run at a time (tests in `tests/test_real_units.py`). The success
rates moved in the fifth decimal; several counts changed (10 satellites get the fall-back
battery, not 74), and so did the audit's figures for what the simulator offers (9.70 per job,
not 9.77; 81.7% in the named set, not 81.2%). Every number in this file is from the corrected
code. The "named" instances were not affected (no satellite is in two runs on this data).

**The instances.**

| | named | dome |
|---|---|---|
| satellites per world (mean; min to max) | 9.89; 4 to 16 | 14.11; 8 to 22 |
| linked candidates per job | 8.34 | 10.17 |
| share of the neighbours the simulator offers that are in the set | 0.817 | 1.000 |
| linked candidates that are not such a neighbour at arrival | 0.048 | 0.046 |

- Every named satellite is in the dome set with the same battery, sunset and dome entry (1484
  of 1484).
- 632 satellites are only in the dome set. The battery timeline gives the battery of 622 of
  them (605 from their last completion before the world, 16 from before their first, 1 from a
  rejected row). No row of the run names the other 10: they get the largest battery the log
  shows for the run, 100000 J in each of the five runs.
- The added satellites are mostly drained: median battery 323 J, 70% below 5 kJ, against a
  median of 41491 J (24.5% below 5 kJ) for the named ones.
- Under "dome" the link rate of a satellite is drawn from a generator seeded with the world's
  seed and the satellite's name, so the two instances also differ in the link rates of the
  satellites they share. The control below separates the two effects.

**Rules.** "Control" is the named satellites with the link rates of the dome instance.

| Rule | C, named | C, dome | Difference (mean; worlds +/0/-) | Per run | Rates only (control minus named) | Added satellites only (dome minus control; worlds +/0/-) | Accepted jobs sent to a satellite the window does not name |
|---|---|---|---|---|---|---|---|
| First feasible satellite | 0.8704 | 0.8730 | +0.0026; 25/120/5 | +0.0014 to +0.0038 | -0.0002 | +0.0028; 23/126/1 | 3.3% |
| Earliest start | 0.8704 | 0.8731 | +0.0026; 23/122/5 | +0.0007 to +0.0039 | -0.0002 | +0.0028; 21/128/1 | 3.3% |
| Least-loaded satellite | 0.8672 | 0.8709 | +0.0037; 29/113/8 | +0.0010 to +0.0067 | -0.0002 | +0.0039; 28/119/3 | 4.7% |
| Most energy left | 0.8809 | 0.8832 | +0.0024; 17/128/5 | +0.0000 to +0.0038 | -0.0003 | +0.0027; 17/133/0 | 0.4% |
| Fastest link | 0.8605 | 0.8636 | +0.0030; 38/89/23 | +0.0009 to +0.0060 | -0.0002 | +0.0032; 25/124/1 | 2.7% |

The order of the five rules by mean C is the same on both sets (two of them, "earliest start"
and "first feasible satellite", are within 0.0001 of each other on both), and the distance
from the best to the worst is 0.0203 and 0.0197. The median difference per world is 0 for every
rule. All five rules have the same C in 64 and 62 of the 150 worlds; "most energy left" is
strictly above the other four in 22 and 22. The mean response time is about 2 ms lower on
"dome" for every rule (323.8 against 321.9 ms for "most energy left").

**Counterfactual: the battery of the added satellites.** Instances that differ from "dome" only
in the battery of the satellites the window's rows do not name. Of those 632 satellites, 440
hold less than 5 kJ as logged, 192 hold 5 kJ or more and 78 more than 50 kJ.

| Rule | C, dome | check: added satellites emptied | all added satellites full (100 kJ) | only those below 5 kJ refilled |
|---|---|---|---|---|
| First feasible satellite | 0.8730 | 0.8701 | 0.9355 | 0.9355 |
| Earliest start | 0.8731 | 0.8702 | 0.9359 | 0.9359 |
| Least-loaded satellite | 0.8709 | 0.8670 | 0.9361 | 0.9361 |
| Most energy left | 0.8832 | 0.8806 | 0.9424 | 0.9424 |
| Fastest link | 0.8636 | 0.8604 | 0.9290 | 0.9290 |

The first column is a check, not a test: a satellite with 0 J can run nothing, so C must equal
the control's, and it does in all 150 worlds for every rule. The two others are the
counterfactuals. With every added satellite full, C rises by 0.059 to 0.065, the order of the
rules changes ("least-loaded satellite" becomes second) and the distance from the best to the
worst falls to 0.0134. Refilling only the 440 that hold less than 5 kJ gives the same figures
to four decimals.

**Bounds.**

| Upper bounds on C (means over worlds) | named | dome |
|---|---|---|
| a job is feasible alone on some satellite | 0.9319 | 0.9363 |
| pooled batteries | 0.9295 | 0.9353 |
| battery bound (section 21) | 0.9145 | 0.9162 |
| "most energy left" | 0.8809 | 0.8832 |
| gap of the rule to the battery bound | 0.0337 | 0.0330 |
| worlds in which the rule is less than one job below the bound | 111 of 150 | 109 of 150 |

**Reading.**

- *Size.* On this data the larger set raises the mean success rate of the hand-written rules
  by 0.0024 to 0.0037 (per run 0.0000 to 0.0067, never negative; median per world 0). The link
  rates account for -0.0002 to -0.0003 of it and the added satellites for +0.0027 to +0.0039.
- *Yardstick.* That is as large as the differences read elsewhere in this setting (0.8793 for
  random search against 0.8809 for the best hand-written rule; 0.8794 against 0.8754 between
  two fitnesses). So it is small next to the room under the bound (0.033) and not small next
  to the differences between methods: a comparison made on the named set cannot be assumed to
  hold on the dome set.
- *Why the added satellites change so little* (from the counterfactual, not only read off a
  median): 440 of the 632 are satellites the logged run drained earlier in the same run. If
  those alone had a full battery, C would be 0.06 higher and the order of the rules would
  change; the 192 that are not drained are there in both cases and do not bring that. The
  selection made by the logged run is therefore carried by the batteries, not by the list:
  "dome" removes the selection of the list, and the batteries, a state from before the window,
  still hold what the logged policy did.
- *Per world.* "Never negative" is per simulation run. Per world, C is lower on "dome" in 5,
  5, 8, 5 and 23 of the 150 worlds (rules in the order of the table), almost all from the
  redrawn link rates: against the control it is lower in 1, 1, 3, 0 and 1.
- *What the instance still takes from the logged run under "dome":* the batteries (from rows of
  the whole run), the access point and the arrival time of each request, which requests are in
  the log at all (57 of 15034 are not: 37 dropped, 20 in service at the end of a run), and with
  them the two ends of the window. A request's candidates are still the neighbours of the
  access point the logged run chose.
- *Provenance.* Each stored output begins with its command, the commit, a fingerprint of the
  data and the satellite set. The outputs stored here (and `posthoc.txt`, `posthoc_constant.txt`
  of `results_online_realistic/`) were regenerated on a clean checkout of commit 3b62380 with a
  module built from it; apart from that line they are identical to those written before the
  commit. The scripts about
  the default set (`leak_audit.py`, `leak_audit_causes.py`, `diagnostic.py`, and `headroom.py`
  and `random_search.py` of `results_online_fitness_realistic/`) now set the satellite set to
  "named" themselves, so an exported `GA_SATELLITES` cannot change what they measure.

**Not covered.** A GP run on the dome set; rules other than these five; the original log;
option (c) of the notes (exactly the simulator's offer per job).
