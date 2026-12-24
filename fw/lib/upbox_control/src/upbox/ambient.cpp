// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/ambient.h"

#include <algorithm>
#include <cmath>

namespace upbox {

std::int32_t dew_point(std::int32_t temperature, std::int32_t humidity) {
  constexpr float kA = 17.62F, kB = 243.12F;  // Magnus over water, as in hw/calc/sensors.py
  const float t = static_cast<float>(temperature) / 10;
  const float g = std::log(static_cast<float>(std::max<std::int32_t>(humidity, 1)) / 1000) + kA * t / (kB + t);
  return static_cast<std::int32_t>(std::lround(10 * kB * g / (kA - g)));
}

bool AmbientReader::take(std::uint32_t now_ms) {
  AirReading r;
  if (!sht40::temperature(data_, r.temperature) || !sht40::humidity(data_ + 3, r.humidity)) return false;
  r.dew_point = dew_point(r.temperature, r.humidity);
  reading_ = r;
  known_ = true;
  read_ms_ = now_ms;
  return true;
}

bool AmbientReader::poll(std::uint32_t now_ms, bool may_start) {
  if (known_ && now_ms - read_ms_ >= kHoldMs) known_ = false;

  if (step_ == Step::kOff || step_ == Step::kReady || step_ == Step::kMeasuring) {
    if (now_ms - since_ms_ < wait_ms_) return false;
    if (step_ == Step::kOff) {
      if (!may_start) return false;
      port_.switch_on();
      step_ = Step::kSwitching;
      return true;
    }
    if (step_ == Step::kReady) {
      port_.measure();
      step_ = Step::kCommand;
    } else {
      port_.receive(data_);
      step_ = Step::kResult;
    }
    return false;
  }

  const AmbientPort::State s = port_.state();
  if (s == AmbientPort::State::kBusy) return step_ == Step::kSwitching;
  const bool ok = s == AmbientPort::State::kDone;
  if (ok && step_ == Step::kSwitching) {
    wait(now_ms, Step::kReady, kPowerUpMs);
  } else if (ok && step_ == Step::kCommand) {
    wait(now_ms, Step::kMeasuring, sht40::kMeasureMs);
  } else if (ok && step_ == Step::kResult && take(now_ms)) {
    wait(now_ms, Step::kReady, kPeriodMs);
  } else {
    // Unplugged, or disturbed while it was plugged in: start from the supply again.
    wait(now_ms, Step::kOff, kPeriodMs);
  }
  return false;
}

}  // namespace upbox
