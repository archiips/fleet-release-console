#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace fleet {

using Tick = std::uint64_t;

struct Configuration {
    std::size_t batch_size = 1;
    Tick max_wait_us = 0;
    Tick deadline_us = 1;
};

struct Reading {
    Tick scheduled_us;
    std::int32_t value;
};

struct Timing {
    Tick queue_us;
    Tick processing_us;
    Tick latency_us;
};

struct Counters {
    std::size_t scheduled = 0;
    std::size_t completed = 0;
    std::size_t late = 0;
    std::size_t dropped = 0;
};

class Workload {
public:
    static constexpr std::size_t capacity = 16;

    struct Batch {
        std::array<Timing, capacity> samples{};
        std::size_t count = 0;
        std::int64_t sum = 0;
    };

    // A valid configuration starts a new measurement window.
    bool configure(Configuration configuration);
    // Enqueue readings in scheduled order. A full queue counts the reading as dropped.
    bool enqueue(Reading reading);
    const Counters& stats() const { return counters_; }

    // Clock returns microseconds from the same monotonic clock used to schedule readings.
    template <typename Clock>
    std::optional<Batch> process_ready(Clock&& clock) {
        if (count_ == 0) {
            return std::nullopt;
        }
        const Tick started = clock();
        const std::size_t ready = ready_count(started);
        if (ready == 0) {
            return std::nullopt;
        }
        Batch batch;
        batch.count = ready;
        for (std::size_t index = 0; index < ready; ++index) {
            batch.sum += queue_[index].value;
        }
        const Tick completed = clock();
        for (std::size_t index = 0; index < ready; ++index) {
            const Tick scheduled = queue_[index].scheduled_us;
            batch.samples[index] = {started - scheduled, completed - started, completed - scheduled};
            counters_.late += batch.samples[index].latency_us > configuration_.deadline_us;
        }
        counters_.completed += ready;
        for (std::size_t index = ready; index < count_; ++index) {
            queue_[index - ready] = queue_[index];
        }
        count_ -= ready;
        return batch;
    }

private:
    std::size_t ready_count(Tick now) const;
    Configuration configuration_{};
    Counters counters_{};
    std::array<Reading, capacity> queue_{};
    std::size_t count_ = 0;
};

}
