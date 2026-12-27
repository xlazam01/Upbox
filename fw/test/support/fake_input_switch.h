// SPDX-License-Identifier: GPL-3.0-or-later
// The switch of the 12 V input. A test keeps the object through a reset and calls power_on() for a power cut.
#pragma once

#include "upbox/input_guard.h"

struct FakeInputSwitch : upbox::InputSwitchPort {
  bool off = false;
  bool memory = false;
  void power_on() { off = memory = false; }
  void switch_off(bool o) override { off = o; }
  void remember(bool latched) override { memory = latched; }
  bool remembered() const override { return memory; }
};
