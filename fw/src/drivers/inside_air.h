// SPDX-License-Identifier: GPL-3.0-or-later
// The SHT40 inside the box, on the internal I2C bus.
#pragma once

#include "platform/i2c_bus.h"
#include "upbox/inside_air.h"

namespace upbox {

class InsideAirSensorPort final : public InsideAirPort {
 public:
  void measure() override { i2c::internal.send(sht40::kDevice, &sht40::kMeasure, 1); }
  void receive(std::uint8_t data[sht40::kResultSize]) override {
    i2c::internal.receive(sht40::kDevice, data, sht40::kResultSize);
  }
  State state() override {
    const i2c::State s = i2c::internal.state();
    return s == i2c::State::kBusy ? State::kBusy : s == i2c::State::kDone ? State::kDone : State::kFailed;
  }
};

}  // namespace upbox
