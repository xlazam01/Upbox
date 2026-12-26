// SPDX-License-Identifier: GPL-3.0-or-later
// The measurement of the 12 V input. A test sets the registers.
#pragma once

#include "upbox/input.h"

struct FakeInput : upbox::InputPort {
  bool measured = true;
  upbox::InputSample sample{968, 9600};  // 1 A at 12 V
  const std::uint32_t* clock = nullptr;  // measured in every millisecond of it
  bool air_known = true;
  std::int32_t air = 250;
  bool input(upbox::InputSample& s) const override {
    if (measured) s = sample;
    if (clock != nullptr) s.at_ms = *clock;
    return measured;
  }
  // On the box some 7 ms apart.
  bool shunt(upbox::ShuntReading& r) const override {
    if (measured) r = {sample.shunt, clock != nullptr ? *clock / 7 * 7 : 0};
    return measured;
  }
  bool inside_air(std::int32_t& tenths) const override {
    if (air_known) tenths = air;
    return air_known;
  }
};
