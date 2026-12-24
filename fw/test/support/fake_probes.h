// SPDX-License-Identifier: GPL-3.0-or-later
// The inputs of the Dew Probes. A test sets the samples; nothing is plugged in at first.
#pragma once

#include "upbox/dew_probe.h"

struct FakeProbes : upbox::ProbePort {
  static constexpr upbox::ProbeSample kOpen{16364, 16360, 16380};  // as measured on the prototype
  bool measured = true;
  upbox::ProbeSample samples[2] = {kOpen, kOpen};
  void set(int probe, std::uint16_t code) { samples[probe - 1] = {code, code, code}; }
  bool probe(int probe, upbox::ProbeSample& sample) const override {
    if (measured) sample = samples[probe - 1];
    return measured;
  }
};
