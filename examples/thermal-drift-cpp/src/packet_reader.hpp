#pragma once
#include <cstdint>
#include <iosfwd>
#include <string>
#include <vector>

struct Packet {
    std::string sensor;
    std::vector<std::uint8_t> deltas;
};

// One row per sensor packet: sensor ID, a space, then hexadecimal bytes.
std::vector<Packet> read_packets(std::istream& input);
