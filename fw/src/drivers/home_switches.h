// SPDX-License-Identifier: GPL-3.0-or-later
// The HOME pins of Stepper Channels 1 and 2 (ST-07): pulled up outside the MCU, with a filter of 0.2 ms (calculated).
#pragma once

#include "platform/gpio.h"
#include "upbox/home_switch.h"

namespace upbox {

class HomeSwitches final : public HomeSwitchPort {
 public:
  void start() {
    gpio::configure(pins::kHome1, GPIO_MODE_INPUT);
    gpio::configure(pins::kHome2, GPIO_MODE_INPUT);
  }
  bool high(int channel) const override { return gpio::read(channel == 1 ? pins::kHome1 : pins::kHome2); }
};

}  // namespace upbox
