// SPDX-License-Identifier: GPL-3.0-or-later
// The two status LEDs on the I/O expander (REQ-IO). Each hangs between +3V3 and its pin, so it is lit when low.
#pragma once

#include "drivers/expander.h"
#include "upbox/status_leds.h"

namespace upbox {

class StatusLedPins final : public LedPort {
 public:
  void show(bool green, bool red) override {
    expander::set(pins::expander_base::kLedStatusGrn, !green);
    expander::set(pins::expander_base::kLedStatusRed, !red);
    expander::write_levels();
    directions_next_ = true;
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

 private:
  bool directions_next_ = false;
};

}  // namespace upbox
