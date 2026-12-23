// SPDX-License-Identifier: GPL-3.0-or-later
// The Power Outputs of the Base Unit: which are on, at power-up and by command (FW-02, FW-03, FW-08).
#pragma once

#include <cstdint>

#include "upbox/frame.h"
#include "upbox/settings.h"

namespace upbox {

// The switches, and a memory that lasts through every reset but not through a power-on. In a mask, bit 0 is
// Power Output 1.
class PowerOutputPort {
 public:
  virtual void write(std::uint8_t on) = 0;              // sets the switches and remembers them
  virtual bool remembered(std::uint8_t& on) const = 0;  // the last write() before the reset; false after a power-on

 protected:
  ~PowerOutputPort() = default;
};

class PowerOutputs {
 public:
  static constexpr int kCount = 3;  // 1 is the Host Output; 4 is on the Extension Module

  enum class State : std::uint8_t { kOff = 0, kOn = 1, kNotAvailable = 4 };  // as in `:60#`

  PowerOutputs(PowerOutputPort& port, const Settings& settings) : port_(port), settings_(settings) {}

  void start();  // once, after the settings were read

  // `powered`: 12 V reaches the switches.
  State state(int output, bool powered) const;
  // `force` switches a protected output off.
  protocol::Error set(int output, bool on, bool force, bool powered);

 private:
  static constexpr std::uint8_t bit(int output) { return static_cast<std::uint8_t>(1U << (output - 1)); }

  PowerOutputPort& port_;
  const Settings& settings_;
  std::uint8_t on_ = 0;
};

}  // namespace upbox
