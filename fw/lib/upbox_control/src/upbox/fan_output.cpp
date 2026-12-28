// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/fan_output.h"

namespace upbox {

bool FanOutput::poll(std::uint32_t now_ms, bool may_start, bool powered) {
  if (transfer_ != Transfer::kNone) {
    if (port_.state() == FanPort::State::kBusy) return true;  // `lost_` waits
    finish(now_ms);
  }
  if (lost_) {
    lost_ = false;
    noticed_ = true;
    powered = false;
  }
  if (!fitted()) {
    forget();
    begun_ = warm_ = regulated_ = false;
    if (!on_ && !unknown_ && !doubt_) {  // nothing to switch or to judge
      powered_ = powered;
      return false;
    }
  } else {
    if (!begun_) seen_ms_ = now_ms;
    begun_ = true;
    regulate(now_ms);
  }

  if (powered_ && !powered) {  // no verdict on what ran, and no fault
    doubt_ = slow_ = measured_ = false;
    count_ = faults_seen_ = 0;
    if (restarting_) --restarts_;
    restarting_ = false;
  }
  const bool returned = powered && !powered_;
  powered_ = powered;
  // The bus was taken while 12 V was away, or a clear came: the supply is still switched on, and it is a new start.
  if ((returned || again_) && on_) begin(now_ms);
  again_ = false;
  if (doubt_ && now_ms - doubt_ms_ >= kConfirmMs) {
    doubt_ = false;
    fail(true);
  }
  if (on_ && powered) watch(now_ms);

  const bool blocked = doubt_ || (failed_ && tripped_) || (pause_ && (on_ || now_ms - since_ms_ < kPauseMs));
  const bool wanted = fitted() && powered && warm_ && !blocked;
  if (!may_start) return false;
  if (unknown_ ? now_ms - since_ms_ >= kRetryMs : wanted != on_) {
    if (wanted) {
      pause_ = false;
      apply(100);
    }
    transfer_ = wanted ? Transfer::kOn : Transfer::kOff;
    port_.switch_supply(wanted);
    return true;
  }
  if (on_ && now_ms - fault_read_ms_ >= kFaultReadMs) {
    fault_read_ms_ = now_ms;
    transfer_ = Transfer::kFault;
    port_.read_fault();
    return true;
  }
  return false;
}

void FanOutput::finish(std::uint32_t now_ms) {
  const Transfer what = transfer_;
  const bool done = port_.state() == FanPort::State::kDone;
  transfer_ = Transfer::kNone;
  if (what == Transfer::kFault) {
    if (!done) return;
    faults_seen_ = port_.fault() && powered_ ? faults_seen_ + 1 : 0;
    if (faults_seen_ < 2 || doubt_) return;
    doubt_ = true;  // which switches it off
    doubt_ms_ = now_ms;
    return;
  }
  unknown_ = !done;
  since_ms_ = now_ms;
  if (what == Transfer::kOn && done) {
    on_ = true;
    fault_read_ms_ = now_ms;
    begin(now_ms);
  } else {
    switched_off();
  }
}

// The fan gets its 12 V now.
void FanOutput::begin(std::uint32_t now_ms) {
  since_ms_ = now_ms;
  starting_ = true;
  turning_ = false;
  if (alarm_ && !failed_) {
    restarting_ = true;
    ++restarts_;
  }
}

void FanOutput::switched_off() {
  on_ = false;
  if (restarting_ && !doubt_) {  // too early to tell, so it does not count
    restarting_ = false;
    --restarts_;
  }
  faults_seen_ = count_ = 0;
  measured_ = slow_ = false;
  rpm_ = 0;
  apply(0);
}

void FanOutput::apply(std::int32_t duty) {
  duty_ = duty;
  port_.set_duty(duty);
}

void FanOutput::regulate(std::uint32_t now_ms) {
  if (regulated_ && now_ms - regulated_ms_ < kRegulateMs) return;
  regulated_ = true;
  regulated_ms_ = now_ms;
  std::int32_t tenths;
  if (mcu_.temperature(tenths)) {
    const std::int32_t start = settings_.value(Key::fan_start);
    seen_ms_ = now_ms;
    warm_ = tenths >= start || (warm_ && tenths > start - kHysteresis);
    target_ = fan_duty(tenths, start, settings_.value(Key::fan_full), settings_.value(Key::fan_min));
  } else if (now_ms - seen_ms_ >= kBlindMs) {
    warm_ = true;
    target_ = 100;
  }
}

// While it is on: the duty, the speed, and whether it turns. A start is judged before its duty goes down.
void FanOutput::watch(std::uint32_t now_ms) {
  const std::int32_t duty = starting_ ? 100 : target_;
  if (duty != duty_) apply(duty);

  const Sample& last = samples_[(next_ + kSamples - 1) % kSamples];
  if (count_ > 0 && now_ms - last.ms < kSampleMs) return;
  samples_[next_] = {now_ms, port_.tach_edges()};
  next_ = (next_ + 1) % kSamples;
  if (count_ < kSamples) ++count_;
  if (count_ < kSamples) return;
  const Sample& first = samples_[next_];
  const Sample& now = samples_[(next_ + kSamples - 1) % kSamples];
  rpm_ = fan_rpm(now.edges - first.edges, now.ms - first.ms);
  measured_ = true;
  judge(now_ms);
}

void FanOutput::judge(std::uint32_t now_ms) {
  const bool turns = rpm_ * 10 >= settings_.value(Key::fan_rpm);  // at most 2.0e9 / 1000 * 10
  bool over = false;  // the start, at this moment
  if (starting_) {
    if (turns && !turning_) turning_ms_ = now_ms;
    turning_ = turns;
    const std::uint32_t age = now_ms - since_ms_;
    over = age >= kStartMostMs || (age >= kStartLeastMs && turns && now_ms - turning_ms_ >= kTurnedMs);
    starting_ = !over;
  }
  if (failed_ || doubt_ || pause_) return;
  if (turns) {
    slow_ = alarm_ = restarting_ = false;
    return;
  }
  if (over) fail(false);
  if (over || starting_) return;
  // FN-08: at the lowest duty a fan may stand still.
  if (duty_ <= settings_.value(Key::fan_min) && duty_ < 100) {
    slow_ = false;
    return;
  }
  if (!slow_) {
    slow_ = true;
    slow_ms_ = now_ms;
  }
  if (now_ms - slow_ms_ >= kStallMs) fail(false);
}

// It stood still, or the eFuse signalled a fault. A restart comes after a pause without supply. When none is left, a
// fan that only stands still keeps its supply: it can have no tach wire, or free itself.
void FanOutput::fail(bool tripped) {
  slow_ = restarting_ = false;
  tripped_ = tripped;
  alarm_ = true;
  if (restarts_ >= kRestarts) failed_ = true;
  pause_ = tripped || !failed_;
}

void FanOutput::forget() {
  alarm_ = failed_ = tripped_ = restarting_ = slow_ = false;
  restarts_ = 0;
}

void FanOutput::clear() {
  if (failed_) again_ = true;
  forget();
}

FanOutput::Reading FanOutput::read() const {
  if (!fitted()) return {State::kNotFitted, 0, true, 0};
  const bool on = on_ && powered_;
  const State state = failed_ ? State::kFailed : alarm_ ? State::kStalled : on ? State::kRunning : State::kIdle;
  return {state, on ? duty_ : 0, !on || measured_, on ? rpm_ : 0};
}

}  // namespace upbox
