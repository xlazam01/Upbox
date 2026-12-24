// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/dew_probe.h"

#include <cmath>

namespace upbox {

bool probe_temperature(const ProbeSample& sample, std::int32_t& tenths) {
  constexpr std::uint16_t kHottest = 568;    // 125 °C
  constexpr std::uint16_t kColdest = 15986;  // -40 °C
  if (sample.lowest < kHottest || sample.highest > kColdest) return false;

  // Resistance over that at 25 °C, which is also that of the pull-up. The same formula as in hw/calc/sensors.py.
  const float ratio = static_cast<float>(sample.mean) / static_cast<float>(ProbeSample::kFullScale - sample.mean);
  const float kelvin = 1 / (1 / 298.15F + std::log(ratio) / 3950);
  tenths = static_cast<std::int32_t>(std::lround(10 * (kelvin - 273.15F)));
  return true;
}

}  // namespace upbox
