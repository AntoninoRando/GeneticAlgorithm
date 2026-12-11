#pragma once

#include <ctime>
#include <vector>
#include <limits>
#include <string>
#include <unordered_set>

using namespace std;
// -----------------------------------------------------------------------------



struct Job {
    int id;
    int arrivalTime;
    string type;
    double ram;
    double disk;
    double imageSize;
    int executionTime;
    int transferTime;
    int numberOfHops;
    string executionServerName;

    /// @brief  Inputs of the per-pair transfer-time estimate, used only when
    ///         FitnessEvaluator::estimatedTransfer is on (see
    ///         detail::jobDuration and thesis/literature_notes.md section 15):
    ///             tau(j, s) = payload / sat.linkRate + linkDelay.
    ///         `payload` is the size of the job's data in MB, already
    ///         multiplied by the world's seconds-to-time-unit factor k_w (the
    ///         factor data_factory uses for executionTime), so tau is in the
    ///         same unit as executionTime.  `linkDelay` is the propagation
    ///         delay, in that unit.  Both are known when the job arrives,
    ///         unlike the logged `transferTime`, apart from the conversion
    ///         factor, which comes from the logged execution times of the
    ///         whole world (thesis/literature_notes.md section 15).
    double payload = 0.0;
    double linkDelay = 0.0;

    /// @brief  Propagation delay of this job to EACH satellite, in the unit of
    ///         linkDelay: entry i is for the satellite with Satellite::id == i
    ///         (its index in the snapshot).  Empty (the default) = linkDelay
    ///         for every satellite.  A NEGATIVE entry means that satellite has
    ///         no link to the place the job enters the network: the pair is not
    ///         offered to the decoder at all.  The real-units loader fills it
    ///         from the satellites' positions, distance / c, as the simulator
    ///         does (thesis/literature_notes.md section 18).  Read through
    ///         pairLinkDelay() below, and only when
    ///         FitnessEvaluator::estimatedTransfer is on.
    vector<double> linkDelays;

    /// @brief  Deadline of the job, RELATIVE to arrivalTime and in the
    ///         decoder's time unit: the job must complete no later than
    ///         arrivalTime + deadline.  0 = no deadline.  Read only by the
    ///         online decoder (FitnessEvaluator::onlineDecoder), which drops a
    ///         satellite that cannot meet it.  The real-units loader sets
    ///         D = (1 + delta)(c + c_net), magliarisi2026thesis Eq. 6.2.
    double deadline = 0.0;

    /// @brief  Energy the job costs the satellite that runs it, in the unit of
    ///         Satellite::remainingEnergy.  0 = not set: the cost is then the
    ///         snapshot's energy rate times the duration, as in the batch
    ///         decoder.  Read only by the online decoder.  The real-units
    ///         loader sets the logged joules (eps = e c C^3 + P c_net,
    ///         magliarisi2026thesis Eq. 6.3).
    double energy = 0.0;
};

struct Satellite {
    int id;
    string name;

    /// @brief  Simulation minute at which this satellite enters its orbital
    ///         sunset and becomes unavailable.  Any job whose completion time
    ///         would exceed this value is rejected for this satellite.
    ///         Set to a large value (e.g. numeric_limits<double>::max()) to
    ///         model a satellite that is always available within the horizon.
    double operationalUntil = numeric_limits<double>::max();

    bool isAccessPoint;
    double elevationAngle;
    vector<int> neighbors;
    double latency;
    double bandwidth;
    /// @brief  Rate (MB/s) of the link that would carry a job's data to this
    ///         satellite, for the per-pair transfer-time estimate (see
    ///         Job::payload).  data_factory draws it from the simulator's
    ///         link-rate range, so it does not come from logged outcomes
    ///         (unlike `bandwidth`, which is built from logged transfer times).
    ///         0 = not set; the estimated model then refuses the snapshot.
    double linkRate = 0.0;
    int completedTasks;

    /// @brief  Simulation minute until which the satellite's CPU is already
    ///         committed.  In the data this is always 0 (no backlog at the
    ///         snapshot).  When FitnessEvaluator::trackBusyUntil is on, the
    ///         greedy decoder writes the completion minute of the last job it
    ///         commits here, which makes the `sat.cpuBusyUntil` terminal a
    ///         live "when is this satellite free?" feature (the same quantity
    ///         as the instance available time IAT in Sun et al. 2024, Table 2,
    ///         and as the buffer load CL in Zhang & Yang 2025, Table 2).
    ///         double, not int: completion minutes are not guaranteed to be
    ///         whole numbers, and truncating them would blur the feature.
    double cpuBusyUntil = 0.0;

    /// @brief  Number of jobs the satellite runs at the same time (parallel
    ///         CPU slots, first come first served).  Read only by the online
    ///         decoder; the batch decoder runs one job at a time whatever this
    ///         says.  The simulator behind the data uses 5 (config.json5,
    ///         cpu_capacity_queue).  Values below 1 count as 1.
    int cpuSlots = 1;
    int networkBusyUntil;
    double cpuCapacity;
    double networkCapacity;
    double energyReserved;
    vector<int> rejectedTasks;
    double remainingEnergy;
    vector<int> tasks;
    vector<int> deadTasks;
};

/// @brief  Propagation delay of the pair (job, sat) in the estimated transfer
///         model: the job's entry for this satellite when it has per-satellite
///         delays (Job::linkDelays, indexed by Satellite::id), else
///         Job::linkDelay.  Negative = no link (also for an id outside the
///         table, so a mismatched snapshot never reads out of bounds).
inline double pairLinkDelay(const Job& job, const Satellite& sat) {
    if (job.linkDelays.empty()) return job.linkDelay;
    if (sat.id < 0 || static_cast<size_t>(sat.id) >= job.linkDelays.size()) return -1.0;
    return job.linkDelays[static_cast<size_t>(sat.id)];
}

/// @brief  Whether `sat` can receive `job` in the estimated transfer model.
///         Always true for a job without per-satellite delays.
inline bool pairLinked(const Job& job, const Satellite& sat) {
    return pairLinkDelay(job, sat) >= 0.0;
}