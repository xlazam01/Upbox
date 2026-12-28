// SPDX-License-Identifier: GPL-3.0-or-later
// TCA6416A. Its pins start as inputs, where the bias resistors hold every load off (IO-05). The first switching of a
// supply makes its pins outputs. It has six users (the supplies of the Ambient Sensor, the light, the servo, the motors
// and the fan, and the status LEDs), and each writes the pins of all as they are to be.
#pragma once

#include "platform/i2c_bus.h"
#include "upbox_pins.h"

namespace upbox::expander {

constexpr std::uint8_t kInputs = 0x00;
constexpr std::uint8_t kOutputs = 0x02;  // each is a pair of registers: P00 to P07, then P10 to P17
constexpr std::uint8_t kConfiguration = 0x06;

// Every reset of the MCU also resets the expander, whose RESET is tied to NRST (IO-04), so after one all pins are inputs
// already. This is for the way into the bootloader (FW-07), and in case that reset did not reach the expander. Waits for
// the bus, 60 ms at most.
inline bool release_outputs() {
  static constexpr std::uint8_t kAllInputs[2] = {0xFF, 0xFF};
  i2c::internal.write(pins::expander_base::kAddress, kConfiguration, 1, kAllInputs, sizeof kAllInputs);
  i2c::State s;
  while ((s = i2c::internal.state()) == i2c::State::kBusy) {
  }
  return s == i2c::State::kDone;
}

// What the outputs are to be, and which pins are inputs. Changed only while no transfer of them runs.
inline std::uint8_t levels[2] = {0x00, 0x00};
inline std::uint8_t inputs[2] = {0xFF, 0xFF};

// Before a write_levels(), which start only here, as write_directions() does. The level goes before the direction, so
// that no pin shows the wrong one.
inline void set(std::uint8_t pin, bool high) {
  const auto bit = static_cast<std::uint8_t>(1U << (pin & 7));
  std::uint8_t& level = levels[pin >> 3];
  level = static_cast<std::uint8_t>(high ? level | bit : level & ~bit);
  inputs[pin >> 3] = static_cast<std::uint8_t>(inputs[pin >> 3] & ~bit);
}
inline void write_levels() { i2c::internal.write(pins::expander_base::kAddress, kOutputs, 1, levels, sizeof levels); }
inline void write_directions() {
  i2c::internal.write(pins::expander_base::kAddress, kConfiguration, 1, inputs, sizeof inputs);
}

}  // namespace upbox::expander
