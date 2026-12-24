// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/input.h"

#include <algorithm>

namespace upbox {

std::int32_t input_ma(std::int16_t shunt, const InputCalibration& calibration, std::int32_t air) {
  // 2.5 uV per bit on 2.42 mOhm: R201 with its share of the current (REQ-IP, open point 15). A negative reading is
  // the offset of the INA226, because no current flows back out of the input.
  // At most 32767 * 25 * 11000 = 9.0e9, and 37.2e6 uA.
  const std::int64_t ua = std::int64_t{std::max<std::int16_t>(shunt, 0)} * 25 * calibration.gain / 242;

  // Copper temperature in mK. The square is at most 1.4e9 mA², times 10000 = 1.4e13. No copper gets warmer than
  // 150 °C, whatever `cal.in.heat` says, so the difference stays below 2e5 mK.
  const std::int64_t ma = ua / 1000;
  const std::int64_t copper = std::min<std::int64_t>(air * 100 + ma * ma * calibration.heat / 1000000, 150000);
  const std::int64_t warmer = copper - calibration.temp * 100;

  // 122 ppm/K. At most 37.2e6 * 1.9e5 * 122 = 8.7e14.
  return static_cast<std::int32_t>((ua + ua * warmer * 122 / 1000000000 + 500) / 1000);
}

bool sht40_temperature(const std::uint8_t data[3], std::int32_t& tenths) {
  std::uint8_t crc = 0xFF;  // polynomial 0x31 (SHT4x datasheet, checksum calculation)
  for (int i = 0; i < 2; ++i) {
    crc ^= data[i];
    for (int bit = 0; bit < 8; ++bit) crc = static_cast<std::uint8_t>((crc & 0x80) != 0 ? crc << 1 ^ 0x31 : crc << 1);
  }
  if (crc != data[2]) return false;
  const std::int32_t raw = data[0] << 8 | data[1];
  tenths = (raw * 1750 + 32767) / 65535 - 450;  // -45 °C to 130 °C; the product is at most 1.2e8
  return true;
}

bool InputMeter::read(std::int32_t& mv, std::int32_t& ma) const {
  InputSample sample;
  if (!port_.input(sample)) return false;
  const InputCalibration calibration{settings_.value(Key::cal_in_gain), settings_.value(Key::cal_in_heat),
                                     settings_.value(Key::cal_in_temp)};
  std::int32_t air;
  if (!port_.inside_air(air)) air = calibration.temp;
  mv = input_mv(sample.bus);
  ma = input_ma(sample.shunt, calibration, air);
  return true;
}

}  // namespace upbox
