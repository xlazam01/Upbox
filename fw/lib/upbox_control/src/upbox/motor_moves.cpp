// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/motor_moves.h"

namespace upbox {

using protocol::Error;

namespace {

struct Keys {
  Key max, speed, accel, run_ma;
};
constexpr Keys kKeys[Stepper::kCount] = {{Key::mot_1_max, Key::mot_1_speed, Key::mot_1_accel, Key::mot_1_run_ma},
                                         {Key::mot_2_max, Key::mot_2_speed, Key::mot_2_accel, Key::mot_2_run_ma}};

// One move heats the inside air no more than 3 minutes at 1.1 A (ST-14). Less current for the same mA2 s heats it less. Several
// moves are not added up before #351.
constexpr std::uint64_t kMostHeat = std::uint64_t{1100} * 1100 * 180000;  // mA2 ms: 2.2e11

}  // namespace

// Stepper Channel 3 is on the Extension Module, which this firmware does not know yet.
Error MotorMoves::known(int channel) {
  if (channel < 1 || channel > Stepper::kCount + 1) return Error::kBadParameter;
  return channel > Stepper::kCount ? Error::kNotAvailable : Error::kNone;
}

std::int32_t MotorMoves::travel(int channel) const { return settings_.value(kKeys[channel - 1].max); }

// A move that has not ended shows as one, even without 12 V, so that `:33` and `:70` agree.
Error MotorMoves::read(int channel, Reading& reading) const {
  const Error error = known(channel);
  if (error != Error::kNone) return error;
  const Stepper::Reading m = stepper_.read(channel);
  const bool there = moving(channel) || stepper_.check(channel) != Error::kNotAvailable;
  reading = {there ? static_cast<int>(m.state) : 0, m.position, m.target, m.trusted, drivers_.current(channel)};
  return Error::kNone;
}

Error MotorMoves::move_to(int channel, std::int32_t position) {
  Error error = known(channel);
  if (error == Error::kNone) error = stepper_.check(channel);
  if (error != Error::kNone) return error;
  if (!stepper_.read(channel).trusted) return Error::kPositionNotTrusted;
  if (position < 0 || position > travel(channel)) return Error::kBadParameter;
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
  const bool inside = m.trusted ? target >= 0 && target <= most : steps >= -most && steps <= most;
  if (!inside || target > Stepper::kFarthest || target < -Stepper::kFarthest) return Error::kBadParameter;
  return start(channel, static_cast<std::int32_t>(target));
}

Error MotorMoves::start(int channel, std::int32_t target) {
  // Without trust 0 can be anywhere, so no step more than was asked for.
  const std::int32_t past = stepper_.read(channel).trusted ? stepper_.past(channel, target) : target;
  if (too_hot(channel, target, past)) return Error::kThermalLimit;
  return stepper_.start(channel, target, past);
}

bool MotorMoves::too_hot(int channel, std::int32_t target, std::int32_t past) const {
  const Keys& keys = kKeys[channel - 1];
  const auto ma = static_cast<std::uint64_t>(settings_.value(keys.run_ma));
  const auto time = [&](std::int32_t from, std::int32_t to) {  // at most 1.01e9 steps at 1 step/s: 1.01e12 ms
    const auto steps = static_cast<std::uint32_t>(to > from ? to - from : from - to);
    return StepRamp::milliseconds(steps, settings_.value(keys.speed), settings_.value(keys.accel));
  };
  const std::int32_t position = stepper_.read(channel).position;
  const std::uint64_t ms = past == target ? time(position, target)
                                          : time(position, past) + Stepper::kSettleMs + time(past, target);
  return ms * ma * ma > kMostHeat;  // at most 1.02e12 * 1.21e6 = 1.2e18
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
