#include "delta.hpp"

// Sensors transmit whole-degree changes as one two's-complement byte.
int decode_delta(std::uint8_t wire_byte) {
    const char delta = static_cast<char>(wire_byte);
    return delta;
}
