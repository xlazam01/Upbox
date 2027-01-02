// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/motor_moves.h"

namespace upbox {

using protocol::Error;

namespace {

constexpr Key kMax[Stepper::kCount] = {Key::mot_1_max, Key::mot_2_max};

}  // namespace

// Stepper Channel 3 is on the Extension Module, which this firmware does not know yet.
Error MotorMoves::known(int channel) {
  if (channel < 1 || channel > Stepper::kCount + 1) return Error::kBadParameter;
  return channel > Stepper::kCount ? Error::kNotAvailable : Error::kNone;
}

std::int32_t MotorMoves::travel(int channel) const { return settings_.value(kMax[channel - 1]); }

// A move that has not ended shows as one, even without 12 V, so that `:33` and `:70` agree.
Error MotorMoves::read(int channel, Reading& reading) const {
  const Error error = known(channel);
  if (error != Error::kNone) return error;
  const Stepper::Reading m = stepper_.read(channel);
  const bool there = moving(channel) || stepper_.check(channel) != Error::kNotAvailable;
  reading = {there ? static_cast<int>(m.state) : 0, m.position, m.target, m.trusted, drivers_.current(channel), stepper_.at_switch(channel)};
  return Error::kNone;
}

Error MotorMoves::move_to(int channel, std::int32_t position) {
  Error error = known(channel);
  if (error == Error::kNone) error = stepper_.check(channel);
  if (error != Error::kNone) return error;
  if (!stepper_.read(channel).trusted) return Error::kPositionNotTrusted;
  const Stepper::Travel t = stepper_.travel(channel);
  if (position < t.low || position > t.high) return Error::kBadParameter;
  return start(channel, position);
}

// Without trust nobody knows where the travel ends, so only the length of the move is limited (MartinLaza, #348).
Error MotorMoves::move_by(int channel, std::int32_t steps) {
  Error error = known(channel);
  if (error == Error::kNone) error = stepper_.check(channel);
  if (error != Error::kNone) return error;
  const Stepper::Reading m = stepper_.read(channel);
  const std::int64_t target = std::int64_t{m.position} + steps;
  const std::int32_t most = travel(channel);
  const Stepper::Travel t = stepper_.travel(channel);
  const bool inside = m.trusted ? target >= t.low && target <= t.high : steps >= -most && steps <= most;
  if (!inside || target > Stepper::kFarthest || target < -Stepper::kFarthest) return Error::kBadParameter;
  return start(channel, static_cast<std::int32_t>(target));
}

Error MotorMoves::start(int channel, std::int32_t target) {
  // Without trust 0 can be anywhere, so no step more than was asked for.
  const std::int32_t past = stepper_.read(channel).trusted ? stepper_.past(channel, target) : target;
  return stepper_.start(channel, target, past);
}

Error MotorMoves::home(int channel) {
  const Error error = known(channel);
  return error == Error::kNone ? stepper_.home(channel) : error;
}

Error MotorMoves::halt(int channel) {
  const Error error = known(channel);
  if (error == Error::kNone) stepper_.halt(channel);
  return error;
}

Error MotorMoves::set_position(int channel, std::int32_t position) {
  const Error error = known(channel);
  if (error != Error::kNone) return error;
  if (!drivers_.fitted(channel)) return Error::kNotAvailable;
  if (moving(channel)) return Error::kBusy;
  if (position < 0 || position > travel(channel)) return Error::kBadParameter;
  return stepper_.set_position(channel, position);
}

}  // namespace upbox
