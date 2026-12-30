// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/stepper.h"

namespace upbox {

namespace {

struct Keys {
  Key speed, accel, reverse;
};
constexpr Keys kKeys[Stepper::kCount] = {{Key::mot_1_speed, Key::mot_1_accel, Key::mot_1_reverse},
                                         {Key::mot_2_speed, Key::mot_2_accel, Key::mot_2_reverse}};

}  // namespace

// ---- the pulses

// The next part of the wait. It counts from the last edge, not from now, so what the interrupt takes does not add up.
inline __attribute__((always_inline)) void Stepper::arm_next() {
  const std::uint32_t part = wait_ <= kLongest ? wait_ : kPart;
  wait_ -= part;
  edge_ = wait_ == 0;
  const auto at = static_cast<std::uint16_t>(at_ + part);
  at_ = port_.arm(at, edge_);
  if (at_ != at && edge_) late_ = late_ + 1;
}

void Stepper::on_timer() {
  if (!running_ || !port_.take()) return;
  if (edge_) {
    sent_ = sent_ + 1;
    wait_ = ramp_.next();
    if (wait_ == 0) {
      port_.close();
      complete_ = true;
      running_ = false;
      return;
    }
  }
  arm_next();
}

void Stepper::cut() {
  if (!running_) return;
  port_.lock();
  if (running_) {
    if (port_.close() && edge_) sent_ = sent_ + 1;
    running_ = false;
  }
  port_.unlock();
}

bool Stepper::set_back(int channel, int pulses) {
  if (phase_ == Phase::kPulses) return false;
  port_.pulse(channel, pulses < 0, pulses < 0 ? -pulses : pulses);
  return true;
}

// The coils can go off at any moment, also from the tick, and then no step may follow.
void Stepper::begin_pulses() {
  if (!unsure_[channel_ - 1]) mishaps_[channel_ - 1] = drivers_.mishaps(channel_);
  port_.open(channel_, negative_ != (settings_.value(kKeys[channel_ - 1].reverse) != 0));
  port_.lock();
  if (!lost_ && drivers_.enabled()) {
    wait_ = 0;
    edge_ = true;
    running_ = true;
    phase_ = Phase::kPulses;
    drivers_.turning(channel_);
    at_ = port_.arm(0, true);  // the counter began at 0, so at once
  } else {
    port_.close();
  }
  port_.unlock();
}

// ---- the move

void Stepper::regulate(std::uint32_t now_ms, bool powered) {
  bool lost = !powered;
  if (lost_) {
    lost_ = false;
    lost = true;
  }
  if (stands_ != 0 && now_ms - stood_ms_ >= kStandMs) {
    drivers_.end_move(stands_, MotorDrivers::Coils::kRest);
    stands_ = 0;
  }
  judge_places(now_ms);
  advance(now_ms, lost);
  judge_ends(lost);  // last: `lost` counts for the move that has just ended too, and nobody hears of it again
}

void Stepper::advance(std::uint32_t now_ms, bool lost) {
  if (phase_ == Phase::kNone) return;
  if (!timed_) {
    timed_ = true;
    began_ms_ = current_ms_ = now_ms;
  }
  if (phase_ == Phase::kWaiting) {
    if (lost) return finish(End::kLost, now_ms);
    if (!drivers_.may_move(channel_)) return finish(End::kFault, now_ms);
    if (now_ms - began_ms_ >= kStartMs) {
      timeout_ = true;
      return finish(End::kTimeout, now_ms);
    }
    if (!drivers_.ready(channel_) || !drivers_.enabled()) current_ms_ = now_ms;
    if (now_ms - current_ms_ >= kSettleMs) begin_pulses();
    return;
  }
  if (running_ && (lost || !drivers_.may_move(channel_))) cut();
  if (running_) return;
  // The tick can have stopped them after `lost` was read.
  const End cut_by = lost || lost_ ? End::kLost : End::kFault;
  finish(!complete_ ? cut_by : halting_ && sent_ != steps_ ? End::kHalted : End::kDone, now_ms);
}

void Stepper::judge_ends(bool lost) {
  for (int i = 0; i < kCount; ++i) {
    if (!unsure_[i] || (phase_ == Phase::kPulses && channel_ == i + 1)) continue;
    if (lost || drivers_.mishaps(i + 1) != mishaps_[i]) {
      trusted_[i] = unsure_[i] = false;
      end_[i] = lost ? End::kLost : End::kFault;
    } else if (drivers_.fine_until(i + 1, ended_ms_[i])) {
      unsure_[i] = false;
    }
  }
}

// A move that waits was asked for with a trusted position, so it does not go to a wrong place.
void Stepper::judge_places(std::uint32_t now_ms) {
  for (int i = 0; i < kCount; ++i) {
    const std::uint32_t displaced = drivers_.displaced(i + 1);
    if (displaced == displaced_[i]) continue;
    displaced_[i] = displaced;
    if (trusted_[i] && phase_ == Phase::kWaiting && channel_ == i + 1) finish(End::kFault, now_ms);
    trusted_[i] = false;
  }
}

void Stepper::finish(End end, std::uint32_t now_ms) {
  const int i = channel_ - 1;
  const auto sent = static_cast<std::int32_t>(sent_);
  position_[i] += negative_ ? -sent : sent;
  end_[i] = end;
  phase_ = Phase::kNone;
  drivers_.turned(channel_, now_ms, sent != 0);
  if (sent == 0) {
    drivers_.end_move(channel_, before_);
  } else if (complete_) {
    stands_ = channel_;
    stood_ms_ = ended_ms_[i] = now_ms;
    unsure_[i] = true;
  } else {
    trusted_[i] = unsure_[i] = false;
    drivers_.end_move(channel_, MotorDrivers::Coils::kRest);
  }
  sent_ = 0;
}

// ---- for the commands

protocol::Error Stepper::check(int channel) const {
  const protocol::Error error = lost_ ? protocol::Error::kNotAvailable : drivers_.check(channel);
  return error == protocol::Error::kNone && moving() ? protocol::Error::kBusy : error;
}

protocol::Error Stepper::start(int channel, std::int32_t target) {
  using protocol::Error;
  if (channel < 1 || channel > kCount || target > kFarthest || target < -kFarthest) return Error::kBadParameter;
  const Error error = check(channel);
  const int i = channel - 1;
  if (error != Error::kNone || target == position_[i]) return error;

  before_ = drivers_.coils(channel) == MotorDrivers::Coils::kOff ? MotorDrivers::Coils::kOff : MotorDrivers::Coils::kRest;
  if (stands_ != 0 && stands_ != channel) drivers_.end_move(stands_, MotorDrivers::Coils::kRest);
  stands_ = 0;
  drivers_.drive(channel, MotorDrivers::Coils::kMove);
  channel_ = channel;
  target_[i] = target;
  negative_ = target < position_[i];
  const std::int32_t distance = negative_ ? position_[i] - target : target - position_[i];  // at most 2e9
  steps_ = static_cast<std::uint32_t>(distance);
  ramp_.start(steps_, settings_.value(kKeys[i].speed), settings_.value(kKeys[i].accel));
  sent_ = 0;
  complete_ = halting_ = timed_ = false;
  phase_ = Phase::kWaiting;
  return Error::kNone;
}

void Stepper::halt(int channel) {
  if (!moving(channel) || halting_) return;
  if (phase_ == Phase::kWaiting) return finish(End::kHalted, 0);
  port_.lock();
  if (running_) {
    halting_ = true;
    if (ramp_.slowest()) {
      if (port_.close() && edge_) sent_ = sent_ + 1;
      complete_ = true;
      running_ = false;
    } else {
      ramp_.halt();
    }
  }
  port_.unlock();
}

protocol::Error Stepper::set_position(int channel, std::int32_t position) {
  if (channel < 1 || channel > kCount || position > kFarthest || position < -kFarthest) return protocol::Error::kBadParameter;
  if (moving(channel)) return protocol::Error::kBusy;
  position_[channel - 1] = target_[channel - 1] = position;
  trusted_[channel - 1] = true;
  unsure_[channel - 1] = false;
  return protocol::Error::kNone;
}

void Stepper::distrust_position(int channel) {
  if (channel <= kCount) trusted_[channel - 1] = false;
}

bool Stepper::take_timeout() {
  const bool timeout = timeout_;
  timeout_ = false;
  return timeout;
}

Stepper::Reading Stepper::read(int channel) const {
  const int i = channel - 1;
  std::int32_t position = position_[i];
  if (!moving(channel)) return {State::kIdle, position, target_[i], trusted_[i], end_[i]};
  const auto sent = static_cast<std::int32_t>(sent_);
  position += negative_ ? -sent : sent;
  return {halting_ ? State::kHalting : State::kMoving, position, target_[i], trusted_[i], end_[i]};
}

}  // namespace upbox
