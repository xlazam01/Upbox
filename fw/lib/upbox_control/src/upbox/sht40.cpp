// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/sht40.h"

#include <algorithm>

namespace upbox::sht40 {

std::uint8_t checksum(std::uint8_t high, std::uint8_t low) {
  std::uint8_t crc = 0xFF;  // polynomial 0x31
  for (const std::uint8_t byte : {high, low}) {
    crc ^= byte;
    for (int bit = 0; bit < 8; ++bit) crc = static_cast<std::uint8_t>((crc & 0x80) != 0 ? crc << 1 ^ 0x31 : crc << 1);
  }
  return crc;
}

bool temperature(const std::uint8_t data[3], std::int32_t& tenths) {
  if (checksum(data[0], data[1]) != data[2]) return false;
  const std::int32_t raw = data[0] << 8 | data[1];
  tenths = (raw * 1750 + 32767) / 65535 - 450;  // -45 °C to 130 °C; the product is at most 1.2e8
  return true;
}

bool humidity(const std::uint8_t data[3], std::int32_t& tenths) {
  if (checksum(data[0], data[1]) != data[2]) return false;
  const std::int32_t raw = data[0] << 8 | data[1];
  // -6 % to 119 %, and the datasheet says to cut that to 0 to 100 %; the product is at most 8.2e7
  tenths = std::clamp<std::int32_t>((raw * 1250 + 32767) / 65535 - 60, 0, 1000);
  return true;
}

}  // namespace upbox::sht40
