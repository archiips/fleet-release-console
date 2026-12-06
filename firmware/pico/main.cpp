#include "runner.hpp"

#include "pico/stdio.h"
#include "pico/stdlib.h"

int main() {
    stdio_init_all();
    static fleet::benchmark::Capture samples{};
    std::array<char, 64> buffer{};
    std::size_t length = 0;
    bool discard = false;
    while (true) {
        const int byte = getchar_timeout_us(1000);
        if (byte == PICO_ERROR_TIMEOUT || byte == '\r') continue;
        if (byte != '\n') {
            if (length == buffer.size()) discard = true;
            if (!discard) buffer[length++] = static_cast<char>(byte);
            continue;
        }

        const std::string_view line(buffer.data(), length);
        length = 0;
        if (discard) {
            discard = false;
            std::puts("error: command too long");
            continue;
        }
        if (line == "ping") {
            std::puts("fleet timing benchmark ready");
            continue;
        }
        const auto separator = line.find(' ');
        if (separator == std::string_view::npos ||
            !fleet::benchmark::valid_trial(line.substr(0, separator), line.substr(separator + 1))) {
            std::puts("usage: steady|burst|shared-stall immediate|batched");
            continue;
        }

        fleet::benchmark::run(line.substr(0, separator), line.substr(separator + 1), samples,
                              time_us_64, [](fleet::Tick duration) { sleep_us(duration); });
        std::puts("end");
    }
}
