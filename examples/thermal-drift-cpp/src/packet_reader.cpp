#include "packet_reader.hpp"
#include <istream>
#include <stdexcept>

namespace {
unsigned nibble(char digit) {
    if (digit >= '0' && digit <= '9') return digit - '0';
    if (digit >= 'A' && digit <= 'F') return 10 + digit - 'A';
    if (digit >= 'a' && digit <= 'f') return 10 + digit - 'a';
    throw std::runtime_error("Invalid hexadecimal digit");
}

bool valid_sensor(const std::string& id) {
    return !id.empty() && id.size() <= 20 &&
           id.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789_-") == std::string::npos;
}
}

std::vector<Packet> read_packets(std::istream& input) {
    std::vector<Packet> packets;
    std::string line;
    while (std::getline(input, line)) {
        if (line.empty() || line.front() == '#') continue;
        const auto split = line.find(' ');
        if (split == std::string::npos || !valid_sensor(line.substr(0, split)))
            throw std::runtime_error("Expected a sensor ID followed by its packet");
        const std::string hex = line.substr(split + 1);
        if (hex.empty() || hex.size() % 2 != 0 || hex.size() > 128)
            throw std::runtime_error("A packet must contain 1 to 64 complete bytes");
        Packet packet{line.substr(0, split), {}};
        for (std::size_t i = 0; i < hex.size(); i += 2)
            packet.deltas.push_back(static_cast<std::uint8_t>(16 * nibble(hex[i]) + nibble(hex[i+1])));
        if (packets.size() == 1024) throw std::runtime_error("Too many packets in one report");
        packets.push_back(packet);
    }
    if (input.bad()) throw std::runtime_error("Cannot read sensor packets");
    return packets;
}
