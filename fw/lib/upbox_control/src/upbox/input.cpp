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

bool InputMeter::read(std::int32_t& mv, std::int32_t& ma) const {
  InputSample sample;
  if (!port_.input(sample)) return false;
  mv = input_mv(sample.bus);
  ma = current(sample.shunt);
  return true;
}

std::int32_t InputMeter::current(std::int16_t shunt) const {
  const InputCalibration calibration{settings_.value(Key::cal_in_gain), settings_.value(Key::cal_in_heat),
                                     settings_.value(Key::cal_in_temp)};
  std::int32_t air;
  if (!port_.inside_air(air)) air = calibration.temp;
  return input_ma(shunt, calibration, air);
}

}  // namespace upbox
