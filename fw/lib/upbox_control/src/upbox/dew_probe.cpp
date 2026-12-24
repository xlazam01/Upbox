// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/dew_probe.h"

#include <cmath>

namespace upbox {

namespace {
// The same formula as in hw/calc/sensors.py, with the resistance over that at 25 °C, which is also that of the pull-up.
float celsius(std::uint16_t code) {
  const float ratio = static_cast<float>(code) / static_cast<float>(ProbeSample::kFullScale - code);
  return 1 / (1 / 298.15F + std::log(ratio) / 3950) - 273.15F;
}
}  // namespace

bool probe_temperature(const ProbeSample& sample, std::int32_t& tenths) {
  constexpr std::uint16_t kHottest = 568;    // 125 °C
  constexpr std::uint16_t kColdest = 15986;  // -40 °C
  if (sample.lowest < kHottest || sample.highest > kColdest) return false;

  if (celsius(sample.lowest) - celsius(sample.highest) > 2) return false;  // a hotter probe has the lower voltage
  tenths = static_cast<std::int32_t>(std::lround(10 * celsius(sample.mean)));
  return true;
}

}  // namespace upbox
