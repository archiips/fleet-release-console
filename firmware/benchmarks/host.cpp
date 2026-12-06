#include "runner.hpp"

#include <chrono>
#include <thread>

int main(int argc, char** argv) {
    const bool scripted = argc == 4 && std::string_view(argv[3]) == "--scripted-clock";
    if ((!scripted && argc != 3) || !fleet::benchmark::valid_trial(argv[1], argv[2])) {
        std::fputs("usage: fleet_host_benchmark steady|burst|shared-stall immediate|batched [--scripted-clock]\n", stderr);
        return 2;
    }

    fleet::benchmark::Capture samples{};
    if (scripted) {
        fleet::Tick tick = 0;
        fleet::benchmark::run(argv[1], argv[2], samples, [&] { return tick; },
                              [&](fleet::Tick duration) { tick += duration; });
        return 0;
    }

    using Clock = std::chrono::steady_clock;
    using Us = std::chrono::microseconds;
    const auto origin = Clock::now();
    fleet::benchmark::run(argv[1], argv[2], samples, [&] {
        return static_cast<fleet::Tick>(std::chrono::duration_cast<Us>(Clock::now() - origin).count());
    }, [](fleet::Tick duration) {
        std::this_thread::sleep_for(Us(duration));
    });
}
