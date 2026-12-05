#include "workload.hpp"

#include <chrono>
#include <deque>
#include <iostream>
#include <string_view>
#include <thread>
#include <vector>

namespace {
using Clock = std::chrono::steady_clock;
using Us = std::chrono::microseconds;
constexpr fleet::Tick deadline = 10000;
constexpr fleet::Tick batch_wait = 22000;
constexpr std::size_t burst_size = 7;

struct Sample {
    fleet::Tick scheduled;
    std::optional<fleet::Timing> timing;
};
}

int main(int argc, char** argv) {
    if (argc != 3) {
        std::cerr << "usage: fleet_host_benchmark steady|burst|shared-stall immediate|batched\n";
        return 2;
    }
    const std::string_view scenario = argv[1];
    const std::string_view mode = argv[2];
    if ((scenario != "steady" && scenario != "burst" && scenario != "shared-stall") ||
        (mode != "immediate" && mode != "batched")) {
        return 2;
    }

    std::vector<Sample> samples;
    for (std::size_t index = 0; index < 84; ++index) {
        const auto scheduled = scenario != "burst"
            ? index * 1500
            : (index / burst_size) * 36000 + (index % burst_size) * 400;
        samples.push_back({scheduled, std::nullopt});
    }

    fleet::Workload workload;
    if (!workload.configure({mode == "immediate" ? 1u : 4u, batch_wait, deadline})) return 1;
    std::deque<std::size_t> pending;
    std::size_t next = 0;
    bool stalled = false;
    const auto origin = Clock::now();
    const auto tick = [&] {
        return static_cast<fleet::Tick>(std::chrono::duration_cast<Us>(Clock::now() - origin).count());
    };

    while ((next < samples.size() || !pending.empty()) && tick() < samples.back().scheduled + 100000) {
        const auto now = tick();
        // Inject the same device-side scheduling interruption into both configurations.
        if (scenario == "shared-stall" && !stalled && now >= 72000) {
            std::this_thread::sleep_for(Us(30000));
            stalled = true;
            continue;
        }
        while (next < samples.size() && samples[next].scheduled <= now) {
            if (workload.enqueue({samples[next].scheduled, static_cast<std::int32_t>(next)})) {
                pending.push_back(next);
            }
            ++next;
        }
        if (const auto batch = workload.process_ready(tick)) {
            for (std::size_t index = 0; index < batch->count; ++index) {
                samples[pending.front()].timing = batch->samples[index];
                pending.pop_front();
            }
        } else {
            std::this_thread::sleep_for(Us(200));
        }
    }

    std::cout << "scheduled_us,deadline_us,queue_us,processing_us,latency_us\n";
    for (const auto& sample : samples) {
        std::cout << sample.scheduled << ',' << deadline << ',';
        if (sample.timing) {
            const auto timing = *sample.timing;
            std::cout << timing.queue_us << ',' << timing.processing_us << ',' << timing.latency_us;
        } else {
            std::cout << ",,";
        }
        std::cout << '\n';
    }
}
