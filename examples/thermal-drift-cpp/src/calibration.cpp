#include "calibration.hpp"
#include <array>
#include <cstring>
#include <fstream>
#include <stdexcept>

// The factory export writes four little-endian bytes as eight hexadecimal digits.
int read_offset(const std::string& path) {
    std::ifstream file(path);
    std::string record, extra;
    if (!(file >> record) || file >> extra || record.size() != 8 ||
        record.find_first_not_of("0123456789abcdefABCDEF") != std::string::npos)
        throw std::runtime_error("Invalid factory calibration record");

    std::array<unsigned char, 4> bytes{};
    for (std::size_t i = 0; i < bytes.size(); ++i)
        bytes[i] = static_cast<unsigned char>(std::stoi(record.substr(i * 2, 2), nullptr, 16));

    long offset = 0;
    if (sizeof offset != bytes.size())
        throw std::runtime_error("Invalid factory calibration record");
    std::memcpy(&offset, bytes.data(), bytes.size());
    if (offset < -30 || offset > 30)
        throw std::runtime_error("Invalid factory calibration record");
    return static_cast<int>(offset);
}
