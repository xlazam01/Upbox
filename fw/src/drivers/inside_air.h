// SPDX-License-Identifier: GPL-3.0-or-later
// The SHT40 inside the box (REQ-SN, SN-15). So far only its temperature, for the correction of the input current.
#pragma once

#include "platform/i2c_bus.h"
#include "upbox/input.h"

namespace upbox {

class InsideAir {
 public:
  bool temperature(std::int32_t& tenths) const {
    if (known_) tenths = tenths_;
    return known_;
  }

  bool on_bus() const { return step_ == Step::kCommand || step_ == Step::kResult; }

  // True while it uses the bus, which is free while the sensor measures. `may_start`: nobody else is using it.
  bool poll(std::uint32_t now_ms, bool may_start) {
    if (on_bus()) {
      const i2c::State s = i2c::state();
      if (s == i2c::State::kBusy) return true;
      const bool ok = s == i2c::State::kDone;
      if (step_ == Step::kCommand && ok) {
        wait(now_ms, Step::kMeasuring, kMeasureMs);
      } else {
        known_ = ok && sht40_temperature(data_, tenths_);
        wait(now_ms, Step::kIdle, kPeriodMs);
      }
    } else if (may_start && now_ms - since_ms_ >= wait_ms_) {
      if (step_ == Step::kIdle) {
        i2c::send(kDevice, &kMeasure, 1);
        step_ = Step::kCommand;
      } else {
        i2c::receive(kDevice, data_, sizeof data_);
        step_ = Step::kResult;
      }
      return true;
    }
    return false;
  }

 private:
  static constexpr std::uint8_t kDevice = 0x44;
  static constexpr std::uint8_t kMeasure = 0xFD;       // temperature and humidity, high precision
  static constexpr std::uint32_t kMeasureMs = 10;      // 8.3 ms at most, and a tick can be 1 ms short
  static constexpr std::uint32_t kPeriodMs = 5000;     // the box warms up over minutes

  enum class Step : std::uint8_t { kIdle, kCommand, kMeasuring, kResult };

  void wait(std::uint32_t now_ms, Step step, std::uint32_t ms) {
    step_ = step;
    since_ms_ = now_ms;
    wait_ms_ = ms;
  }

  std::uint8_t data_[6] = {};  // temperature and humidity, each with its checksum
  Step step_ = Step::kIdle;
  bool known_ = false;
  std::int32_t tenths_ = 0;
  std::uint32_t since_ms_ = 0;
  std::uint32_t wait_ms_ = 0;
};

}  // namespace upbox
