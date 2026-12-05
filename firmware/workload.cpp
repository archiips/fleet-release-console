#include "workload.hpp"

namespace fleet {

bool Workload::configure(Configuration configuration) {
    if (configuration.batch_size == 0 || configuration.batch_size > capacity ||
        configuration.deadline_us == 0 ||
        (configuration.batch_size > 1 && configuration.max_wait_us == 0)) {
        return false;
    }
    configuration_ = configuration;
    counters_ = {};
    count_ = 0;
    return true;
}

bool Workload::enqueue(Reading reading) {
    ++counters_.scheduled;
    if (count_ == capacity) {
        ++counters_.dropped;
        return false;
    }
    queue_[count_++] = reading;
    return true;
}

std::size_t Workload::ready_count(Tick now) const {
    std::size_t ready = 0;
    while (ready < count_ && ready < configuration_.batch_size && queue_[ready].scheduled_us <= now) {
        ++ready;
    }
    if (ready == configuration_.batch_size ||
        (ready > 0 && now - queue_[0].scheduled_us >= configuration_.max_wait_us)) {
        return ready;
    }
    return 0;
}

}
