// SPDX-License-Identifier: GPL-3.0-or-later
// The switches of the Power Outputs. A test keeps the object through a reset and calls power_on() for a power cut.
#pragma once

#include "upbox/power_outputs.h"

struct FakeOutputs : upbox::PowerOutputPort {
  std::uint8_t on = 0;
  bool valid = false;
  bool host_dropped = false;  // the Host Output was switched off at some moment
  std::int32_t uv[3] = {-1, -1, -1};  // sense voltages, -1: not measured
  void power_on() { on = 0, valid = false; }
  void write(std::uint8_t mask) override {
    on = mask, valid = true;
    if ((mask & 1) == 0) host_dropped = true;
  }
  bool remembered(std::uint8_t& mask) const override {
    if (valid) mask = on;
    return valid;
  }
  bool sense_uv(int output, std::int32_t& value) const override {
    value = uv[output - 1];
    return value >= 0;
  }
};
