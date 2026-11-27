#include "calibration.hpp"
#include "packet_reader.hpp"
#include "report.hpp"
#include <exception>
#include <fstream>
#include <iostream>
#include <stdexcept>

int main(int argc, char** argv) {
    if (argc != 2 && argc != 3) {
        std::cerr << "Usage: thermal_drift PACKETS [FACTORY_CALIBRATION]\n";
        return 2;
    }
    try {
        std::ifstream input(argv[1]);
        if (!input) throw std::runtime_error("Cannot open packet file");
        const auto packets = read_packets(input);
        const int offset = argc == 3 ? read_offset(argv[2]) : 0;
        write_report(std::cout, summarize(packets, offset));
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
