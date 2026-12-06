#pragma once

#include "workload.hpp"

#include <array>
#include <cinttypes>
#include <cstdio>
#include <string_view>

namespace fleet::benchmark {
constexpr Tick deadline = 10000;
constexpr Tick batch_wait = 22000;
constexpr std::size_t burst_size = 7;

struct Sample {
    fleet::Tick scheduled;
    std::optional<fleet::Timing> timing;
};

using Capture = std::array<Sample, 84>;

inline bool valid_trial(std::string_view scenario, std::string_view mode) {
    return (scenario == "steady" || scenario == "burst" || scenario == "shared-stall") &&
           (mode == "immediate" || mode == "batched");
}

template <typename Clock, typename Sleep>
void run(std::string_view scenario, std::string_view mode, Capture& samples, Clock clock, Sleep sleep) {
    for (std::size_t index = 0; index < samples.size(); ++index) {
        const auto scheduled = scenario != "burst"
            ? index * 1500
            : (index / burst_size) * 36000 + (index % burst_size) * 400;
        samples[index] = {scheduled, std::nullopt};
    }

    fleet::Workload workload;
    if (!workload.configure({mode == "immediate" ? 1u : 4u, batch_wait, deadline})) return;
    std::array<std::size_t, Workload::capacity> pending{};
    std::size_t head = 0;
    std::size_t count = 0;
    std::size_t next = 0;
    bool stalled = false;
    const auto origin = clock();
    const auto tick = [&] { return clock() - origin; };

    while ((next < samples.size() || count != 0) && tick() < samples.back().scheduled + 100000) {
        const auto now = tick();
        // Inject the same device-side scheduling interruption into both configurations.
        if (scenario == "shared-stall" && !stalled && now >= 72000) {
            sleep(30000);
            stalled = true;
            continue;
        }
        while (next < samples.size() && samples[next].scheduled <= now) {
            if (workload.enqueue({samples[next].scheduled, static_cast<std::int32_t>(next)})) {
                pending[(head + count) % pending.size()] = next;
                ++count;
            }
            ++next;
        }
        if (const auto batch = workload.process_ready(tick)) {
            for (std::size_t index = 0; index < batch->count; ++index) {
                samples[pending[head]].timing = batch->samples[index];
                head = (head + 1) % pending.size();
                --count;
            }
        } else {
            sleep(200);
        }
    }

    std::puts("scheduled_us,deadline_us,queue_us,processing_us,latency_us");
    for (const auto& sample : samples) {
        if (sample.timing) {
            const auto timing = *sample.timing;
            std::printf("%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n",
                        sample.scheduled, deadline, timing.queue_us, timing.processing_us, timing.latency_us);
        } else {
            std::printf("%" PRIu64 ",%" PRIu64 ",,,\n", sample.scheduled, deadline);
        }
    }
}

} // namespace fleet::benchmark
