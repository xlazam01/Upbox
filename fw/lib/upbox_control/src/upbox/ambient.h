// SPDX-License-Identifier: GPL-3.0-or-later
// The Ambient Sensor: an SHT40 on a cable, which can be plugged in and out at any time (REQ-SN).
#pragma once

#include <cstdint>

#include "upbox/sht40.h"

namespace upbox {

struct AirReading {
  std::int32_t temperature;  // 0.1 °C
  std::int32_t humidity;     // 0.1 %
  std::int32_t dew_point;    // 0.1 °C
};

// Over water, as the SHT40 defines its humidity. In 0.1 °C and 0.1 %. Dry air has no dew point, so 0 % counts as the
// smallest step, 0.1 %.
std::int32_t dew_point(std::int32_t temperature, std::int32_t humidity);

// Each call starts something, and state() tells how it goes.
class AmbientPort {
 public:
  enum class State : std::uint8_t { kDone, kBusy, kFailed };
  virtual void switch_on() = 0;  // the supply of the sensor, over the internal I2C bus; also when it is on already
  virtual void measure() = 0;
  virtual void receive(std::uint8_t data[sht40::kResultSize]) = 0;  // the data must stay until the end
  virtual State state() = 0;

 protected:
  ~AmbientPort() = default;
};

class AmbientReader {
 public:
  explicit AmbientReader(AmbientPort& port) : port_(port) {}

  // False if there is no sensor, or none answered yet.
  bool read(AirReading& reading) const {
    if (known_) reading = reading_;
    return known_;
  }
  // The same, with the age of the reading.
  bool read(AirReading& reading, std::uint32_t now_ms, std::uint32_t& age_ms) const {
    age_ms = now_ms - read_ms_;
    return read(reading);
  }

  // True while it uses the internal I2C bus. `may_start`: nobody else is using that. The sensor has its own bus.
  bool poll(std::uint32_t now_ms, bool may_start);

 private:
  static constexpr std::uint32_t kPeriodMs = 5000;   // also between the attempts to find a sensor
  static constexpr std::uint32_t kPowerUpMs = 10;    // the sensor needs 1 ms, its supply less
  static constexpr std::uint32_t kHoldMs = 15000;    // one or two bad readings on a long cable do not show

  enum class Step : std::uint8_t { kOff, kSwitching, kReady, kCommand, kMeasuring, kResult };

  void wait(std::uint32_t now_ms, Step step, std::uint32_t ms) {
    step_ = step;
    since_ms_ = now_ms;
    wait_ms_ = ms;
  }
  bool take(std::uint32_t now_ms);

  AmbientPort& port_;
  std::uint8_t data_[sht40::kResultSize] = {};
  Step step_ = Step::kOff;
  AirReading reading_ = {};
  bool known_ = false;
  std::uint32_t read_ms_ = 0;
  std::uint32_t since_ms_ = 0;
  std::uint32_t wait_ms_ = 0;
};

}  // namespace upbox
