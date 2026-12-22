// SPDX-License-Identifier: GPL-3.0-or-later
// TCA6416A. So far only its reset state: all pins inputs, where the bias resistors hold every load off (IO-05).
#pragma once

#include "platform/i2c_bus.h"
#include "upbox_pins.h"

namespace upbox::expander {

// The expander keeps its outputs through a reset of the MCU. Waits for the bus, 60 ms at most.
inline bool release_outputs() {
  static constexpr std::uint8_t kAllInputs[2] = {0xFF, 0xFF};
  static constexpr std::uint8_t kConfiguration = 0x06;
  i2c::write(pins::expander_base::kAddress, kConfiguration, 1, kAllInputs, sizeof kAllInputs);
  i2c::State s;
  while ((s = i2c::state()) == i2c::State::kBusy) {
  }
  return s == i2c::State::kDone;
}

}  // namespace upbox::expander
