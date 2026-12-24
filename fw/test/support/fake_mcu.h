// SPDX-License-Identifier: GPL-3.0-or-later
// The temperature and the supply of the MCU. A test sets them.
#pragma once

#include "upbox/mcu.h"

struct FakeMcu : upbox::McuPort {
  bool temperature_known = true, supply_known = true;
  std::int32_t tenths = 412, mv = 3301;
  bool temperature(std::int32_t& value) const override {
    if (temperature_known) value = tenths;
    return temperature_known;
  }
  bool supply(std::int32_t& value) const override {
    if (supply_known) value = mv;
    return supply_known;
  }
};
