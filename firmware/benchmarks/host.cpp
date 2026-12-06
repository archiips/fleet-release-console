#include "runner.hpp"

#include <chrono>
#include <thread>

int main(int argc, char** argv) {
    if (argc != 3 || !fleet::benchmark::valid_trial(argv[1], argv[2])) {
        std::fputs("usage: fleet_host_benchmark steady|burst|shared-stall immediate|batched\n", stderr);
        return 2;
    }

    using Clock = std::chrono::steady_clock;
    using Us = std::chrono::microseconds;
    const auto origin = Clock::now();
    fleet::benchmark::Capture samples{};
    fleet::benchmark::run(argv[1], argv[2], samples, [&] {
        return static_cast<fleet::Tick>(std::chrono::duration_cast<Us>(Clock::now() - origin).count());
    }, [](fleet::Tick duration) {
        std::this_thread::sleep_for(Us(duration));
    });
}
