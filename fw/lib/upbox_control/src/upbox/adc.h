// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <cstddef>
#include <cstdint>

namespace upbox {

// The scan of the output currents, 92 us each: the ring holds 44 ms, and the fast check takes the newest 1.1 ms.
constexpr std::size_t kAdcScans = 478, kAdcNewest = 12;
constexpr std::size_t kAdcSamples = 4;  // summed in one value of a scan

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

// The same value as adc_uv(), to the last µV, for many channels against one sum of the reference, and without 64 bits: for
// the interrupt. A division in 64 bits takes some 600 cycles there.
class AdcRatio {
 public:
  constexpr AdcRatio() = default;
  // Both sums are over kAdcNewest scans.
  constexpr AdcRatio(std::uint32_t reference_sum, std::uint32_t reference_uv)
      : reference_sum_(reference_sum), reference_uv_(reference_uv) {
    if (reference_sum < kLeast || reference_sum > kMost || reference_uv >= 1U << 21) return;  // uv() then divides
    inverse_ = 0x80000000U / reference_sum;               // 10925 to 43690
    scale_ = (reference_uv >> 5) * inverse_ >> 18;        // µV per step, times 256. 65535 * 43690 = 2.9e9
  }

  // `sum` is at most kMost.
  constexpr std::int32_t uv(std::uint32_t sum) const {
    if (inverse_ == 0) return adc_uv(sum, reference_sum_, reference_uv_);
    // A first value, up to 5000 too low because `scale_` is rounded down, at most 196560 * 10922 = 2.1e9. What is left of
    // the dividend tells by how much. The two products of `rest` pass 32 bits, but their difference does not: at most
    // 5000 * 196560 = 9.8e8. So it is right also when both wrap.
    std::uint32_t uv = sum * scale_ >> 8;
    std::uint32_t rest = sum * reference_uv_ - uv * reference_sum_;
    const std::uint32_t more = (rest >> 14) * inverse_ >> 17;  // 6.0e4 * 43690 = 2.6e9; at most 2 too low
    uv += more;
    for (rest -= more * reference_sum_; rest >= reference_sum_; rest -= reference_sum_) ++uv;
    return static_cast<std::int32_t>(uv);
  }

 private:
  static constexpr std::uint32_t kLeast = 4096 * kAdcNewest;   // VREFINT reads 5400 or more at 3.6 V
  static constexpr std::uint32_t kMost = 16380 * kAdcNewest;  // 196560
  std::uint32_t reference_sum_ = 1;
  std::uint32_t reference_uv_ = 0;
  std::uint32_t inverse_ = 0;
  std::uint32_t scale_ = 0;
};

// For single results, also with 32 bits: µV per step of a 14-bit result, times 256. `reference_sum` over `scans` results of
// the reference, at least 4096 each on average: VREFINT reads 5400 or more at 3.6 V.
constexpr std::uint32_t adc_scale(std::uint32_t reference_sum, std::uint32_t scans, std::uint32_t reference_uv) {
  return (reference_uv << 8) / (reference_sum / scans);  // at most 1.24e6 * 256 = 3.2e8, and 77500
}
constexpr std::int32_t adc_scaled_uv(std::uint16_t code, std::uint32_t scale) {
  return static_cast<std::int32_t>(code * scale >> 8);  // at most 16380 * 77500 = 1.27e9
}

// The supply of the ADC in mV, from the sum of `samples` 12-bit readings of the internal reference. `reference_sum` is
// not 0.
constexpr std::int32_t adc_supply_mv(std::uint32_t reference_sum, std::uint32_t samples, std::uint32_t reference_uv) {
  const std::uint64_t part = std::uint64_t{reference_sum} * 1000;
  // At most 3.0e6 * 4095 * 1912 = 2.3e13.
  return static_cast<std::int32_t>((std::uint64_t{reference_uv} * 4095 * samples + part / 2) / part);
}

}  // namespace upbox
