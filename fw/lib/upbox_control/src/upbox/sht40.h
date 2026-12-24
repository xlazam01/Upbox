// SPDX-License-Identifier: GPL-3.0-or-later
// The SHT40 temperature and humidity sensor (SHT4x datasheet): one inside the box, one is the Ambient Sensor.
#pragma once

#include <cstdint>

namespace upbox::sht40 {

constexpr std::uint8_t kDevice = 0x44;
constexpr std::uint8_t kMeasure = 0xFD;     // temperature and humidity, high precision
constexpr std::uint32_t kMeasureMs = 10;    // 8.3 ms at most, and a tick can be 1 ms short
constexpr std::uint8_t kResultSize = 6;     // temperature and humidity, two bytes and a checksum each

std::uint8_t checksum(std::uint8_t high, std::uint8_t low);

// In 0.1 °C and 0.1 %, from two bytes and their checksum. False if that is wrong; then the result does not change.
bool temperature(const std::uint8_t data[3], std::int32_t& tenths);
bool humidity(const std::uint8_t data[3], std::int32_t& tenths);

}  // namespace upbox::sht40
