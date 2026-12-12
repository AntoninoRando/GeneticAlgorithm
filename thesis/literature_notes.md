# Literature notes

Reading notes for `references.bib`, written 2026-10-21. They cover the six papers already in the bibliography and the references they led to. Every new BibTeX entry was checked against Crossref (DOI, authors, venue, pages) or against the paper itself.

## 1. What was read, and how

This was done in two passes. The first used open-access copies found on the web, because I had not yet opened your Google Drive folder. The second read the Drive folder, which contains all six original papers (including the two I could not get legitimately, the fog paper and the DTGPAM journal article), `GeneitProgrammingSEC.pdf` (which is the MTGPER paper) and your `Appunti` notes.

| Bib key | Paper | Where I read it | Coverage |
|---|---|---|---|
| `magliarisi2025orbit` | Magliarisi, Casalicchio, Salvatore (2025), *Orbit-aware task scheduling in SEC* | Open-access web version (CC BY). Springer blocks scripted downloads, so there is no local PDF | **Full text** |
| `icdcs_sc` | Magliarisi, Casalicchio, *Handling of energy- and time-constrained heterogeneous satellite computing services* | Drive: `IEEE_ICDCS_MCS.pdf`, plus Chapter 6 of `magliarisi2026thesis` | **Abstract, contributions, complexity and success-rate sections of the paper**; the rest via the thesis chapter. The PDF carries no author names |
| `koza1994gp` | Koza (1994) | Author's website, `papers/koza1994gp.pdf` (a Drive copy also exists) | **Full text** (35 pp.) |
| `mtgp_multicloud` | Sun et al. (2024) | Wellington repository, `papers/sun2024mtgp.pdf` (the Drive copy is the IEEE version) | **Full text** |
| `dtgpam` | Yang et al. (2025), journal article | Drive PDF, plus Chapter 3 of `yang2025thesis` | **Method: full, via the thesis chapter.** Journal article: contributions, parameter settings, results discussion and conclusions |
| `gp_fog` | Xu et al. (2023) | Drive PDF | **Abstract, contributions, method (representation and breeding), parameter and results discussion, conclusion.** Related work, simulator and the further-analysis sections were not read in detail |
| `zhang2025mtgper` | Zhang, Yang (2025), MTGPER | Drive: `GeneitProgrammingSEC.pdf` | **Full text** (figures and most of the reference list not inspected) |
| `zhang2018mtgp` | Zhang, Mei, Zhang (2018) | Author's homepage, `papers/zhang2018mtgp.pdf` | **Introduction, goals and conclusions** |
| `nguyen2017gpsurvey` | Nguyen, Mei, Zhang (2017) | Wellington repository, `papers/nguyen2017gpsurvey.pdf` | **Sections 3.3, 5.2 and the conclusions** |
| `magliarisi2026thesis` | Magliarisi (2026), PhD thesis, Sapienza | Open access | **Chapters 1 and 6**, abstract and publication list |
| `yang2025thesis` | Yang (2025), PhD thesis, Wellington | Open access | **Chapter 3** (DTGPAM) |

The open-access PDFs are in `thesis/papers/` and are gitignored, so they are not committed. The Drive PDFs were read through the Drive connector and are not copied into the repository. Your `Appunti` document confirms the same reading plan (MTGPER first, then Koza for GP basics, then the three GP-for-workflow papers) and its description of MTGPER matches the paper.

## 2. Summaries

### Satellite edge computing (SEC) scheduling

**`magliarisi2025orbit`**: *Orbit-aware task scheduling in SEC* (Cluster Computing 28, 2025)
- **Problem.** Ground-user tasks arrive at a LEO constellation. The scheduler must offload each task to a satellite edge node (SEN) and allocate resources there. The objective is the average response time, subject to deadline, memory and storage constraints (Eqs. 6–9).
- **Model.** Satellite motion comes from SGP4 and Starlink TLE data. A satellite counts as visible while its elevation is at least 40° (the "listening dome"), so each ground user has a "sunset time". Satellites have tens of neighbours within 659 km, not a four-neighbour grid. Each SEN is an M/M/1 non-preemptive priority queue with two priority classes.
- **Algorithms.** DTS-TMAX is decentralised: each SEN picks the feasible neighbour with the lowest response time, or propagates the search. OrbitAware additionally requires that the response time be shorter than the SEN's remaining visibility. Access points are chosen among satellites approaching the observer. A dynamic-priority scheme moves tasks between the two queue classes using waiting-time thresholds.
- **Evaluation.** SimPy discrete-event simulation, 40 satellites, 5 access points, service times of 10–50 s, a 600 s horizon, and a 20/80 high/low priority split. Dynamic priority beats static priority on success rate and mean response time. Fewer than 15% of requests finish after sunset under OrbitAware. DTS-TMAX and OrbitAware behave alike unless servers are overloaded.
- **Relevance to this thesis.** This is the problem, simulator and workload that `problem.tex` builds on. The paper deliberately uses fast heuristics rather than GA/optimisation, because satellite nodes cannot afford expensive decisions (its Related Work).

**`casalicchio2024dts`**: FMEC 2024. The precursor that introduced DTS-TMAX (cited as [15] in the journal paper). Not read; summarised from how the journal paper and the PhD thesis describe it.

**`icdcs_sc`**, read via `magliarisi2026thesis` Ch. 6
- **Extension.** It adds heterogeneous requests (generic, CPU-intensive, CPU-and-data-intensive, and data-intensive batch traffic), a per-SEN battery budget (a dynamic-voltage-scaling CPU energy model that grows with the cube of CPU frequency, plus 1 W transmission power), and result routing for the downlink.
- **Methods.** Distributed filter-and-select heuristics (minTime, OrbitAware, DTS variants) are compared with a weighted ILP and a hierarchical ILP (minimise time, then energy). The paper gives the heuristics O(n log n) per request (sorting n neighbours) against O(n^2.5) for the ILP, and explains why it chose heuristics: it prefers them to deep learning, genetic algorithms or optimisation because it needs a small performance footprint that scales with the constellation.
- **Results.** At λ = 10 req/s DTS-APopt and OrbitAware reach 76.5% and 75.7% success, against 34.7–37.2% for the two ILPs. The ILPs fail mostly on deadlines (79% of failures for the hierarchical ILP, 90.75% for the weighted one) because solving takes too long. The heuristics fail mostly on energy (about 61%). The ILPs give better load balancing and lower per-node energy, while the heuristics create hotspots around the access points. Heuristic selection costs O(|E|) or O(|E| log |E|). Greedy geometric routing beats B.A.T.M.A.N. on time, and B.A.T.M.A.N. finds shorter paths.
- **Agreement with the thesis.** Your sentence in `related_work.tex` (heuristics better on response time and success rate, ILP better on balancing and energy) matches this.
- **Inconsistencies.** The thesis calls the paper "submitted to ICDCS 2025", while a GitHub README cites "IEEE MASCOTS 2026". The thesis also lists two author sets for it. The venue and year are therefore still TODO in the bib.

**`magliarisi2026thesis`**: Sapienza PhD thesis (defended 11 May 2026) that bundles all of the above: the DTS framework, orbit-aware scheduling, the heterogeneous/energy chapter and a hybrid routing protocol. Its publication list also mentions an unpublished journal submission (*Offloading and resource allocation in SEC: long-running tasks performance analysis*, ICCK Journal of Systems Scalability). It is open access and the best single source on the simulator.

**Background cited by Magliarisi, added as context**
- `wang2023satellite`: vision and challenges of satellite computing.
- `leyva2023sec`: SEC for Earth observation.
- `han2020taskscheduling`: task scheduling on high-dynamic edge clusters.
- `wang2021ga`: genetic-algorithm computation offloading for multi-satellite tasks.
- `vallado2006spacetrack`: the SGP4 reference.

### Genetic programming for scheduling

**`koza1994gp`** is the founding paper. It frames problem solving as a search over programs, represented as trees of functions and terminals, and states the GP loop: random initial population, fitness evaluation, then reproduction and subtree crossover. Closure (every function must accept any value a terminal or function can return) and sufficiency are the preconditions, which is why protected division and similar operators exist. It also introduces automatically defined functions. Examples use populations of 500–10,000 and 51 generations.
- **Fit with this thesis.** `background.tex` cites it for the GP loop. Its closure requirement is the reason `method.tex` needs protected operators (an inference from the paper, not a claim the paper makes about this project).

**`nguyen2017gpsurvey`** is the main survey of GP hyper-heuristics for scheduling. Its unified framework has these components: meta-algorithm, component to evolve, representation, evaluation model, search mechanism and post-processing. Section 5.2 says there are two ways to evolve several decision rules at once: a richer representation holding multiple rules with custom operators, or cooperative coevolution of several subpopulations. It also advises against evolving every component, because search space and evaluation cost grow. The paper was read in part. It is the best citation for the choice between one tree and several.

**`zhang2018mtgp`** proposes multi-tree GP (MTGP) for dynamic flexible job shop scheduling, evolving a routing rule and a sequencing rule together. It adds a tree-swapping crossover (sMTGP) and compares against cooperative coevolution (CCGP). MTGP and sMTGP give better performance, smaller rules and shorter training than CCGP. This is the source of the MTGP and sMTGP names used in `related_work.tex`, which currently has no citation for them.

**`xiao2022cccgp`**: cooperative-coevolution GP hyper-heuristic for workflow scheduling. Cited by both Sun and Yang as the alternative to multi-tree. Not read.

### Cloud/fog workflow scheduling with GP

**`yang2025thesis` Ch. 3 / `dtgpam`**: DTGPAM
- **Individual.** Two trees, a VM selection rule (VMSR) and a task selection rule (TSR), evolved as one individual, for deadline-constrained dynamic workflow scheduling in the cloud.
- **Adaptive mutation.** Two levels. Tree level: a vector `ts = [p_both, p_vmsr, p_tsr]` is derived from a Beta distribution whose parameter α is adjusted by the 1/5 success rule on the mutation success ratio. Terminal level: terminal-weight vectors for each tree are estimated by maximum likelihood (convex optimisation with water-filling) from the best individuals, and a sampling ratio mixes them with uniform sampling.
- **Results.** Baselines are JIC-FCFS, HEFT-FCFS, plain DTGP and a frequency-weighted DTGP_f. DTGPAM gets the lowest mean cost in about half of 15 test scenarios and is significantly better mainly under loose deadlines (ξ = 12, 18, 24). Under tight deadlines (ξ = 1, 6) it is **not** significantly better than plain DTGP. It is insensitive to the initial α. Evolved rules are interpretable (VMR and LFT dominate the VM rules).
- **Journal article vs thesis.** The journal paper (Drive copy) has the same contributions and conclusions. Its GP settings are population 1024, 51 generations, one elite, tournament size 7, initial depth 2–6 and maximum depth 8. It reports the same pattern: significantly better under loose deadlines, not under the tightest ones.

**`gp_fog`**: Xu et al., *GP for dynamic workflow scheduling in fog computing*
- **Problem.** Workflows released by mobile devices can run on the device, an edge server or the cloud, all with limited resources. The objective is makespan. It proposes a new problem model, a new discrete-event simulator, and two decision points: routing (when a task is ready) and sequencing (when a processor is idle).
- **Method.** Multi-tree GP with two trees per individual (routing and sequencing). Both trees share one terminal set of ten terminals (queue length, queued work and so on). Initialisation is ramped half-and-half, selection is tournament, and breeding uses reproduction, subtree mutation and the tree-swapping crossover of `zhang2018mtgp`.
- **Results.** Nine scenarios of different scale (30 or 50 workflows, one to three mobile devices). The abstract claims makespan reductions of up to 50%, and the results text says the hand-designed baselines (HEFT and others) were two to three times worse. The paper counts seven baselines in one place and four in another.
- **Why it matters here.** It is the closest structural match to the routing and queuing split in SEC, and it is the source of the idea that the same terminals can feed both rules.

**`mtgp_multicloud`**: Sun et al.
- **Contribution.** Three trees per individual: task selection, cloud selection and instance selection. Rule priorities are minimised, so a lower value means higher precedence. There are 22 terminals in four groups (task, workflow, instance, cloud), the function set is {+, −, ×, protected ÷, max, min}, and the objective is total monetary cost under workflow deadlines.
- **Parameters.** Population 200, 50 generations, ramped half-and-half with depth 2–7, elitism 5, max depth 8, crossover 0.8, mutation 0.15, reproduction 0.05, tournament size 7, terminal selection rate 10%.
- **Results.** 30 runs per scenario, Friedman and Wilcoxon tests with Bonferroni correction. The 3-tree version beats the hand-designed baselines (DWS, REMSM, RMWS) on cost in every scenario, and beats the 2-tree variant in every Alibaba-trace scenario. In three of the four 20-workflow (scientific) scenarios, 3-tree and 2-tree are not significantly different. The decision time is under 0.02 s per decision point.
- **Why it matters here.** It is the clearest evidence that adding a decision tree helps only when the problem structure justifies it (an extra selection level), and that the gain grows with problem size.

**`escott2020gphh`, `yang2021budget`, `yang2022dtgp`, `riley2016terminal`, `topcuoglu2002heft`, `arabnejad2019dynamic`**: earlier single-tree GP for cloud workflows (Escott, Yang 2021), the conference version of DTGPAM (Yang 2022), the terminal-weighting and adaptive-mutation idea that DTGPAM generalises (Riley), the HEFT baseline, and a hand-designed dynamic multi-workflow baseline. Cited by Sun or Yang, not read.

### GP for SEC

**`zhang2025mtgper`**: Zhang and Yang, *MTGPER* (Future Generation Computer Systems 166, 2025), read in full
- **Problem.** Dynamic task scheduling in SEC. Tasks are randomly generated by ground devices (a non-homogeneous Poisson process), offloaded to a primary satellite and up to four neighbours, and the objective is the **task success rate** (fraction finishing before their deadline). There are two decision points: a routing rule that picks a satellite and a queuing rule that orders the satellite's buffer. Satellites are heterogeneous in speed, load and remaining energy, and a failed task is resubmitted.
- **Method.** Two trees per individual. Crossover does subtree crossover on one tree and swaps the whole other tree (the sMTGP idea). **Elite recombination** is the new part. The n elites in the Hall of Fame are combined in all n² ways, all n² combinations are evaluated, and the best n replace the Hall of Fame. A **behavioural repetition test** in the first 30 generations mutates individuals that rank servers and tasks identically on sample decisions, to keep the population diverse. Elite recombination then runs in generations 31–51. Your `Appunti` and `related_work.tex` describe this correctly.
- **Terminals and functions.** Eight terminals: NT (tasks in buffer), CL (computing load), RE (remaining energy), CC (computing capability), AT (arrival time), TS (task size), IDDL and RDDL (initial and remaining deadline). The paper says NT, CL, RE and CC make up the routing rule and AT, TS, IDDL and RDDL the queuing rule; its Table 2 also marks some terminals as shared, and its example evolved routing rule uses IDDL. Functions are +, −, ×, protected ÷, max, min.
- **Settings.** Population 200, 51 generations, ramped half-and-half with depth 1–3, maximum depth 7, crossover 0.8, mutation 0.15, reproduction 0.05, tournament size 2. Each individual's fitness is the mean over 100 simulation runs. 30 independent runs, tested on 30 unseen instances, in six scenarios ⟨simulation clock, arrival rate⟩.
- **Results.** Against eight hand-designed heuristics (FCFS, HEFT, EDF, MaxMin, MinMin, WMDC, MinTWK, MaxTWK) MTGPER is better in every scenario, for example 0.9374 against 0.9044 for the best baseline in ⟨100, 2.5⟩ and 0.9145 against 0.8388 in ⟨200, 3.5⟩. Against MTGP and sMTGP it is better in all six scenarios by mean, and significant in five of six. In ⟨200, 2.5⟩ the difference from MTGP is not significant. The gains over the other GP methods are small (mean success rate up by roughly 0.2 to 1.2 percentage points) and it runs slightly longer (mean runtime per run of about 5,500–18,000 s across scenarios, a few percent more than MTGP).
- **Interpretability.** The paper simplifies one evolved routing rule to roughly "fewest tasks, lowest load, highest capability" and one queuing rule to a mix of task size, remaining deadline and arrival time that combines LCFS, EDF and MinMin ideas.
- **Differences from this thesis's setting.** Its constellation is a Walker star with four neighbours and a 5° minimum elevation, and it has no satellite-visibility (sunset) constraint. This is exactly what Magliarisi et al. model and criticise, so the two papers do not share a model. The objective is success rate, not response time. It cites Yang's dual-tree paper (`yang2022dtgp`) as the "classical MTGP" and `zhang2018mtgp` as sMTGP.

**`zhang2026mtgpft`**: follow-up that adds a learned choice between task resubmission and replication for fault tolerance (abstract-level only; not read).

## 3. How the papers connect

```mermaid
flowchart LR
  subgraph SEC[Satellite edge computing]
    FMEC[casalicchio2024dts<br/>DTS-TMAX] --> ORB[magliarisi2025orbit<br/>orbit-aware]
    ORB --> ICD[icdcs_sc<br/>heterogeneous + energy + ILP]
    FMEC & ORB & ICD --> MTH[magliarisi2026thesis]
    BG[wang2023satellite, leyva2023sec,<br/>han2020, wang2021ga] --> ORB
    SGP[vallado2006spacetrack<br/>SGP4] --> ORB
  end
  subgraph GP[GP for scheduling]
    KOZA[koza1994gp] --> HH[burke2013, branke2016,<br/>nguyen2017gpsurvey]
    HH --> MT[zhang2018mtgp<br/>multi-tree]
    HH --> CC[xiao2022cccgp<br/>coevolution]
    MT --> FOG[gp_fog<br/>2 trees: route+sequence]
    MT --> MC[mtgp_multicloud<br/>3 trees]
    CC --> DT[yang2022dtgp<br/>dual tree]
    ESC[escott2020gphh<br/>1 tree] --> DT
    DT --> DTG[dtgpam<br/>adaptive mutation]
    RIL[riley2016terminal] --> DTG
  end
  FOG & MT --> MTGPER[zhang2025mtgper<br/>GP for SEC]
  ORB -. simulator / problem .-> THIS((This thesis:<br/>single tree, SEC))
  MTGPER -. closest prior work .-> THIS
  DTG -. adaptive mutation idea .-> THIS
  MC -. 3-tree evidence .-> THIS
```

Three threads tie the papers together.

1. **A single line of SEC work.** Casalicchio and Magliarisi (FMEC 2024) introduced decentralised scheduling. The Cluster Computing paper adds orbital motion and sunset, and the ICDCS-style paper adds heterogeneity, energy and an ILP comparison. The PhD thesis collects all three. Each step keeps the same decision structure, and every algorithm is a hand-written greedy filter-and-select rule.

2. **A single line of GP work.** Koza's tree GP became GP hyper-heuristics (Burke, Branke, Nguyen). For scheduling with more than one decision, there are two designs: multi-tree (Zhang 2018) and cooperative coevolution (Xiao 2022). Cloud workflow scheduling went from one tree (Escott) to two trees (Yang's DTGP, then DTGPAM; Xu's fog work with routing and sequencing) to three (Sun's multi-cloud work, adding cloud selection). Each added tree corresponds to a new decision point in the problem.

3. **The bridge.** `zhang2025mtgper` is the only paper I found that applies GP to SEC. It evolves routing and queuing rules, so it matches the two-rule structure in `related_work.tex`. It does not use the orbit-aware model: its constellation is a four-neighbour grid with no visibility window, which is the assumption Magliarisi et al. remove. Magliarisi's papers in turn mention GAs but not GP, and name small decision cost as the reason for choosing heuristics. This thesis sits between the two: a GP priority function over (task, satellite) pairs, on top of the Magliarisi simulator and its orbit-aware model.

## 4. What this suggests for the thesis

1. **Justify "single tree" with evidence.** Nguyen §5.2 and Sun's 2D/3D comparison are the strongest citations. Sun found the extra tree gave no significant gain on the smallest scenarios and a clear gain on large ones, so a single tree is defensible for a small first study, and MTGPER is the natural future-work comparison.
2. **Terminal ideas that already exist** (MTGPER's eight terminals are a ready starting point: queue length, load, remaining energy, capability, size and deadlines). Magliarisi's quantities map directly onto candidate terminals: estimated response time, remaining visibility (sunset), queue waiting times for the two priority classes, residual battery, and transmission time. Sun's list (execution cost, earliest available time, slack time to sub-deadline) is a model for how to name and group them. Whether these match the current terminal registry in `method.tex` is for you to check.
3. **Hyper-parameters.** The papers use population 200 (Sun, MTGPER) or 1024 (Yang), about 50 generations, crossover 0.8 and mutation 0.15 (Sun, MTGPER), elitism 5 (Sun) or 1 (Yang), and tournament size 7 (Sun, Yang) or 2 (MTGPER). Your `method.tex` uses elitism 2, tournament 5, crossover 0.80 and per-node mutation 0.08, so you sit within the range. That is fine, but a sentence explaining the choices would pre-empt a reviewer.
4. **Adaptive mutation is a concrete future-work item.** DTGPAM's tree-level adaptation does not apply to one tree, but its terminal weighting does, and Yang's results suggest the benefit appears mainly in easier (loose-deadline) regimes, so it should be tested in more than one load regime.
5. **Possible `related_work.tex` edits** (not applied, since you asked only for the bibliography):
   - Replace the `\todo` with `\citep{zhang2025mtgper}`. Your description of elite recombination is accurate (checked against the paper).
   - Cite `\citep{yang2022dtgp}` for plain MTGP and `\citep{zhang2018mtgp}` for sMTGP, which is how MTGPER itself attributes them.
   - Cite `\citep{xiao2022cccgp,nguyen2017gpsurvey}` for the contrast with cooperative coevolution.
   - Add a sentence noting that Magliarisi et al. chose heuristics over optimisation or GA for decision cost (`magliarisi2025orbit`, `icdcs_sc`), which is the gap GP can fill: the cost of evolving the heuristic is paid offline.
   - Cite `\citep{burke2013hyperheuristics,branke2016automated}` in `background.tex` where it introduces GP as a hyper-heuristic.

## 5. Still open

- **`icdcs_sc` venue and year.** Unconfirmed; the Drive PDF carries no author names or venue. Magliarisi's thesis says "submitted to IEEE ICDCS 2025", while a GitHub README cites "IEEE MASCOTS 2026". `booktitle` and `year` still say TODO in the bib.
- **Not fully read.** The fog paper's related-work, simulator and further-analysis sections, and its parameter table (which did not extract as text). For DTGPAM, the journal article's experiment tables (I read the matching thesis chapter instead).
- **Entries cited but not read.** `escott2020gphh`, `yang2021budget`, `yang2022dtgp`, `riley2016terminal`, `xiao2022cccgp`, `topcuoglu2002heft`, `arabnejad2019dynamic`, `han2020taskscheduling`, `wang2021ga`, `leyva2023sec`, `wang2023satellite`, `casalicchio2024dts`, `zhang2026mtgpft`, `zhang2021gpbook`, `koza1992book`, `zhang2024jssurvey`, `he2019hadrt`, `chai2023joint`. Their metadata is verified, and their descriptions come from the papers that cite them.
- **Drive PDFs are not in the repository.** If you want local copies for offline reference, say so and I can download them into `thesis/papers/` (also gitignored).

## 6. Where the papers show up in the code

The C++ headers in `include/scheduler/` carry a *LITERATURE NOTES* comment at
the top of each file and short citations at each decision (population and
operator settings, terminal set, feasibility filters, objectives, several
worlds per evaluation). Seven opt-in options came out of this reading; the
ablation that tests them is `thesis/experiments/run_ablation.py` and its
summary is in the project `readme.md` ("GP options taken from the literature").
Short version: scoring on several worlds and clone retries removed a
premature-convergence failure mode (16 of 40 baseline runs ended on an FCFS-like
rule, 0 and 1 of 40 with the options), while tournament size, initial depth,
crossover bias, terminal weighting, constant-terminal pruning and a live
availability terminal made no significant difference on this data.


## 7. Theory references added for the onboarding guide (2026-11-14)

Seven entries were added to `references.bib` to support the theory page of the
onboarding guide (`docs/onboarding/theory.html`). Their metadata (authors,
title, venue, volume, pages, year, DOI) was checked against Crossref. **None of
them was re-read for this note**: each is cited only for a standard, widely
reproduced result, listed below. Before citing any of them in the thesis for
something more specific, read the relevant section.

| Bib key | Cited for |
|---|---|
| `blickle1996selection` | Order-statistics analysis of tournament selection: P(rank i wins) = (i^k − (i−1)^k)/N^k with replacement, and the takeover-time approximation (ln N + ln ln N)/ln k |
| `luke2006bloat` | Empirical comparison of bloat-control methods for GP, with Koza-style depth limiting as the standard baseline |
| `das1997weighted` | A weighted sum of objectives only reaches the convex part of the Pareto front, and even weight spacing does not give even solution spacing |
| `deb2002nsga2` | NSGA-II, the standard Pareto-based alternative to a weighted-sum fitness |
| `wolpert1997nfl` | No-free-lunch theorems: no optimiser is better than another averaged over all problems, hence problem-specific baselines |
| `mann1947test` | The Mann-Whitney U (Wilcoxon rank-sum) test used by `run_ablation.py` |
| `lenstra1977complexity` | NP-hardness of P‖Cmax (makespan on parallel identical machines), the special case behind "can every job finish before sunset?" |

The derivations on the theory page (tournament probabilities applied to N = 100,
k = 5; the size bound 2^(D+1) − 1 implied by the depth cap; the hoist leaf
probability; the fitness-weight inequality ΔC > (w_R + w_E)/w_C ≈ 0.67; the
reduction of the terminal-weight MLE to empirical frequencies when every
terminal is active) are worked out from the code and the cited results; they
are not taken from a paper.

## 8. References for the fixed-bound fitness (2026-11-14)

Two entries were added for the opt-in fixed-bound fitness
(`FitnessEvaluator::fixedBounds`, `--fixed-bounds`; maths in
`thesis/chapters/method.tex`, section "Fixed-bound fitness").

| Bib key | Paper | How it was checked | Coverage |
|---|---|---|---|
| `marler2004survey` | Marler, Arora (2004), *Survey of multi-objective optimization methods for engineering*, Struct. Multidisc. Optim. 26(6), 369–395 | Crossref record for DOI 10.1007/s00158-003-0368-6: authors, title, journal, volume, issue, pages and year all match | **Metadata only.** The publisher page is paywalled and no legitimate open copy was found, so the text was **not read** for this note |
| `shabtay2013rejection` | Shabtay, Gaspar, Kaspi (2013), *A survey on offline scheduling with rejection*, J. Scheduling 16(1), 3–28 | Crossref record for DOI 10.1007/s10951-012-0303-z: all fields match. Crossref also lists an erratum (J. Scheduling 18(3), 329, 2015, DOI 10.1007/s10951-015-0417-1), which is not cited | **Metadata only**, plus fragments of the abstract shown by search engines. The text was **not read** |

**What each is cited for, and how sure that is.**

- `marler2004survey` is cited for one standard statement: in a weighted sum the
  objectives should first be made comparable by a transformation that uses fixed
  bounds of each objective's range (the ideal or "utopia" value as the lower
  bound and a maximum as the upper bound), which gives dimensionless terms in
  [0, 1]. This is recalled from general knowledge of the survey, not from a
  reading in this session. **Before the defence, open the paper and check the
  passage on objective-function transformations**; no section or equation
  number is quoted anywhere in the code, thesis or guide for that reason.
- `shabtay2013rejection` is cited for the problem class: jobs may be rejected,
  and the objective combines a criterion over the accepted jobs' completion
  times with the total rejection cost (the search fragments describe exactly
  this: one criterion depending on completion times, the other the total
  rejection cost, with a rejection cost e_j per job). The fixed-bound response
  term is of that form, with total flow time as the criterion and a uniform
  rejection cost e_j = R^max. The survey treats rejection as a *decision* of an
  offline algorithm; here a job is "rejected" when the greedy decoder finds no
  feasible satellite for it. The analogy is in the objective, not in the
  algorithm. **Same caveat: read the introduction and problem definition before
  quoting anything more specific.**
- `icdcs_sc` (already in the bibliography, read earlier through
  `magliarisi2026thesis` Ch. 6) is the closest support: it normalises energy by
  the battery and time by the largest response in the same satellite setting.
  Its venue is still unconfirmed (section 5).

**Why these support the choice.** The population-relative fitness had two
documented defects (the mean response ignores unscheduled jobs; min-max
stretches a 1% energy spread to the full weight). Fixed bounds are the textbook
remedy for the second, and a rejection cost is the standard way to make
"did not schedule" comparable with "scheduled late", which addresses the first.

**What is NOT from the literature.** The bounds themselves,
R^max = (t0 − a_min) + max_s T_s and E^max = min(Σ_s ρ_s T_s, ρ_max D) with
T_s = max(0, min(D, ω_s − t0, E_s/ρ_s)), are derived in this project from the
decoder's constraints (Proposition 1 in `method.tex`), and so are the five
properties listed there. Choosing the rejection cost equal to R^max (rather
than a tunable penalty) is also a project choice: it is the smallest penalty
for which an unscheduled job is never cheaper than a scheduled one.

**Not yet backed by an experiment.** No run with `fixedBounds` on the held-out
worlds exists yet (`data/` was not available when the option was written). The
configurations `fixed` and `fixed+clones+worlds3` in
`thesis/experiments/run_ablation.py` are there for it. Until they are run, the
thesis and the guide claim only the mathematical properties, not better test
metrics, and the option stays off by default.

## 9. References for the decoder tie-break (2026-11-14)

Two entries were added for the opt-in tie-break of the greedy decoder
(`FitnessEvaluator::earliestFreeTieBreak`, `--earliest-free-tie-break`; maths in
`thesis/chapters/method.tex`, section "Selection rule and ties"). A third,
`topcuoglu2002heft`, was already in the bibliography.

| Bib key | Paper | How it was checked | Coverage |
|---|---|---|---|
| `graham1966bounds` | Graham (1966), *Bounds for certain multiprocessing anomalies*, Bell System Technical Journal 45(9), 1563–1581 | Crossref record for DOI 10.1002/j.1538-7305.1966.tb01709.x: author, title, journal, volume, issue, pages and year all match | **Metadata only.** Not re-read for this note |
| `braun2001comparison` | Braun, Siegel, Beck, Bölöni, Maheswaran, Reuther, Robertson, Theys, Yao, Hensgen, Freund (2001), *A comparison of eleven static heuristics for mapping a class of independent tasks onto heterogeneous distributed computing systems*, J. Parallel and Distributed Computing 61(6), 810–837 | Crossref record for DOI 10.1006/jpdc.2000.1714: all eleven authors, title, journal, volume, issue, pages and year match | **Metadata only.** Not read |
| `topcuoglu2002heft` | Topcuoglu, Hariri, Wu (2002), HEFT | Already listed in section 5 under "entries cited but not read" | **Metadata only** |

**What each is cited for, and how sure that is.**

- `graham1966bounds` is cited for two textbook facts: (1) *list scheduling*, where
  jobs are taken from a priority list and each goes to the machine that becomes
  available first, and (2) its worst-case makespan on m identical machines, at
  most 2 − 1/m times the optimum. Both are recalled from general knowledge of
  this classic result and are restated in every scheduling textbook; the paper
  itself was not opened in this session. Note that Graham published two papers
  with similar titles: this one (1966, Bell System Technical Journal) and
  *Bounds on multiprocessing timing anomalies* (1969, SIAM J. Appl. Math. 17(2),
  416–429, DOI 10.1137/0117039). The 2 − 1/m bound for an arbitrary list is
  attributed here to the 1966 paper; **check this attribution in the paper
  before the defence**, and cite the 1969 paper as well if the examiner expects
  it. No section or theorem number is quoted for that reason.
- `braun2001comparison` and `topcuoglu2002heft` are cited only for the fact that
  established mapping heuristics choose, for a given task, the machine on which
  it finishes first (minimum completion time in Braun et al.; earliest finish
  time in HEFT). Recalled from general knowledge, **not verified by reading**.
  In our model a job lasts the same on every satellite, so "finishes first" and
  "is free first" are the same satellite.

**Why these support the choice.** The default tie-break (lowest satellite
index) is an artefact of the scan order: a rule that does not look at the
satellite queues every job on satellite 0 while the others are idle. Choosing
the earliest-available machine is the standard, long-established way to place
a job once the job has been chosen, so using it for the pairs the tree leaves
undecided replaces an arbitrary convention with a conventional one.

**What is NOT from the literature.**

- Using the earliest-free machine *only as a tie-break* inside a joint argmax
  over (job, satellite) pairs, and the key (score, −start, −job index,
  −satellite index), are project choices. In the cited heuristics the machine
  rule is the primary rule, not a tie-break.
- Treating NaN as the lowest score and accepting the first feasible pair (so
  that −inf and NaN scores are still scheduled) is a project choice. It follows
  the closure requirement of GP (`koza1994gp` §4: every function must be defined
  for every value it can receive) but no paper prescribes this exact handling.
- Proposition 2 in `method.tex` (for a job-only rule and no constraints, the
  k-th job completes by t0 + (1/S) Σ_{i<k} d + d_k, never later than under the
  default) is proved in this project. So is the counter-example with tight
  energy budgets (two satellites with 30 units, jobs 10, 10, 30: the default
  schedules 3, the option schedules 2).

**Not yet backed by an experiment, and a known risk.** No run with the option
on the held-out worlds exists (`data/` was not available). In the thesis data
the energy budget is the binding constraint (each satellite runs one or two
jobs), which is exactly the regime of the counter-example: the option should
lower response times and may lower the completion ratio. The configurations
`tiebreak` and `tiebreak+fixed+clones+worlds3` in
`thesis/experiments/run_ablation.py` are there to measure it. Because the
option changes the decoder, the hand-written baselines must be re-scored with
it too before any comparison. Until then the option stays off by default and
the thesis and guide claim only what is proved.

## 10. References for the depth-aware operators (2026-11-14)

Two entries were added for the opt-in depth-aware subtree mutation and
crossover (`depthAwareMutation`, `depthAwareCrossover` in
`SchedulerGP::initialize`; `--depth-aware-mutation`, `--depth-aware-crossover`;
maths in `thesis/chapters/method.tex`, section "Offspring that exceed the depth
limit").

| Bib key | Work | How it was checked | Coverage |
|---|---|---|---|
| `poli2008fieldguide` | Poli, Langdon, McPhee (2008), *A Field Guide to Genetic Programming*, published via lulu.com, freely available at gp-field-guide.org.uk, ISBN 978-1-4092-0073-4, with contributions by J. R. Koza | Bibliographic data read from the book itself: the ISBN on its imprint page and the book's own citation entry in its bibliography. No DOI exists | **Section 11.3.2 "Bloat Control in Practice" read in full** (the parts "Size and Depth Limits" and "Anti-bloat Genetic Operators", pp. 104–106), from a PDF copy hosted by a university course page. The text was extracted with a crude script, so words were read without spaces; the content is unambiguous. Nothing else in the book was read |
| `langdon2000sizefair` | Langdon (2000), *Size fair and homologous tree crossovers for tree genetic programming*, Genetic Programming and Evolvable Machines 1(1–2), 95–119 | Crossref record for DOI 10.1023/A:1010024515191: author, title, journal, volume, issue, pages, year match | **Metadata only.** Known here only through the Field Guide's description of it |

**What the Field Guide section says** (paraphrased from the reading):

- Many implementations, Koza's included, apply a genetic operator and then
  check the offspring against the size or depth limit; if it exceeds the limit,
  one of the parents is returned.
- The authors call this a serious problem. Parents that are more likely to
  violate the constraint get copied unaltered more often, so the population
  fills up with programs that nearly infringe it. For depth limits the known
  result is a population of very bushy programs in which most branches reach
  the limit (effectively full trees); size limits give stringy programs near
  the size limit. They point to Crane and McPhee (2005) and McPhee, Jarvis and
  Crane (2004) for the evidence. **Neither of those was read**; they are not in
  the bibliography.
- The fix is not to return parents when the offspring violates the constraint.
  Two strategies: (1) return the oversized offspring with fitness 0, so that
  selection removes it; (2) declare the operation failed and try again, either
  (a) with the same parent or parents and new mutation or crossover points,
  possibly up to a maximum number of attempts, or (b) with newly selected
  parents.
- Under "Anti-bloat genetic operators": size-fair crossover and mutation
  (Crawford-Marks and Spector 2002; Langdon 2000) constrain the choices made
  during the operation. In size-fair crossover the point in the first parent is
  chosen at random as usual, the size of the subtree to be removed is computed,
  and that size constrains the choice of the second point so that the subtree
  taken from the second parent is not too big. Older mutation operators are
  listed: Kinnear (1993) prevents the offspring's depth from exceeding the
  parent's by more than 15%; Langdon (1998) makes the new random subtree on
  average the same size as the code it replaces; hoist (Kinnear 1994) and
  shrink (Angeline 1996) mutation. **None of these cited works was read.**

**Why this supports the choice.** The default behaviour of this project,
reverting an oversized child to its parent, is exactly the implementation the
section criticises, and the thesis experiments run at a depth limit of 4, where
the limit binds often. Depth-aware crossover is strategy (2a) carried out
without a loop: drawing the second point among the nodes that fit is the
distribution that "redraw the second point until the children fit" produces.
It is also the size-fair idea (constrain the second point by what the first one
removed) with depth in place of size. Depth-aware mutation follows the same
principle of constraining the choice during the operation.

**What is NOT from the literature.**

- The criterion δ_a(u) + η_b(v) ≤ D and δ_b(v) + η_a(u) ≤ D, and Proposition 3
  (a fitting second point always exists for parents within the limit), are
  derived and proved in this project.
- Redrawing only the *second* point (the first is kept) is a project choice;
  the Field Guide speaks of new points in general. Keeping the first point
  preserves the existing internal-node bias for it.
- The mutation bound grow(min(3, D − δ)) is a project choice. It is not
  "redraw the subtree until it fits": that would give a different distribution
  over subtrees.
- The figures in the thesis (0.32 of children lost for two full trees of depth
  4; 62% and 42% of subtree mutations discarded at depths 3 and 2 with a limit
  of 4) are computed in this project from the code's own probabilities.

**A caveat the Field Guide implies.** The section presents depth limits
themselves as a blunt tool that shapes the population. These options keep the
limit and only remove the parent-copy side effect; they do not address bloat
or the shape bias of a depth limit as such.

**Not yet backed by an experiment.** A unit test
(`tests/test_paper_features.py`, `DepthAwareOperators`) shows the mechanical
effect on synthetic populations: with crossover only at limit 4, the share of
offspring already present in the previous generation fell from about 0.39 to
0.24; with mutation only at per-node rate 1.0 and limit 3, among multi-node
trees, from about 0.12 to 0.03. These are counts of copies, not performance.
No run on the held-out worlds exists (`data/` was not available). The
configurations `depthmut`, `depthx`, `depthops` and `depthops+clones+worlds3`
in `thesis/experiments/run_ablation.py` are there to measure it; `clones` is
the natural comparison, because clone retries remove parent copies after the
fact and the two effects should overlap.

## 11. Sources of the realistic trace generator (2026-11-20)

`data_processing/realistic_trace` generates a task log with the columns of `data/example.csv` for use when the original log is not available. It changes nothing in the GP, the decoder, the fitness or the loader. It is part of the evaluation protocol in the sense that it produces problem instances, so its sources are recorded here. Guide page: `docs/onboarding/realistic-data.html`. Thesis: Section "Generated Simulation Data" of `problem.tex`.

**What was read, and how.** A research sub-agent fetched the sources on 2026-11-20 and reported sections, tables and equation numbers; I then read the passages below myself in its text extraction of the thesis PDF.

| Bib key | Source | What was read |
|---|---|---|
| `magliarisi2026thesis` | PhD thesis, open-access PDF (8 MB) converted to text | Sub-agent: Chapters 3, 4, 5 and 6 in full, Sec. 2.2 and Chapter 7; figures not readable as numbers. **Read by me:** Sec. 6.2 (request model, Eqs. 6.1 to 6.3, Table 6.1), Sec. 6.3.1 (feasibility, Eqs. 6.4 to 6.8, the waiting-time estimate), Table 6.2, Table 6.3 and Sec. 6.5.1 to 6.5.3 |
| `magliarisi2025orbit` | Journal article, Springer HTML | Sub-agent: all sections and Tables 1 to 5. **Checked by me:** the sentences on the buffer zone (25 to 40 degrees), the 40 satellites per scheduling instant and the time in the dome (25 to 176 s, mean 138.53 s) |
| `cosmos2025` | Public source code, 23 files | Sub-agent: all files except the two ILP modules. **Read by me:** the request flow, the selection of the node, the waiting-time estimate, the score, the result routing and the code that writes the result file. Read for behaviour only; nothing was executed and no code was copied |
| `vallado2006spacetrack` | SGP4 reference | **Not read.** Metadata checked again on Crossref (DOI 10.2514/6.2006-6753) |
| (no key) | `config.json5` in this repository | The settings file of the run that produced `data/example.csv`. Identical to the `config.json5` of `cosmos2025` |

**`cosmos2025` is a new entry.** It is a GitHub repository, not a paper: public, created 2025-12-18, last push 2026-06-07, no licence file (checked through the GitHub API). Neither the article nor the thesis links to it (thesis Sec. 4.1 says the code will be released when the paper is accepted). The attribution rests on the owner's account name, the README and the fact that its `config.json5` is the file already in this project. Because there is no licence, the generator re-implements the model and does not reuse the code; whether the original program may be run or redistributed is a question for its author.

**What each source supports.**

- *Model and equations* (network demand, deadline, energy, feasibility): thesis Eqs. 6.1 to 6.5. The energy model is attributed by the thesis to its reference [61] (Zhou et al.), which I did not open and did not add to the bibliography.
- *Parameter values*: thesis Table 6.3 and `config.json5`. The text extraction of Table 6.3 separated the names from the values; the pairing was done by order and agrees with `config.json5` for every value that appears in both.
- *Payload size ranges*: only in `cosmos2025` (`img_resolution.json5`). The thesis gives the mixing weights and no sizes.
- *Geometry* (Starlink elements from CelesTrak, SGP4, dome at 40 degrees, links below 659 km, five access points, AP-Optimal): the article Sec. 3 and 5.1, thesis Eq. 5.2 and Table 6.3.
- *Validation targets*: thesis Sec. 6.5.1, the only numbers in Chapter 6 that are not plots: OrbitAware reaches about 75.7% success at 10 requests per second, and about 61% of its rejections are for insufficient energy.

**Where the program differs from the thesis text** (the generator follows the program, because the log it replaces was written by the program). The full list is on the guide page. The three that matter most:

1. *Service demand.* Table 6.3 gives uniform distributions, U(0.01, 0.1) and U(0.1, 1). The program draws an exponential with the mean in `config.json5` (0.05 and 0.5 s) and does not apply the bounds.
2. *Selection.* The text selects the feasible node with the smallest estimated response time (Eq. 6.7). The program sorts the candidates by a score, w_e B/B_max - w_R W/D with weights 0.7 and 0.3 from `config.json5`, and takes the first that passes the deadline and sunset tests.
3. *Waiting-time estimate.* The text gives W = (sum of the queued demands) + 0.5 c_r. With the deadline D = 1.1 (c + c_net) of Eq. 6.2 this makes every request infeasible, since R = W_cpu + c + W_net + c_net >= 1.5 (c + c_net) > D. This is my own derivation from the two formulas, not a statement of the thesis. The program uses a work-based estimate instead.

**The fitted parameter.** The program charges CPU energy with one frequency per run, drawn uniformly from 10 MHz to 10 GHz, which the thesis does not report. The generator fits it by least squares to the two validation targets. This is a calibration of an unreported input, not a choice supported by a paper; it is described as such in the thesis section and on the guide page. On an incomplete orbit file (4774 satellites, epoch 2026-11-19) the fit gave 4.64 GHz, success 0.717 and energy share 0.605 over five runs.

**An indirect check against the original data.** `docs/onboarding/results.html` records the four hand-written baselines on the 10 original test worlds. On the 130 generated test worlds (`run_experiments.py --worlds-dir data/realistic/worlds --baselines-only`) they give C = 0.197, 0.272, 0.210, 0.218 against 0.204, 0.268, 0.216, 0.214, with response times and energies within 6% as well and the same ranking. The loader rescales every world to fixed ranges, so this mostly shows that the generated worlds have about the same number of tasks and servers as the original ones. One data seed, no statistical test.

**What is not established.**

- The generator has never been compared with `data/example.csv` itself, which was not available.
- It has only been run on an incomplete download of the orbital elements (about half the constellation). The figures above will change with a complete file.
- Only two published numbers were available for validation. Response times, energy per node, hop counts and results at other arrival rates exist in the thesis only as plots.
- The public repository may not be the exact program version that produced the thesis figures or `data/example.csv`.
- A possible inconsistency in this project, found while reading: the thesis and `config.json5` give the simulated time as 300 **seconds**, while `problem.tex`, the code and the guide describe the data as a 300-**minute** simulation. The 2960 rows of the log match 10 requests per second for 300 s. This needs to be confirmed with the supervisor; nothing was changed in `problem.tex`.
- One GP experiment has been run on generated data (2026-11-20, `thesis/experiments/results_ablation_realistic/`): 10 seeds each of `baseline`, `fixed`, `clones+worlds3` and `fixed+clones+worlds3`, trained on generated worlds 0 to 19 and tested on the other 130. Completion C: 0.2559, 0.2713, 0.2569, 0.2715; the two fixed-bound configurations beat the default in 10 of 10 seeds with non-overlapping samples (Mann-Whitney U, p = 0.0002, normal approximation), at a higher mean response time (15.8 against 14.4). The energy ceiling on C for any rule on these test worlds is 0.280, and 0.272 is reached by packing the shortest jobs first (`completion_ceiling` in `run_experiments.py`). The bound is my own derivation from the decoder's energy constraint, not from a paper. One data seed, half the constellation; not repeated on the original worlds. The literature behind the fixed-bound fitness is in section 8.

## 12. Which inputs a rule may read: the hop count (2026-12-11)

**Question.** `job.numberOfHops` is read from the `Num Hops Routing` column. In the re-implemented simulator that is the length of the route of the *result* back to an access point, known only after the task ran on the satellite that simulator chose. Should the evolved rule see it?

**`kaufman2011leakage`** (KDD 2011; read: abstract, introduction, most of Sections 2 and 3, start of Section 4). Leakage is information about the target that should not legitimately be available. A feature is legitimate if it is observable to the user of the model for the purpose of the inference (Section 3.1); the most common rule is that it must carry only information from before the time of the target, the "no-time-machine" requirement (Section 3.2, Eq. 3). The remedy is to build the examples so that only legitimate inputs are included (Section 4.1). The paper is about supervised learning, not scheduling or GP: applying it to the terminal set of a dispatching rule is my transfer of the principle.

**`vargha2000a12`** (metadata only, not read). Source of the A12 effect size.

**What supports removal.** The argument is validity: the value does not exist at decision time. It also reveals the original run's outcome: in the generated log, rejected requests load as 1 hop, and values 2 and 3 occur only on completed ones. This was decided before the experiment: a loss of completion after removal would not have been a reason to keep the input.

**Experiment** (generated data, never to be mixed with results on the original log). `run_ablation.py --configs baseline,nohops --seeds 20 --worlds-dir data/realistic/worlds --split first20` (`--split` added 2026-12-11; the run used the then only split), results in `thesis/experiments/results_nohops_realistic/`. Two-sided Mann-Whitney U (normal approximation) on 20 runs per configuration, 130 test worlds.

| Metric | With hop count | Without | p | A12 (without vs with) |
|---|---|---|---|---|
| Completion C, mean (sd) | 0.2547 (0.0103) | 0.2590 (0.0094) | 0.053 | 0.68 |
| Response time R | 14.50 (0.48) | 15.07 (1.27) | 0.39 | 0.58 |
| Energy E | 165.5 (1.4) | 164.8 (2.7) | 1.00 | 0.50 |

The difference in mean C is +0.0043, bootstrap 95% interval [-0.0015, +0.0105] (10000 resamples). Only 1 of the 20 winning rules with the input available used it.

**Reading.** The rank tests find no significant difference on any metric at the 5% level, but mean R is higher without the input: +0.57, bootstrap 95% interval [+0.02, +1.17], which excludes zero. The medians are close (14.41 with, 14.46 without). The gap comes from the upper tail: 5 of 20 runs without the input, against 1 of 20 with it, ended with R above 15.5, and those runs also have high completion (about 0.267). R is averaged over scheduled tasks only. This is not a proof of equivalence, and removal must not be described as an improvement.

**Decision (2026-12-11).** The user chose to drop the input: `main.py` excludes it unless `--hop-count-input` is given. `run_experiments.py` and the `baseline` configuration of `run_ablation.py` still use it, so results obtained before this date remain reproducible; they were obtained with the input available.

**Support.** No source from scheduling or GP was checked for this point; it rests on the transferred principle above. One data seed, half the Starlink constellation, not run on the original worlds.

**Not covered.** `job.executionTime` and `job.transferTime` are also logged outcomes (the former includes queueing on the chosen server), and the decoder uses them as the task's duration. They were not changed.

## 13. Statistical protocol for experiments (2026-12-11)

**Why they were added.** The project now has a Claude Code skill, `.claude/skills/experiment-protocol/SKILL.md`, that writes down how experiments are planned, run and reported. The two references below are the methodological sources it points to. Metadata (authors, title, venue, volume, pages, year, DOI) was checked against Crossref with `scripts/check_bib.py --doi`. Crossref holds no abstract for either.

| Bib key | Read | Cited for |
|---|---|---|
| `derrac2011tutorial` | **Metadata only, not read** | Its stated subject: a tutorial on non-parametric tests for comparing evolutionary and swarm-intelligence algorithms |
| `arcuri2014hitchhiker` | **Metadata only, not read** | Its stated subject: statistical tests for randomised algorithms in software engineering. Using it for GP scheduling is a transfer from another field, made by this project. The same authors have an ICSE 2011 paper with a related title ("A practical guide for using statistical tests to assess randomized algorithms in software engineering", pp. 1–10, doi:10.1145/1985793.1985795, checked on Crossref); Crossref records no relation between the two, and whether the journal paper extends it was not checked. Nothing is attributed to either paper beyond its title's subject |

**Added later the same day.** Holm's step-down correction for multiple comparisons is now `holm1979simple`: it has no DOI and no Crossref record, and an automated fetch of its JSTOR page was refused (a "client challenge" page), but its record and abstract were then read on the publisher's JSTOR page in a browser on 2026-12-11 (Sture Holm, *Scandinavian Journal of Statistics* 6(2), 65–70, 1979, Wiley; JSTOR stable 4615733). **Metadata and abstract only, not read**: cited only as the source of the procedure. **Not added.** The project names without citing Spearman's ρ, the rank-biserial correlation and the bootstrap, which have no bib entry either.

**Before citing either paper in the thesis** for a specific recommendation (a minimum number of runs, a choice of test, a correction method), read the relevant section and update this note. Until then they support only the general practice the project already follows: independent seeded runs, a two-sided Mann–Whitney U test (`mann1947test`) and the A12 effect size (`vargha2000a12`), as in `run_ablation.py` and section 12.

**One thing found while writing the skill.** At commit 12ccb12, `thesis/chapters/experiments.tex` reported 10 seeds per configuration as mean ± standard deviation, and its own threats-to-validity list noted that many differences are about one standard deviation. The skill asks for at least 20 runs and a rank test with an effect size for any claim that one configuration is better, as done in section 12. The number 20 is a project convention, not taken from either paper. That commit did not change the chapter; later sections of it (sections 14 to 18 of these notes) use 20 seeds and rank tests.

**Revision after the referee review (2026-12-11, same day).** A referee sub-agent reviewed the skill and this section. Changes:
- *Design decides the test.* Configurations run on the same seed list share initial populations (and, under the folds-over-runs split, test runs), so they are paired: the skill now asks for the Wilcoxon signed-rank test (`wilcoxon1945individual`) on per-seed differences for that design, the Mann–Whitney U test only for independent samples, and a test over the truly independent units when runs share a training set (section 16).
- *Power.* 20 runs is a floor, not a justification. The referee's simulation (two-sided rank test at 0.05, normal shifts, 2000 replicates) gave rejection rates of 0.33 for A12 = 0.64 and 0.64 for A12 = 0.71 with 20 against 20, and 0.18 and 0.45 at the smallest Holm threshold of three tests. The skill now asks for a smallest effect of interest and a power estimate by simulation in the plan. This is the project's own computation, not a sourced rule.
- *Multiple comparisons.* Holm is cited as `holm1979simple` (metadata and abstract only, see above). `run_ablation.py` and the app report uncorrected p-values; Holm is implemented in `thesis/experiments/online_posthoc.py`, the posthoc scripts of sections 15 and 19, and `results_noprofile_realistic/posthoc.py` (section 20).
- *Wording.* A12 = 0.5 means stochastic equality, not equal distributions; a rank test is not a test of medians; the bootstrap statistic, method, resamples and seed are fixed in the plan.
- The bib comment and the guide's references page no longer say more than the titles do ("pairwise and multiple comparisons", "effect sizes" were removed).

## 14. Which inputs a rule may read: the transfer time (2026-12-11)

**Question.** `job.transferTime` is read from the `transfer_time` column. In the re-implemented simulator it is the time to send the payload to the satellite that simulator *chose* (payload over link rate, plus distance over the speed of light; `simulator.py`, lines 419-420), and it is logged as 0 for every request the simulator rejected. Should the evolved rule see it?

**Measured leak** (generated data, 150 worlds loaded through `create_jobs_from_csv`). After rescaling to whole minutes in [1, 8], a rejected task always gets 1 (4212 of 4212). A value of 2 or more occurs only on tasks the simulator completed (28.1% of 10765). On the first 100 rows of each world, which is what `run_experiments.py` and `run_ablation.py` load (`ROW_LIMIT`, rescaled over those rows), the figures are 2986 of 10326 completed tasks (28.9%) and 0 of 4033 rejected ones. The hop count of section 12 leaks the same way, more strongly (62.7% on whole worlds).

**Options considered.**

- (a) Keep the terminal (behaviour before 2026-12-11). Uses a value that encodes the original run's choice and outcome.
- (b) Remove the terminal, keep the value in the decoder's duration. Removes the rule's view of the leak only. The decoder still reads $t_j$ when it decides: in the sunset and energy feasibility checks and in the completion time (`fitness_evaluator.h`, lines 402-423 and 479-481); tasks the original run rejected still get the shortest transfer in the decoder.
- (c) Remove it from the terminal set *and* the duration. Removes the leak everywhere, but changes the decoder and every baseline result.
- (d) Replace it by a per-(job, satellite) estimate from decision-time quantities (payload over link rate), in both the terminal and the duration. This is how the original simulator itself estimates transfer before choosing, and how `zhang2025mtgper` §2.1.2 models transmission delay (as recorded in the `registry.h` notes; not re-read for this section). The largest change; `sat.bandwidth` is itself built from logged transfer times averaged per server, so it would need a new source.

**What supports the choice.** `kaufman2011leakage` (read: see section 12): a feature is legitimate only if it is available at the time of the inference. Applying this to the terminal set of a dispatching rule is my transfer of the principle from supervised learning; no scheduling or GP source was checked for it. The concept of a transfer time is available at decision time; what leaks is its encoding (the chosen satellite's value, 0 for rejected tasks). Option (b) is the smallest change that stops the rule from reading the leak.

**Plan.** Not written down before the run, unlike section 12. The comparison, metric and seeds were fixed before it (same command as section 12 with `nohops` as the reference, primary metric C on the test worlds, seeds 0 to 19), but no rejection criterion was stated in advance. The user chose option (b) on validity grounds before the run; the run was then made to measure its cost.

**Experiment** (generated data, never to be mixed with results on the original log). `python3 thesis/experiments/run_ablation.py --seeds 20 --configs nohops,noleak --reference nohops --worlds-dir data/realistic/worlds --split first20 --out thesis/experiments/results_noleak_realistic` (`--split first20` added 2026-12-11: the run used the then only split), uncommitted working tree on top of commit 61549b7. `noleak` drops both inputs; `nohops` (the previous default) drops only the hop count. Seeds 0 to 19, trained on worlds 0 to 19, tested on the other 130. Two-sided Mann-Whitney U (`mann1947test`, normal approximation), Vargha-Delaney A12 (`vargha2000a12`), bootstrap 95% interval of the difference of means (10000 resamples, seed 0). The `nohops` runs reproduce section 12 exactly (C 0.2590, R 15.07, E 164.8). Run time 341 s on 15 processes.

| Metric (20 runs each) | nohops: median [IQR] | noleak: median [IQR] | p | A12 (noleak vs nohops) | mean difference, 95% bootstrap |
|---|---|---|---|---|---|
| Completion C (primary) | 0.2604 [0.2577, 0.2651] | 0.2544 [0.2374, 0.2586] | 0.012 | 0.27 | -0.0155 [-0.0279, -0.0046] |
| Response time R | 14.46 [14.26, 15.31] | 14.35 [14.26, 14.60] | 0.38 | 0.42 | -0.49 [-1.12, +0.08] |
| Energy E | 165.8 [164.1, 166.6] | 165.5 [165.3, 165.8] | 0.32 | 0.41 | +0.32 [-0.98, +1.67] |

Means (sample sd): C 0.2590 (0.0094) against 0.2435 (0.0252). R and E are secondary and uncorrected for multiple comparisons; neither differs significantly at the 5% level. Paired wins are not reported as evidence: with a different terminal set, the same seed gives an unrelated run.

**Post-hoc checks.** `python3 thesis/experiments/results_noleak_realistic/posthoc.py` reproduces every number in this section from `ablation.json` and the worlds.

- Hand-written rules on the same 130 test worlds: shortest total duration first, `-(executionTime + transferTime)`, reaches C = 0.2715, and shortest execution first, `-executionTime`, reaches 0.2697. The second needs no transfer time and beats all 40 GP runs (best 0.2685 with and without the input).
- Longest transfer first reaches 0.1741, shortest transfer first 0.2034, FCFS 0.1968. These do not separate the leak from job length, since $t_j$ is part of the duration $d_j$, so they do not show whether the leak helps.
- Only 2 of the 20 `nohops` winners used `job.transferTime`. A job-only input that is the same for every satellite can serve a rule only as part of the job's length (a shortest-job-first term).
- 5 of the 20 `noleak` runs ended with C below 0.24 (four at 0.199 to 0.200, three with the one-terminal rule `job.arrivalTime`), against 1 of the 20 `nohops` runs (seed 4, C = 0.229). The 0.24 threshold was chosen after looking at the data, and no runs were dropped.

**Reading.** Removing the input significantly lowers mean completion on this data (p = 0.012, A12 = 0.27). One possible reading is a search effect: more runs end on a trivial rule, while a fixed rule without the input loses little. It is **not tested**: the collapse onto `job.arrivalTime` was not investigated (for example by tracking when runs collapse, or with more seeds), and that GP rules stay below a trivial shortest-job-first rule means the fixed-rule gap says little about what GP loses. The result must not be described as "no cost": on this data the default now gives lower mean completion.

**Decision (2026-12-11).** The user chose option (b) after seeing these results: `main.py` excludes `job.transferTime` unless `--transfer-time-input` is given (also in `menu.py`). With both defaults, formulas see 16 of the 18 terminals. `run_experiments.py`, the `baseline` configuration of `run_ablation.py` and `nohops` are unchanged, so earlier results stay reproducible; `--hop-count-input --transfer-time-input` restores the old terminal set in `main.py`.

**Status.** Heuristic choice: the leakage principle is established in supervised learning (`kaufman2011leakage`) and transferred here; no source on GP scheduling was checked for it (no literature search was recorded). Labelled as such in `main.py`, `registry.h`, `method.tex` and the guide.

**Not covered.** The main open threat: the decoder still reads the leaked $t_j$ when it decides (feasibility checks and completion time) and charges it in the duration, so the rule is denied a value the decision procedure itself uses. Option (c) or (d) would remove the leak there too; option (d) is implemented as an opt-in model in section 15. `job.executionTime` includes queueing on the server the original simulator chose (`simulator.py`, line 533) and is still used, as input and as duration. One data seed, half the Starlink constellation, one train/test split, not run on the original worlds.

## 15. A transfer time known at decision time: the per-pair estimate (2026-12-11)

**Question.** Section 14 removed the logged transfer time t_j from the rule's inputs, but the decoder still reads it in its feasibility checks and completion times (the main open threat recorded there). Can it be replaced, in the decoder and as an input, by a quantity that is known when the access point decides?

**Options considered** (options (c) and (d) of section 14, refined).

- (a) Keep the logged t_j in the decoder (the default until now). Reproduces every earlier result; leaves the leak in the decision procedure.
- (b) Drop the transfer from the duration, d_j = e_j. Removes the leak but also every network cost.
- (c) A job-only estimate, d_j = e_j + p_j / b with one nominal rate b. This is what the cited source supports: `magliarisi2026thesis` Eq. 6.1 uses one nominal inter-satellite rate (the project's own `scenario.py` keeps it as `nominal_isl_mb_per_s`, 2150 MB/s, "used for deadlines and c_net"). The rule could not prefer a faster link.
- (d) A per-pair estimate tau^(j, s) = p_j / b_s + delta_w, in the duration d(j, s) = e_j + tau^(j, s) and as a new input `pair.transferEstimate`. **Implemented**, opt-in (the user chose, in plan mode, link rates drawn from the simulator's range and what the plan called the "physical" time scale; see the correction under Reading).

**The model.** For world w let k_w = 25 / (e_max - e_min) be the slope of the loader's execution-time map e = 5 + k_w (e_s - e_min) (seconds to the decoder's unit, e in [5, 30]). Then p_j = k_w z_j with z_j the raw `Image_Size_MB`, delta_w = k_w * 659 km / c, and b_s ~ U(2150, 3125) MB/s, drawn once per satellite and world from a seeded stream separate from the loader's other draws (`data_factory.py`, `_LINK_RATE_MB_PER_S`, `_LINK_DELAY_S`). The decoder uses d(j, s) in the window check, the energy check, the completion time and the energy (`detail::jobDuration`, `FitnessEvaluator.estimatedTransfer`, `main.py --estimated-transfer`). Formal statement: `method.tex`, section "Estimated transfer time"; generalised fixed bounds, with proof, after Proposition 1; the proof of Proposition 2 (earliest-free tie-break) does not go through, with a counterexample for arbitrary durations.

**What supports it.**

- `magliarisi2026thesis` Eq. 6.1 (read by me, see section 11): the network demand of a request is its size over one nominal link rate. Table 6.3 (read by me): neighbour radius 659 km.
- `cosmos2025`: that the simulator adds distance over c and draws a rate per link from `available_bandwidth` (2150 to 3125 MB/s), redrawn at every topology update, is known from this project's re-implementation (`data_processing/realistic_trace/simulator.py`, lines 198 and 419-420), whose topology code was checked against the original only by a sub-agent (section 11). It is not a claim read by me in the original code.
- No scheduling or GP paper was checked for using such an estimate inside a GP decoder; `zhang2025mtgper` §2.1.2 was not re-read for this section and is not cited for it.
- Modelling choices of this project: using the estimate in the decoder, a fixed rate per satellite (not per link, not over time), drawing it instead of observing it, the time conversion, and the constant delta_w (an upper value of one hop).

**Plan.** Written before the run in `thesis/experiments/results_pairtransfer_realistic/README.md` (question, configurations, primary and secondary comparisons, tests). The file was not committed, and the results were appended to it afterwards, so the order cannot be checked from the repository; the timestamps of `ablation.json` (14:28) and of later edits do not prove it either. Decided before the run: the default is chosen on validity grounds, and a lower completion ratio is not a reason to reject the model.

**Reproducibility of earlier results.** `pair.transferEstimate` is appended as registry entry 18, and `main.py`, `run_experiments.py` and every other configuration of `run_ablation.py` exclude it. Terminal draws then use exactly the old random stream: all 20 `noleak` seeds of the new run give the same C, R, E and tree as `results_noleak_realistic/ablation.json` (also checked by the referee). This holds only for callers that exclude entry 18: a caller of `SchedulerGP.initialize()` that excludes nothing now draws from 19 terminals. The logged decoder path, `computeWorldBounds` included, is unchanged. `run_experiments.py` now passes `excludedTerminals=[18]` where it passed nothing, which goes through the active-set path of `tree_builder.h`; its runs (and the fixed-bounds and original-data runs) were not rerun, so their reproduction is expected, not checked. The code was an uncommitted working tree on top of commit 9d27d00 (not 61549b7 as first written); `working_tree.patch` in the results folder records the tree after the second review, `world_split.py` included, which differs from the one of the runs by the controls, the analysis and another session's train/test split work (section 16; `world_split_at_save.py`, changed after the runs; only its `first20` branch, worlds 0-19 against 20-149, was used). `worlds_sha256.txt` hashes the generated worlds. Every run of this section uses the old split (`--split first20`).

**Experiment** (generated data, never to be mixed with results on the original log). `noleak` against `pairtransfer`, 20 seeds each (0 to 19), trained on worlds 0 to 19, tested on the other 130; every selected rule scored with both decoders. `noleak` reproduces section 14 exactly. Every number below is printed by `posthoc.py` (`posthoc_output.txt`).

| Scored with | Metric | noleak, median [IQR] | pairtransfer, median [IQR] | p | A12 |
|---|---|---|---|---|---|
| estimated (primary) | C | 0.2925 [0.2690, 0.2977] | 0.3085 [0.3003, 0.3121] | 1.0e-4 | 0.86 |
| estimated | R | 13.96 [13.78, 14.05] | 14.86 [13.91, 15.40] | 0.021 | 0.71 |
| estimated | E | 162.3 [161.1, 163.2] | 158.8 [157.5, 159.2] | 4.2e-5 | 0.12 |
| logged | C | 0.2544 [0.2374, 0.2586] | 0.2681 [0.2606, 0.2691] | 5.9e-5 | 0.87 |
| logged | R | 14.35 [14.26, 14.60] | 15.36 [14.44, 15.89] | 0.008 | 0.75 |
| logged | E | 165.5 [165.3, 165.8] | 163.2 [162.0, 164.7] | 4.1e-4 | 0.17 |

All six planned tests hold after Holm's step-down correction (`holm1979simple`, metadata and abstract only, see section 13) at 0.05 (largest adjusted p 0.021). Under the estimated model the `noleak` rules are scored on a decoder they were not trained on; under the logged model `pairtransfer` is: the second comparison is the less favourable one for `pairtransfer` and gives the same direction. R is a mean over scheduled tasks only, so a higher R together with a higher C is partly an effect of the metric (`method.tex`, weakness (i)). Fixed rules, C under the logged | estimated model: FCFS 0.1968 | 0.2227, -e 0.2697 | 0.3129, -(e+t) 0.2715 | 0.3124, -(e+tau^) 0.2689 | 0.3142. 5 of the 20 `pairtransfer` rules read `pair.transferEstimate`.

**Post hoc, after seeing the table** (not in the plan; a separate family of 16 distinct tests, Holm-corrected on its own in `posthoc.py` section 8c).

1. *The input alone.* `pairtransfer_noinput`: estimated decoder, terminal set of `noleak`, so the same initial populations. Against `pairtransfer` under the estimated model: no detectable difference in C (p = 0.72, A12 0.54, 95% interval of the difference of means [-0.0026, +0.0097], which does not exclude a third of the primary effect). Energy is lower with the input (difference -1.11, interval [-2.14, -0.15], although p = 0.11).
2. *The decoder used in training.* `noinput` against `noleak`: higher C under both decoders (unpaired p = 0.002 and 0.003; paired by seed, exact Wilcoxon signed-rank `wilcoxon1945individual` p = 0.0003 and 0.0004, `noinput` higher on 17 and 16 of 20 seeds; the unpaired versions hold after Holm over the family; the paired tests check the same hypotheses and are not counted again). Part of it is `noleak`'s 5 collapsed runs: on the 15 other seeds (logged model) `noinput` is higher on 11 (exact signed-rank p = 0.013; descriptive only, since the seeds are kept by one arm's own outcome against a post-hoc threshold). Avoiding collapse and finding better rules are not separated.
3. *Controls after the referee's review* (`thesis/experiments/transfer_controls.py`, results in `controls/`): `transfer_zero`, the estimated decoder with tau = 0, i.e. option (b), d = e; and `transfer_logged_scaled`, the LOGGED transfer converted with the same k_w as the estimate. A first run of the controls was wrong (the helper changed the shared worlds in place, so the second control ran with zero transfer); it was discarded, the helper fixed and both rerun. Results:
   - Fixed rule -e: 0.3171 with d = e, 0.3161 with the scaled logged transfer, 0.3129 with the estimate, 0.2697 with the logged model.
   - GP rules scored with the logged model, against `noleak` (median C 0.2544): `transfer_zero` 0.2619 (p = 0.004), `transfer_logged_scaled` 0.2629 (p = 0.056), `noinput` 0.2652, `pairtransfer` 0.2681. `transfer_zero` against `noinput`: p = 0.13, difference of means -0.0008 [-0.0044, +0.0031].
   - Runs below C = 0.24 under the logged model (threshold chosen in section 14 after seeing those results): `noleak` 5, `noinput` 0, `transfer_zero` 0, `transfer_logged_scaled` 4, `pairtransfer` 0.
4. *After the second review* (`posthoc.py` section 8, logged model). `pairtransfer` against `transfer_zero`, the comparison that tests "estimated ≈ d = e" directly: median C 0.2681 against 0.2619, p = 0.011, A12 0.74, difference of means +0.0038 [+0.0010, +0.0065]; not significant after Holm over the family (adjusted p = 0.13). `transfer_logged_scaled` against `transfer_zero`: p = 0.94, A12 0.51; collapses 4/20 against 0/20, Fisher exact p = 0.11 (against `noleak`'s 5/20: p = 1.0).

**Size of the estimate** (test worlds). Raw payload median 0.061 MB (mean 17.6). tau^ / e is 0.026 at the median in seconds but 0.0042 in decoder units (means 0.39 and 0.0125): the affine map of e has the offset 5, so converting the transfer by its slope keeps time differences, not ratios. The plan's description of this as a "physical scale" was wrong; the referee found it. The logged t, rescaled to [1, 8] on its own, is distorted the other way (mean 1.38 units, against 0.03 when converted by k_w). Across satellites, tau^ of one task varies by 0.00008 units at the median, 0.019 at the 90th and 0.58 at the 99th percentile; 1.5% of tasks vary by more than 0.5 units (the rounding of e). The delay delta_w makes up 99% of tau^ for the median task (all printed by `posthoc.py` section 8e).

**Reading.**

- On this data, with this conversion, the estimated model is approximately option (b), d ≈ e, not equal to it. Fixed rules lose 0.003 to 0.004 in C with tau^ against tau = 0 (deterministic values, no test applies). GP rules trained with tau^ (`pairtransfer`) complete slightly more tasks than with tau = 0 under the logged model (mean +0.004, p = 0.011, not significant after correction); without the new input (`noinput`) no difference is detected (p = 0.13, A12 0.64). No equivalence margin was fixed, so "≈" is a reading of small differences, not a test. The experiment therefore does **not** show that a decision-time transfer estimate helps; most of the table is what removing the inflated logged transfer (at least one unit on every task) does.
- That removal raises C for fixed rules by 0.045 to 0.048 for the shortest-job rules and 0.030 for FCFS (`posthoc.py` 8d), and rules trained without it complete more tasks even when scored with the logged model (post hoc; collapse avoidance and better rules not separated, see item 2). The logged transfer converted to the same scale gives nearly the same fixed-rule results as d = e; for GP the medians do not differ (p = 0.94), but the mean is lower by 0.0085 [-0.019, +0.0002], driven by its 4 low runs, and no equivalence was tested; its 4 collapsed runs against 0 are not significant (Fisher p = 0.11). Nothing here shows that the logged value misleads the search.
- Choosing a satellite by the pair input changes the duration by less than the rounding of e for 98.5% of tasks, so its effect on the schedule is small; the input still ranks satellites exactly by link rate and carries the payload between tasks. Its value cannot be judged from this experiment.
- GP still does not beat the fixed rules under any model (mean `pairtransfer` C 0.3058 against -(e+tau^) 0.3142).

**Decision (2026-12-11).** The user chose option (i): the conversion is kept as implemented and the model is labelled "in practice d ≈ e on this data" wherever it is described (`main.py` and `menu.py` help, `readme.md`, `method.tex`, `experiments.tex`, the guide). The model stays opt-in and off by default; the default (logged model) is unchanged, and so are the earlier results that were rerun (see Reproducibility). Consequence: the model is a working implementation of a decision-time transfer, not a test of whether such information helps; no result may be read as one. Options not taken: (ii) convert tau per task with the task's own ratio, tau_u = (tau_s / e_s) e_u, which keeps every logged-model result but gives a heavy tail (mean 2.0 units, median 0.17, 99th percentile 18, maximum 6446 on the test worlds, `posthoc.py` 8e; it would need a cap, itself a choice); (iii) rescale e linearly in both models, which changes every result; (iv) option (c) with the nominal rate of Eq. 6.1, the variant the source supports, with the same conversion question.

**Status.** Modelling choice of this project (novel/heuristic): the network-demand formula is the source's (`magliarisi2026thesis` Eq. 6.1, one nominal rate), but the per-satellite rates, using the estimate inside a GP decoder, the time conversion and the constant delay are not taken from a paper. Labelled as such in `fitness_evaluator.h`, `registry.h`, `data_factory.py`, `main.py`, `menu.py`, `method.tex` and the guide.

**Not covered.** The estimate removes only the t_j part of the leakage, and it inherits one: p_j and delta_w carry k_w = 25 / (e_max - e_min), the range of the logged execution times of all rows of the world, tasks not yet arrived included, so tau^ is not a function of the information at decision time alone (the same holds for e_j itself). The satellites' energy budgets E_s, used in the binding energy constraint, are means of the logged remaining energy over the world's rows (after the original run, future rows included); `sat.cpuCapacity` comes from logged execution times (queueing included) and `sat.bandwidth`, `sat.latency` and `sat.networkCapacity` from logged transfer times, and they stay terminals (the best `pairtransfer` rule of seed 1 reads `sat.bandwidth`). The section 12 test has not been applied to them. `job.executionTime` includes queueing on the server the original simulator chose (`simulator.py`, line 533). The energy of the transfer is charged to the executing satellite at rho_s; in the simulator the sender pays. One data seed, half the Starlink constellation, one train/test split, not run on the original worlds. The 3D view and the playground of the guide keep the logged model.

## 16. Which worlds train and which test: folds over simulation runs (2026-12-11)

**Question.** The generated data (`data/realistic/worlds`) has 5 independent simulation runs of 30 worlds each (data seed 2026 + k, each run 600 s later on the constellation). The experiments trained on worlds 0 to 19, the first 200 s of run 0, and tested on the other 130. Training therefore saw one data seed and one orbit pass only. How should the training and test worlds be chosen so that training covers every run?

**Options considered.**

| Option | Training worlds | Test worlds | Note |
|---|---|---|---|
| A. `first20` (the previous split) | 0 to 19 (run 0, first 200 s) | 20 to 149 | one run trained; test worlds 20 to 29 directly follow the training worlds in the same run |
| B. stratified | 4 evenly spaced worlds of every run | the other 130 | every run trained; every test world shares its run with training worlds |
| C. `runfolds` (chosen) | seed s: 5 evenly spaced worlds of each run except f = s mod 5 | the 30 worlds of run f | every run trained and tested across the folds; no test world shares a run with a training world |
| D. runs 0 to 2 train, 3 and 4 test | | | cleanest test, but does not train on all runs |

**What supports the choice, and how much was read.**

| Source | Read | Used for |
|---|---|---|
| `yang2025thesis`, Ch. 3 (already in the bib) | **Read in full** (section 1) | General practice of GP hyper-heuristics for scheduling: training instances vary during evolution and the rule is scored on instances it never saw. It has no run structure like ours. |
| `wilcoxon1945individual` (added) | **Metadata only, not read** (Crossref; the record gives the first page only) | Source of the signed-rank test, used as the paired primary test |
| `hodges1963estimates` (added for the confirmatory rerun) | **Metadata only, not read** (Crossref; the Project Euclid page returned no text to an automated fetch) | Listed for its subject only: a paper on location estimates derived from rank tests, whose authors give the estimate its usual name. Nothing in it is attributed to it: the form used (the median of the Walsh averages \((D_i + D_j)/2\), \(i \le j\)) and its exact interval from their order statistics are our implementation, with no source read (reference for the interval not yet verified) |
| Roberts et al. 2017, *Ecography* 40:913–929, doi:10.1111/ecog.02881 | **Not read** (the publisher refused the automated fetch); metadata checked on Crossref | Not added to the bib. Its stated subject, cross-validation for data with temporal, spatial or hierarchical structure, is the natural source for "leave whole groups out"; read it before citing it |
| Bergmeir & Benítez 2012, *Information Sciences* 191:192–213, doi:10.1016/j.ins.2011.12.028 | **Not read**; metadata checked on Crossref | Not added. Cross-validation for time series |
| Hildebrandt, Heger & Scholz-Reiter 2010, GECCO, doi:10.1145/1830483.1830530 | **Not read**; metadata checked on Crossref | Not added. GP dispatching rules trained in a simulator; often cited for changing the simulation instances during training, which has not been checked in the paper itself |

The argument for C is therefore **our own** (status below). Before the run it was: with `first20` the GP trains on one run only, and test worlds 20 to 29 come from the same run as the training worlds; with folds every run is trained on and no rule is tested on a run that gave it a training world. (A first version of this note also argued that the battery levels drain through a run; that does not reach the rule, because `data_factory.py` rescales every satellite attribute per world, so it was withdrawn after the referee review.) Formal definition: `thesis/chapters/method.tex`, Section "Training and test worlds" (`sec:split`); code: `thesis/experiments/world_split.py`.

**Properties of C.** Fold f(s) = s mod R; S(s) = W_f; T(s) = interleave over r ≠ f of pick(W_r, q_r), pick(W, k) = W[floor((i + 1/2)|W|/k)], sum q_r = 20 (q_r = 5 for R = 5: windows 3, 9, 15, 21, 27). Over seeds 0..R−1 every run is trained on R−1 times and tested once. Interleaving matters because the loop visits T[floor(g/10) mod 20] and, with 300 generations, the first 10 entries twice: with 4 training runs, 2 of them get 8 of the 30 blocks and 2 get 7. The test set has 30 worlds per seed instead of 130, and the runs differ in difficulty (shortest job first: C from 0.233 to 0.321 per run), so seeds are no longer exchangeable between folds: comparisons between configurations must take the test run as a block (seeds with the same fold share their test set, and within an arm also their training set), and the seed count should be a multiple of R.

**Experiment** (generated data, never to be mixed with results on the original log). Plan written before the run, command, seeds and full tables in `thesis/experiments/results_runfolds_realistic/README.md`; every number below is printed by `posthoc.py` in that folder. `noleak` under folds over runs (20 training worlds from 4 runs) against `noleak_onerun_spaced` (20 evenly spaced worlds of the single run (f + 1) mod 5; primary) and `noleak_onerun` (the first 20 worlds of that run, the old protocol moved to another run; secondary). Seeds 0 to 19, 4 per test run; seed s has the same test run in all three. Primary test: exact two-sided Wilcoxon signed-rank on the 20 paired differences (`wilcoxon1945individual`), because the test runs differ in difficulty; Mann–Whitney U (`mann1947test`) and A12 (`vargha2000a12`) reported for continuity. Run time 844 s.

| C | median [IQR] | paired diff vs `noleak` [95% CI] | Wilcoxon p | A12 | MW p |
|---|---|---|---|---|---|
| `noleak` (4 runs) | 0.2287 [0.2142, 0.2450] | | | | |
| `noleak_onerun_spaced` | 0.2386 [0.2250, 0.2500] | −0.0122 [−0.0229, −0.0014] | 0.033 | 0.36 | 0.13 |
| `noleak_onerun` | 0.2406 [0.2282, 0.2684] | −0.0174 [−0.0273, −0.0073] | 0.006 | 0.34 | 0.086 |

R (secondary, descriptive only): lower for `noleak` by 0.31 and 0.49; it is a mean over scheduled tasks, so fewer completions can lower it by themselves. E: no significant difference against `onerun_spaced` (p = 0.32). The bootstrap intervals treat the 20 seeds as independent and are too narrow (see below). A12 is unpaired.

**Reading.** The planned paired test points against the hypothesis (p = 0.033). A post-hoc analysis added after the referee review shows that this p-value rests on a pairing the design does not provide: within a test run the 4 seeds of an arm share one training set, and seed s of two arms trains on different worlds, so the independent units are the 5 (training set, test run) pairs. Per test run, C of `noleak` minus `onerun_spaced` is +0.0013, −0.0012, −0.0240, −0.0399, +0.0027; the Wilcoxon test over these five gives p = 0.625 (it cannot fall below 0.0625 with five). Over 2000 random re-pairings inside the test runs the planned p ranges from 0.026 to 0.066 (5th to 95th percentile), above 0.05 in 27.5% of them; a permutation test within test runs that treats seeds as units gives p = 0.025. **Conclusion: no evidence that training on several runs raises C on an unseen run; that it lowers C is not established** (the difference comes from test runs 2 and 3). The one-run arm always trains on run (f + 1) mod 5, so "one run" is confounded with that run. Overlap check (post hoc, `satellite_overlap.py`): the five runs share no satellite; consecutive worlds of one run share 71% of their satellites (Jaccard), any two 19%; under `first20` the test worlds 20 to 29 had 100, 92, 91, 83, 75, 57, 25, 33, 38 and 22% of their satellites in the training worlds and worlds 30 to 149 none, so about 10 of the 130 old test worlds overlapped with training. Whether this made the old scores optimistic was not measured.

**Decision (2026-12-11).** The user chose option C. As written in the plan before the run, it is kept as the default on multi-run worlds on the pre-run grounds above (`run_experiments.py` and `run_ablation.py`, `--split auto`), whatever this experiment showed; the overlap check came later and is supporting description only. `--split first20` reproduces earlier results on generated data (sections 11 to 15): checked for 6 GP runs of `results_nohops_realistic` (identical C, R, E and trees) and for the baselines; the post-hoc scripts of sections 14 and 15 ask for it explicitly. On the original log (one run) `auto` is `first20`, so nothing there changes. `main.py` is unchanged: it has no held-out set and cycles through all worlds. Provenance: the run used an uncommitted working tree (see the README of the results folder); re-run after committing before citing it as confirmatory.

**Status.** **Heuristic choice.** Leaving whole runs out of training is our own reasoning; no paper that was read supports it yet (read Roberts et al. 2017 or another source on grouped validation first). The evenly spaced picking and the interleaving are design choices of this project.

**Not covered.** Generated data only, one generator seed, half the constellation; one training set per test run and arm; the one-run arm's training run not varied; one training-set size; options B and D not run; no confirmation on fresh seeds; whether more training worlds per run (rather than more runs) would help is open. Earlier generated-data results (sections 11 to 15) were measured with `first20`; they were not re-run under folds and are not comparable with the table above (other test sets). Their stored commands need `--split first20` to reproduce.

**Confirmatory rerun (planned and run 2026-12-11).** Pre-registered in `thesis/experiments/results_runfolds_confirm/README.md` (plan commit 701ab6b, pushed before any code or data; reviewed by the referee). The 5 runs above cannot confirm anything at the run level (an exact two-sided signed-rank test over 5 blocks cannot go below 0.0625), and they produced the hypothesis. So the rerun uses 20 freshly generated 5-run datasets (new data seeds, other time slots, the same orbit file and pinned energy model). Its arms are `noleak` under folds over runs against `noleak_onerun_rotated`, whose one training run rotates over all 4 candidates (split `onerun_rotated`, `world_split.py`), with fresh GP seeds 100–199. The block is the dataset. The primary test is the exact two-sided Wilcoxon signed-rank test over the 20 block differences of C (`wilcoxon1945individual`), with the Hodges–Lehmann estimate (the median of the Walsh averages and its exact interval: our implementation, no source read; `hodges1963estimates` is listed for its subject only, metadata only, not read). The secondary check is equivalence at an arbitrary ±0.01, and the decision table is fixed in advance. Its answer is conditional on those 20 slots, that orbit file and that loader (the loader's random draws are shared across datasets). It asks the general question (averaged over training runs), not for a replication of the -0.012 above. Code: `run_confirm.py`, `analysis.py`, `tests/test_confirm_analysis.py`.

**Confirmatory result (run 2026-12-11 from commit 2dcd789, generated data, 20 of 20 blocks, no run failed).** Exact two-sided signed-rank test over the 20 block differences of C (four runs minus one run): p = 0.674 (W+ = 93, W- = 117). Hodges–Lehmann estimate -0.0013, exact 95% interval [-0.0111, +0.0086]; mean D_b -0.0006, bootstrap [-0.0091, +0.0086]; D_b > 0 in 9 of 20. The exact 90% interval [-0.0098, +0.0076] lies inside ±0.01, so the pre-registered reading is **no difference larger than 0.01 of C** (two one-sided tests at 5%). It passed narrowly: the lower bound is 0.0002 inside the margin, the 95% interval reaches -0.0111, and the block spread (sd 0.0207) was larger than every scenario of the power simulation. R and E are descriptive (no test) and their intervals contain 0. Both arms stay below shortest job first in all 20 datasets (that rule reads `job.transferTime`). Eight deviations from the plan are listed in the README; none changes the analysis. The first `generate` call, which stopped at b02 over a 1 s rounding of the start time, was fixed before any GP run (Deviation 6). **Terminal set (Deviation 8, found after the run):** both arms used `noleak`, as planned, but before the run `main.py`'s default had become `noprofile` (section 20). 68 of 100 winning rules in each arm read at least one of the seven inputs `noprofile` leaves out (post hoc count), and in the test worlds those inputs come from the test run's own logged rows. So the result is about the `noleak` terminal set, not today's default. The margin is ours; the result holds on generated data, one scenario, one orbit file, 20 slots of one day, loader draws shared across datasets and one GP setting. **Consequence for the decision above:** none. The split `runfolds` stays on its validity grounds. The exploratory -0.012 was not reproduced (this design was not a replication of it). Not run: the same design with `noprofile`.

**Confirmatory rerun with `noprofile` (planned and run 2026-12-11, `thesis/experiments/results_runfolds_confirm_noprofile/`).** The same design, datasets and seed numbers, with both arms on `noprofile`, the default since section 20. Plan committed before the run (34bd557, after a referee review); its power simulation said the equivalence check would pass only about one time in three even with no difference. Run from 34bd557; no run failed. A pre-registered reproduction check reran the first rerun's `noleak` arms on two datasets at this commit: 20 of 20 runs gave the same C and tree. Primary: p = 0.841 (W+ = 99, W- = 111); Hodges–Lehmann -0.0008, exact 95% interval [-0.0121, +0.0086]; exact 90% interval [-0.0106, +0.0069], not inside ±0.01. Pre-registered reading: **inconclusive, no evidence either way**; by the plan's power table it is about as likely with a true difference of 0.01 (about 0.43) as with none (about 0.62). As fixed in the plan, this is not evidence that the `noleak` answer fails to carry over, and the two reruns are not pooled (same datasets and seeds). It does show that the first rerun's pass was not robust: on the same datasets, test runs and training runs, the lower 90% end moved from -0.0098 to -0.0106 (terminal set or GP randomness: not measured). Descriptive, not tested: C(`noprofile`) - C(`noleak`) is +0.0000 [-0.0085, +0.0083] (folds over runs) and +0.0013 [-0.0052, +0.0077] (one run), from initial populations with the same tree shapes and other leaves (same seed numbers; `thesis/experiments/results_runfolds_confirm_reseed/populations_output.txt`); no difference detected, which is not evidence that the seven inputs carry nothing, since 73 and 74 of 100 winning rules read `job.executionTime` or `sat.remainingEnergy`, which may have taken their place. No baseline that reads only allowed inputs was run on these datasets. **Consequence:** none; `runfolds` stays on its validity grounds. A larger design (more datasets) would be needed to settle the question for the default terminal set; not planned.

**Reseeded rerun (planned and run 2026-12-11, `thesis/experiments/results_runfolds_confirm_reseed/`).** The first rerun again (`noleak`, same datasets and splits) with GP seeds 1100 + 5b + f, which keep every test and training run, to measure how much the GP seeds alone move the reading and the block values, and to set the `noprofile` change against that. The plan was reviewed twice by the referee and committed before the run; it notes that `noleak` and `noprofile` runs with the same seed number share their random stream (same initial tree shapes), so the terminal-set comparison is made against the new, independent seeds. Results (run 2026-12-11 UTC from 9e7eaf9; 20 of 20 earlier runs reproduced, 200 of 200 runs): p = 0.898, Hodges–Lehmann +0.0012, exact 90% interval [-0.0091, +0.0116], not inside ±0.01: **inconclusive**. So the first rerun's pass does not survive new seeds on the same data. Descriptive: one GP run's C has a seed-to-seed sd of about 0.022; the block values of the two seed sets correlate at +0.40 (under our model, 1 - 0.40 = 0.60 estimates the seed share of the block variance: a point estimate from 20 blocks, one replicate); sd(T')/sd(S) = 0.97 [0.72, 1.30] (low power): no dataset-specific terminal-set effect beyond seed noise detectable; the plan's location condition was not met (the terminal-set change with independent seeds moved the interval ends by 0.0016 and 0.0047, the seeds alone by 0.0007 and 0.0040; one replicate each); the coupling of the initial populations was not detected in the results (correlation difference -0.14 [-0.48, +0.23]); 49% of recombinations of the two seed sets pass the check (not a probability over seeds). Reading: the run neither puts the `noprofile` change of reading down to the seeds nor excludes a terminal-set effect. **Consequence:** none for the split; the first rerun's "no difference larger than 0.01" is reported as not robust to reseeding.

**Noprofile rerun with new GP seeds (planned 2026-12-12, `thesis/experiments/results_runfolds_confirm_noprofile_reseed/`).** The noprofile rerun again (same datasets and splits) with NL2's GP seeds 1100 + 5b + f, so that the four runs form a 2 x 2 design, terminal set (`noleak`, `noprofile`) x seed set (100.., 1100..). Primary: the same pre-registered reading, a second one for `noprofile`. Descriptive, fixed knowing three of the four runs: the terminal-set contrast TS_b = (D_b(NP1) + D_b(NP2) - D_b(NL1) - D_b(NL2)) / 2 against the interaction contrast I_b = (D_b(NL1) + D_b(NP2) - D_b(NL2) - D_b(NP1)) / 2, whose noise variance equals TS_b's whatever the coupling of runs with the same seed numbers and whatever each terminal set's seed noise (our derivation, README "Model"; no source cited), with a model check (mean of I_b), a ratio sd(TS) / sd(I) for a dataset-specific effect, and a coupling check that compares same-seed with different-seed cross-terminal correlations. A reproduction check reruns NP1's and NL2's runs on two datasets at the new commit. No decision rests on it: `runfolds` and `noprofile` stay the defaults. Results: not yet run.

## 17. Real units and the online decoder (2026-12-11)

**Question.** The loader (`data_processing/data_factory.py`) rescales every world to made-up ranges, and the decoder schedules all jobs of a 10 s window together at its end. Do the instances the GP is trained on still resemble the system that produced the trace, and if not, what should replace them?

**Update (same day, section 18).** The propagation delay is now computed per (job, satellite) pair and a request is offered only to the neighbours of its access point. Points 3 and 5 of the list of simplifications below, the tables and the reading of this section describe the *constant-delay* model, kept here as the record of what was measured before that decision; `posthoc.txt` still prints its success rates (sections 3.4–3.6), and `python3 thesis/experiments/online_posthoc.py --worlds-dir data/realistic/worlds --delay-model constant` reproduces every other figure of this section (waiting, pairwise tests, battery bracket, link-rate draws, random trees) in `results_online_realistic/posthoc_constant.txt`; where this section says "`posthoc.txt`" for those, read that file. The current figures are in section 18.

**Where the numbers come from.** Every figure of this section is printed by `python3 thesis/experiments/online_posthoc.py --worlds-dir data/realistic/worlds` and stored in `thesis/experiments/results_online_realistic/posthoc.txt`. Generated data only (150 worlds, half the Starlink constellation, one data seed, five simulated runs), never to be mixed with results on the original log. Nothing is trained, so there is no train/test split: all 150 worlds are scored, and the five runs (the test sets of the folds of section 16) are also shown one by one. The analysis is exploratory: it was designed while looking at these same worlds, so none of them is untouched for a later GP run.

**What the default loader does to the log** (all 150 worlds).

| Quantity | Real units (from the log) | Default loader |
|---|---|---|
| Job length | CPU demand: median 119 ms, mean 314 ms | 6–38 units (execution 5–30 + transfer 1–8, per-world min–max) |
| Battery at the start of a window | median 41 kJ of a 100 kJ budget; 256 of 1484 below 1 kJ | 14–26 units for every satellite |
| All batteries of a world ÷ energy its jobs ask for | median 2.7 | median 0.18 |
| Sunset (time left in view) | median 89 s, at most 162 s, from the orbit | snapshot time + U(300, 600), random |

So the default instances are about fifteen times more energy-starved than the log, the sunset never binds, and neither value comes from the data.

**Options considered.**

- (a) Keep the default loader. Every earlier result stays valid as a result on *that* synthetic problem. No source supports the rescaled ranges; they are a legacy choice of this project.
- (b) Keep the ranges but move them to other values (the user's first idea: a 20 minute sunset, an 80 kJ budget). 80 kJ is one of the three budgets of `magliarisi2026thesis` (Table 6.3: 80, 100, 120 kJ; the generated log uses 100 kJ). A 20 minute pass has no support in the source model: with its 40° elevation mask the longest pass through the dome is under three minutes (about 164 s by an own calculation for a 550 km orbit; section 11 records a maximum of 176 s from the article; 162 s is the longest in the generated data). Rejected for that reason.
- (c) Real units, batch decoder: read the physical values (`data_processing/real_units.py`) and keep `greedyDecode`. Measured: the batch decoder then schedules about 99% of the jobs with mean responses of 8–13 s for jobs that last a tenth of a second, because every job waits for the end of its 10 s window; the deadline of the source system (median about 0.14 s) cannot be represented.
- (d) Real units, online decoder: dispatch each job when it arrives, the tree chooses the satellite, a satellite runs several jobs at once, and a satellite that would miss the job's deadline, its sunset or its battery is not a candidate. **Chosen.**
- Not considered or not evaluated: a *soft* deadline (dispatch anyway, count the misses afterwards, as `zhang2025mtgper` scores its rules according to the notes of section 2); a second, queuing rule; a per-pair propagation delay from the geometry; terminals for the deadline, the sunset and the job's energy. No further literature search was made for this decision.

**What supports (d), and how far.**

- *The system model* is that of `magliarisi2026thesis`, Chapter 6 (read: the parts used by `data_processing/realistic_trace`, see section 11; Eqs. 6.1–6.3 and Table 6.3 are quoted from there): network demand `c_net = size / b_isl`, deadline `D = (1 + δ_D)(c + c_net)` with `δ_D = 0.1`, energy `ε = e·c·C³ + P_net·c_net`, admission or rejection of a request when it arrives. The five parallel slots are *not* from the thesis text (section 2 records its published model as an M/M/1 queue): they are `cpu_capacity_queue` in the simulator's `config.json5` and the behaviour of the public code (`cosmos2025`).
- *The GP setting*: `zhang2025mtgper` (read in full, section 2) has tasks arriving over time, a routing rule that picks the satellite of each, and the task success rate as objective. It is the GP paper on satellite edge computing that was read in full (its follow-up `zhang2026mtgpft` is known at abstract level only). It is support for the *kind* of problem, not for this decoder: it has no visibility window, a queuing rule as well, resubmission of failed tasks, and section 2 says "the two papers do not share a model". The notes do not record that it filters infeasible satellites; here the deadline is a hard filter, so every accepted job is a success by construction, which is not the same as a success rate earned by the rule.
- `shabtay2013rejection`, `graham1966bounds` and `nguyen2017gpsurvey` are *not* cited for this decision (the first two are recorded as metadata only). `mtgp_multicloud` and `gp_fog` also apply a rule to a task at a decision point (cloud and instance selection; routing: section 2), and the code cites the former for the available-time terminals. They were not weighed as support here: their settings as recorded in section 2 (workflows in clouds, monetary cost under workflow deadlines; workflows in fog, makespan) are further from this one, and whether either rejects a task on arrival was not checked. The same holds for `zhang2018mtgp`.

**What is this project's own (novel / heuristic).** The decoder `detail::onlineDecode` is a simplification written here, not an algorithm from either source:

1. One stage with `m_s` parallel slots, held for the whole duration `d(j, s)` (execution + transfer). The simulator has a CPU stage and then a network stage, each with five slots.
2. The exact start time on each satellite is used in the feasibility test. The simulator uses an estimate of the queue waits, counts the payload's time on the link twice, and tests again when the request reaches the node.
3. Every satellite of the world is a candidate for every job. The simulator offers only the neighbours of the access point that received the request, and the set changes every 2 s. The satellites of a world are the servers its rows name, so the candidate set still depends on the original run's policy. They are ordered by name.
4. Satellites start a world idle; work carried over from the previous window is ignored. A satellite that enters the dome during the window is available from its entry (114 of the 1484 satellites of the 150 worlds).
5. The propagation delay is the same 2.2 ms (659 km) for every pair, as in section 15. The simulator uses the distance between the two nodes. **This constant decides the results, see below.**
6. Three quantities are estimated from the log (`real_units.py`): the CPU demand of a completed job (`Energy_CPU / ρ`), the CPU power `ρ` (largest `Energy_CPU / Execution time`: 4999.9 against the true 5000.0 J/s), and the battery at the start of a window. The simulator draws a job's CPU energy when its CPU stage ends and its network energy when its transfer ends, and a completed row logs the battery at the end of the job. The battery is read from the whole run (`BatteryTimeline`): the value logged by the satellite's last completion before the window (79.6% of the satellites), else the value just before its first completion of the run (19.6%), else, for a satellite that completes nothing in the run, the value on its rejected rows (0.7%). It is an **upper estimate**: the energy of jobs in progress at the window start is not subtracted. 230 of 1484 satellites have such jobs (median 4.9 kJ, at most 30 kJ); subtracting all of it lowers C of the five rules by 0.0015–0.0023 and the bound by 0.0006 (`posthoc_constant.txt`, section 8; under the per-pair delay of section 18 it is 0.006–0.007 and 0.001). A first version took the rejected rows' value whenever the window had no completion of that satellite; that value is written at the END of the run, was wrong for one satellite in five (found by the referee), and moved every result by four points. A single file loaded without the data-set timeline still falls back on its own rows.
7. Durations are rounded to whole milliseconds (at least 1), because the C++ core stores them as integers; the deadline is computed from the rounded value. 206 of 14359 jobs are at the 1 ms floor.
8. The link rate `b_s` is drawn per satellite, as in section 15; the deadline uses the nominal 2150 MB/s.
9. The bounds of the fixed-bound fitness for this decoder (`detail::computeOnlineBounds`) are derived here (`method.tex`, Proposition 4) and checked numerically (`tests/test_online_decoder.py`: 40 random worlds, half under the estimated transfer model, 30 random trees, both tie-break rules).

**Experiment** (no GP run). Hand-written rules on all 150 worlds, first 100 rows, online decoder, estimated transfer time. Nothing is trained and a rule is deterministic on a given world; a world contains one seeded random draw, the link rate of each satellite (seed 1000 + world index), and the tables use that draw (five others are in `posthoc.txt`, section 9). Also `python3 thesis/experiments/run_experiments.py --worlds-dir data/realistic/worlds --real-units --baselines-only` for the first column and the per-run table. The first column's delay is the value of the estimated transfer model (659 km, the longest single hop): an upper value, not a calibrated one.

| Rule (score to maximise) | C, delay 2.20 ms (default) | C, delay 1.10 ms | C, delay 0 |
|---|---|---|---|
| First feasible satellite (constant) | 0.820 | 0.897 | 0.984 |
| Earliest start (−`sat.cpuBusyUntil`) | 0.820 | 0.897 | 0.984 |
| Least-loaded (−`sat.completedTasks`) | 0.820 | 0.895 | 0.982 |
| Most energy left (`sat.remainingEnergy`) | 0.823 | 0.900 | 0.988 |
| Fastest link (−`pair.transferEstimate`) | 0.820 | 0.897 | 0.984 |
| Upper bound for any rule (`online_ceiling`) | 0.832 | 0.909 | 0.997 |

Default delay, per simulation run (30 worlds each; with the folds of section 16, a GP seed is tested on one of these runs):

| Rule | run 0 | run 1 | run 2 | run 3 | run 4 |
|---|---|---|---|---|---|
| First feasible satellite | 0.803 | 0.815 | 0.839 | 0.822 | 0.821 |
| Earliest start | 0.803 | 0.815 | 0.839 | 0.823 | 0.822 |
| Least-loaded | 0.803 | 0.816 | 0.838 | 0.822 | 0.819 |
| Most energy left | 0.811 | 0.817 | 0.839 | 0.823 | 0.826 |
| Fastest link | 0.805 | 0.817 | 0.839 | 0.821 | 0.818 |
| Upper bound | 0.816 | 0.828 | 0.840 | 0.832 | 0.846 |

**Reading.**

- *The propagation delay decides the level of C.* With the default 2.2 ms, 16.5% of the jobs miss their deadline on every idle satellite, because their slack `0.1(c + c_net)` is below the delay. That is an artefact of the constant: the simulated system **completed 1334 of these 2371 jobs** (and rejected 1037), and the delay it logs for the node it chose is about 1.1–1.3 ms at the median (transfer time minus payload over link rate; the rate is not logged, hence the range). With delay 0 no job is infeasible. No battery and no dome window excludes a job on its own.
- So it is **not** shown that these instances are in the regime of the source system. In the generated log most rejections are for energy; here almost all are forced deadline misses. The level of C (0.82) being near the source's success rate (72% in the generated log, 75.7% in `magliarisi2026thesis` as recorded in section 11) is a coincidence of the constant.
- *A rule can change very little*, for every delay: the five rules are within 0.006 of each other and the best is within 0.009 of the bound (in run 2 within 0.002). With the 2.2 ms delay the constant rule reaches the world's bound in 134 of 150 worlds (the others in 132–138), and 120 random depth-4 trees score 0.817–0.823 (median 0.820): a random rule does as well as the hand-written ones. So **a rule, evolved or not, can gain about 0.01 in C at most here**. The bound holds inside this model only. The load is light (work over slot-time: median 0.07, at most 0.17); 352 of 11768 accepted jobs wait at all (mean wait 1.0 ms). Ten numeric fields have one value in every real-unit world as loaded (`job.ram`, `job.disk`, `job.linkDelay`, `sat.latency`, `sat.networkBusyUntil`, `sat.cpuCapacity`, `sat.cpuSlots`, `sat.networkCapacity`, `sat.energyReserved`, and `sat.completedTasks`, which changes while decoding), so terminals that read only the first nine carry no information.
- *Which rule is better is not claimed.* Ten paired comparisons (Wilcoxon signed-rank over the 150 worlds, `wilcoxon1945individual`, normal approximation; Holm's adjustment; effect size matched-pairs rank-biserial; all in `posthoc.txt`): one has an adjusted p below 0.05 (most energy left against fastest link: better in 11 worlds, worse in 2, equal in 137; adjusted p = 0.041, r = 0.90), on 13 non-tied worlds and a difference of 0.003 in mean C. The same sign appears in five other draws of the link rates (unadjusted p 0.008–0.045), where C of fastest link ranges over 0.819–0.821 and that of the other rules moves by at most 0.0003. The worlds are consecutive windows of five runs, not independent pairs, and the mean C per run ranges from 0.80 to 0.84, more than the rules differ. Holm's adjustment and the rank-biserial effect size have no entry in `references.bib` yet: their sources were not verified in this task, so none was added. (Later the same day Holm was added as `holm1979simple`, section 13; the rank-biserial correlation still has none.)
- *R and E do not measure placement under this decoder.* Accepted jobs respond within 0.65–1.00 of their own deadline (median 0.92) and `Job.energy` is the same on every satellite, so R and E are essentially the mean length and summed energy of the accepted jobs: they fall when long jobs are rejected. In the weighted-sum fitness, `w_R` and `w_E` would then work against `w_C`. They are not reported in the table for that reason. (**Refined in section 19:** for E this holds by construction, since every accepted job adds to the sum; for R it was an argument, not a measurement, and among random trees a higher C goes with a *lower* R.)
- With the logged transfer time instead of the estimate, first feasible reaches C = 0.966: the two transfer models are different problems here too (section 15).

**Decision (2026-12-11).** The user chose "the trace's real values" over other ranges, and then "online with deadlines" (option d) after seeing a first measurement of (c). Both are opt-in: `--real-units`, `--online-decoder` (also in `menu.py`, the app, `runConfigurations/realistic-online.json`, `run_ablation.py --real-units --configs online`). The defaults are unchanged, so every earlier result reproduces; the batch decoder ignores the new fields `Job.deadline`, `Job.energy`, `Satellite.cpuSlots`. **What the measurement says about the choice:** as built, option (d) leaves a rule about 0.01 of C to gain and its fitness still carries R and E terms that reward rejecting long jobs, so it is not yet a setting on which GP can be evaluated. `main.py` prints this when `--online-decoder` is on, and `run_ablation.py` refuses to write such runs into the default results folder. `runConfigurations/realistic-online.json` is for exploring, not for results.

**Status.** *Novel / heuristic choice.* The setting is assembled from two sources that do not share a model (`magliarisi2026thesis` for the system, `zhang2025mtgper` for GP routing rules scored by success rate); the decoder, its simplifications, the estimators and the bounds are this project's own. Labelled as such in `fitness_evaluator.h`, `real_units.py`, `method.tex` and the guide.

**Not covered; to decide before any GP run in this setting.**

- The propagation delay: keep 659 km for every pair, calibrate one value on the log, or compute it per pair. It moves C from 0.82 to 0.98. Until it is decided, no column of the table is "the result". **Decided: per pair, section 18.**
- The objectives: C alone, or R as waiting time and E per accepted job. The shipped configuration still uses the default weighted sum.
- The load: with satellites at 7% of their capacity the choice of satellite rarely matters. A higher arrival rate, carry-over between windows or the neighbour restriction would leave room for a rule; none was tried. (Section 18 models the neighbour restriction.)
- The terminal set: the tree cannot read the deadline or the slack, the sunset, or the job's energy, the three quantities the feasibility test uses (`registry.h` already calls the missing deadline terminals a gap); several satellite terminals are constant with real units.
- Fresh data: more runs or another data seed, since all 150 worlds were used to design the setting. A GP experiment would use the folds over runs of section 16 (`run_ablation.py --real-units --configs online`), with the per-run table above as its reference.
- Not run on the original log (absent on this machine; it has no visibility file, so sunset and dome entry would not be modelled). Carry-over between windows, the two-stage queue and the neighbour restriction are not modelled. The results of sections 12–16 were obtained on the rescaled problem and say nothing about this one.

## 18. Propagation delay per pair, from the satellites' positions (2026-12-11)

**Question.** Section 17 left the propagation delay open: one constant of 2.2 ms (659 km, the longest single hop) for every pair made 16.5% of the jobs miss their deadline everywhere, although the simulated system completed 1334 of those 2371. Which delay should a real-units world use?

**Where the numbers come from.** `python3 thesis/experiments/online_posthoc.py --worlds-dir data/realistic/worlds`, output in `thesis/experiments/results_online_realistic/posthoc.txt` (sections G, 3.1–3.6, 4, 5, 8–10). GENERATED data, 150 worlds, first 100 rows, hand-written rules, nothing trained, no GP run. Exploratory: designed after looking at these worlds.

**Options considered.**

- (a) Keep the constant and label it an upper value. No support beyond "an upper value of one hop"; produces the artefact above.
- (b) One value calibrated on the log (the logged run's delays have a median of about 1.1–1.3 ms). Quick, but the value would come from the nodes the logged policy chose, and it would still be the same for a near and a far satellite.
- (c) Per pair from the geometry: the distance between the access point of the job and the candidate satellite, over c. This is what the simulator charges for the hop it uses (`cosmos2025`, as re-implemented in `data_processing/realistic_trace/simulator.py`, `_on_arrive`; provenance of that statement: section 15). It needs the positions and the access point of every request, which the log does not have.

**What supports (c), and how far.**

- *The formula* (distance over the speed of light for one inter-satellite hop, range 659 km) is the simulator's: `magliarisi2026thesis` Table 6.3 for the range (read by me, section 11); the delay term is known from this project's re-implementation of `cosmos2025`, not from a passage of the thesis read by me (section 15). No paper is cited for using it inside a GP decoder. `zhang2025mtgper` was not checked for how it models link delays; it is not claimed as support.
- *A check on the data.* The simulator logs `transfer_time = size / link + distance / c` for the node it chose, with the link rate between 2150 and 3125 MB/s. With the distances computed here, the logged value lies in `[size/3125, size/2150] + distance/c` for 10326 of 10326 completed rows of the 150 worlds (`posthoc.txt`, section G; `tests/test_real_units.py` repeats it on 20 worlds). The interval is narrow (median width 0.009 ms, about 3 km; it is wide only for the few large payloads), and the check fails when one input is wrong: with the access point of another request of the window it passes for 71 of 464 rows, with the topology update after the right one for 3499 of 10283 (corrected 2026-12-11: the update after the last one of a run is no longer read from the next run), with the one before for 3365 of 10235. So the loader reads the positions, the access points and the update time consistently with the log. It is not a validation of the generator: the same program wrote the log and the two files.
- *Where the access-point exclusion comes from* (found by the referee, who read the public code through a fetch tool; not read line by line by the assistant). In COSMOS the access point is in its own candidate list and the assignment code has a branch for local execution with 0 hops; it is never chosen because the bandwidth lookup of a node to itself returns nothing, which makes its completion estimate infinite. `data_processing/realistic_trace/simulator.py` reproduces the effect and says so in a comment. So "the access point never runs its own request" is an observed behaviour of the code, possibly unintended, not a rule stated in `magliarisi2026thesis` as far as it was read.
- *Maths*: `thesis/chapters/method.tex`, Section "Propagation delay per pair" (Eq. `eq:pair-delay`). The per-pair delay lies in (0, 2.198 ms), so the old constant is its supremum. Proposition 4 (bounds of the fixed-bound fitness) holds with every maximum taken over the linked satellites of a job; the numerical check now includes worlds with missing links.

**What was built.**

1. Generator (`data_processing/realistic_trace`): two new files next to the log. `positions.csv`: the Earth-fixed position of every satellite of the network at every topology update (2 s). `entry_points.csv`: the access point each logged request entered through (a completed row names the executing node, not this). The log keeps its 27 columns. Generating again with the same orbit file and seed reproduced `trace.csv`, `visibility.csv`, `report.json` and all 150 worlds byte for byte (checked on 2026-12-11 before adding the two files to `data/realistic`).
2. Loader (`real_units.py`, class `Geometry`): for job j with access point α_j and arrival a_j, and every satellite s of the world, the distance ℓ(j, s) between α_j and s at the topology update in force at a_j; delay = ℓ / c. Used automatically when the two files are next to the worlds directory and no constant is asked for; `main.py` prints which model is in force and records it in the formula log (`pair_delay`).
3. Core: `Job.linkDelays` (one entry per satellite, indexed by `Satellite.id`; empty = the old `linkDelay` for all). A negative entry means "no link": the pair is skipped by both decoders, by the bounds and never scored. `pairLinkDelay` / `pairLinked` in `types.h`.

**The sub-decision this forces: which satellites get a link (`reach`).** A delay "from the geometry" is only defined where there is a hop. Three rules are implemented:

- `neighbours` (default): satellites less than 659 km from the access point, and not the access point itself. This is the candidate set of the simulated system ("the AP considers its neighbours that are in the dome"; that the AP never runs its own requests is an observed behaviour of the public code, marked [S] in the re-implementation, and was not checked line by line in the original).
- `with_access_point`: the same plus the access point itself, at delay 0.
- `all`: every satellite at its straight-line distance (beyond 659 km a lower bound on any relayed path), the access point at 0.

**Experiment** (hand-written rules, all 150 worlds; C = task success rate).

| Rule | per pair, neighbours | + access point | every satellite | constant 2.20 ms | constant 0 |
|---|---|---|---|---|---|
| First feasible satellite | 0.870 | 0.980 | 0.981 | 0.820 | 0.984 |
| Earliest start | 0.870 | 0.980 | 0.981 | 0.820 | 0.984 |
| Least-loaded satellite | 0.867 | 0.979 | 0.981 | 0.820 | 0.982 |
| Most energy left | 0.881 | 0.985 | 0.986 | 0.823 | 0.988 |
| Fastest link | 0.861 | 0.978 | 0.979 | 0.820 | 0.984 |
| Upper bound for any rule | 0.930 | 0.997 | 0.997 | 0.832 | 0.997 |

Per run, default (runs 0–4): first feasible 0.857 0.840 0.922 0.870 0.863; earliest start 0.858 0.838 0.922 0.871 0.863; least-loaded 0.858 0.832 0.921 0.863 0.862; most energy left 0.874 0.856 0.930 0.871 0.874; fastest link 0.847 0.826 0.917 0.858 0.855; upper bound 0.920 0.916 0.966 0.901 0.944.

Geometry (section G): 142397 (job, satellite) pairs, of which 84.1% within 659 km of the access point, 10.1% the access point itself, 5.9% at 659 km or more; none without a position. The access point is one of the world's satellites for 14315 of 14359 jobs. A job has a median of 8 satellites in range (1 to 15; never 0). Delay of the linked pairs: median 1.29 ms (0.08 to 2.20). Distance to the node the logged run chose: median 375 km, i.e. 1.25 ms.

**Reading.**

- *The artefact of the constant is gone.* Jobs that miss their deadline on every idle satellite: 16.5% with the constant (the logged run completed 1334 of those 2371), 4.4% with the per-pair delay and the neighbours rule, and of those 629 jobs the logged run rejected 624. That agreement holds by construction and in one direction only: the simulator's deadline test counts the payload's time on the link twice, so it is stricter than the decoder's, and what the decoder cannot place the simulator could not place either. The converse is false. Decoder (first feasible rule) against log, all 14359 jobs: completed in the log 10326, of which accepted here 10048 and rejected here 278; rejected in the log 4033, of which accepted here 2437 and rejected here 1596 (`posthoc.txt`, section 4). The two are different systems; the 624 is not evidence for the `neighbours` rule.
- *The level of C now rests on the `reach` rule*: 0.86–0.88 with neighbours only, 0.98 as soon as the access point may run the job itself (it then always has a candidate at delay 0), the same as with no delay at all. The range limit hardly matters once the access point is in (0.980 against 0.981). The 0.98 is helped by selection: the logged run chose each access point among those that could themselves meet the deadline and pay (`simulator.py`, `_score`), and dropped without logging the requests for which none could, so the access point is feasible for every logged request almost by construction (which is also why no job is battery-infeasible in that column). The default follows the simulator's behaviour (see "Where the access-point exclusion comes from" above); it is a modelling decision, not a result.
- *The candidate set is smaller than the simulated system's.* A world contains only the satellites its rows name. Per job, the access point has a median of 16 neighbours in the whole network, 10 of them in the dome (the simulated system's candidates, 1 to 20), and 8 of those are among the world's satellites; all dome neighbours are in the world for 5688 of 14359 jobs (40%; corrected 2026-12-11, section 22: the first count read two simulation runs at a run boundary). A completed job always has its logged executor among its links (10326 of 10326); a job the log rejected has a median of 7 linked satellites against 8 for a completed one. Adding the missing dome neighbours to a world would need their batteries, which the timeline of the whole run could give; done later as an opt-in (section 22, `satellites="dome"`).
- *A rule now matters, within limits.* The five rules span 0.020 (they spanned 0.003 with the constant); the best (most energy left, 0.881) is 0.049 below the bound, which is a relaxation and need not be reachable. A rule reaches its world's bound in 62–109 of 150 worlds (132–138 before). 120 random depth-4 trees score 0.855–0.881, median 0.870. Batteries now exclude jobs on their own: 2.4% of the jobs cannot be paid by any satellite that could otherwise serve them (0 before); that a rule changes C by where it spends energy is a possible mechanism, not tested. The load is unchanged and light: 287 of 12485 accepted jobs wait at all. C in the tables is the mean over worlds of each world's rate; pooled over jobs the first-feasible rule has 12485/14359 = 0.8695 against 0.8704.
- *Comparisons between rules, exploratory.* Wilcoxon signed-rank over the 150 worlds (`wilcoxon1945individual`, normal approximation), Holm over the ten pairs, matched-pairs rank-biserial r: seven pairs have an adjusted p below 0.05. Most energy left is ahead of each other rule (against fastest link: 75 worlds won, 2 lost, 73 tied, mean difference 0.020, r = 0.97), fastest link behind each other rule. The worlds are consecutive windows of five runs, not independent, and the analysis was not planned: a description of these worlds, not a ranking. The independent units are the five runs: most energy left has the higher mean in 5 of 5 runs against each other rule and fastest link the lower mean in 5 of 5, and a two-sided sign test on five runs cannot give a p below 0.0625. Holm's adjustment and the rank-biserial effect size still had no entry in `references.bib` when this was written (sources not verified, none added); Holm has since been added as `holm1979simple` (section 13).
- *R and E are still not placement measures* (response within 0.65–1.00 of the job's own deadline, median 0.92; `Job.energy` does not depend on the satellite).
- *Sensitivity.* Battery bracket (section 17, point 6): subtracting the energy of jobs in progress lowers C of the rules by 0.006–0.007 and the bound by 0.001 (it was 0.002 with the constant: batteries matter more now). Five other draws of the link rates leave each rule within 0.001 of the draw of the tables (the spread over the six draws is at most 0.0017, for fastest link).
- *What it does not show.* Nothing about GP: no rule was evolved. The batch decoder on these worlds (0.94–0.97 with responses of 8–12 s) and the online decoder with the logged transfer time (0.966) are other quantities.

**Decision (2026-12-11).** The user chose "per pair from geometry" over a calibrated constant. Implemented as (c) with `reach = "neighbours"` as the default, chosen by the assistant because it is what the simulator's code does (not because of the 624 of 629, which holds by construction, and with the caveat that the exclusion of the access point may be unintended in that code); the other two rules stay available in the loader (`reach=`, `GA_REACH` in the experiment scripts) and are reported next to it. The constant is still used when the data set has no geometry files or when a constant is asked for (`link_delay_s`, `GA_LINK_DELAY_S`). **Confirmed by the user on 2026-12-11**, after seeing both columns (0.87 and 0.98) and the referee's finding on where the exclusion comes from: `neighbours` only is the candidate rule of this project; `with_access_point` and `all` stay in the loader as sensitivity variants and are reported next to it, never as the result. `online_posthoc.py --delay-model constant` writes the figures of section 17 to `posthoc_constant.txt` (checked: 0.8174–0.8233 for the random trees, 352 of 11768, 11/2/137 with Holm p 0.0414, bracket 0.0015–0.0023). Defaults of `main.py` are unchanged: `--real-units` is still opt-in.

**Status.** *Novel / heuristic choice* in its use: the delay formula and the candidate rule are the simulated system's, applying them to every satellite of a world inside this decoder is this project's. Labelled in `real_units.py`, `types.h`, `fitness_evaluator.h`, `method.tex` and the guide.

**Not covered.**

- Whether the exclusion of the access point is *intended* in the source system. The rule itself is decided (neighbours only, see Decision); what remains is a fact to check, because C is 0.98 under the other rule: the text of `magliarisi2026thesis` on local execution, or its authors. If they say the access point may execute, the decision should be reopened.
- The per-pair table is read only under the estimated transfer model; `main.py` loads the geometry only with `--estimated-transfer`. The formula log records `pair_delay` but not the link rule (`main.py` has only the default one).
- The access point of a job is the one the logged run chose, with its own batteries and queues (step 1 of the simulated policy: highest battery, lowest wait). A rule evolved here decides only step 2. The candidate satellites are still those the logged run named in the window, not all dome neighbours.
- The link rate is still drawn per satellite (section 15); the simulator draws it per link and update.
- The objectives under this decoder and the terminal set (section 17) are still open, so `runConfigurations/realistic-online.json` stays "for exploring, not for results". No GP run has been made; one needs the user's go-ahead (cost) and the folds of section 16.
- Not run on the original log: it has no positions and no access-point column, so there the constant would be used.

## 19. Objectives under the online decoder (2026-12-11)

**Question.** Which fitness should a GP run use with real units and the online decoder? The shipped default is the weighted sum of C, R and E (weights 0.60/0.25/0.15, cost terms min-max normalised over the population). Sections 17 and 18 left it open.

**Where the numbers come from.** `posthoc.txt`, section 11 (`online_posthoc.py`). Five populations of 120 random depth-4 trees (SchedulerGP seeds 0–4) from the search space a run would use (without `job.numberOfHops` and `job.transferTime`, as the configuration `online` of `run_ablation.py`), scored by the evaluator itself. **Part A scores one world at a time**, which is what `main.py` and `run_ablation.py` do in every generation (`worlds_per_eval` = 1): 750 cases = 150 worlds × 5 populations. **Part B pools a training set** (20 worlds, about 1900 jobs; the five folds of section 16, whose training sets share 15 of 20 worlds pairwise, so its 25 cases are not independent) and all 150 worlds. GENERATED data, per-pair delay, neighbours rule. No evolution: in a run the population changes every generation, so this shows the direction a fitness pulls in. Exploratory, on worlds that were also used to design the setting. Two self-checks in the script: the evaluator's fitness with weights (1, 0, 0) equals the pooled C computed from the schedules (difference 0), and its default fitness equals the formula recomputed from the schedules (8e-15). History: a first version (one population, worlds 0–19) and a second (pooled sets only) were replaced after two referee reviews; the second review pointed out that a run scores one world at a time.

**What was measured.**

*Part A, one world at a time (750 cases; a world has 75–100 jobs).*

| | |
|---|---|
| distinct behaviours (C, R, E) among the 120 trees | median 29 (1–37) |
| distinct values of C among them | median 3 (1–19) |
| cases where every tree accepts the same number of jobs | 218 |
| behaviours sharing the highest C; cases with two or more | median 22; 687 |
| Spearman of R with C (532 cases where defined) | median −0.73; negative in 511 |
| Spearman of E with C | median +1.00; positive in 444 |
| Spearman of mean wait; of mean overhead with C | median −0.14; −0.02 |

| Fitness | Part A: cases where its first-ranked tree accepts fewer jobs than the best (of 750); largest shortfall | Part B, training sets (of 25); largest shortfall | Part B, all worlds (of 5) |
|---|---|---|---|
| weighted sum, population-relative (default of `main.py`) | **170**; 9 jobs | **25**; 17 | 2, by 18 |
| control: the same without the energy term | 108; 3 | 20; 9 | 1, by 4 |
| control: the same without the response term | 501; 11 | 25; 66 | 5, by 387 |
| weighted sum, fixed bounds | 21; 1 | 3; 3 | 0 |
| fixed bounds without the energy term (0.60/0.25/0): **chosen** | 0 | 0 | 0 |
| C alone | 0 | 0 | 0 |
| lexicographic: C, then lower mean overhead / then smaller tree | 0 | 0 | 0 |

*What the chosen fitness prefers among the behaviours with the highest C* (687 cases): a summed response 140 ms below the mean of the others, of which 29 ms is CPU time of the accepted jobs (which jobs) and 111 ms transfer and waiting (where they run).

*Part B, further figures.* Training sets: 34–39 distinct behaviours, 17–27 values of C, the highest held by 1–2 behaviours (1–7 in fold 1); Spearman of R with C −0.99 to −0.64, of E with C +0.23 to +0.66; E differs by 0.4–1.2% between trees; the whole range of C is worth 0.012–0.021 of fitness (0.60 × range) against 0.25 and 0.15 for the stretched ranges of R and E. All 150 worlds: 38–41 behaviours, 31–35 values of C; Spearman of R with C −0.96 to −0.92, of E with C −0.21 to +0.13 (no relation).

Energy inequality (derived here, `method.tex`, paragraph "What the three objectives measure here"): with fixed bounds and one world, a schedule with one more accepted job j, otherwise the same, differs in fitness by [w_C + w_R(1 − r_j/Rmax)]/J − w_E·e_j/Emax. With the default weights that is negative for certain when e_j > 5.67·Emax/J and positive for certain when e_j < 4·Emax/J. Of the 14359 jobs, 693 are above 4 and 238 above 5.67 (the ratio has median 0.40 and maximum 15.6); Emax is the summed energy of the world's jobs in 141 of 150 worlds.

**Reading.**

- *The energy term works against C by construction* (E is a sum over accepted jobs), as section 17 said. *The response term does not, on this data*: R is a mean and a higher C goes with a lower R in almost every case. Section 17's sentence was right for E and unmeasured for R; the texts now say this.
- *The default fitness can select against C*: in 170 of 750 single-world cases (23%) and in all 25 pooled training sets its first-ranked tree accepts fewer jobs than another tree of the same population. The scale explains it: the range of C is worth about 0.02 of fitness, while min-max stretching gives the ranges of R and E the full 0.25 and 0.15 (the defect recorded for the batch decoder in section 8). The two controls show that both the stretched response term and the energy term contribute.
- *Fixed bounds mostly remove it* (21 of 750, by one job; 3 of 25), and entirely without the energy term. The agreement with C is partly by construction: for one world R~ = 1 − C(1 − Rbar/Rmax), which restates C.
- *C alone hardly separates trees within one world.* A world has about 96 jobs and the trees differ by a median of 2 accepted jobs; the highest C is shared by most behaviours (median 22 of 29), and in 29% of the cases by all of them. A fitness of C alone would then leave selection among those trees to chance in most generations. (The pooled view, where ties are rare, hid this; it is not what a run scores.)
- *The chosen fitness breaks those ties mostly by placement*: about four fifths of the response it saves is transfer and waiting, one fifth is the accepted jobs being shorter. So it is not only "faster schedules": it also prefers accepting shorter jobs (see property (iv) in `method.tex`: a short accepted job is worth up to 1.42 long ones).
- Limits: random trees, not populations under selection; five populations; worlds used to design the setting; counts only, no test.

**Options** (put to the user on 2026-12-11).

- (a) *Keep the weighted sum with population-relative normalisation.* Current behaviour. Weighted objectives exist in the literature read (`icdcs_sc` compares its heuristics with a weighted ILP and a hierarchical ILP, section 2; it normalises by fixed bounds), but none of the GP papers read optimises a sum, and here it selects against C in 25 of 25 cases.
- (b) *C alone, the task success rate.* The objective of `zhang2025mtgper` (read in full; its follow-up `zhang2026mtgpft` is known at abstract level only). The other GP scheduling papers read also optimise one objective (`gp_fog` makespan; `mtgp_multicloud`, `dtgpam` cost). To disclose: `magliarisi2025orbit`, whose problem this is, minimises the mean response time (its Eqs. 6–9), and `problem.tex` states three objectives, so the thesis would have to say that in this setting R and E are reported, not optimised; C here is the success rate *by construction* (the deadline is a filter, section 17), which is not how `zhang2025mtgper` earns it (soft deadline, a queuing rule); energy then counts only as the battery constraint. Needs a way to set the weights from `main.py` and a configuration in `run_ablation.py`.
- (c) *Lexicographic: C first, then a second criterion.* Ordering objectives instead of weighting them is the hierarchical ILP of `icdcs_sc` / `magliarisi2026thesis` ch. 6 (minimise time, then energy; section 2 and the note in `fitness_evaluator.h`; the passage was not re-read for this note). Candidates for the second criterion: lower mean overhead (this project's own measure: transfer time plus wait, so it leans towards the "fastest link" behaviour, the weakest hand-written rule on C), or smaller tree (lexicographic parsimony pressure; I know of no verified reference in `references.bib` — `luke2006bloat` is recorded at metadata level only — so one would have to be found and checked). Within one world most trees tie on C (Part A), so the second criterion would act often. Needs new code in the evaluator.
- (d) *Fixed-bound weighted sum without the energy term* (`--fixed-bounds`, weights 0.60/0.25/0). Implemented apart from setting the weights. `marler2004survey` (metadata only, section 8) and the fixed-bound normalisation of `icdcs_sc`. In effect C plus a small reward for a lower mean response among equal C; still a weighted sum whose second term mostly restates the first. With the energy term kept it penalises accepting the 693 most energy-hungry jobs.
- (e) *Pareto selection* (NSGA-II, `deb2002nsga2`, metadata level) over C and R or E. Changes the selection scheme. **No search for multi-objective GP hyper-heuristics in scheduling was made for this note**; that would be the first step if this option is wanted. Not weighed further here.

**Recommendation of the assistant.** (b), with (d) as the second arm. It was made on the pooled figures only, where ties in C look rare. The per-world analysis done afterwards (Part A) shows the weakness of (b) to be larger than the assistant had said: most trees tie on C within a world.

**Decision (2026-12-11).** The user chose **(d)**: the fixed-bound fitness of success rate and response time, without the energy term (weights 0.60/0.25/0), for runs with the online decoder. What changed: `main.py` has `--weight-jobs`, `--weight-time`, `--weight-energy` (also in `menu.SETTINGS`, so in the menu and the app); `runConfigurations/realistic-online.json` sets `fixed_bounds` and `weight_energy` 0; `main.py` prints that this is the chosen fitness, or a warning when a run with the online decoder uses another one; `run_ablation.py` has the configurations `online+cr` (the choice) and `online+c` (success rate alone, option b), next to `online` (the old default) and `online+fixed`. The defaults of `main.py` and of the evaluator are unchanged (0.60/0.25/0.15, population-relative), so every earlier result reproduces. Formal statement and properties (never penalises an accepted job; bounded between two multiples of C; not lexicographic: a schedule gives up a job only for more than 3.4 units of normalised response): `method.tex`, paragraph "Fitness used with this decoder" (Eq. `eq:fon`), derived there from the definition and checked by `tests/test_online_decoder.py`, class `ChosenFitness` (closed form to 1e-12, the bounds, independence from the jobs' energy); readable version in the guide, `theory.html#online-fitness`.

**What supports the choice, and what does not.** For it: in the diagnostic it never ranked first a tree accepting fewer jobs (0 of 750 single worlds and 0 of 25 pooled sets, like C alone; the default: 170 and 25); the energy term is removed for a structural reason (E is a sum over accepted jobs); and, unlike C alone, it separates the many trees that share the highest C of a world, mostly by where the jobs run. The fixed-bound normalisation is that of section 8 (`marler2004survey`, **metadata only**: cited there for one standard statement recalled from general knowledge, not from a reading) and what `icdcs_sc` does as read through `magliarisi2026thesis` ch. 6. Against it, to be said at a defence: none of the GP papers read optimises such a sum, and `magliarisi2026thesis` itself warns against weighting non-homogeneous metrics; the response term also rewards accepting shorter jobs (a short accepted job counts for up to 1.42 long ones); its advantage over C alone in a search is untested; the evidence is from random trees on worlds also used to design the setting; and the problem chapter names energy as an objective, which under this decoder is now a constraint and a reported quantity only (said in `problem.tex`).

**Experiment (2026-12-11, after the decision; the user's go-ahead).** Plan written before the run, power, commands, commit and full tables: `thesis/experiments/results_online_fitness_realistic/README.md`; every number is printed by `posthoc.py` there. Four fitnesses, 20 seeds each (seeds 0–19, folds over runs, four seeds per test run; the same seed has the same initial population, training worlds and test run in every arm), generated data, real units, online decoder. Primary metric test C; three planned tests of `online+cr` against the others, paired by seed (exact Wilcoxon signed-rank, `wilcoxon1945individual`), Holm over the three (`holm1979simple`, metadata and abstract only); effect sizes: paired mean difference with bootstrap interval, A12 (`vargha2000a12`). Smallest effect of interest 0.005. 80 runs, 913 s. The plan was written before the run but committed only during it (by another session, with 45 lines of output already there), so its date cannot be proven from git; the README says exactly what git shows.

| Arm | test C, mean | median [IQR] | mean size | distinct rules |
|---|---|---|---|---|
| `online` (old default) | 0.8754 | 0.8712 [0.8547, 0.8739] | 4.8 | 12 |
| `online+fixed` | 0.8709 | 0.8637 [0.8542, 0.8727] | 8.6 | 17 |
| `online+cr` (**the choice**) | 0.8734 | 0.8715 [0.8635, 0.8739] | 9.0 | 17 |
| `online+c` (C alone) | 0.8794 | 0.8737 [0.8712, 0.8739] | 1.0 | 2 |
| random search, same budget | 0.8793 | | 11.6 | 20 |
| best hand-written rule (most energy left) | 0.8809 | | 1 | |
| upper bound | 0.9295 | | | |

| `online+cr` minus | mean difference (95% CI) | higher / equal / lower | A12 | p | Holm-adjusted |
|---|---|---|---|---|---|
| `online` (primary) | −0.0020 (−0.0058, +0.0012) | 7 / 6 / 7 | 0.51 | 0.50 | 0.65 |
| `online+c` | **−0.0060 (−0.0106, −0.0019)** | 3 / 6 / 11 | 0.40 | 0.0067 | **0.020** |
| `online+fixed` | +0.0025 (−0.0022, +0.0071) | 10 / 4 / 6 | 0.56 | 0.32 | 0.65 |

**Reading of the experiment.** Planned results first, then what was added after the run and after an independent review (post hoc, not tests of hypotheses).

- *Planned: the chosen fitness tends to reach a lower test C than C alone, given these five folds* (adjusted p = 0.020; mean −0.0060, interval −0.0106 to −0.0019, median −0.0007, so a minority of seeds carries the mean). With the test runs as units, the independent units of the design, p = 0.125 (4 of 5 runs negative; floor 0.0625). Post hoc, without test run 0 the adjusted p is 0.097 and without run 2 it is 0.126. The plan named this outcome in advance as the reason to recommend revisiting the choice; it is weak evidence, not an established difference.
- *Planned: against the old default and against fixed bounds with energy, no significant difference, and inconclusive.* The per-seed differences have a standard deviation of 0.008–0.011; the planned power for 0.005 at 0.01 was 0.53, computed for continuous differences, while 6 and 4 of the 20 differences are exact zeros that the test drops.
- *Secondary: no arm is higher on average than random search with the same budget (0.8793) or than the best hand-written rule (0.8809).* The choice is 0.0058 below random search (p = 0.011, uncorrected) and 0.0074 below the rule (p = 0.0006); C alone is level with both. Single runs are above the rule (3 seeds of `online+fixed`, 2 of `online+cr`). The comparison favours random search, which selects by training C over all 20 training worlds.
- *Post hoc: about three quarters of the planned difference arises in the final selection.* Selecting from the whole final population by training C brings the four arms to 0.8768–0.8787 and the difference to −0.0015 (p = 0.24); the per-seed difference between the two is −0.0045 (interval −0.0083 to −0.0013, p = 0.008). The planned selection takes the 20 best by a fitness measured on the last training world only.
- *Post hoc: what C alone finds, and two explanations.* A one-node rule in 20 of 20 seeds, `sat.remainingEnergy` in 18 (the hand-written rule "most energy left"), structural diversity 0.11. Either the search finds the best simple rule, or it is drift: under C alone most trees of a world tie, a tournament keeps the first tree drawn on a tie, and hoist mutation only shrinks, so a population under tied fitness shrinks to single terminals. On test run 1 the two terminals found have the same training C to five decimals (0.914965, 0.914964) and test C 0.8419 and 0.8560: which one a seed kept looks like chance. No control (hoist rate 0, constant fitness) was run.
- *Post hoc: there is almost no room above the hand-written rule* (`headroom.py`). The best of 1500 random trees chosen on the test run itself (an oracle) is 0.0000 to 0.0021 above "most energy left" (mean 0.0008; never the 0.005 of interest); a median of 5 trees of 1500 are above it at all. The upper bound is 0.049 above, but the sampled search space does not reach towards it. So this experiment could not have shown a gain for any fitness, only which one loses less.
- *Not shown:* that C alone searches better; that the fitness is what limits the result (the terminal set and the selection step were not varied); anything on fresh data (one generated data set, five test runs, worlds used to design the setting). *To check* (reported by the review, not verified by a stored script): how many of the inputs vary at all in these worlds.

**Recommendation after the experiment (the assistant's; the decision stays the user's).** By the rule fixed in the plan, the choice should be revisited: on the planned test it did worse than C alone. But the evidence is fragile (it does not survive leaving out either of two test runs, and most of it comes from the final selection step), and C alone wins by shrinking to one terminal. C alone is also the objective of `zhang2025mtgper` (full text read; another model and a multi-tree GP, so a transfer, with the caveats of option (b) above: plateaus of tied trees). The larger finding is that the search space holds almost nothing better than "most energy left": the next questions are the terminal set (no input for the deadline, the slack or the job's energy) and the final selection step, and the fitness is worth re-testing only after them. Nothing was switched.

**Status.** *Novel / heuristic choice* (labelled so in `fitness_evaluator.h`, `method.tex`, `theory.html`, `run_ablation.py` and the message of `main.py`). **Not covered:** the terminal set (no input for the deadline, the slack or the job's energy); whether plateaus in C slow the search or only shrink the trees (no control run); a rule evolved with inputs for the deadline or the slack; multi-objective GP literature. **Refined in section 21:** the deadline and the job's energy are determined by inputs a rule reads (no new information), but a tree has no constants and cannot build them.

## 20. Which inputs a rule may read: every input of the default loader (2026-12-11)

**Question.** Sections 12 and 14 left out two inputs (the hop count and the transfer time) because their value reveals the outcome of the run that produced the log. Does the same hold for the other inputs a rule may read under the default loader (`data_processing/data_factory.py`)? And if so, which should be left out?

**Why it came up.** A referee sub-agent reviewed sections 12 and 14 on 2026-12-11. It found that the legitimacy criterion (`method.tex`, transferred from `kaufman2011leakage`, section 12) had been applied to two inputs only. It also found two inputs that leak more strongly than the transfer time:
- every rejected task has `job.ram` at exactly its type's midpoint;
- every satellite with no completed row has `sat.elevationAngle` = 45.0.

**The audit, every input** (`thesis/experiments/results_noprofile_realistic/leak_audit.py`, output in `leak_audit_output.txt`).
- Data: the 150 generated worlds, first 100 rows each, the same loader as the experiments: 14359 tasks (10326 completed, 4033 rejected) and 1484 satellites (1194 with a completed row in the window, 290 without).
- Measure: for each input, the AUC, P(value of a completed task, or of a satellite with a completed row, is larger) + ½ P(equal). 0.5 means that the value says nothing about the outcome.
- Results, jobs: `arrivalTime` 0.492, `imageSize` 0.439, `disk` 0.458, `executionTime` 0.555, `ram` 0.364, `transferTime` 0.645, `numberOfHops` 0.813.
- Results, satellites: `elevationAngle` 0.000, `latency` 0.993, `bandwidth` 0.035, `networkCapacity` 0.054, `cpuCapacity` 0.337, `remainingEnergy` 0.855.
- Exact markers: `job.ram` is at its type's midpoint for 4033 of 4033 rejected tasks and 2592 of 10326 completed ones; `elevationAngle` is 45.0 for 290 satellites, none of which has a completed row.
- The AUC alone does not decide legitimacy: an input known at arrival may still correlate with the outcome (the image size does, 0.439). What decides it is how the value is built. The cause of each leak, in the code:
  - `job.ram` comes from the task's logged queue length. The log (`simulator.py`, `_collect`) writes no queue length on rejected rows, and the loader imputes the midpoint.
  - The satellite values are means over the satellite's logged rows in the window, future rows included.
    - `elevationAngle` is built from the mean queue length (45.0 when there is none, without the `* 0.2` of the other branch).
    - `latency`, `bandwidth` and `networkCapacity` are built from the mean transfer time, which rejected rows log as 0, so a satellite with only rejected rows lands at the end of the range.
    - `cpuCapacity` is built from the mean execution time (wait + CPU + network on completed rows, CPU demand only on rejected ones).
  - `sat.loadRatio` is the size of the satellite's task list divided by `cpuCapacity`. That list is never filled (both loaders set it empty, and the C++ code never adds to it), so the value is 0 everywhere. **Corrected after the referee review:** the first version of this section listed it as built from outcomes. It is not, so six inputs are built from outcomes, and `loadRatio` is a constant whose definition divides by one of them.
  - The dynamic inputs (`completedTasks`, `cpuBusyUntil`, `networkBusyUntil`, `energyReserved`) start equal for every satellite. Under the default decoder only `completedTasks` changes during decoding; the other three stay 0 (`cpuBusyUntil` is live only with `--track-busy-until`).

**Options considered** (put to the user with the audit's numbers).
- (a) Leave out only `job.ram` and `sat.elevationAngle`, as first asked. Then `latency`, `bandwidth` and `networkCapacity`, which leak almost as strongly, would stay, and the default set would still fail the criterion.
- (b) Leave out every input that the criterion rejects and that the decoder does not use. These are the seven inputs `job.ram`, `sat.elevationAngle`, `sat.latency`, `sat.bandwidth`, `sat.networkCapacity`, `sat.cpuCapacity` and `sat.loadRatio`, with a flag to restore them, as for sections 12 and 14.
- (c) Rebuild the values from information that does not depend on a row's status. This is only partly possible: the log holds no outcome-free satellite data, so satellite values would still summarise the original run.

**What supports the choice.** The criterion and the remedy (leave out what is not legitimate) are those of `kaufman2011leakage`, sections read as recorded in section 12; their transfer to a scheduling rule is ours, as in section 12. The audit and the causes in the code are our own analysis. The decoder uses `job.executionTime` and `job.transferTime` (duration) and `sat.remainingEnergy` (energy constraint), but none of the seven. So leaving them out changes only what a rule may read, not the problem it solves.

**Experiment.** The plan was written before the run, in `thesis/experiments/results_noprofile_realistic/README.md`. Command: `python3 thesis/experiments/run_ablation.py --seeds 20 --seed-start 0 --configs noleak,noprofile --reference noleak --worlds-dir data/realistic/worlds --split runfolds --out thesis/experiments/results_noprofile_realistic`, generated data, optimised build. Analysis: `posthoc.py` in that folder.

| | C median [IQR] |
|---|---|
| `noleak` (16 inputs, the old default) | 0.2287 [0.2142, 0.2450] |
| `noprofile` (9 inputs) | 0.2264 [0.2190, 0.2619] |

- **Primary test.** C(noprofile) − C(noleak), paired by seed (same training worlds, test run and random start; not the same initial population, because the input sets differ; the tree shapes are the same, only leaves differ: `thesis/experiments/results_runfolds_confirm_reseed/populations_output.txt`):
  - median +0.0020, mean +0.0055 (bootstrap 95% [−0.0018, +0.0128]);
  - 7 seeds lower, 12 higher;
  - exact signed-rank (`wilcoxon1945individual`) p = 0.18.
- **Secondary metrics.** R p = 0.76, E p = 0.21; Holm (`holm1979simple`) 0.54, 0.76, 0.54.
- **Per test run.** +0.012, −0.006, +0.018, −0.012, +0.016.
- **Reproducibility.** `noleak` reproduces `results_runfolds_realistic` (C and tree) for 20 of 20 seeds.
- **Use of the inputs.** 17 of the 20 `noleak` winners read at least one of the seven inputs; no `noprofile` winner does.

**Reading** (revised after the referee review). No difference in C was detected (p = 0.18). This is **not** evidence of no cost:
- the seed-level interval [−0.0018, +0.0128] is conditional on the 5 runs;
- at the level of the run (the independent unit), the t interval over the 5 run means is [−0.011, +0.022], so a loss of 0.01, the smallest effect of interest, is not excluded;
- the planned test had a power of 0.67 for that loss (simulated after the run).

The expected drop (as for the transfer time, section 14) did not appear. A possible reason, not tested: `job.executionTime` and `sat.remainingEnergy`, which carry the same outcome signal, remain readable. 20 of 20 `noleak` and 18 of 20 `noprofile` winners read one of them; the other 2 are `job.arrivalTime` alone. So the result does not separate "the removed inputs were useless" from "the remaining leaky inputs replaced them". It is one data set of 5 runs, and it does not show that the inputs are harmless where the leak is stronger.

**Decision (2026-12-11).** The user chose option (b) on validity grounds, before the experiment. `main.py` now leaves the seven inputs out unless `--profile-inputs` is given (also in `menu.py` and the app). With the other defaults a rule reads 9 of the 19 registry inputs:
- `job.arrivalTime`, `job.disk`, `job.imageSize` and `job.executionTime`;
- `sat.completedTasks`, `sat.cpuBusyUntil`, `sat.networkBusyUntil`, `sat.energyReserved` and `sat.remainingEnergy`.

With `--real-units` the seven stay in. There, `real_units.py` builds `sat.bandwidth` from the link-rate draw and `sat.elevationAngle` from the geometry. It sets `job.ram`, `sat.latency` and `sat.networkCapacity` to 0 and `sat.cpuCapacity` to the constant `CPU_SLOTS`, and `sat.loadRatio` is 0. So under that loader five of them carry nothing, and `--profile-inputs` has no effect. `run_ablation.py` has the configuration `noprofile`. `run_experiments.py` and the other configurations are unchanged, so every earlier result stays reproducible. The registry is unchanged, so no index moved.

**Status.** *Heuristic choice* (the leakage principle transferred from supervised learning, as in sections 12 and 14), labelled so in `main.py` and `method.tex`.

**Not covered.**
- **Two inputs the decoder uses.** `job.executionTime` (AUC 0.555; completed rows log wait + CPU + network, rejected rows CPU demand only) and `sat.remainingEnergy` (AUC 0.855; rejected rows log the battery at the end of the run) are still readable and still leak. Both are also part of the problem (duration and energy constraint), like the transfer time in section 14. Leaving them out of the rule alone would not remove the leak from the problem instance.
- **The criterion is not applied consistently** (referee review, after the run). The reason given for keeping these two ("the decoder reads them") also holds for `job.transferTime`, which section 14 removed from the rule while the decoder still reads it ("only the rule's view is removed"). A fourth option, (d), was not put to the user: also leave out `job.executionTime` and `sat.remainingEnergy`, for the same reason as the transfer time. That would leave a rule four informative inputs (`arrivalTime`, `disk`, `imageSize`, `completedTasks`; the other three of the nine are always 0). The user asked for that arm the same day; see "Experiment, option (d)" below. The decision is still open and is the user's.
- **Comparisons with "most energy left" under the default loader** are conditional on the battery mark, which is also the decoder's energy budget for every rule (section 25, which audits `data/simulated` and applies one standard to both generated sources; not to the real-units setting, whose battery is rebuilt by `BatteryTimeline`, section 22).
- **The original data.** The audit ran on generated data only. `data/example.csv` was not available to check that the original log has the same row-status pattern.
- **The `--real-units` loader** was not audited input by input (done later: section 22).
- **Plan precedence.** The plan README was committed (ebc7ff5) only after the run, together with the results, so its precedence is asserted, not recorded.
- **Within-world AUC.** The audit pools values over 150 worlds that the loader rescales per world, while a rule ranks within one world. A per-world AUC was not computed in this audit (only for the battery, in the cause analysis below: 1.000 to 0.571); for every input it was on 2026-12-12, with the same loader, in `thesis/experiments/leak_audit_simulated/leak_audit_output.txt` (the `data/realistic` block; section 25), e.g. `job.executionTime` 0.634, `job.transferTime` 0.550, `sat.remainingEnergy` 1.000 (per-world medians).
- **The 45 fallback** applies when a satellite has no row with a logged queue length. Residual "In Queue" rows have one, so on other windows this need not coincide with "no completed row". On the first 100 rows it does.
- **Earlier results.** Every GP result before this section (sections 12 to 18, the thesis chapters) used the old default set or the full set, both of which include the seven inputs.

**Experiment, option (d)** (2026-12-11, after the referee review; `thesis/experiments/results_nodec_realistic/README.md`).
- **Plan.** Written before the run. Its exact text is in `plan_prerun.md`, whose SHA-256 was recorded in `plan_hashes.txt` before training. Nothing was committed before the run, so the precedence is asserted, not recorded.
- **Design.** `noprofile_nodec` (7 inputs: `noprofile` without `job.executionTime` and `sat.remainingEnergy`) against `noprofile` (9), the same 20 paired seeds, `runfolds`.
- **Primary, conditional on the 5 runs.** C(nodec) − C(noprofile): mean −0.0196, seed-level bootstrap 95% [−0.0323, −0.0058]; 16 of 20 seeds lower; exact signed-rank p = 0.017 (Holm over C, R, E: 0.033).
- **R.** The mean response time of the scheduled jobs is +0.30 (p = 0.0005); the two arms schedule different jobs.
- **Per simulation run.** −0.030, −0.029, −0.018, +0.019, −0.040. The t interval over the 5 is [−0.048, +0.009]; an exact signed-rank over the 5 gives p = 0.19 (post hoc).
- **Power, post hoc.** The observed sd of the seed differences is 0.0314, not the 0.0171 the plan assumed. The power is about 0.26 for a loss of 0.01 and 0.74 for 0.02, so the point estimate is probably high.
- **Reproducibility.** `noprofile` reproduces the run above (20 of 20).
- **Reading.**
  - On these runs, hiding the two lowers C. Across runs this is not established.
  - The loss cannot be attributed. One candidate channel: a short logged execution time marks a rejected row, whose transfer time is logged as 0. The test below (rewritten worlds plus a uniform-transfer control) finds no sign of this channel or of the battery's mark; the execution-time rewrite itself was nearly empty.
  - Confound: 3 of the 7 inputs are always 0 (43% of draws, against 33%).
  - The 5 test runs have now been used to choose the terminal set, so a confirmatory claim needs fresh generated runs.
- **Decision.** No default changed; the decision is the user's.

**Cause of the loss, exploratory** (2026-12-11, after the option (d) run; `thesis/experiments/results_nodec_cause_realistic/README.md`).
- **Design.** No training. The 40 stored winners were scored on their seeds' test worlds:
  - O: the original worlds;
  - E: every row's execution time set to its CPU demand (`Energy_CPU` / rho, from the generator's constants);
  - B: every row of a satellite given its battery at the window's start, rebuilt by `real_units.BatteryTimeline`;
  - EB: both.
  
  The plan and script were hashed before scoring. All 40 stored C values were reproduced on O.
- **Planned result.** The cost of hiding the two inputs is the same on every variant: D_O −0.0196, D_EB −0.0199. The primary Δ_EB = −0.0004 (seed bootstrap [−0.0014, +0.0007], signed-rank p = 0.54). By the planned rule this reads as "cost persists", but only at the seed level. Over the 5 runs, D_EB's t interval [−0.049, +0.009] includes 0. Several seeds selected the same rule.
- **Battery.** B removed the mark: the within-world AUC of satellites with against without a completed row fell from 1.000 to 0.571. Δ_B per run has t interval [−0.0024, +0.0023].
  - The test was weak by construction. Under the logged decoder `sat.remainingEnergy` is the decoder's own energy budget, so B can only detect a use of the mark beyond that budget.
  - The budget, built from logged outcomes for both arms, is untouched.
  - Not detected, rather than ruled out.
- **Execution time.** The test was nearly empty, because the mark is tiny. On completed rows, queue wait plus network is a median 0.017 of one step of the loader's rescaling to integers 5–30. Only 473 of 14 359 jobs changed, and the AUC stayed about 0.63. As loaded, the input is almost the CPU demand, known on arrival.
- **The channel named above (post hoc control after the referee review).** Every job's transfer time was set to 1 (the rejected-row value) for both arms. This removes the decoder's transfer leak. It also shortens the completed jobs' durations for both arms, so it is a change of distribution. The cost stays: D = −0.0219, 16 of 20 seeds lower, per run −0.031, −0.035, −0.022, +0.018, −0.040. So that channel does not explain it.
- **Fixed rules (post hoc).**
  - Shortest execution first (−`job.executionTime`) has a higher C than the mean rule of both arms on every test run: 0.266 against 0.235 and 0.215.
  - Its R is higher (17.6 against 14.2). R averages only the scheduled jobs, and it schedules about 13% more, so part of that is the metric (method.tex weakness (i)). The arms were trained on the fitness 0.6 C − 0.25 R̂ − 0.15 Ê with population-normalised R̂ and Ê, so whether the GP misses this rule or trades it away for R was open; the probe below addresses it for the final populations.
  - As in section 15 (−e 0.2697 in C), the C gap is not due to the transfer time: adding it changes C by 0.0016.
- **Limits.** The same 5 test runs, used for the third time, so the analysis is exploratory. B also changes the decoder's energy constraint for both arms, and about 20% of rebuilt batteries use the satellite's first completion after the window's start. The rules were trained on unrewritten worlds. The code state at the scoring is given as base commit plus a list of changed files. A diff was stored only for the post hoc run, later.

**Does the GP miss shortest execution first? Probe, exploratory** (2026-12-11; `thesis/experiments/results_sef_probe_realistic/README.md`).
- **Design.** The plan and script were hashed before the run.
  - The 20 `noprofile` seeds were retrained; all 20 reproduced the stored selected tree and test C.
  - In each final population, SEF (−`job.executionTime`) replaced the lowest-fitness individual, and the run's own population-relative fitness and selection were applied on the last training world: the top 20 by fitness, then the best training C.
- **Planned result.** "Trade-off" in 20 of 20 seeds, i.e. 5 of 5 runs, with 15 distinct selected rules. SEF ranks 41st to 97th on the last world. By the planned rule: "the objective's choice".
- **Post hoc checks after the referee review** (`posthoc.py`, stored output):
  - **The verdict depends on the world.** With each training world in turn as the last, 16 of 20 worlds give the same reading and 4 give "mixed". In 14 of 20 seeds the selection would return SEF for at least one choice of the last world.
  - **Selection over the whole population** by training C returns SEF, or a rule behaving like it, in 12 of 20 seeds.
  - **Fixed-bound fitness.** SEF ranks 1st to 5th in P. That fitness is close to monotone in C, since on one world R~ = 1 − C(1 − R̄/R_max), and SEF's training C is higher in every seed: 0.267 against 0.234.
  - **On the jobs both rules schedule**, SEF's R is lower in 20 of 20 seeds. It schedules more and shorter jobs, and the extra jobs finish late and raise its mean R.
  - **Replacement.** SEF in place of the median individual changes the last-world rank by at most 6 (at most 3 by the best rank of a tie).
- **Reading.** In 12 of 20 seeds, the step that removes SEF is the top-20 filter by one world's population-relative fitness: the fitness and the selection protocol together. In the other 8, selection by training C itself prefers another rule: 1–3 rules have a higher C in 7 seeds, and one ties and wins on R. Its mechanism fits the cause of weakness (i) of `method.tex` (R over scheduled tasks only), not its stated example. Only in the 7 seeds where a SEF-like rule was in the final population can the search be cleared.
- **Not shown.** Whether training with the fixed-bound fitness on the `noprofile` inputs does better. The existing configuration `fixed` uses the full, leaking terminal set, so it is not the right test. Same 5 runs; exploratory.

## 21. Which inputs a rule may read under the online decoder (2026-12-11)

**Question.** The fitness experiment of section 19 ended with "the terminal set has no input for the deadline, the slack or the job's energy". Should such inputs be added for the online decoder, and would they help?

**Where the numbers come from.** `thesis/experiments/results_online_inputs_realistic/` (`diagnostic.py`, `candidate_inputs.py`, their outputs, README). Exploratory: generated data, real units, online decoder, all 150 worlds, no GP run and no test. This section was corrected the same day after a referee review; the README lists the corrections.

**What was measured.**

- *Eight of the 17 inputs are constant* in every world and never updated by the decoder: `job.ram`, `job.disk`, `sat.latency`, `sat.networkBusyUntil`, `sat.cpuCapacity`, `sat.networkCapacity`, `sat.energyReserved`, `sat.loadRatio`. The real-units loader has no source for them. Seven are 0 and `sat.cpuCapacity` is 5. **Ephemeral constants are disabled in this project (`method.tex`), so these eight are the only constants a tree has.**
- *The candidate inputs carry no new information, but a tree cannot build them.* `Job.deadline` is exactly (1 + δ)(`job.executionTime` + `job.imageSize`/b_isl), with δ = 0.1 and the nominal rate 2150 MB/s. `Job.energy` is 5.0 J per ms of execution time up to the rounding of that time to whole milliseconds (difference at most 0.52 ms for completed rows, 1.00 ms for rejected ones; relative residual above 5% for 1.1% and 13.6% of them, very short jobs). A tree has no 1.1, no 1/2150 and no 5 (other than `sat.cpuCapacity`, by coincidence). For one job, ordering the satellites by slack needs no constant (it is the ordering by completion time); anything that uses the size of the deadline or of the energy does. So the sentence quoted in the question was right about the names and about expressibility, and wrong only if read as "the information is absent". The time a satellite stays in view is information no input carries; only 31 of 1484 satellites leave before the last arrival of their world.
- *Where jobs are lost.* "Most energy left" rejects 0.120 of the jobs. For 0.068 no linked satellite could run the job even alone (idle, with the battery reconstructed for the start of the world; 0.044 the deadline). For 0.048 some satellite could have alone, but earlier jobs had used up the batteries; 0.002 waiting; 0.001 both. These 0.051 are not jobs that some schedule accepts together.
- *A tighter upper bound on C* (derived here; statement and proof in `experiments.tex` and in `battery_bound`): for any v_s ≥ 0, accepted ≤ Σ_j max(0, 1 − ε_j min_{s∈N(j)} v_s) + Σ_s B_s v_s, with N(j) the satellites that could run j alone. Mean over worlds 0.9145, against 0.9295 for the pooled-battery ceiling used so far and 0.8809 for the rule. The proof does not use that the decoder accepts every feasible job, so **the bound also holds for a scheduler that may refuse jobs.** The rule equals the bound in 109 of 150 worlds and is at least one job below in 39; mean gap 0.034, median 0. Time is ignored, so the bound need not be reachable.
- *Hand-written rules* (Python replica of the decoder, identical to the C++ one for the five existing rules in 150 of 150 worlds). Three read the time left in view, the one new piece of information: −0.014, −0.011 and −0.0005 against "most energy left". Three are controls that read nothing new for one job (least energy left −0.026; largest slack, the same as earliest completion, −0.020; energy left after the job over job energy, identical to the reference). Parameter-free rules only; that they were fixed before their results were seen is asserted, not recorded.
- *Legitimacy of the inputs under this loader: not audited when this section was written; done in section 22.* AUC against the logged outcome (Status column): `Job.energy` 0.573, `job.executionTime` 0.573, the deadline 0.554. By section 20 the AUC does not decide; construction does. `real_units.load_real_world` builds `job.executionTime` and `Job.energy` differently for rows completed and rejected in the log (logged CPU energy over ρ and logged total energy, against the logged "Execution time" and a formula). `job.executionTime` is already an input in every online run, so this is an open point of sections 17 to 19 as well, not only of new inputs.

**Reading.** For the success rate, this data leaves little room to any scheduler: at most 0.034 on average above the best hand-written rule, and nothing in 109 of 150 worlds. Nothing here is about the response time. What a rule can still affect is which batteries are emptied; how much of the 0.034 a different choice, or a refusal, recovers was not measured. Deadline and energy inputs would add expressiveness, not information; the diagnostic neither supports nor refutes that this helps the search.

**Options considered.**

- (a) *Keep the 17 inputs.* Current behaviour. Eight of 17 random terminal draws are constants, which are also the trees' only constants (0 and 5).
- (b) *Drop the eight constant inputs* (nine remain). No new mechanism: `dropTerminals` in `run_ablation.py`, `--prune-constant-terminals` in `main.py`. Support: the GP papers read in full use small hand-picked terminal sets (8 in `zhang2025mtgper`, 22 in `mtgp_multicloud`, as recorded in `registry.h`; not re-read for this section). Cost: the trees lose 0 and 5, so, for example, max(x − y, 0) is no longer expressible. Own earlier measurement on another problem (batch decoder, default loader): dropping constants did not change held-out C significantly.
- (c) *Add deadline inputs*: `job.deadline` and a per-pair slack. Deadline terminals exist in the GP scheduling papers read in full: IDDL and RDDL in `zhang2025mtgper` Table 2, which the paper assigns to the *queuing* rule (the notes of section 2 record that its Table 2 marks some terminals as shared and that one example routing rule uses IDDL, which is the whole of the support for routing); the slack time to the sub-deadline in `mtgp_multicloud` Table 2; the deadline of `magliarisi2025orbit` Eq. 7. Here: no new information, new expressiveness; deadlines decide few rejections that are not already unavoidable (0.003 of the jobs).
- (d) *Add energy and visibility inputs*: `job.energy`, the battery left after the job, the time left in view. No GP paper read uses them as terminals (`zhang2025mtgper` has the satellite's remaining energy only); they are the quantities of the feasibility test of `magliarisi2026thesis` Chapter 6: a transfer, to be labelled a heuristic choice. `Job.energy` is redundant with the execution time up to a constant a tree lacks; for one job, any increasing function of the battery orders the satellites as the battery does; three rules on the time in view did not beat the reference. Needs the legitimacy audit first.
- (e) *Not an input: let the rule refuse a job.* It changes the decoder of section 17 ("where, not whether") and the meaning of C; scheduling with rejection is a known problem class (`shabtay2013rejection`, metadata only). The bound above covers it too: at most 0.034 on average, nothing in 109 worlds. Not evaluated; nothing measured shows that it gains.

**What the literature says.** Deadline and slack terminals are established in the GP scheduling papers read, mainly for ordering a queue. Task-energy and visibility terminals were not found in them; no further search was made. Nothing read speaks to adding inputs that are functions of other inputs when the trees have no constants (enabling ephemeral constants is the textbook alternative, `koza1992book` and `poli2008fieldguide`, neither read for this point; it would be its own decision).

**Recommendation of the assistant.** Do not add inputs now, because of the bound, not because the inputs are redundant: on this data no change of inputs, and no admission rule either, can raise the mean success rate by more than 0.034, and the smallest effect of interest was 0.005 with a power of about one half. (b) is optional hygiene with a known cost (the constants 0 and 5). Before any further GP run in this setting two things matter more: the legitimacy audit of the real-units inputs (`job.executionTime` first), and the question whether this data set, where the best simple rule is at the ceiling in most worlds, is the right place to compare rules at all (the load is light: section 4 of `results_online_realistic/posthoc.txt` gives a median CPU load of 0.066). What would change this: the user wanting the terminal set to mirror the literature's for comparability, then (c); or evidence from a size-dependent rule.

**How to test (b), (c) or (d), if wanted.** Arms that differ only in the terminal set, same fitness, 20 seeds, folds over runs, paired by seed, primary metric test C, each arm also against "most energy left" on the same test runs; about 4 minutes per arm. The plan must be committed before the run (section 19 could not prove its plan's date). Expect an inconclusive result: with 20 seeds the power to detect 0.005 was about 0.5 in section 19.

**Decision (2026-12-11).** The user chose to keep the inputs as they are, option (a), and to audit the real-units inputs for leakage before anything else. Nothing changes in the code: no input is added or dropped, and the fitness of section 19 stays. The audit is section 22.

**Status.** Decided: no change (the present set is the one of sections 17 to 19). **Not covered:** the optimum of the online problem; size-dependent rules and rules with constants; any GP run with another terminal set; option (e); the response time. The legitimacy audit, missing when this section was written, is section 22.

## 22. Leakage audit of the real-units loader (2026-12-11)

**Question.** Section 20 audited the default loader. Under `--real-units` with the online decoder (sections 17 to 19, 21), does a value a rule reads, or the set of satellites it chooses among, reveal the outcome of the run that produced the log? Asked for by the user ("keep the inputs, audit first", section 21).

**Criterion and source.** As in sections 12, 14 and 20: an input is legitimate if its value is available when the decision is taken (`method.tex`, `sec:legitimate-inputs`), transferred from `kaufman2011leakage` (read: abstract, introduction, most of Sections 2 and 3, start of Section 4; for this section also Sections 3.3 and 3.4, see "The paper's second condition" below; a paper on supervised learning, so this is a transfer). No new reference. Construction decides, not an AUC (section 20); no threshold on the AUCs was fixed before looking.

**Scope.** Generated data (150 worlds, 5 runs), the online decoder with the estimated transfer model, the 17 inputs of the online configurations (`job.transferTime` and `job.numberOfHops` excluded; the loader still fills them with logged outcomes). Exploratory: no GP run, no test, no interval.

**Where the numbers come from.** `thesis/experiments/results_online_inputs_realistic/`: `leak_audit.py` (associations) and `leak_audit_causes.py` (where they come from), with their outputs; the README there has the construction of every value, read from `real_units.py` and the generator's `simulator.py`, and all tables.

**Findings.**

- *The values a rule reads are available at decision time, by construction.* `job.arrivalTime` and `job.imageSize` are task properties. `job.executionTime` is the task's CPU demand on rejected rows and `Energy_CPU`/ρ on completed ones: the same quantity as long as the CPU energy is ρ times the demand with one ρ for the data set. The generator computes it so, with one frequency for all five runs (`report.json`: e C³ = 5000.0000 J/s; the loader's estimate 4999.9493). It would fail for runs with different frequencies and is an assumption for the original log. The battery at the start is the value logged by the satellite's last completion before the world (79.6%), or the value before its first completion of the run, read from a later row (19.6%; these are within 2.2 J of the initial 100 kJ), or from its rejected rows (0.7%). Elevation, dome entry and sunset are geometry; the link rate is a random draw; `pair.transferEstimate` uses the access point of the logged run, taken as part of the arrival. `Job.energy` (decoder) is a function of the demand, the size and the type on both kinds of row.
- *No exact marker.* No value identifies the logged outcome or the satellite the logged run chose. Among a completed job's linked candidates (chance 0.126), P(the logged choice has the larger value): battery 0.657, sunset 0.580, link rate 0.500, `cpuBusyUntil` 0.499, `pair.transferEstimate` 0.479, elevation 0.410.
- *Associations exist, and only part of them has a cause the decoder shares.* Execution time against the logged status: 0.573 pooled, 0.656 per-world median. It is the net of two parts: "no suitable server" rejections (35% of the logged rejections; median 7 ms against 128 ms; AUC 0.804; all 206 jobs at the 1 ms floor), where a deadline of 1.1 times the demand leaves almost no slack, a mechanism the decoder shares (it rejects 48% of that class and 198 of the 206; AUC against its own outcome 0.809 for the generic service); and battery rejections at the chosen node (63%), where the rejected requests are not shorter (0.503, 0.298) and the decoder accepts two thirds. Size against the logged status: 0.433 (0.306 within the CPU-and-data type); it comes from the simulator counting the payload's link time twice, a rule the decoder does not have, and against the decoder's outcome the sign is reversed (0.539). Battery against "the satellite has a completed row": 0.633, a mixture of 149 drained satellites named only by battery rejections (0.991) and 138 access points named only by "no suitable server" (0.240), so it says nothing about the policy. Elevation (0.410, 0.434): no cause established. The random link rate, the control: 0.481 pooled, 0.500 per world.
- *The set of satellites of a world does not meet the criterion.* It is the servers named in the world's first 100 rows (67 of 150 world files have more). The simulator offers a request 9.70 in-dome neighbours of its access point on average (reconstruction checked: the node a row names is among them in 12935 of 12935 rows); 81.7% of them are in the set (7.93 per job, 6.53 with a starting battery that covers the job), all of them for 5688 of 14359 jobs; 2.19 offered satellites are missing per world. The logged run's own choice is always in the set. 19.5% of the members (290 of 1484) ran nothing in the window: they are in the set only because the logged run failed at them. 4.8% of the linked candidates are not in-dome neighbours at the job's arrival (the decoder tests entry and sunset by time).
- *The set of jobs.* 57 of 15034 generated requests have no row in the log (`report.json`): 37 were dropped at the access-point step and 20 were still in service when their run ended.

**Reading.** The audit finds no input that should be removed. The associations are neither evidence for nor against that: one of them (size) comes from a rule the decoder does not share, and legitimacy rests on the construction. It does find that every result of this setting is conditional on a candidate set built from the logged run's behaviour in the very window being scheduled, rejections included. A rule cannot read that, so it is not input leakage in the sense of section 12, but it is an outcome of the original run inside the problem instance. Its effect was not measured: it may lower C (a fifth of the offered satellites is missing, and a fifth of the present ones is there for a failure) and it may compress the differences between rules.

**Options for the candidate set (not decided).**

- (a) *Keep it, with the measured caveat.* Current behaviour; results of sections 17 to 21 stay comparable.
- (b) *Per world, from the visibility file*: every satellite in the dome at some sample of the window (opt-in, a new loader option): 14.11 per world against 9.89, that is 4.21 more (632 in all). The battery timeline knows 622 of them and not 10, which no row of the run names; those would need a rule (the run's initial energy is the natural one, an upper value since relays and access points pay for links).
- (c) *Per job, exactly the simulator's offer*: the in-dome neighbours of the access point at the topology update in force at arrival (9.70 per job). It needs the satellites of (b) and replaces the decoder's test of entry and sunset by time with the simulator's test at arrival; a change of the link rule of section 18.

Under (b) or (c) the list of satellites no longer depends on the window's outcome. The instance still takes from the logged run the batteries (from rows of the whole run), the access point and the arrival of each request, and which requests are in the log at all. Both are another problem than the one of sections 17 to 21: results would not be comparable, and the bound, the baselines and the fitness check would have to be recomputed. No literature was searched for either; they follow from the criterion.

**Recommendation of the assistant.** (b) as an opt-in option, then recompute the hand-written rules and the bound before any GP run: it applies the criterion, keeps the link rule the user confirmed, and makes it cheap to measure whether the set matters. Until then, (a) with the caveat stated wherever a number of this setting is quoted.

**Decision (2026-12-11).** The user chose (b) as an opt-in. The default stays "named", so every earlier result is reproducible and unchanged. Label: **novel / heuristic choice** (it follows from the legitimacy criterion transferred from `kaufman2011leakage`; no paper on scheduling was searched for it). The two sets are two problems: results must not be pooled.

**Implementation.** `data_processing/real_units.py`: `load_real_world(..., satellites="named" | "dome")`, `Visibility.in_view`, `BatteryTimeline.largest`; `main.py --dome-satellites` (in `menu.SETTINGS`, recorded in the formula log and read back by `formula_test.py`); `run_ablation.py --dome-satellites` (a results folder holds one set only); `GA_SATELLITES` in `run_experiments.py`. Definition: a world has every satellite that the visibility file flags as in the listening dome at some sample of the world's own simulation run, from the sample in force at the first arrival to the last arrival. The battery is the timeline's value when a row of the run names the satellite (so a satellite drained in an earlier window comes with its drained battery), else the largest battery the log shows for that run. That fall-back is an upper value if every satellite starts a run with the same budget and the log shows an untouched one; the draws the log does not show (access-point link, relayed hop, unlogged batch transfers) are at most 0.23 J each in the generator. The link rate is drawn from a generator seeded with the world's seed and the satellite's name, so that it does not depend on the set. Tests: `tests/test_real_units.py` (classes `DomeSatellites` and `DomeEndToEnd`, tests in `MainEndToEnd` and `GeneratedData`).

**Measurement (2026-12-11; `results_online_inputs_realistic/candidate_set.py`, descriptive, hand-written rules only, no GP run, no test).** 14.11 satellites per world against 9.89; every neighbour the simulator offers is in the set (1.000 against 0.817); all 1484 named satellites keep their battery, sunset and dome entry. Of the 632 added satellites the timeline knows 622; 10 get the largest battery of the run (100000 J). The added satellites are mostly drained (median 323 J against 41491 J). "Control": the named satellites with the link rates of the dome instance.

| Rule | C, named | C, dome | Difference (mean; worlds +/0/-) | Per run | Rates only (control minus named) | Added satellites only (dome minus control; worlds +/0/-) | Accepted jobs sent to a satellite the window does not name |
|---|---|---|---|---|---|---|---|
| First feasible satellite | 0.8704 | 0.8730 | +0.0026; 25/120/5 | +0.0014 to +0.0038 | -0.0002 | +0.0028; 23/126/1 | 3.3% |
| Earliest start | 0.8704 | 0.8731 | +0.0026; 23/122/5 | +0.0007 to +0.0039 | -0.0002 | +0.0028; 21/128/1 | 3.3% |
| Least-loaded satellite | 0.8672 | 0.8709 | +0.0037; 29/113/8 | +0.0010 to +0.0067 | -0.0002 | +0.0039; 28/119/3 | 4.7% |
| Most energy left | 0.8809 | 0.8832 | +0.0024; 17/128/5 | +0.0000 to +0.0038 | -0.0003 | +0.0027; 17/133/0 | 0.4% |
| Fastest link | 0.8605 | 0.8636 | +0.0030; 38/89/23 | +0.0009 to +0.0060 | -0.0002 | +0.0032; 25/124/1 | 2.7% |

| Rule | C, dome | check: added satellites emptied | all added satellites full (100 kJ) | only those below 5 kJ refilled |
|---|---|---|---|---|
| First feasible satellite | 0.8730 | 0.8701 | 0.9355 | 0.9355 |
| Earliest start | 0.8731 | 0.8702 | 0.9359 | 0.9359 |
| Least-loaded satellite | 0.8709 | 0.8670 | 0.9361 | 0.9361 |
| Most energy left | 0.8832 | 0.8806 | 0.9424 | 0.9424 |
| Fastest link | 0.8636 | 0.8604 | 0.9290 | 0.9290 |

| Upper bounds on C (means over worlds) | named | dome |
|---|---|---|
| a job is feasible alone on some satellite | 0.9319 | 0.9363 |
| pooled batteries | 0.9295 | 0.9353 |
| battery bound (section 21) | 0.9145 | 0.9162 |
| "most energy left" | 0.8809 | 0.8832 |
| gap of the rule to the battery bound | 0.0337 | 0.0330 |
| worlds in which the rule is less than one job below the bound | 111 of 150 | 109 of 150 |

Same order of the rules on both sets (best minus worst 0.0203 and 0.0197); median difference per world 0 for every rule. Of the 632 added satellites 440 hold less than 5 kJ as logged, 192 hold 5 kJ or more, 78 more than 50 kJ. Emptying the added satellites is a check (a satellite with 0 J runs nothing): C equals the control's in all 150 worlds. With all of them full, C rises by 0.059 to 0.065 and the order of the rules changes (best minus worst 0.0134); refilling only the 440 below 5 kJ gives the same figures to four decimals. Per world, C is lower on "dome" in 5, 5, 8, 5 and 23 of 150 worlds (against the control: 1, 1, 3, 0, 1).

**Reading of the measurement.** On this data the larger set raises the mean C of the hand-written rules by 0.0024 to 0.0037 (per run 0.0000 to 0.0067, never negative); the redrawn link rates account for -0.0002 to -0.0003 and the added satellites for +0.0027 to +0.0039. That is small next to the room under the bound (0.033) and as large as the differences between methods read in section 19 (0.8793 against 0.8809; 0.8794 against 0.8754), so a comparison made on the named set cannot be assumed to hold on the dome set. The added satellites change so little because the logged run drained most of them (440 of 632) earlier in the run: if those alone were full, C would be 0.06 higher and the rules would be reordered. The logged run's selection is carried by the batteries, which "dome" keeps (a battery before the window is a legitimate state). Nothing is shown for evolved rules: no GP run exists on the dome set.

**Review.** An independent review of the first version of the audit found that it explained the associations by causes "that also act in the decoder" without measuring; `leak_audit_causes.py` was written in answer and the text above replaces it. It also found an error about `Job.energy` (no part of it is an outcome) and a consistency check that could not fail (removed). A second review, of the dome option, found that the first version of the loader read the visibility samples of the previous simulation run at a run boundary (the last sample of a run and the first of the next have the same trace time): four worlds held 14 to 20 satellites of another run with full batteries. `Visibility` and `Geometry` now read one run at a time; C moved in the fifth decimal, the counts changed (10 fall-back batteries, not 74) and so did the audit's figures for what the simulator offers (9.70 per job and 81.7%, not 9.77 and 81.2%; all numbers above are the corrected ones). It also asked for the control and the counterfactual above, and found tests that could not fail; they were replaced.

**The paper's second condition (read 2026-12-11 after a reviewer's question).** Read for this: Sections 3.3 "Leakage in Training Examples" and 3.4 "Discussion" of `kaufman2011leakage`, KDD version, in a public course copy; the prose only (the symbols of the equations were lost in the text extraction, so conditions (2) and (9) are known here from the surrounding sentences, not from the formulas). What it says: besides the condition on features, the training examples (their targets and feature vectors) must be legitimate for every evaluation target; the authors suggest thinking of the training information as constant features built into the model. With independent examples this reduces to the condition on features; it does not when the samples of the target are dependent, as in their KDD-Cup 2007 example. Section 3.4 adds that illegitimate knowledge can also enter through design decisions (choice of features, of the algorithm, of meta-parameters), known as data snooping. How it bears on this work, all of it my reading and not the paper's: (i) the worlds of one simulation run are dependent (the batteries carry over), which is the situation of Section 3.3 and is what the split by folds over runs answers (section 16); the battery timeline and ρ are computed from all worlds, test worlds included, which the audit above already lists; (ii) the "named" candidate set is neither a feature of the rule nor a training example: it is part of the instance on which a rule is evaluated, built from the logged outcome of the window, and the logged outcome is not the quantity scored here (the success rate is the decoder's own). Neither condition of the paper covers it literally. Calling it a legitimacy problem, and "dome" a remedy, is this work's own extension of the principle; (iii) Section 3.4 applies to the design of this setting, which was made while looking at all 150 worlds (already under "Not covered": a confirmation needs fresh worlds).

**Third review (2026-12-11).** A review of the corrections confirmed every number above against regenerated outputs and an independent recomputation from the CSV files, and that "named" instances are unchanged by the run-aware readers. It found: a sentence in the thesis and the guide that equated the emptied arm with the named set instead of the control (corrected); stored outputs that did not say which satellite set they were computed on (each now begins with command, commit, data fingerprint and set; the scripts about the default set pin it); a reader that took the sample in force at the first arrival as a multiple of 2 s where the geometry reads it from the file (now read from the file; no effect on this data, whose runs start on even seconds); 20 requests in service at the end of a run that the texts did not count; that the emptied arm cannot fail (now called a check; an arm that refills only the drained satellites was added); and that the paper has a second condition (paragraph above). A world whose window crosses the start of a run, and files in which two runs start at the same time, are now refused.

**Status.** Audit done: inputs kept; satellite set "dome" available as an opt-in (heuristic choice), default unchanged. **Not covered:** the original log (`data/worlds` is absent); a GP run on the dome set; option (c); the cause of the elevation association; intervals for the AUCs; the access-point choice, taken as given; decoder figures for rules other than "most energy left"; a search for a rule that exploits a leak.

## 23. Which fitness for the default decoder: population-relative or fixed-bound (2026-12-11)

**Question.** With the default inputs (`noprofile`) and the batch decoder, should the GP be trained with the population-relative fitness (the default) or with the fixed-bound fitness (`--fixed-bounds`, opt-in since 2026-11-14)? If fixed-bound, with or without the energy term?

**Options considered.**
- (a) **Keep the population-relative fitness**: 0.60 C − 0.25 R̂ − 0.15 Ê, with min–max over the population (`method.tex`). It is a weighted sum. That a weighted sum reaches only the convex part of a Pareto front is cited to `das1997weighted` (section 7: metadata checked, **not re-read**, cited only for that standard result). Its two weaknesses (R over scheduled tasks only; min–max stretching) are this work's own observation (`method.tex`, Section "Fixed-bound fitness"), not from a paper.
- (b) **Fixed-bound fitness, same weights** (0.60, 0.25, 0.15). Sources:
  - dividing each objective by fixed bounds of its range: `marler2004survey`, **metadata only** (section 8). That this is "the standard transformation" is this work's statement, recalled and not read, so the paper is cited only for its subject until the passage is checked;
  - fixed bounds for time and energy in this setting: `icdcs_sc`, read through `magliarisi2026thesis` ch. 6;
  - the charge on unscheduled tasks: the problem class of scheduling with rejection, `shabtay2013rejection`, **metadata only**;
  - the bounds themselves: derived here (`method.tex`, Proposition 1).

  **Property, corrected 2026-12-12 after the second plan review:** f_fix is not monotone in C (`method.tex` eq:ffix-c: the coefficient of C lies in [w_C, w_C + w_R], and the energy term subtracts). A first version of this note said that the energy term "rewards leaving long tasks unscheduled", from the change in f_fix when one task is added as the last task of a satellite. That comparison never occurs: the batch decoder commits while any feasible pair is left, so its schedules are maximal and differ in which tasks they hold, not by one task. Measured instead on decoder schedules of random initial populations on `data/realistic` (`results_fixed_confirm/energy_term.py`, 5 seeds, 15 worlds, exploratory): with the default weights f_fix orders a median 2.6% of the pairs of rules with different C against C (max 18%); without the energy term 0.3% (max 12%). On those random initial populations the two rank rules almost alike (Spearman median 0.97, min 0.70; top-20 overlap median 19, min 12 of 20). This says nothing about evolved populations: arms that share an initial population diverge as soon as their fitnesses rank one generation differently (plan, "Pairing").
- (c) **Fixed-bound without the energy term** (0.60, 0.25, 0), as chosen for the online decoder (section 19). It orders fewer pairs of rules against C than (b) (above), but it is not monotone in C either. The cost: energy is no longer an objective, only a constraint and a reported quantity. That is a modelling change.
- (d) **Keep (a) for evolution, change only the final selection**: drop the top-20 filter, or filter by f_fix. This is suggested by the probe of section 20, which located the loss of SEF in that filter (post hoc, SEF inserted). It is the cheapest change. The plan measures it descriptively, from the same runs.
- (e) **C alone.** Under the online decoder most rules tie on it within a world (section 19). Not tested here.

**What supports the choice.** The literature is silent on this exact choice, and the evidence is this work's own:
- None of the GP hyper-heuristic papers read optimises a weighted sum of C, response time and energy.
- `magliarisi2026thesis` §6.3.2 warns against weighting non-homogeneous metrics (section 19).
- The one earlier training run with (b): `results_ablation_realistic`, 2026-11-20, section 11. It used the full (leaking) terminal set, the `first20` split and 10 seeds. Test C was higher than (a) in 10 of 10 seeds, by a mean of +0.0154 (sd 0.0058).
- The exploratory probes of section 20.
- The maths above.

**Scope of the criterion.** The criterion is "does the fitness reward a schedule for leaving a task out?". It was applied to every term of every option:
- the time term of (b) and (c): no reward for an unscheduled task (Property 2 of `method.tex`), but a schedule with more tasks and a much larger mean response can still score lower (eq:ffix-c);
- the energy term of (b): it can rank a maximal schedule with fewer tasks above one with more, if the latter spends more energy (eq:ffix-c; measured above);
- the cost terms of (a): R̂ is a mean over scheduled tasks (weakness (i)) and Ê is a sum over them, so both can reward it;
- C: never rewards it.

**Experiment.** Plan with its code, not run: `thesis/experiments/results_fixed_confirm/README.md`. Arm P is (a); the fixed-bound arms are (b) and (c) (the user's choice, below). It uses the 20 confirmatory datasets, folds over runs and 5 seeds per dataset. The primary analysis is the exact signed-rank test on test C over 20 dataset blocks, with the decision table fixed in the plan. (d) is measured descriptively from the same runs.

**Reading.** None yet.

**Decision.** Arms (2026-12-11, the user's): train (a), (b) and (c), 5 seeds per dataset. Revised 2026-12-12 by the user after the energy argument was withdrawn, to keep a single test with its full power (the initial-population similarity of (b) and (c) is not evidence that the trained arms are equivalent): one primary test, (b) against (a); (c) against (a) and (b) against (c) descriptive; the test is on C only and cannot by itself justify a new default (R on common tasks and E are reported for that decision). The default fitness is unchanged.

**Status.** Either way, a heuristic choice: there is no direct support in the GP scheduling literature read.

**Validity caveat (2026-12-12, review of draft 4).** `job.executionTime` and `sat.remainingEnergy` stay readable and still carry the original run's outcome (section 20). The rule the plan expects a C-heavier fitness to let through, shortest execution first, reads `job.executionTime`. A C win of (b) therefore cannot separate the fitness from a better use of that leak; the plan reports the winners' C split by whether they read it, descriptively.

**Not covered.**
- The weights themselves.
- A lexicographic fitness (`magliarisi2026thesis` §6.3.2, mentioned in `fitness_evaluator.h`).
- (e).
- Checking the `marler2004survey` passage.
- Any of this on `data/worlds`, under the online decoder, or with real units.

## 24. Testing formulas on another data source (2026-12-12)

**Question.** How should a rule evolved on one data source (the original log `data/worlds`, the generated data `data/realistic`, the simulator runs `data/simulated`) be scored on another, and what may such a score be used for?

**Options considered.**

| Option | How it works | Status |
|---|---|---|
| A. No cross-source test (the previous behaviour) | `formula_test.py` scores only on the run's own data source | |
| B. Cross-source scoring, baselines as the reference (chosen) | the run's settings are kept, the worlds come from the other source (evenly spaced over all its files, seed 1000 + index); the hand-written rules are always scored on the same worlds and each formula is compared with each of them world by world | built |
| C. B plus an in-domain reference | also the last formula of a run trained on the target source, scored on the same worlds: the only way to tell how much a transferred rule loses (see "What the difference removes" below) | not built; listed for later |
| D. Train on a mix of sources | what `branke2016automated` (III-E) suggests for rules meant to cope with many scenarios; changes training, not testing | out of scope |

**Sources, and how much was read.** A research subagent searched and checked the metadata of every candidate on Crossref (or the publisher); the passages below about `branke2016automated` and `nguyen2017gpsurvey` were then re-read by me in the extracted text of the repository copies, and the referee re-checked them (2026-12-12).

| Source | Read | Used for |
|---|---|---|
| `branke2016automated` (already in the bib) | **Sections III-B (the paragraph on normalised attributes), III-E (training instances), IV-B (training and test instances) and IV-F (overfitting and robustness)** of the "IEEE Proof" copy in the Wellington repository (doi 10.26686/wgtn.13151315; section numbers as in that copy) | IV-B: training and test instances must be kept apart, rules tested on previously unseen instances. IV-F: only a few studies have examined robustness, and they found evolved rules reasonably robust to changes in machines, processing times, arrival pattern, utilisation and due dates; the authors suggest finding the limits, i.e. when evolved rules become worse than benchmark rules, and note that with larger changes one can rerun the hyper-heuristic. III-E: other studies report relative performance deteriorating as test instances deviate from training ones, so the training set should reflect the problems the rule will meet. III-B: normalising attributes improved two hyper-heuristics when attributes differ in scale (cited in `method.tex`, "Inputs on another source") |
| `nguyen2017gpsurvey` (already in the bib) | **Sections 3.8, 4.1 and 5.3** of the accepted manuscript in the Wellington repository (doi 10.26686/wgtn.13152413), in addition to the sections listed in section 1 | 3.8: robustness, test performance in unseen scenarios, is one of three evaluation criteria. 5.3: how to measure it on different or unseen scenarios is an open question. 4.1: transfer and multitask learning as alternatives |
| `mei2016reusability` (added) | **Abstract** (through OpenAlex); metadata checked on Crossref | The abstract says earlier studies looked only at training instances and calls this the first systematic study of reusability on unseen instances; for makespan in the job shop, reusability depends strongly on how the numbers of jobs and machines differ from training, and training instances whose ratio of jobs to machines is closer to the test ones do better. Job shop with makespan only: applying it to satellites is our analogy (below) |
| Hildebrandt, Heger & Scholz-Reiter 2010, GECCO, doi:10.1145/1830483.1830530 | **Abstract only** (section 16 recorded it as not read) | Not added. What it tested is known only through `branke2016automated` III-E (rules trained on static instances did poorly in a dynamic simulation) |
| Ardeh, Mei & Zhang: CEC 2019 doi:10.1109/CEC.2019.8789920; IEEE TEVC 26(4) 2022 doi:10.1109/TEVC.2021.3129278; Ardeh, Mei, Zhang & Yao, IEEE TEVC 27(2) doi:10.1109/TEVC.2022.3169289 | **Abstracts** (subagent); metadata on Crossref | Not added. Transfer learning for GP hyper-heuristics in uncertain arc routing: a different protocol (reuse knowledge when the scenario changes), relevant to option D and the "Not covered" list |
| Moreno-Torres et al. 2012 (Pattern Recognition), Shimodaira 2000 (JSPI), Quiñonero-Candela et al. (MIT Press), on dataset shift | **Metadata only** | Not added and not cited: the thesis describes the change of worlds in its own words instead of borrowing the term "covariate shift" without having read a source |
| Demšar 2006 (JMLR 7:1–30) | **Abstract** (subagent) | Not added: no test across data sets is made (three sources would give n = 3) |

**What supports the choice.** Robustness, the test performance of a rule in unseen scenarios, is a recognised evaluation criterion of GP hyper-heuristics for scheduling (`nguyen2017gpsurvey` 3.8), but it is **not** established practice: only a few studies have examined it (`branke2016automated` IV-F), `mei2016reusability` call theirs the first systematic one, and there is no standard measure (`nguyen2017gpsurvey` 5.3). The evidence on what to expect is mixed: the studies Branke et al. review found evolved rules reasonably robust (IV-F), while others report relative performance falling as test instances deviate from training ones (III-E, `mei2016reusability`). Measuring a rule against benchmark rules on the same worlds follows the suggestion of `branke2016automated` IV-F to find where evolved rules become worse than benchmark rules. The form, the world-by-world difference Γ^C(w) = C(φ, w) − C(φ̄, w) with its mean, median and better/worse/tied counts, is ours, and so is the refusal rule.

**What the difference removes** (our derivation; `method.tex`, "What the difference removes, and what it does not"). The sources differ in load (`thesis/experiments/cross_source/source_profile_output.txt`: median 99 tasks per world on `data/realistic` against 19 on `data/simulated`, range 75–126 and 7–29; a median of 10 and 9 satellites named per world; 4212/14977 = 28% and 197/2813 = 7% of logged tasks rejected by each simulator's own policy). With μ^D'_φ = E_{w∼D'}[C(φ, w)], the mean of Γ over the scored worlds is exactly the difference of the two rules' mean C there and estimates μ^D'_φ − μ^D'_φ̄. Pairing on the same worlds changes no expectation; it only removes the world-to-world variation the two rules share, which sharpens the counts and the spread. It does **not** remove the source, because the reference rule shifts too. It does, relative to the others: on 20 evenly spaced worlds per source, FCFS minus shortest execution first is −0.066 on `data/realistic` and +0.006 on `data/simulated`, where the five rules lie within 0.023 (same file; one draw of worlds, no test). So Γ describes a rule against the hand-written rules on D'; how much a transferred rule loses needs option C. An earlier version of this note and of `method.tex` said the difference removed the source "to first order" under an additive model with one μ per rule; the referee review of 2026-12-12 showed that model assumes perfect transfer, the hypothesis under test, and it was withdrawn.

**The jobs-to-machines analogy.** `mei2016reusability` (abstract only) name the ratio of jobs to machines as the factor that matters for makespan in the job shop. Tasks per satellite named in a world's rows is about 10 on `data/realistic` and 2 on `data/simulated`; reading that as the same ratio is our analogy, not a result: single-stage assignment on satellites is another problem, and the count of satellites named in the rows itself depends on the logged outcome. No prediction is drawn from it.

**Scope of the criterion.** The criterion is "only the distribution of the worlds may change". Applied to every field of the formula log header (`main.py`, the `run` line):
- decoder options (`online_decoder`, `track_busy_until`, `earliest_free_tie_break`, `estimated_transfer`): carried over; they read only columns every source has. Under the online decoder the reference rules are its own five (`run_experiments.ONLINE_BASELINES`).
- `fixed_bounds`, `fitness_weights`: do not apply; the test reports the raw C, R, E, not the fitness.
- `seed`: does not apply (no evolution); the run's seed is reported.
- `terminals`, `excluded_terminals`: carried over; a formula or baseline using an excluded input is flagged as before.
- `world_files`, `worlds_dir`: describe the run's own data; used only for the self-check (which aborts, as without a target, if the own worlds are present but are not the run's).
- `csv_row_limit`: carried over. At the default 100 it cuts 67 of the 150 realistic worlds and none of the simulated ones (same file).
- `real_units`: carried over only if the target has `visibility.csv`, because the loader otherwise runs without the satellites' sunset, which would be another problem; refused if the run's own worlds had none but the target has one; refused when the run's own worlds are not on the machine (then nothing says whether they had one); refused for a run on demo data. CPU power and batteries are taken from the target's files (they describe its system), as for any test world.
- `pair_delay`: refused unless the target has `positions.csv` and `entry_points.csv` (`data/simulated` has neither).
- `dome_satellites`: refused without `visibility.csv`.
- `worlds_per_eval`, `demo`: do not apply to scoring, apart from where the run's own worlds are.
- Identity of the data: a target holding a world file whose content equals one of the run's own, byte for byte, is refused; a near-copy is not detected (the test fixture, the demo worlds with their last row dropped, passes as another source: it checks the mechanics only), and nothing is checked when the run's own worlds are absent (the reason printed says so). A target whose `report.json` names the same generator as the run's data (e.g. `data/realistic_confirm/bNN` against `data/realistic`) gets a warning, "another data set of the same source", but keeps the relation `other_source` and the app's label "another data source".
- The seed rule of unseen worlds (1000 + index) is that of every other test world.
- **Leakage on `data/simulated`: audited in section 25** (2026-12-12; this bullet first said "not settled"). Both generators write a rejected row's "Execution time" as the raw CPU demand and its "Remaining_energy [J]" as the server's battery at the end of the run (`SIMULATOR/main.py`; `data_processing/realistic_trace/simulator.py`, the rejected rows of its log writer): the construction is the same, and an earlier draft of this change, which said the simulators write them differently, was wrong (second referee review, 2026-12-12). The higher per-world AUC of the logged execution time on `data/simulated` (0.785, against 0.660 on `data/realistic`, `source_profile_output.txt`) is mostly the CPU demand's own association (0.776), from the simulator's rejection rule; the outcome mark changes 171 of 2813 loaded values. The battery is a marker on both sources (per-world AUC 1.000; no association once rebuilt from the past). Both inputs are not legitimate by construction on either source, and the battery is also the decoder's energy budget, so comparisons with rules that read them (shortest execution first, most energy left), and every comparison through the budget and the logged transfer time, are conditional on these marks. `formula_test.py` states this on every cross-source test.

**Experiment.** Not run. The tool is descriptive. It was exercised on 2026-12-12 on two logs already in `metrics/`, one unseeded training run per direction: `run_20261211_164421` (trained on `data/realistic`) scored on 20 worlds of `data/simulated`, self-check 1012/1012, and `run_20261212_172028` (trained on `data/simulated`) on 20 worlds of `data/realistic`, self-check 911/911; a real-units run with the per-pair delay (`realistic_online`) was refused on `data/simulated`. These are smoke checks, not results, and are not quoted in the thesis. A claim that rules carry over would need a plan written before any run (`experiment-protocol` skill), at least: rules trained on D (independent GP seeds, `runfolds`) and on D' scored on the **same** held-out worlds of D' (for D', its fold's held-out run, and the D-trained rules on that same run); either disjoint seed lists (independent samples, Mann–Whitney U, `mann1947test`, with A12, `vargha2000a12`) or a design in which the pairing is real (then the signed-rank test); a smallest effect of interest and its power by simulation; a correction for the several ordered pairs of sources (Holm's procedure, `holm1979simple`); and, for a claim that involves energy or "most energy left" on `data/simulated`, the battery mark of section 25 removed first (its option (c)). The runfolds experiment of section 16 ran 60 GP runs in 844 s with 15 worker processes (its README), about 3.5 CPU-minutes per run.

**Reading.** Nothing measured beyond the source profile above.

**Referee reviews (2026-12-12).** The first review raised 17 points (among them: "established practice" overstated; the difference said to remove the source; the jobs-to-machines analogy presented as a result; untraced numbers; real units with absent own worlds; near-copies); the text, the tool and this note were revised. The second review found 11 fixed and 6 partly fixed, and 5 new problems, addressed in this version (not re-reviewed since): the false claim that the generators write logged outcomes differently (now measured, above); a clash of κ with the CPU demand of section `sec:real-units` (the decomposition was dropped for a definition of μ); FCFS called "the best" on `data/simulated` within noise (now its shift relative to shortest execution first); the decomposition said to single out a world effect (pairing now said to reduce variance only); and the fixture's near-copies (recorded above).

**Decision (2026-12-12).** The user chose option B, refusal when a setting cannot be rebuilt on the target, and, when the run's own worlds are not on the machine, scoring all the same with the self-check marked "not run" (except in real units, refused as above after the referee review). The default of `formula_test.py` is unchanged (no `--target-worlds-dir`: the run's own data), and every earlier result file still opens in the app (output version 3 adds `cross_source`, `same_generator`, `comparisons`, `check.ran`, `settings.target_worlds_dir`, `provenance.training_data_sha256`, the last null unless the run's own worlds were checked).

**Status.** Robustness to unseen scenarios is a recognised but little-studied criterion with no standard measure; the measure used here (difference to baselines on the same worlds) and the refusal rules are a **heuristic choice** of this work.

**Not covered.** Option C (an in-domain reference) and option D (training on several sources); the experiment above; the leakage audit of `data/simulated` (done later the same day: section 25); the original log as a target or source on this machine (`data/worlds` is absent here); the interactive `menu.py` (it builds the command but offers no target); transfer learning (the Ardeh papers, not read beyond abstracts).

## 25. Leakage audit of the default loader on `data/simulated` (2026-12-12)

**Question.** Section 24 left open whether the inputs of the default loader leak the logged outcome on the third data source, `data/simulated/worlds` (`SIMULATOR/main.py`, run by `data_processing/simulator_runs`), as sections 12, 14 and 20 found on `data/realistic`. Until this was settled, comparisons there with rules that read logged outcomes (shortest execution first, most energy left) were "not known to be fair". Which inputs leak there, why, and does it matter for those comparisons?

**Criterion and source.** As in sections 12, 14, 20 and 22: an input is legitimate if its value is available when the decision is taken (`method.tex`, `sec:legitimate-inputs`), transferred from `kaufman2011leakage` (sections read as recorded in sections 12 and 22; a paper on supervised learning, so this is a transfer). Its remedy, as recorded in section 12, is to build the examples so that only legitimate inputs are included (its Section 4.1, of which only the start was read). No new reference. Construction decides, not an AUC (section 20); no threshold on the AUCs, and no size of effect that would count as "small", was fixed before looking.

**Scope.** All 19 inputs of the registry (`registry.h`), as `main.load_world` builds them without real units (`--real-units` does not apply to this source: it has no visibility file), on the first 100 rows of each of the 150 worlds (every world has fewer: 7 to 29 rows), with the default decoder options of `main.default_config()`. `data/simulated` as generated on 2026-12-12 (fingerprint in the output): one data seed (2026–2030 for the five runs), one replayed topology (section 24, `simulated-data.html`); another generation of this folder is not covered. Exploratory: no GP run, no test, no interval.

**Where the numbers come from.** `thesis/experiments/leak_audit_simulated/` (`leak_audit.py`, `leak_audit_output.txt`, README). Measure: AUC = P(value of a completed task, or of a satellite with a completed row, is larger) + ½ P(equal), pooled over worlds (as section 20) and per world (a rule ranks within one world): median [Q1, Q3] over the worlds that have both kinds of item (106 of 150 for tasks, 96 for satellites; in 94 of those 96 exactly one satellite has no completed row, so a per-world satellite AUC is the percentile of that one satellite). Data: 2813 tasks (2616 completed, 197 rejected; no "In Queue" row), 1379 satellites (1281 with a completed row, 98 without). The same script on `data/realistic` reproduces section 20's pooled AUCs to three decimals and adds the per-world AUCs section 20 had not computed (printed apart; never pooled).

**How the simulator writes a row** (read from the code). A completed row (`SIMULATOR/main.py`, line 401) takes its values from `EdgeServer.task_completed`, whose last field is the server's battery right after that task; a rejected row (lines 418–446) writes the CPU demand as "Execution time" (line 428), 0 as `transfer_time` (436), "N/A" as "Queue length" and "Num Hops Routing" (434–435), and `srv.energy`, the server's battery when the log is written at the end of the run, as "Remaining_energy [J]" (442). On a completed row, "Execution time" is `end_time − start_time` (`simulation.py`, line 276), from the task's arrival at the chosen server: the wait for the CPU, the demand, and either the downlink to the ground (image size over `Bandwidth_to_GU_Bps`, line 152) or the wait and time on the NET queue for CPU-and-data tasks. The simulator never recharges a battery (the only assignment to `.energy` is `EdgeServer.py` line 51). 195 of the 197 rejections have the reason "No suitable server found after deadline/sunset filters" (`report.json`, `trace.csv`), recorded on the access point the task arrived at (`server_selected`, `simulation.py` line 405), not on a server that tried it; the other 2 ("Deadline Exceeded", CPU-and-data tasks) on the server chosen for the task. The access point cannot take the task itself: the topology fills each server's latency and bandwidth maps with its neighbours only (`topology.py`, lines 452–463), so for itself `d_net_on_link` is infinite (`simulation.py`, lines 336–338).

**The simulator's rejection rule** (`simulation.py`, lines 330–362 and 574–593). The deadline is $D_r = 1.1\,(\kappa + s/b^{\mathrm{nom}})$, with $\kappa$ the CPU demand, $s$ the payload and $b^{\mathrm{nom}}$ = 2150 MB/s (the margin 0.1 is `deadline: 10` of `config.json5`, divided by 100 at line 582). A neighbour with link rate $b$ and latency $\ell$ passes if its waits $W$ plus $\kappa + s/b + (s/b + \ell)$ (the payload's link time counted twice: once on its own, once inside the transfer time) are below $D_r$ and below its sunset. The margin is $0.1\,\kappa + 1.1\,s/b^{\mathrm{nom}} - 2s/b - \ell - W$. At its best for the task ($b$ = 3125 MB/s, the fastest drawn, no wait, no latency) it is negative for 88 of the 103 rejected CPU-and-data tasks and for none of the 612 completed ones: those are rejected for their payload, whatever their demand. For Generic tasks the best-case margin is a median 0.225 ms when rejected against 3.57 ms when completed (1 of 89 rejected negative), and for the 5 rejected CPU-intensive tasks 0.070 ms against 33.7 ms: there the slack, a tenth of the task's own length, is too short for the latency to a neighbour, so the shortest tasks find no server. The default decoder has no deadline and no such rule.

**Findings, every input.**

| Input | Pooled AUC | Per world, median [Q1, Q3] | In the default set? | Verdict |
|---|---|---|---|---|
| `job.arrivalTime` | 0.507 | 0.500 [0.330, 0.702] | yes | legitimate |
| `job.imageSize` | 0.308 | 0.197 [0.025, 0.465] | yes | legitimate (association from the simulator's rule, below) |
| `job.disk` | 0.394 | 0.330 [0.033, 0.674] | yes | legitimate (image size × a type constant) |
| `job.executionTime` | 0.701 | 0.768 [0.576, 0.906] | yes | not legitimate by construction (a small mark); most of the association is the demand's (below) |
| `job.ram` | 0.396 | 0.362 [0.236, 0.537] | no | leaks: at its type's midpoint for 197/197 rejected tasks (161/2616 completed) |
| `job.transferTime` | 0.817 | 0.944 [0.594, 1.000] | no | leaks: at the bottom of its range for 197/197 rejected (959/2616 completed) |
| `job.numberOfHops` | 0.952 | 0.970 [0.932, 1.000] | no | leaks: 1 for 197/197 rejected (252/2616 completed) |
| `pair.transferEstimate` | 0.290 | 0.197 [0.025, 0.465] | no (on only with `--estimated-transfer`) | as image size within a world; its time factor $k_w$ comes from the world's logged execution times (section 15) |
| `sat.elevationAngle` | 0.000 | 0.000 [0.000, 0.000] | no | leaks: 45.0 for 98/98 satellites without a completed row, 0/1281 with one |
| `sat.latency` | 0.978 | 1.000 [1.000, 1.000] | no | leaks (mean logged transfer, 0 on rejected rows) |
| `sat.bandwidth` | 0.081 | 0.000 [0.000, 0.000] | no | leaks (same) |
| `sat.networkCapacity` | 0.079 | 0.000 [0.000, 0.000] | no | leaks (same) |
| `sat.cpuCapacity` | 0.238 | 0.155 [0.000, 0.375] | no | leaks (mean logged execution time, the demand alone on rejected rows) |
| `sat.remainingEnergy` | 0.876 | 1.000 [0.825, 1.000] | yes | leaks (below) |
| `sat.loadRatio`, `sat.completedTasks`, `sat.cpuBusyUntil`, `sat.networkBusyUntil`, `sat.energyReserved` | 0.500 | 0.500 | yes, except `loadRatio` | 0 for every satellite at the start of a snapshot (but see "Not covered" for their values during decoding) |

The seven inputs of section 20's option (b), and the hop count and transfer time, leak here as they do on `data/realistic`, by the same construction (section 20, "The cause of each leak"), and the default set leaves them out. What needed checking were the two outcome-built inputs the default set keeps, and the size inputs, whose association is the strongest left in it.

- *`job.executionTime`: a small mark; most of the association is the CPU demand's.* The demand of every row can be rebuilt: on a rejected row it is the logged value; on a completed one it is the logged value minus the time in queue and minus the downlink (or NET) time. The rebuild is exact: `Energy_CPU` divided by it is one constant per run (ρ, from the run's single draw of `C_sen`, `simulation.py` line 15), with a relative spread below 2·10⁻¹¹ in all five runs. On completed rows the outcome part (waits plus downlink) is a median 0.0016 s, 1.3% of the logged value [0.3%, 4.2%]. Writing the demand in place of the logged value changes the loaded integer (5–30) of 171 of 2813 tasks (6.1%), and the per-world AUC goes from 0.768 to 0.755 (pooled 0.701 to 0.696). On `data/realistic` a rewrite to the demand changed 473 of 14 359 tasks (3.3%; section 20, where the demand was rebuilt as `Energy_CPU`/ρ, not by subtracting waits): the mark is small on both sources, nearly twice as frequent here. The demand itself, known on arrival, has a per-world AUC of 0.776 (pooled 0.752): rejected tasks are much shorter (median 0.0086 s against 0.141 s). That is partly the simulator's rule above (within type: Generic 0.996, CPU-intensive 0.999 with 5 rejected) and partly the mix of types (CPU-and-data tasks are rejected for their payload, AUC of the demand 0.748 within the type; their rejected median, 0.159 s, is above the completed Generic median, 0.036 s). So the higher figure that section 24 quoted for this source (per-world median 0.785 for the raw logged value, against 0.660 on `data/realistic`) is mostly not leakage: it is the demand's own association with a rule of the logged simulator that the default decoder does not share.
- *`job.imageSize` and `job.disk`: legitimate.* Both kinds of row write the task's own size (`img_size` on a rejected row, `image_size` on a completed one). Rejected tasks are larger (per-world median AUC 0.197). Within type, the association is that of CPU-and-data tasks (AUC 0.066; Generic 0.510, CPU-intensive 0.375 with 5 rejected): the payload term of the margin above.
- *`sat.remainingEnergy`: leaks, as on `data/realistic`.* The loader averages a satellite's logged batteries over its rows in the window. Both kinds of row log a battery after the decision being scheduled: a completed row the battery after its own task, a rejected row the end-of-run battery, which is at or below every battery the same server logs on its completed rows of the run (197 of 197 rejected rows; every one of their servers also completed tasks elsewhere in the run). The 98 satellites without a completed row in their window are named only by rejected rows: access points at which the logged run found no server (all but at most 2 of them, the servers of the two "Deadline Exceeded" rows). Their mean logged battery is lower (median 90.6 kJ against 96.2 kJ), and the per-world rescaling to [14, 26] stretches a difference of about 6% over the whole range: satellites without a completed row rank below most of their world's other satellites in 89 of 96 worlds (per-world AUC 1.000 [0.825, 1.000]). Rebuilt from the past only (the satellite's lowest battery on completed rows of the same run that ended before the window's first arrival, or the run's initial 100 kJ when there is none: 45 of the 98 and 447 of the 1281), the per-world AUC is 0.333 [0.167, 0.750] (pooled 0.466); that reversal comes from the fall-backs, all tied at the top of their world. Among satellites with an earlier completion only, it is 0.500 [0.000, 0.908] over 51 worlds (pooled 0.560, 53 negatives): no association. So the marker is the logging construction, not the satellites' state. On `data/realistic` the same input has a per-world AUC of 1.000 [0.733, 1.000] (this output) and section 20's rebuild took it to 0.571: the same marker, by the same construction.
- *The satellite set* (as section 22 found for the real-units loader): the 98 access points are in the default loader's satellite list only because the logged run failed at them in that window: 7% of the satellites, against 290 of 1484 (20%) on `data/realistic`. A rule cannot read this, but it is part of the instance.

**Experiment** (descriptive, not planned in advance; not an experiment in the sense of the `experiment-protocol` skill). The hand-written rules (`run_experiments.BASELINES` and shortest execution first) were scored on all 150 worlds as logged (O) and with each mark removed, the world seed fixed (1000 + index) so that only the rewritten column differs. E: execution time := demand. B: every row of a satellite logs its rebuilt battery at the window's start. T: every transfer time := 0, the rejected-row value, so every task loads the same transfer time. EBT: all three. Each rewrite also changes the decoder's instance for every rule (E the durations of 171 tasks, B the energy budgets, T every duration). Mean C:

| Rule | O | E | B | T | EBT | B − O (worlds +/0/−) |
|---|---|---|---|---|---|---|
| FCFS (first-fit) | 0.7439 | 0.7406 | 0.7188 | 0.6407 | 0.6058 | −0.0251 (30/58/62) |
| Shortest job first | 0.7338 | 0.7338 | 0.7045 | 0.6486 | 0.6086 | −0.0293 (32/51/67) |
| Least-loaded satellite | 0.7365 | 0.7349 | 0.7098 | 0.6410 | 0.6053 | −0.0268 (32/50/68) |
| Most energy left | 0.7148 | 0.7124 | 0.6935 | 0.6337 | 0.6056 | −0.0214 (29/58/63) |
| Shortest execution first | 0.7405 | 0.7402 | 0.7079 | 0.6486 | 0.6086 | −0.0327 (28/51/71) |

- E moves the mean C of the five rules by −0.0033 (FCFS, which does not read the input, through the durations) to 0.0000, their mean R by at most 0.01 and their mean energy by at most 0.6 (output), and leaves the order unchanged.
- B lowers every rule by 0.021 to 0.033. "Most energy left", the rule that reads the battery, moves least, and shortest execution first most. The gaps between rules change by up to 0.011 (shortest execution first minus most energy left: 0.026 on O, 0.014 on B; FCFS minus shortest execution first by 0.008). Least-loaded and shortest execution first swap places (0.7098 and 0.7079). B changes the decoder's energy budget for every rule as well as the input "most energy left" reads, and it moves the 492 fall-back satellites to the top of their world's budget range; these effects are not separated here.
- T is a large change of distribution (the uniform transfer loads as 4 for every task, where 1156 of 2813 tasks loaded 1 before), not a removal of the leak alone: every rule loses 0.08 to 0.10, and the order changes (FCFS falls from first to fourth). It shows that every comparison on this source depends on the logged transfer time inside the decoder's duration, as on `data/realistic` (section 14, "Not covered"), not that a rule exploits it. The decision-time alternative, `--estimated-transfer` (section 15), was not scored here.

**Reading.** One standard for both sources and both kept inputs:
- `job.executionTime` and `sat.remainingEnergy` are not legitimate by construction on `data/simulated`, as on `data/realistic` (section 20): the first through a small mark (171 of 2813 loaded values here), the second as a marker of the satellites the logged run only failed at. So comparisons with rules that read them (shortest execution first; most energy left) are conditional on these marks on both sources, and every comparison on either source is conditional on the battery and the transfer time that the decoder takes from the log.
- What the scoring adds, for the five hand-written rules only, in mean C on these 150 worlds: removing the execution-time mark changes them by at most 0.0033; removing the battery mark changes every rule by 0.02 to 0.03 and the gaps between them by up to 0.011, without singling out the rule that reads it. Whether 0.003 or 0.011 is small was not decided in advance, and nothing here is about evolved rules: an evolved formula can combine the execution time with other inputs, and none was scored on the rewritten worlds.
- "Shortest job first" reads `job.transferTime`, which leaks strongly here (per-world AUC 0.944); `formula_test.py` already flags it with ⚠, as an input the GP could not draw.
- The higher separation of the logged execution time on this source, which section 24 reported, is mostly the CPU demand's own (known on arrival), not more leakage.

**Options considered** (not decided; for the user).
- (a) *Record the audit and state the caveats* (above) wherever a comparison on `data/simulated` is reported. No code change beyond the text of the warning. Every earlier result stays as it is.
- (b) *(a), and label "most energy left" and "shortest execution first"* in `formula_test.py` and the app as references that read inputs built from logged outcomes, as ⚠ does for inputs the GP could not draw. Small tool change; the decoder's budget and durations stay marked for every rule.
- (c) *An opt-in rebuild of the battery* at the window's start, from earlier completions only (variant B), as a loader option for both generated sources, like the "dome" set of section 22. It removes the mark from the input and the budget; it is another problem, its results are not comparable, and the fall-back (the initial battery for satellites with no earlier completion, 492 of 1379 here) is an upper value which the per-world rescaling puts at the top of the budget range. Together with `--estimated-transfer` it would leave no logged outcome in what the decoder reads, apart from the execution-time mark.
- (d) Leave out `job.executionTime` and `sat.remainingEnergy` from the rule (section 20, option (d)): already open there; on this source the audit adds that the execution-time input is almost the demand, which weakens the case for leaving it out, and that leaving out the battery would not remove it from the decoder.

**What supports the options.** The criterion and remedy of `kaufman2011leakage` (include only legitimate inputs); their application to a scheduling rule, and the audit itself, are ours, as in sections 12 to 22. Calling the decoder's energy budget and the satellite set "marked" extends the principle beyond the inputs of the rule; that extension is this work's own, as section 22 says. No source on GP scheduling was searched for this point.

**Recommendation of the assistant.** (a) now: the audit answers the question section 24 left open. (c) before any confirmatory cross-source experiment whose claim involves energy, with the fall-back handled (for example by rebuilding only satellites with an earlier completion) and with the input and the budget separated. (b) is cheap but only labels what (a) already states. What would change this: a GP run whose winners read `sat.remainingEnergy` and that is reported on either generated source (then (c) first).

**Decision.** None yet; the defaults are unchanged (`main.py`, `formula_test.py`, the loader). The decision is the user's.

**Status.** Audit done (exploratory, descriptive). The verdicts are a transfer of `kaufman2011leakage`, a **heuristic choice** of this work as in sections 12 to 22.

**Referee review (2026-12-12).** A referee sub-agent re-ran the script (byte-identical output) and checked every number and line reference. It raised 13 points; all were addressed in this version (then reviewed again, below): a syntax error in the app's caveat text (fixed; `tests/test_app.py` now checks that the app's scripts parse when Node is available); "most energy left" singled out as unfair while the scoring does not single it out, and only on this source although `data/realistic` has the same marker (now one standard for both inputs and both sources); a warning with hard-coded numbers printed for every target (now generic, naming the audited data sets); the E result generalised beyond five rules and C (now scoped; R and energy reported); the rejection mechanism (the filter's margin now derived, with the per-type split); the 0.333 driven by fall-backs (now also without them); and several line numbers and wordings. A second review found 10 points fixed and 3 partly fixed (section 20 and the guide's pages on generated data not yet under the same standard; the payload cause missing from one guide page; "no association" said of the rebuild with fall-backs), and 3 new minor problems (the warning also printed for real-units runs, whose battery is rebuilt; δ used for the deadline margin, which the chapter calls γ; the new test skipped where Node is absent). All were addressed (not re-reviewed since).

**Not covered.** A GP run scored on the rewritten worlds; separating, in B, the input from the budget, and the fall-back satellites from the rest; `--estimated-transfer` as the transfer model on this source; the live state inputs during decoding (`sat.remainingEnergy`, `sat.completedTasks` and, with `--track-busy-until`, `sat.cpuBusyUntil` are updated from durations that include the logged transfer time, `fitness_evaluator.h`), audited here only at the start of a snapshot; other seeds, settings or topologies of the simulator (all five runs replay one topology); the original log (`data/worlds` is absent here); intervals for the AUCs; a search for a rule that exploits the battery mark.
