// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/status_leds.h"

namespace upbox {

StatusLeds::Row StatusLeds::row(const Condition& c) {
  if (c.defaults) return Row::kDefaults;
  if (c.fault) return Row::kFault;
  if (!c.powered) return Row::kNoPower;
  return c.host ? Row::kHost : Row::kNoHost;
}

StatusLeds::Lit StatusLeds::wanted(std::uint32_t now_ms) const {
  if (row_ < Row::kFault && settings_.value(Key::led_on) == 0) return {false, false};
  const std::uint32_t age = now_ms - row_ms_;
  const bool blink = age % kPeriodMs >= kPeriodMs - kLitMs;
  switch (row_) {
    case Row::kHost: return {true, false};
    case Row::kNoHost: return {blink, false};
    case Row::kNoPower: return {false, blink};
    case Row::kFault: return {false, true};
    case Row::kDefaults: return {false, age % kFastPeriodMs >= kFastPeriodMs - kFastLitMs};
  }
  return {false, false};
}

bool StatusLeds::poll(std::uint32_t now_ms, bool may_start, const Condition& condition) {
  if (busy_) {
    const LedPort::State s = port_.state();
    if (s == LedPort::State::kBusy) return true;
    busy_ = false;
    failed_ = s != LedPort::State::kDone;
    failed_ms_ = now_ms;
  }
  const Row now = row(condition);
  if (!begun_ || now != row_) {
    begun_ = true;
    row_ = now;
    row_ms_ = now_ms;
  }
  const Lit lit = wanted(now_ms);
  if (!may_start || (failed_ ? now_ms - failed_ms_ < kRetryMs : lit == shown_)) return false;
  shown_ = lit;
  busy_ = true;
  port_.show(lit.green, lit.red);
  return true;
}

}  // namespace upbox
