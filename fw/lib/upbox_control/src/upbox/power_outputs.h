// SPDX-License-Identifier: GPL-3.0-or-later
// The Power Outputs of the Base Unit: which are on, at power-up and by command (FW-02, FW-03, FW-08), and their
// currents.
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
  // Voltage on the switch's current-sense resistor, averaged. False if it is not measured.
  virtual bool sense_uv(int output, std::int32_t& uv) const = 0;

 protected:
  ~PowerOutputPort() = default;
};

// Load current of a BTS7008 in mA: `uv` on 1.5 kOhm at 14800 A of load per A of sense current, times the gain
// `cal.po.n` in per mille (REQ-PO, PO-04).
constexpr std::int32_t load_ma(std::int32_t uv, std::int32_t gain) {
  return static_cast<std::int32_t>((std::int64_t{uv} * 148 * gain + 7500000) / 15000000);
}

class PowerOutputs {
 public:
  static constexpr int kCount = 3;  // 1 is the Host Output; 4 is on the Extension Module

  enum class State : std::uint8_t { kOff = 0, kOn = 1, kNotAvailable = 4 };  // as in `:60#`

  PowerOutputs(PowerOutputPort& port, const Settings& settings) : port_(port), settings_(settings) {}

  void start();  // once, after the settings were read

  // `powered`: 12 V reaches the switches.
  State state(int output, bool powered) const;
  // 0 while the output is off. False if there is no value: no 12 V, not measured, or the switch signals a fault.
  bool current_ma(int output, bool powered, std::int32_t& ma) const;
  // `force` switches a protected output off.
  protocol::Error set(int output, bool on, bool force, bool powered);

 private:
  // From here on the sense voltage is the switch's fault signal, not a load. PO-05 puts it above 2.9 V, and 9 A, the
  // highest trip level, at 0.95 V.
  static constexpr std::int32_t kFaultUv = 2000000;

  static constexpr std::uint8_t bit(int output) { return static_cast<std::uint8_t>(1U << (output - 1)); }

  PowerOutputPort& port_;
  const Settings& settings_;
  std::uint8_t on_ = 0;
};

}  // namespace upbox
