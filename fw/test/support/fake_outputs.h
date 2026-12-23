// SPDX-License-Identifier: GPL-3.0-or-later
// The switches of the Power Outputs. A test keeps the object through a reset and calls power_on() for a power cut.
#pragma once

#include "upbox/power_outputs.h"

struct FakeOutputs : upbox::PowerOutputPort {
  std::uint8_t on = 0;
  std::uint16_t memory = 0;
  bool valid = false;
  bool host_dropped = false;  // the Host Output was switched off at some moment
  std::int32_t uv[3] = {-1, -1, -1};  // sense voltages, -1: not measured
  std::int32_t peak_uv[3] = {-1, -1, -1};  // the highest sample, -1: the same as `uv`
  int locks = 0;
  void power_on() { on = 0, valid = false; }
  void write(std::uint8_t mask) override {
    on = mask;
    if ((mask & 1) == 0) host_dropped = true;
  }
  void remember(std::uint16_t state) override { memory = state, valid = true; }
  bool remembered(std::uint16_t& state) const override {
    if (valid) state = memory;
    return valid;
  }
  bool sense_uv(int output, std::int32_t& value) const override {
    value = uv[output - 1];
    return value >= 0;
  }
  bool sense_now_uv(int output, std::int32_t& value) const override { return sense_uv(output, value); }
  bool sense_peak_uv(int output, std::int32_t& value) const override {
    if (peak_uv[output - 1] < 0) return sense_uv(output, value);
    value = peak_uv[output - 1];
    return true;
  }
  void lock() override { ++locks; }
  void unlock() override { --locks; }
};
