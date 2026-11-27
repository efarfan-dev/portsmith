#include "report.hpp"
#include "delta.hpp"
#include <algorithm>
#include <ostream>

Readings summarize(const std::vector<Packet>& packets, int offset) {
    Readings readings;
    for (const auto& packet : packets) {
        // The reference temperature is 20 degrees before the first sample.
        // Calibration shifts the scale once, never once per reading.
        auto& reading = readings.try_emplace(packet.sensor, Reading{20 + offset, 0, 0, 0}).first->second;
        for (auto byte : packet.deltas) {
            reading.current += decode_delta(byte);
            reading.minimum = reading.count ? std::min(reading.minimum, reading.current) : reading.current;
            reading.maximum = reading.count ? std::max(reading.maximum, reading.current) : reading.current;
            ++reading.count;
        }
    }
    return readings;
}

void write_report(std::ostream& out, const Readings& readings) {
    out << "THERMAL REPORT\n";
    for (const auto& entry : readings) {
        const auto& r = entry.second;
        out << entry.first << " samples=" << r.count << " min_c=" << r.minimum
            << " max_c=" << r.maximum << " temperature_c=" << r.current << '\n';
    }
}
