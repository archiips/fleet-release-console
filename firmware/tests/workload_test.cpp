#include "workload.hpp"

#include <cstdlib>
#include <iostream>
#include <optional>

namespace {
void require(bool result, const char* message) {
    if (!result) {
        std::cerr << message << '\n';
        std::exit(1);
    }
}
}

int main() {
    using fleet::Workload;
    using fleet::Tick;
    Workload workload;
    require(!workload.configure({0, 0, 10}), "zero batch size must be rejected");
    require(!workload.configure({Workload::capacity + 1, 1, 10}), "overflow batch size must be rejected");
    require(!workload.configure({3, 0, 10}), "batch requires a finite wait");
    require(!workload.configure({1, 0, 0}), "deadline must be positive");
    require(workload.configure({1, 0, 10}), "immediate profile");
    require(workload.enqueue({0, 10}), "enqueue immediate sample");
    Tick now = 1;
    auto clock = [&] { return now++; };
    auto immediate = workload.process_ready(clock);
    require(immediate && immediate->count == 1, "immediate sample must complete");
    require(immediate->samples[0].queue_us == 1 && immediate->samples[0].processing_us == 1,
            "queue and processing timing must be separate");
    require(immediate->samples[0].latency_us == 2 && workload.stats().late == 0,
            "immediate mode must meet deadline");

    require(workload.configure({3, 20, 10}), "batch profile");
    require(workload.enqueue({0, 10}), "batch sample 1");
    require(workload.enqueue({5, 20}), "batch sample 2");
    now = 6;
    require(!workload.process_ready(clock), "partial batch must wait");
    require(workload.enqueue({10, 30}), "batch sample 3");
    now = 10;
    auto batch = workload.process_ready(clock);
    require(batch && batch->count == 3 && batch->sum == 60, "full batch processes readings together");
    require(batch->samples[0].latency_us == 11 && batch->samples[1].latency_us == 6,
            "sample latency starts at each scheduled time");
    require(workload.stats().scheduled == 3 && workload.stats().completed == 3 &&
            workload.stats().late == 1, "late denominator includes all scheduled readings");

    require(workload.enqueue({20, 11}), "tail sample");
    now = 40;
    require(workload.process_ready(clock).has_value(), "partial batch flushes after maximum wait");

    require(workload.configure({1, 0, 10}), "reset counters and queue");
    for (std::size_t index = 0; index < Workload::capacity; ++index) {
        require(workload.enqueue({index, 1}), "fill fixed queue");
    }
    require(!workload.enqueue({Workload::capacity, 1}), "overflow must be accounted for");
    require(workload.stats().scheduled == Workload::capacity + 1 && workload.stats().dropped == 1,
            "overflow contributes to the scheduled total");
    require(!workload.configure({0, 0, 10}) && workload.stats().dropped == 1,
            "invalid reconfiguration must preserve current state");
    require(workload.configure({1, 0, 10}) && workload.stats().scheduled == 0 &&
            !workload.process_ready(clock), "valid reconfiguration clears prior measurements and queue");

    const auto replay = [](std::size_t batch_size) {
        Workload replay_workload;
        require(replay_workload.configure({batch_size, 20, 10}), "replay configuration");
        std::int64_t sum = 0;
        for (Tick tick = 0; tick < 30; ++tick) {
            if (tick < 15 && tick % 5 == 0) {
                require(replay_workload.enqueue({tick, static_cast<std::int32_t>(tick)}), "replay enqueue");
            }
            auto clock = [time = tick]() mutable { return time++; };
            if (auto result = replay_workload.process_ready(clock)) {
                sum += result->sum;
            }
        }
        require(sum == 15, "both configurations must produce the same aggregate");
        return replay_workload.stats();
    };
    const auto baseline = replay(1);
    const auto candidate = replay(3);
    require(baseline.completed == 3 && candidate.completed == 3, "both windows must complete");
    require(baseline.late == 0 && candidate.late == 1,
            "batching increases deadline misses on the same replay");
}
