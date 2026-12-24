// SPDX-License-Identifier: GPL-3.0-or-later
// The Dew Probes: 10 kOhm NTCs with B = 3950, each on a 10 kOhm pull-up to the reference of the ADC (REQ-SN).
#pragma once

#include <cstdint>

namespace upbox {

// Voltage at a probe in readings about a second apart, as a part of the reference: 0 is a short, kFullScale an open input.
struct ProbeSample {
  static constexpr std::int32_t kFullScale = 16384;
  std::uint16_t mean, lowest, highest;
};

class ProbePort {
 public:
  // False if it is not measured. `probe` counts from 1.
  virtual bool probe(int probe, ProbeSample& sample) const = 0;

 protected:
  ~ProbePort() = default;
};

// In 0.1 °C. False without a probe: colder than -40 °C means open, hotter than 125 °C shorted (SN-09). One such value
// is enough, because the mean of a probe that is being plugged in or out would look like a temperature. Also false if
// the readings differ by more than 2 °C: the input still settles after a plug. So the mean is never off by more than 1.
bool probe_temperature(const ProbeSample& sample, std::int32_t& tenths);

}  // namespace upbox
