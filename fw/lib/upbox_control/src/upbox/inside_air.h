// SPDX-License-Identifier: GPL-3.0-or-later
// The air inside the box, from an SHT40 on the internal I2C bus (REQ-SN, SN-15).
#pragma once

#include <cstdint>

#include "upbox/sht40.h"

namespace upbox {

struct InsideAir {
  std::int32_t temperature;  // 0.1 °C
  std::int32_t humidity;     // 0.1 %
};

// Each call starts a transfer, and state() tells how it goes.
class InsideAirPort {
 public:
  enum class State : std::uint8_t { kDone, kBusy, kFailed };
  virtual void measure() = 0;
  virtual void receive(std::uint8_t data[sht40::kResultSize]) = 0;  // the data must stay until the end
  virtual State state() = 0;

 protected:
  ~InsideAirPort() = default;
};

class InsideAirReader {
 public:
  explicit InsideAirReader(InsideAirPort& port) : port_(port) {}

  // False if the last attempt to read the sensor failed, or none was made yet.
  bool read(InsideAir& air) const {
    if (known_) air = air_;
    return known_;
  }

  bool on_bus() const { return step_ == Step::kCommand || step_ == Step::kResult; }

  // True while it uses the bus, which is free while the sensor measures. `may_start`: nobody else is using it.
  bool poll(std::uint32_t now_ms, bool may_start) {
    if (on_bus()) {
      const InsideAirPort::State s = port_.state();
      if (s == InsideAirPort::State::kBusy) return true;
      const bool ok = s == InsideAirPort::State::kDone;
      if (step_ == Step::kCommand && ok) {
        wait(now_ms, Step::kMeasuring, sht40::kMeasureMs);
      } else {
        known_ = ok && sht40::temperature(data_, air_.temperature) && sht40::humidity(data_ + 3, air_.humidity);
        wait(now_ms, Step::kIdle, kPeriodMs);
      }
    } else if (may_start && now_ms - since_ms_ >= wait_ms_) {
      if (step_ == Step::kIdle) {
        port_.measure();
        step_ = Step::kCommand;
      } else {
        port_.receive(data_);
        step_ = Step::kResult;
      }
      return true;
    }
    return false;
  }

 private:
  static constexpr std::uint32_t kPeriodMs = 5000;  // the box warms up over minutes

  enum class Step : std::uint8_t { kIdle, kCommand, kMeasuring, kResult };

  void wait(std::uint32_t now_ms, Step step, std::uint32_t ms) {
    step_ = step;
    since_ms_ = now_ms;
    wait_ms_ = ms;
  }

  InsideAirPort& port_;
  std::uint8_t data_[sht40::kResultSize] = {};
  Step step_ = Step::kIdle;
  bool known_ = false;
  InsideAir air_ = {};
  std::uint32_t since_ms_ = 0;
  std::uint32_t wait_ms_ = 0;
};

}  // namespace upbox
