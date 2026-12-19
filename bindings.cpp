#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <random>
#include <utility>
#include <vector>

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>   // needed for vector conversion
#include <pybind11/stl_bind.h>   // ← add this include

#include "scheduler/expr_tree.h"
#include "scheduler/registry.h"
#include "scheduler/tree_builder.h"
#include "scheduler/tree_operators.h"
#include "scheduler/types.h"
#include "scheduler/scheduler_gp.h"
#include "scheduler/fitness_evaluator.h"

namespace py = pybind11;

// ── Build information ─────────────────────────────────────────────────────────
// CMakeLists.txt passes the configuration name (RelWithDebInfo, Debug, ...).
// A build made without CMake reports "unknown".
#ifndef SCHEDULER_BUILD_TYPE
#define SCHEDULER_BUILD_TYPE "unknown"
#endif

// Was this translation unit compiled with optimisation?  GCC and Clang define
// __OPTIMIZE__ at -O1 and above; MSVC defines _DEBUG for its debug runtime.
#if defined(__OPTIMIZE__) || (defined(_MSC_VER) && !defined(_DEBUG))
static constexpr bool kSchedulerOptimized = true;
#else
static constexpr bool kSchedulerOptimized = false;
#endif

PYBIND11_MAKE_OPAQUE(std::vector<GPIndividual>);
PYBIND11_MODULE(scheduler, m) {
    m.doc() = "Python library to create satellites and tasks and solve the scheduling problem with a genetic programming algorithm.";

    // `scheduler.build_type` / `scheduler.optimized` let a script (and the
    // tests) check which build they are running.  An unoptimised module is
    // many times slower, and nothing else would tell: results are still
    // produced, just far later.  So importing one raises a RuntimeWarning,
    // once, in every script, not only in main.py.
    m.attr("build_type") = SCHEDULER_BUILD_TYPE;
    m.attr("optimized")  = kSchedulerOptimized;
    if (!kSchedulerOptimized) {
        if (PyErr_WarnEx(PyExc_RuntimeWarning,
                "the 'scheduler' module was built WITHOUT optimisation (build type: "
                SCHEDULER_BUILD_TYPE "). It is meant for debugging and runs many times "
                "slower. For experiments rebuild with: cmake -S . -B build "
                "-DCMAKE_BUILD_TYPE=RelWithDebInfo && cmake --build build",
                1) != 0) {
            throw py::error_already_set();   // warnings are configured as errors
        }
    }

    // Inside PYBIND11_MODULE, before the SchedulerGP binding:
    py::bind_vector<std::vector<GPIndividual>>(m, "Population");

    py::enum_<NodeType>(m, "NodeType", "Enum representing the type of operation or value in an expression tree node")
        .value("ADD", NodeType::ADD, "Addition operator")
        .value("SUB", NodeType::SUB, "Subtraction operator")
        .value("MUL", NodeType::MUL, "Multiplication operator")
        .value("DIV", NodeType::DIV, "Division operator")
        .value("MAX_OP", NodeType::MAX_OP, "Maximum of two values")
        .value("MIN_OP", NodeType::MIN_OP, "Minimum of two values")
        .value("NEG", NodeType::NEG, "Negation operator")
        .value("ABS", NodeType::ABS, "Absolute value operator")
        .value("INV", NodeType::INV, "Inverse value operator")
        .value("TERMINAL", NodeType::TERMINAL, "Terminal node (variable)")
        .value("CONST", NodeType::CONST, "Constant value node");

    py::class_<ExprNode>(m, "ExprNode", "A node in the expression tree representing an individual in the Genetic Programming population")
        .def(py::init<>(), "Construct an empty node (fields set afterwards).")
        .def_readwrite("nodeType", &ExprNode::nodeType, "Type of the node (e.g., ADD, CONST, TERMINAL)")
        .def_readwrite("terminalIndex", &ExprNode::terminalIndex, "Index of the terminal if the node is a TERMINAL")
        // Read by formula_io.py, so a formula can be saved and rebuilt exactly
        // (toString rounds constants to 3 decimals) and a typed formula can hold
        // a constant. Evolved trees currently contain no CONST nodes.
        .def_readwrite("constValue", &ExprNode::constValue, "Value of a CONST node")
        .def_readwrite("children", &ExprNode::children, "List of child nodes")
        .def("size", &ExprNode::size, "Get the size of the subtree rooted at this node");

    py::class_<Satellite>(m, "Satellite", "Represents a computing satellite resource")
        .def(py::init<>())
        .def_readwrite("id",                 &Satellite::id)
        .def_readwrite("name",               &Satellite::name)
        .def_readwrite("operationalUntil",   &Satellite::operationalUntil,
            R"doc(
Simulation minute at which this satellite enters its orbital sunset and
becomes unavailable for new work.  Any job whose projected completion time
would exceed this value is rejected for this satellite by the greedy decoder.

Set to ``float('inf')`` (or a very large number) to model a satellite that
is available for the entire simulation horizon.
            )doc")
        .def_readwrite("isAccessPoint",      &Satellite::isAccessPoint)
        .def_readwrite("elevationAngle",     &Satellite::elevationAngle)
        .def_readwrite("neighbors",          &Satellite::neighbors)
        .def_readwrite("latency",            &Satellite::latency)
        .def_readwrite("bandwidth",          &Satellite::bandwidth)
        .def_readwrite("linkRate",           &Satellite::linkRate,
             "Link rate (MB/s) for the estimated transfer time; 0 = not set.")
        .def_readwrite("completedTasks",     &Satellite::completedTasks)
        .def_readwrite("cpuBusyUntil",       &Satellite::cpuBusyUntil)
        .def_readwrite("cpuSlots",           &Satellite::cpuSlots,
             "Jobs the satellite runs at the same time (online decoder only; default 1).")
        .def_readwrite("networkBusyUntil",   &Satellite::networkBusyUntil)
        .def_readwrite("cpuCapacity",        &Satellite::cpuCapacity)
        .def_readwrite("networkCapacity",    &Satellite::networkCapacity)
        .def_readwrite("energyReserved",     &Satellite::energyReserved)
        .def_readwrite("rejectedTasks",      &Satellite::rejectedTasks)
        .def_readwrite("remainingEnergy",    &Satellite::remainingEnergy)
        .def_readwrite("tasks",              &Satellite::tasks)
        .def_readwrite("deadTasks",          &Satellite::deadTasks);

    py::class_<Job>(m, "Job", "Represents a job/task to be scheduled")
        .def(py::init<>())
        .def_readwrite("id",                 &Job::id)
        .def_readwrite("arrivalTime",        &Job::arrivalTime)
        .def_readwrite("type",               &Job::type)
        .def_readwrite("ram",                &Job::ram)
        .def_readwrite("disk",               &Job::disk)
        .def_readwrite("imageSize",          &Job::imageSize)
        .def_readwrite("executionTime",      &Job::executionTime)
        .def_readwrite("transferTime",       &Job::transferTime)
        .def_readwrite("numberOfHops",       &Job::numberOfHops)
        .def_readwrite("executionServerName",&Job::executionServerName)
        .def_readwrite("payload",            &Job::payload,
             "Data size in MB times the world's seconds-to-time-unit factor, for the "
             "estimated transfer time payload / sat.linkRate + linkDelay.")
        .def_readwrite("linkDelay",          &Job::linkDelay,
             "Propagation delay in the decoder's time unit, for the estimated transfer time.")
        .def_readwrite("linkDelays",         &Job::linkDelays,
             "Propagation delay to each satellite (entry i: the satellite with id i); empty = "
             "linkDelay for all. A negative entry = no link: the pair is never offered.")
        .def_readwrite("deadline",           &Job::deadline,
             "Deadline relative to arrivalTime, in the decoder's time unit; 0 = none. "
             "Read by the online decoder only.")
        .def_readwrite("energy",             &Job::energy,
             "Energy cost of the job, in the unit of Satellite.remainingEnergy; 0 = energy "
             "rate times duration. Read by the online decoder only.");

    py::class_<GPIndividual>(m, "Individual", "Represents a single candidate solution in the Genetic Programming population")
           .def_readwrite("id", &GPIndividual::id, "Unique identifier of the individual")
           .def_readwrite("tree", &GPIndividual::tree, "The individual's expression tree root node")
           .def_readwrite("fitness", &GPIndividual::fitness, "Evaluated fitness score");

    py::class_<SchedulerGP>(m, "SchedulerGP", "Genetic Programming Scheduler Manager")
        .def(py::init<const std::vector<Satellite>&, const std::vector<Job>&, long long>(),
             py::arg("satellites"), py::arg("jobs"), py::arg("seed") = -1,
             R"doc(
Initialize the GP solver.

Parameters
----------
satellites, jobs : list
    Accepted for API compatibility; the world state actually used for
    fitness evaluation is the one passed via :py:class:`SimulationSnapshot`.
seed : int, optional
    ``-1`` (default) seeds from the OS entropy source, so every run differs.
    Any value ``>= 0`` makes the evolution fully deterministic and
    reproducible, independent of the number of OpenMP threads.
             )doc")
        .def(py::init([](const std::vector<std::string>& terminals, long long seed) {
                 return new SchedulerGP(namedTerminals(terminals), seed);
             }),
             py::kw_only(), py::arg("terminals"), py::arg("seed") = -1,
             R"doc(
Initialize the GP solver on terminals known by name only.

For a problem whose fitness is measured outside this module: read each
``getPopulation()[i].tree`` (``formula_io.from_node(tree, terminals)``), score
it, write ``getPopulation()[i].fitness`` (higher is better), then call
:py:meth:`solveNextGeneration`.  :py:class:`FitnessEvaluator` cannot score
these trees.

Parameters
----------
terminals : list[str]
    The terminal names; ``terminalIndex`` is the position in this list.
seed : int, optional
    As in the other constructor.
             )doc")
           .def("initialize", &SchedulerGP::initialize,
               py::arg("populationSize") = 200,
               py::arg("crossoverRate") = 0.80,
               py::arg("mutationRate") = 0.08,
               py::arg("elitismCount") = 2,
               py::arg("maxDepth")     = 7,
               py::arg("hoistRate")    = 0.05,
               py::arg("tournamentSize") = 5,
               py::arg("initialMaxDepth") = -1,
               py::arg("internalCrossoverBias") = 0.0,
               py::arg("cloneRetries") = 0,
               py::arg("terminalWeighting") = false,
               py::arg("excludedTerminals") = std::vector<int>{},
               py::arg("depthAwareMutation") = false,
               py::arg("depthAwareCrossover") = false,
               R"doc(
Initialize the GP population with parameters.

The first six parameters are the classic GA settings.  The rest are opt-in
refinements taken from the GP-for-scheduling literature; their defaults
reproduce the behaviour of earlier versions exactly.

Parameters
----------
tournamentSize : int
    Candidates per tournament.  Larger = stronger selection pressure.
    (Sun et al. 2024 and Yang et al. 2025 use 7, Zhang & Yang 2025 use 2.)
initialMaxDepth : int
    Maximum depth of the initial trees; ``-1`` means ``maxDepth``.  The papers
    start below the depth cap so that crossover has room to grow trees.
internalCrossoverBias : float
    Probability that a crossover point is an operator node (Koza 1994 uses
    0.9).  ``0`` = uniform over all nodes.
cloneRetries : int
    Re-mutation attempts for an offspring identical to a parent or an elite
    (structural proxy of the repetition test in Zhang & Yang 2025).  ``0`` off.
terminalWeighting : bool
    Adaptive terminal weighting for mutation (Yang et al. 2025): terminal
    probabilities are the maximum-likelihood fit to the best individuals.
depthAwareMutation : bool
    Subtree mutation grows the replacement within the depth left below the cap
    (``min(3, maxDepth - depth of the node)``) instead of always at depth 3,
    so a mutation is never thrown away for exceeding the cap.
depthAwareCrossover : bool
    The second crossover point is drawn among the nodes for which both children
    respect the depth cap, so crossover never returns a copy of a parent.
    (Poli, Langdon & McPhee 2008, Sec. 11.3.2: do not return the parent when an
    offspring violates the limit; choose new points instead.)
excludedTerminals : list[int]
    Terminal registry indices that are never drawn, e.g. the constant
    terminals returned by :py:meth:`FitnessEvaluator.constant_terminals`.
               )doc")
           .def("solveNextGeneration", &SchedulerGP::solveNextGeneration,
                // Pure C++/OpenMP work over the opaque population vector; no
                // Python objects are touched, so the GIL can be released to let
                // the offspring loop run fully parallel.
                py::call_guard<py::gil_scoped_release>(),
                R"doc(
Evolve the population to the next generation (selection, crossover,
mutation, hoist).

.. warning::
   This replaces the population's storage.  Any ``Individual`` or
   ``Population`` element reference obtained earlier (e.g. via
   ``getPopulation()[i]`` or ``max(...)``) becomes DANGLING after this call —
   re-fetch individuals from ``getPopulation()`` afterwards instead of
   holding them across generations.
                )doc")
           .def("getPopulation",
                static_cast<vector<GPIndividual>& (SchedulerGP::*)()>(
                    &SchedulerGP::getPopulation),
                py::return_value_policy::reference_internal,
                R"doc(
Get the current population of individuals (mutable reference).

Element references into it are only valid until the next
``solveNextGeneration()`` call (see the warning there).
                )doc")
           .def("structuralDiversity", &SchedulerGP::structuralDiversity,
                "Fraction of the population that is structurally distinct "
                "(1.0 = all different, 1/N = all clones).")
           .def_static("solveTerminalWeights", &SchedulerGP::solveTerminalWeights,
                py::arg("counts"), py::arg("samplingRatio"),
                R"doc(
Maximum-likelihood terminal probabilities p_i for observed terminal counts and
a sampling ratio r (Yang et al. 2025, yang2025thesis section 3.2.4): the
solution of max sum x_i ln(r p_i + (1-r)/n) on the simplex, found by water
filling.  Exposed for testing; example: counts [3, 5, 8], r = 0.5 gives
[1/24, 7/24, 2/3].
                )doc")
           .def_static("terminalSamplingRatio", &SchedulerGP::terminalSamplingRatio,
                py::arg("generation"),
                "The 'log rev' sampling-ratio schedule 1 - 1/(1 + 2 ln(g+1)), "
                "capped at 0.9.")
           .def("topIndividuals", &SchedulerGP::topIndividuals,
                py::arg("k") = 1,
                "Copies of the best k individuals, best first (safe to hold "
                "across generations).")
           .def("printSchedule", &SchedulerGP::printSchedule, "Print the best schedule found so far");
    
           // ── SimulationSnapshot ────────────────────────────────────────────────────
    py::class_<SimulationSnapshot>(m, "SimulationSnapshot",
        R"doc(
A self-contained, point-in-time snapshot of the simulation world.

The external application must construct and populate a snapshot before
calling :py:meth:`FitnessEvaluator.evaluate` for each GP generation.
All satellite and job objects are copied into the snapshot, so subsequent
changes to the originals have no effect on the evaluator.

Example
-------
.. code-block:: python

    snap = scheduler.SimulationSnapshot(
        currentMinute = 0.0,
        satellites    = my_satellites,
        jobs          = my_jobs,
        uniformEnergy = 2.5,   # watts per minute per satellite
    )
        )doc")

        .def(py::init<double, vector<Satellite>, vector<Job>, double>(),
             py::arg("currentMinute"),
             py::arg("satellites"),
             py::arg("jobs"),
             py::arg("uniformEnergy") = 1.0,
             R"doc(
Construct a snapshot.

Parameters
----------
currentMinute : float
    Simulation clock at the time of the snapshot, in minutes from the
    simulation epoch.  Jobs whose ``arrivalTime`` is greater than this
    value are treated as not yet available and are ignored by the decoder.
satellites : list[Satellite]
    Current state of every satellite in the constellation.
jobs : list[Job]
    Pool of jobs available for scheduling at this instant.
uniformEnergy : float, optional
    Energy consumed per minute of active computation, applied uniformly
    to every satellite.  Defaults to ``1.0``.  Pass ``0.0`` to use the
    per-satellite ``energyPerMinute`` vector instead.
             )doc")

        .def_readwrite("currentMinute", &SimulationSnapshot::currentMinute,
            "Simulation clock at snapshot time (minutes from epoch).")
        .def_readwrite("satellites", &SimulationSnapshot::satellites,
            "Current state of every satellite in the constellation.")
        .def_readwrite("jobs", &SimulationSnapshot::jobs,
            "Pool of jobs available for scheduling at this instant.")
        .def_readwrite("energyPerMinute", &SimulationSnapshot::energyPerMinute,
            R"doc(
Energy consumed per minute of computation, indexed by satellite position in
the ``satellites`` list.  When non-empty this overrides ``uniformEnergy``.
Must have the same length as ``satellites`` if provided.
            )doc");


    // ── FitnessEvaluator ──────────────────────────────────────────────────────
    py::class_<FitnessEvaluator>(m, "FitnessEvaluator",
        R"doc(
Evaluates a population of GP individuals by simulating a greedy schedule
with each individual's expression tree as the priority function.

After evaluation every :py:class:`Individual` in the population will have
its ``fitness`` field set to a scalar value that reflects how well the tree
minimised response time and energy consumption.

Fitness formula
---------------
Three raw objectives are collected for each individual:

* ``compRatio``  – fraction of available jobs that were successfully
  scheduled (higher is better).
* ``meanResp``   – average response time (completion - arrival) in minutes
  (lower is better).
* ``energy``     – total energy consumed across all satellites in watt-
  minutes (lower is better).

Each objective is normalised to ``[0, 1]`` across the current population
so that differences in scale cannot dominate the result.  The final fitness
is then:

.. math::

    f = w_{\\text{jobs}} \\cdot \\widehat{r}
      - w_{\\text{time}} \\cdot \\widehat{t}
      - w_{\\text{energy}} \\cdot \\widehat{e}

where :math:`\\hat{\\cdot}` denotes population-normalised values and the
default weights are ``(0.60, 0.25, 0.15)``.

Example
-------
.. code-block:: python

    from scheduler import SchedulerGP, FitnessEvaluator, SimulationSnapshot
    from scheduler import buildTerminalRegistry

    gp   = SchedulerGP(satellites, jobs)
    gp.initialize(populationSize=100)

    eval = FitnessEvaluator(buildTerminalRegistry())

    for generation in range(50):
        snap = SimulationSnapshot(current_minute, satellites, jobs)
        eval.evaluate(gp.getPopulation(), snap)  # writes fitness in place
        gp.solveNextGeneration()
        )doc")

        .def(py::init<vector<TerminalDef>>(),
             py::arg("registry"),
             R"doc(
Construct the evaluator.

Parameters
----------
registry : list[TerminalDef]
    Terminal registry produced by :py:func:`buildTerminalRegistry`.
             )doc")

        .def_readwrite("trackBusyUntil", &FitnessEvaluator::trackBusyUntil,
            R"doc(
If ``True`` the decoder keeps ``Satellite.cpuBusyUntil`` up to date (the
completion minute of the last job placed on the satellite), turning the
``sat.cpuBusyUntil`` terminal into a live availability feature.  Default
``False``: that terminal is then constantly 0.
            )doc")

        .def_readwrite("fixedBounds", &FitnessEvaluator::fixedBounds,
            R"doc(
If ``True`` the two cost terms are normalised by fixed per-world bounds instead
of by the population's minimum and maximum, and every unscheduled job is
charged the worst possible response::

    fitness = weightJobs * C - weightTime * R~ - weightEnergy * E~
    R~ = mean over ALL jobs of r_j / Rmax   (an unscheduled job counts as 1)
    E~ = E / Emax

The fitness of a tree then does not depend on the rest of the population, so
it can be compared across generations.  ``(Rmax, Emax)`` are returned by
:py:meth:`world_bounds`.  Default ``False`` (population-relative fitness).
Sources: Marler & Arora 2004 (fixed-bound normalisation of weighted sums),
Shabtay et al. 2013 (rejection penalty).
            )doc")

        .def_readwrite("earliestFreeTieBreak", &FitnessEvaluator::earliestFreeTieBreak,
            R"doc(
Tie-break of the greedy decoder.  Default ``False``: among equally scored
feasible pairs the first of the scan wins (lowest job index, then lowest
satellite index), so a rule that ignores the satellite fills satellite 0 first.

If ``True`` the decoder takes the lexicographic maximum of
``(score, -start minute, -job index, -satellite index)``: among equally scored
pairs, the satellite that is free earliest (the machine choice of list
scheduling, Graham 1966).  A strictly higher score always wins.  Scores are
then compared in a total order (NaN lowest, ``-inf`` selectable), so the
decoder keeps scheduling while a feasible pair exists.
            )doc")

        .def_readwrite("estimatedTransfer", &FitnessEvaluator::estimatedTransfer,
            R"doc(
Transfer-time model of the decoder.  Default ``False``: the logged model, the
duration of a job is ``executionTime + transferTime`` on every satellite.
If ``True`` the duration of a (job, satellite) pair is
``executionTime + payload / sat.linkRate + linkDelay``, from inputs known at
decision time apart from the world's time factor k_w, which comes from the
logged execution times of the whole world (every satellite needs
``linkRate > 0``).  See
thesis/literature_notes.md section 15.
            )doc")

        .def_readwrite("onlineDecoder", &FitnessEvaluator::onlineDecoder,
            R"doc(
Which decoder turns a formula into a schedule.  Default ``False``: the batch
decoder (every job of the snapshot at once, one job at a time per satellite).

If ``True``: the online decoder.  Jobs are dispatched in order of arrival and the
formula chooses the satellite among the feasible ones.  A satellite is feasible
if the job would end before its sunset, within ``Job.deadline`` of its arrival
(when set) and within the battery; it runs ``Satellite.cpuSlots`` jobs at once.
A job with no feasible satellite is rejected, so the completion ratio is the
task success rate.  ``sat.cpuBusyUntil`` then holds the job's start time on
that satellite.  See thesis/literature_notes.md section 17.
            )doc")

        .def("schedule",
             [](const FitnessEvaluator& self,
                const GPIndividual&       ind,
                const SimulationSnapshot& snap) -> py::list
             {
                 py::list out;
                 for (const detail::Assignment& a : self.schedule(ind, snap))
                     out.append(py::make_tuple(a.jobIndex, a.satIndex,
                                               a.startMinute, a.completionMinute));
                 return out;
             },
             py::arg("individual"), py::arg("snap"),
             R"doc(
The schedule the decoder builds for *individual* on *snap*: one
``(job index, satellite index, start, completion)`` tuple per scheduled job, in
the order the decoder committed them.  Jobs that are missing were not
scheduled.  For inspection and tests; uses the evaluator's current options.
             )doc")

        .def_static("world_bounds",
             [](const SimulationSnapshot& snap, bool estimated, bool online) -> py::tuple
             {
                 const detail::WorldBounds b = FitnessEvaluator::worldBounds(snap, estimated, online);
                 return py::make_tuple(b.maxResponse, b.maxEnergy);
             },
             py::arg("snap"), py::arg("estimated_transfer") = false,
             py::arg("online_decoder") = false,
             R"doc(
Fixed bounds ``(Rmax, Emax)`` of *snap* used when ``fixedBounds`` is on:
``Rmax`` bounds the response time (in the snapshot's time unit) of any job in any
schedule the decoder can produce (the online decoder with ``online_decoder``), ``Emax`` bounds the total energy of any such schedule.
Both depend on the snapshot only.
             )doc")

        // ── Weights ───────────────────────────────────────────────────────
        .def_readwrite("weightJobs", &FitnessEvaluator::weightJobs,
            R"doc(
Weight applied to the completion-ratio reward term.  Default ``0.60``.
Increase this to make the GP prioritise scheduling as many jobs as possible.
            )doc")
        .def_readwrite("weightTime", &FitnessEvaluator::weightTime,
            R"doc(
Weight applied to the mean-response-time penalty.  Default ``0.25``.
Increase this to make the GP prioritise faster job turnaround.
            )doc")
        .def_readwrite("weightEnergy", &FitnessEvaluator::weightEnergy,
            R"doc(
Weight applied to the energy-consumption penalty.  Default ``0.15``.
Increase this to make the GP prefer energy-efficient satellite assignments.
            )doc")

        // ── Core method ───────────────────────────────────────────────────
        .def("evaluate",
             &FitnessEvaluator::evaluate,
             py::arg("population"),
             py::arg("snap"),
             // Release the GIL: evaluate() runs a pure-C++, OpenMP-parallel
             // workload over an opaque std::vector<GPIndividual> and touches no
             // Python objects, so holding the GIL would needlessly serialize it.
             py::call_guard<py::gil_scoped_release>(),
             R"doc(
Score every individual in *population* and write the result into each
individual's ``fitness`` field.

This is the only method the main GP loop needs to call each generation.

Parameters
----------
population : list[Individual]
    The current GP population, obtained via :py:meth:`SchedulerGP.getPopulation`.
    Each individual's ``fitness`` field is updated in place.
snap : SimulationSnapshot
    Read-only snapshot of the current simulation state.  The evaluator
    runs a fresh greedy simulation for every individual, so ``snap`` is
    never modified.

Notes
-----
Fitness values are population-relative: the same tree may receive a
different score in a different generation if the rest of the population
has changed.
             )doc")

        .def("evaluate_many",
             &FitnessEvaluator::evaluateMany,
             py::arg("population"),
             py::arg("snaps"),
             py::call_guard<py::gil_scoped_release>(),
             R"doc(
Score every individual on SEVERAL snapshots and write the pooled result into
each individual's ``fitness`` field.

Completion ratio, mean response time and energy are pooled over the snapshots
before the population-relative normalisation, so with one snapshot this equals
:py:meth:`evaluate`.  Training on several worlds at once follows Yang et al.
2025 (5 training instances per individual per generation) and Zhang & Yang
2025 (mean of 100 simulations).
             )doc")

        .def("constant_terminals",
             &FitnessEvaluator::constantTerminals,
             py::arg("snap"),
             R"doc(
Registry indices of terminals that take the same value for every (job,
satellite) pair of *snap* and are not updated by the decoder.  Useful as
``excludedTerminals`` for :py:meth:`SchedulerGP.initialize`.
             )doc")

        // ── Debug helper ──────────────────────────────────────────────────
        .def("evaluate_single",
             [](const FitnessEvaluator& self,
                const GPIndividual&       ind,
                const SimulationSnapshot& snap) -> py::tuple
             {
                 double cr, mr, en;
                 self.evaluateSingle(ind, snap, cr, mr, en);
                 return py::make_tuple(cr, mr, en);
             },
             py::arg("individual"),
             py::arg("snap"),
             R"doc(
Evaluate a single individual and return its raw (un-normalised) objectives.

Useful for inspecting the best individual after evolution has finished.

Parameters
----------
individual : Individual
    The GP individual to evaluate.
snap : SimulationSnapshot
    Simulation snapshot used for the evaluation.

Returns
-------
tuple[float, float, float]
    ``(comp_ratio, mean_response_time, total_energy)``

    * ``comp_ratio``          – fraction of available jobs scheduled ∈ [0, 1].
    * ``mean_response_time``  – average (completion - arrival) in minutes.
    * ``total_energy``        – total energy consumed (watt-minutes).
             )doc");

// ── TerminalDef ───────────────────────────────────────────────────────────────
py::class_<TerminalDef>(m, "TerminalDef",
    "A named terminal variable used in GP expression trees (e.g. 'job.priority').")
    .def_readonly("name", &TerminalDef::name,
        "Human-readable name of the terminal (e.g. ``'job.priority'``).");

// ── buildTerminalRegistry ─────────────────────────────────────────────────────
m.def("buildTerminalRegistry", &buildTerminalRegistry,
    R"doc(
Build and return the terminal registry used by the GP algorithm.

The registry maps human-readable names to field accessors that the expression
tree evaluator uses to read job and satellite features at runtime.  You must
pass the returned list to :py:class:`FitnessEvaluator` and, if you construct
a :py:class:`TreeBuilder` directly, to that as well.

Returns
-------
list[TerminalDef]
    Ordered list of terminal definitions.  The index of each entry corresponds
    to the ``terminalIndex`` stored in ``TERMINAL`` nodes of the expression tree.

Example
-------
.. code-block:: python

    from scheduler import buildTerminalRegistry, FitnessEvaluator

    registry = buildTerminalRegistry()
    evaluator = FitnessEvaluator(registry)
    )doc");
}