// SPDX-License-Identifier: GPL-3.0-or-later
// The Ambient Sensor on its own I2C bus. The I/O expander on the internal bus switches its supply (REQ-SN).
#pragma once

#include "drivers/expander.h"
#include "platform/i2c_bus.h"
#include "upbox/ambient.h"

namespace upbox {

class AmbientSensorPort final : public AmbientPort {
 public:
  void switch_on() override {
    expander::set(pins::expander_base::kAmbPwrEnN, false);  // on when low
    expander::write_levels();
    step_ = Step::kLevel;
  }
  void measure() override {
    // After each switch_on(), so after each failure: plugging can look like a START to the bus, which then waits for
    // a STOP for ever. The pull-ups hang on the switched supply, so this has to come after it.
    if (step_ != Step::kSensor) i2c::ambient.start();
    step_ = Step::kSensor;
    i2c::ambient.send(sht40::kDevice, &sht40::kMeasure, 1);
  }
  void receive(std::uint8_t data[sht40::kResultSize]) override {
    i2c::ambient.receive(sht40::kDevice, data, sht40::kResultSize);
  }
  State state() override {
    const i2c::State s = step_ == Step::kSensor ? i2c::ambient.state() : i2c::internal.state();
    if (s == i2c::State::kBusy) return State::kBusy;
    if (s != i2c::State::kDone) return State::kFailed;
    if (step_ == Step::kLevel) {
      expander::write_directions();
      step_ = Step::kDirection;
      return State::kBusy;
    }
    return State::kDone;
  }

 private:
  enum class Step : std::uint8_t { kLevel, kDirection, kSensor };
  Step step_ = Step::kLevel;
};

}  // namespace upbox
