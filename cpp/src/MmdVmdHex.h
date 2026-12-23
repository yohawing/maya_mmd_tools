#pragma once

#include <array>
#include <cstddef>

// The caller checks the input length (two lowercase hex digits per output byte).
inline bool mmdDecodeVmdHex(const unsigned char* src, void* dest, std::size_t size)
{
    static const auto digits = [] {
        std::array<unsigned char, 256> table;
        table.fill(0xff);
        for (int i = 0; i < 10; ++i) table['0' + i] = i;
        for (int i = 0; i < 6; ++i) table['a' + i] = 10 + i;
        return table;
    }();
    auto* bytes = static_cast<unsigned char*>(dest);
    for (std::size_t i = 0; i < size; ++i) {
        const auto hi = digits[*src++];
        const auto lo = digits[*src++];
        if ((hi | lo) > 15) return false;
        bytes[i] = static_cast<unsigned char>(hi * 16 + lo);
    }
    return true;
}
