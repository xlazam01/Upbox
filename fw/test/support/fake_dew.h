// SPDX-License-Identifier: GPL-3.0-or-later
// The switches of the Dew Channels. A test keeps the object through a reset and calls power_on() for a power cut.
#pragma once

#include "upbox/dew_channels.h"

struct FakeDew : upbox::DewChannelPort {
  std::uint8_t on = 0;
  std::uint32_t memory = 0;
  bool valid = false;
  std::uint8_t cut = 0;
  std::int32_t uv[kCount] = {-1, -1};  // sense voltages while on, -1: not measured
  int locks = 0;
  int wrong = 0;  // measured while it was off
  void power_on() { on = 0, valid = false, cut = 0; }
  void load(int channel, std::int32_t ma) { uv[channel - 1] = ma * 15000 / 148 + 1; }  // at most 21 A
  void write(std::uint8_t mask) override { on = mask; }
  void remember(std::uint32_t state) override { memory = state, valid = true; }
  bool remembered(std::uint32_t& state) const override {
    if (valid) state = memory;
    return valid;
  }
  void remember_cut(std::uint8_t c) override { cut = c; }
  std::uint8_t remembered_cut() const override { return cut; }
  bool sense_uv(std::uint8_t channels, std::int32_t (&value)[kCount]) override {
    if ((channels & ~on) != 0) ++wrong;
    for (int i = 0; i < kCount; ++i) {
      if ((channels >> i & 1) != 0 && uv[i] < 0) return false;
      value[i] = uv[i];
    }
    return true;
  }
  void lock() override { ++locks; }
  void unlock() override { --locks; }
};
