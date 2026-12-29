// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/input_guard.h"

#include <algorithm>

namespace upbox {

void InputGuard::start(bool safe_mode) {
  safe_mode_ = safe_mode;
  latched_ = port_.remembered();
  apply();
  if (!safe_mode_) trip_.load();
}

void InputGuard::poll(std::uint32_t now_ms, bool powered) {
  if (safe_mode_) return;
  watch_voltage(now_ms);
  watch_current(now_ms, powered);
  if (starting_ && (powered || start_.update(true, now_ms, kStartMs))) starting_ = false;
}

int InputGuard::mean_ms(int pwm_hz) {
  const int periods = std::max(1, (pwm_hz + 2) / 5);
  return (1000 * periods + pwm_hz / 2) / pwm_hz;
}

void InputGuard::watch_current(std::uint32_t now_ms, bool powered) {
  new_mean_ = false;
  ShuntReading reading;
  const bool fresh = input_.shunt(reading) && !(read_ && reading.at_ms == read_ms_);
  const std::uint32_t step = fresh && read_ ? std::min(reading.at_ms - read_ms_, kStepMs) : 1;
  if (fresh) {
    read_ = true;
    read_ms_ = reading.at_ms;
  }
  const std::int32_t pwm_hz = settings_.value(Key::dew_pwm_hz);
  if (pwm_hz != pwm_hz_) {
    pwm_hz_ = pwm_hz;
    mean_ = mean_ms(pwm_hz);
    return forget_current();
  }
  if (!powered || latched_ || held_) return forget_current();
  if (!fresh) {
    if (now_ms - read_ms_ >= kSilentMs) forget_current();
    return;
  }

  // A reading stands for the time since the one before, so one that is late does not shift the mean.
  for (std::uint32_t i = 0; i < step; ++i) {
    if (count_ < mean_) {
      ++count_;
    } else {
      sum_ -= values_[next_];
    }
    values_[next_] = reading.value;
    sum_ += reading.value;
    if (++next_ == mean_) next_ = 0;
  }
  if (count_ < mean_) return;

  const std::int32_t ma = meter_.current(static_cast<std::int16_t>(sum_ / mean_));
  warning_ = ma > settings_.value(Key::in_warn_ma);
  new_mean_ = true;
  mean_ma_ = ma;
  step_ms_ = step;
  if (ma <= settings_.value(Key::in_trip_ma)) {
    over_ms_ = 0;
    return;
  }
  over_ms_ += step;
  if (over_ms_ >= kLatchMs) latch(ma);
}

// What was measured before a gap says nothing about the time after it.
void InputGuard::forget_current() {
  sum_ = 0;
  count_ = next_ = 0;
  over_ms_ = 0;
  warning_ = new_mean_ = false;
}

void InputGuard::watch_voltage(std::uint32_t now_ms) {
  InputSample sample;
  const bool known = input_.input(sample);
  if (unknown_.update(!known, now_ms, kUnknownMs) && held_) {
    held_ = false;
    apply();
  }
  if (!known) {
    measured_ = outside_.on = inside_.on = gone_.on = false;
    return;
  }
  if (measured_ && sample.at_ms == measured_ms_) return;
  measured_ = true;
  measured_ms_ = sample.at_ms;
  mv_ = input_mv(sample.bus);

  const bool gone = mv_ < kPresentMv;
  if (gone_.update(gone, sample.at_ms, kGoneMs) && latched_) unlatch();
  // Without 12 V nothing is held off, so that the box starts at once when it is plugged in.
  if (gone) {
    held_ = outside_.on = inside_.on = false;
  } else if (!held_) {
    held_ = outside_.update(mv_ < kLowMv || mv_ > kHighMv, sample.at_ms, kOutsideMs);
    inside_.on = false;
  } else if (inside_.update(mv_ >= kLowBackMv && mv_ <= kHighBackMv, sample.at_ms, kInsideMs)) {
    held_ = outside_.on = false;
  }
  apply();
}

// The input is off before the value is stored: the logic has its supply from before the switch (REQ-IP, `+12V_TAP`).
void InputGuard::latch(std::int32_t ma) {
  latched_ = true;
  port_.remember(true);
  apply();
  forget_current();
  trip_.store(ma);
}

void InputGuard::unlatch() {
  latched_ = false;
  port_.remember(false);
  apply();
}

void InputGuard::apply() {
  const bool off = latched_ || held_;
  if (off_ && !off) starting_ = true, start_.on = false;
  off_ = off;
  port_.switch_off(off);
}

InputGuard::State InputGuard::state(bool powered) const {
  if (latched_) return State::kOvercurrent;
  if (held_) return State::kVoltage;
  if (powered) return State::kOn;
  // The hot-swap controller is off by its own limits, before or without this guard.
  const bool own = measured_ && mv_ >= kPresentMv && (mv_ < kLowBackMv || mv_ >= kOwnHighMv);
  if (own) return State::kVoltage;
  return starting_ && measured_ && mv_ >= kPresentMv ? State::kOn : State::kNoPower;
}

protocol::Error InputGuard::release() {
  if (safe_mode_) return protocol::Error::kNotAvailable;
  if (!measured_ || held_ || mv_ < kLowMv || mv_ > kHighMv) return protocol::Error::kBadParameter;
  if (latched_) unlatch();
  return protocol::Error::kNone;
}

}  // namespace upbox
