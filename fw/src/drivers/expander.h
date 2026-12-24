// SPDX-License-Identifier: GPL-3.0-or-later
// TCA6416A. Its pins start as inputs, where the bias resistors hold every load off (IO-05). So far only the supply of
// the Ambient Sensor is switched.
#pragma once

#include "platform/i2c_bus.h"
#include "upbox_pins.h"

namespace upbox::expander {

constexpr std::uint8_t kOutputPort1 = 0x03;  // P10 to P17
constexpr std::uint8_t kConfiguration = 0x06;
constexpr std::uint8_t kConfigurationPort1 = 0x07;

// The expander keeps its outputs through a reset of the MCU. Waits for the bus, 60 ms at most.
inline bool release_outputs() {
  static constexpr std::uint8_t kAllInputs[2] = {0xFF, 0xFF};
  i2c::internal.write(pins::expander_base::kAddress, kConfiguration, 1, kAllInputs, sizeof kAllInputs);
  i2c::State s;
  while ((s = i2c::internal.state()) == i2c::State::kBusy) {
  }
  return s == i2c::State::kDone;
}

// Two transfers, the level before the direction. Both only start here. AMB_PWR_EN_N is on when low. The other pins of
// the port stay inputs, so their level does not matter yet.
inline void write_outputs() {
  static constexpr std::uint8_t kLow = 0x00;
  i2c::internal.write(pins::expander_base::kAddress, kOutputPort1, 1, &kLow, 1);
}
inline void connect_ambient_switch() {
  static_assert(pins::expander_base::kAmbPwrEnN >= 8);
  static constexpr std::uint8_t kInputs = 0xFF & ~(1U << (pins::expander_base::kAmbPwrEnN - 8));
  i2c::internal.write(pins::expander_base::kAddress, kConfigurationPort1, 1, &kInputs, 1);
}

}  // namespace upbox::expander
