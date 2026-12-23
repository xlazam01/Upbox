// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <cstdint>

namespace upbox {

// Voltage on an ADC channel in µV, from two sums over the same number of samples: of the channel, and of the MCU's
// internal reference. `reference_cal` is the factory's 12-bit reading of that reference at VDDA = 3.0 V.
// `reference_sum` is not 0.
constexpr std::int32_t adc_uv(std::uint32_t sum, std::uint32_t reference_sum, std::uint16_t reference_cal) {
  const std::uint64_t reference_uv = std::uint64_t{reference_cal} * 3000000 / 4095;  // the product needs 33 bits
  return static_cast<std::int32_t>(sum * reference_uv / reference_sum);
}

}  // namespace upbox
