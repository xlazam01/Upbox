// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <cstdint>

namespace upbox {

// The MCU's internal reference in µV. `reference_cal` is the factory's 12-bit reading of it at VDDA = 3.0 V. It never
// changes, so the interrupt that reads the currents need not do this division.
constexpr std::uint32_t adc_reference_uv(std::uint16_t reference_cal) {
  return static_cast<std::uint32_t>(std::uint64_t{reference_cal} * 3000000 / 4095);  // the product needs 33 bits
}

// Voltage on an ADC channel in µV, from two sums over the same number of samples: of the channel, and of the internal
// reference. `reference_sum` is not 0.
constexpr std::int32_t adc_uv(std::uint32_t sum, std::uint32_t reference_sum, std::uint32_t reference_uv) {
  return static_cast<std::int32_t>(std::uint64_t{sum} * reference_uv / reference_sum);
}

}  // namespace upbox
