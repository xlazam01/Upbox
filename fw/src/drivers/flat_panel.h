// SPDX-License-Identifier: GPL-3.0-or-later
// The share of the servo in the supply of the Flat Panel Port, and its eFuse fault, on the I/O expander.
#pragma once

#include "drivers/expander.h"
#include "drivers/panel_supply.h"
#include "upbox/flat_panel.h"

namespace upbox {

class ServoSupply final : public PanelSupplyPort {
 public:
  void switch_on(bool on) override {
    panel_supply::for_servo = on;
    panel_supply::set();
    expander::write_levels();
    directions_next_ = true;
  }
  void read_fault() override {
    constexpr std::uint8_t kPort = pins::expander_base::kServoEfuseFlt >> 3;
    i2c::internal.read(pins::expander_base::kAddress, expander::kInputs + kPort, 1, &inputs_, 1);
  }
  State state() override {
    const i2c::State s = i2c::internal.state();
    if (s == i2c::State::kBusy) return State::kBusy;
    if (s != i2c::State::kDone) {
      directions_next_ = false;
      return State::kFailed;
    }
    if (!directions_next_) return State::kDone;
    directions_next_ = false;
    expander::write_directions();
    return State::kBusy;
  }
  bool fault() const override { return (inputs_ >> (pins::expander_base::kServoEfuseFlt & 7) & 1) == 0; }

 private:
  bool directions_next_ = false;
  std::uint8_t inputs_ = 0xFF;
};

}  // namespace upbox
