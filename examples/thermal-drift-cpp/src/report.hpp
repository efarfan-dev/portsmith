#pragma once
#include "packet_reader.hpp"
#include <iosfwd>
#include <map>

struct Reading {
    int current;
    int minimum;
    int maximum;
    unsigned count;
};
using Readings = std::map<std::string, Reading>;

Readings summarize(const std::vector<Packet>& packets, int offset);
void write_report(std::ostream& out, const Readings& readings);
