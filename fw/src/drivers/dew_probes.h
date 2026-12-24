// SPDX-License-Identifier: GPL-3.0-or-later
// The two Dew Probes of the Base Unit on the ADC scan. Their pull-ups hang on VREF+, so the reading is a part of the
// reference, whatever its voltage is.
#pragma once

#include "drivers/adc_scan.h"
#include "upbox/dew_probe.h"

namespace upbox {

class DewProbeInputs final : public ProbePort {
 public:
  bool probe(int probe, ProbeSample& sample) const override {
    static_assert(ProbeSample::kFullScale == adc_scan::kFullScale);
    return adc_scan::read_probe(probe, sample.mean, sample.lowest, sample.highest);
  }
};

}  // namespace upbox
