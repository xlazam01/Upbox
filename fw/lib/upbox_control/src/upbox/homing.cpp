// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/homing.h"

#include "upbox/step_ramp.h"

namespace upbox {

namespace {

std::int32_t apart(std::int32_t a, std::int32_t b) { return a > b ? a - b : b - a; }

// From the change of the switch until the motor stands: up to 1 ms until it is read, 4 ms in the filter, and the ramp. Bounce
// makes it up to 4 ms later. That is not in here, and the longest times are still long enough (test_homing).
std::uint32_t stopping(std::int32_t speed, std::int32_t accel) {
  const auto v = static_cast<std::uint32_t>(speed), a = static_cast<std::uint32_t>(accel);
  return v * v / (2 * a) + v * 5 / 1000 + 2;  // v * v is at most 4e8
}

// milliseconds() can be 2 ms and 0.25 % short.
std::uint64_t time(std::uint32_t steps, std::int32_t speed, std::int32_t accel) {
  const std::uint64_t ms = StepRamp::milliseconds(steps, speed, accel);
  return ms + ms / 256 + 3 + Homing::kTurnMs;
}

}  // namespace

// ---- the rule for other moves

void HomeRule::start(const HomeAxis& axis, bool trusted, bool active) {
  axis_ = axis;
  hit_ = {};
  trusted_ = trusted;
  active_ = active;
  refused_ = false;
}

bool HomeRule::allows(const HomeSwitch& sensor, std::int32_t at, bool inward) {
  if (!refused_) refused_ = !judge(sensor, at, inward);
  return !refused_;
}

bool HomeRule::judge(const HomeSwitch& sensor, std::int32_t at, bool inward) {
  const bool before = active_;
  active_ = sensor.active();
  if (!active_) return true;
  if (!before && inward) hit_ = {true, sensor.changed_at()};
  // Without trust it can only stay active on the way out, as nobody knows where home is.
  if (!trusted_) return before && !inward;
  if (!before && inward) return apart(hit_.at, axis_.home) <= axis_.spread();
  return apart(at, axis_.home) <= axis_.release();
}

// ---- the parts of a homing

// So that slowing down takes at most 50 full steps: speed^2 / (2 * accel). The root is at most 50596. With up to 4 ms of bounce
// and 5 reads it stands up to 81 full steps behind the switch, at 1 microstep and `accel` 100000, and 68 without bounce
// (measured in the simulator). PROTOCOL says 100.
std::int32_t Homing::fast(const HomeAxis& axis) {
  const std::uint64_t square = std::uint64_t{100} * static_cast<std::uint32_t>(axis.usteps) * static_cast<std::uint32_t>(axis.accel);
  const auto most = static_cast<std::int32_t>(StepRamp::root(square));
  return axis.speed < most ? axis.speed : most;
}

std::int32_t Homing::slow(const HomeAxis& axis) {
  const std::int32_t speed = fast(axis), most = 25 * axis.usteps;
  return speed < most ? speed : most;
}

Homing::State Homing::run(Stage stage, std::int32_t to, std::int32_t speed) {
  stage_ = stage;
  part_ = {to, speed};
  caught_ = false;
  watching_ = stage != Stage::kReturn;  // last: from here on the tick writes
  return state_ = State::kMoves;
}

Homing::State Homing::end(State state) {
  watching_ = false;
  return state_ = state;
}

void Homing::stop() { end(State::kIdle); }

bool Homing::caught(const HomeSwitch& sensor) {
  if (!watching_) return false;
  if (!caught_ && sensor.active() == (stage_ != Stage::kBackOff)) {
    caught_at_ = sensor.changed_at();
    caught_ = true;
  }
  return caught_;
}

Homing::State Homing::begin(const HomeAxis& axis, const HomeSwitch& sensor, std::int32_t at, HomeHit hit, bool search) {
  watching_ = false;
  axis_ = axis;
  search_ = search;
  seeks_ = sure_ = false;
  places_ = found_ = approaches_ = 0;
  if (!sensor.active()) return seek(at);
  if (hit.valid) keep(hit.at, axis.speed);
  return back_off(hit.valid ? hit.at : at);
}

Homing::State Homing::next(const HomeSwitch& sensor, std::int32_t at) {
  if (state_ != State::kMoves) return state_;
  watching_ = false;
  switch (stage_) {
    case Stage::kSeek:
      return caught_ ? hit(sensor.active(), at) : end(State::kNotFound);
    case Stage::kApproach:
      return caught_ ? hit(sensor.active(), at) : seek(at);
    case Stage::kBackOff:
      if (!caught_) return end(State::kNotFound);
      if (!sure_) return approach();
      if (at == hits_[places_ - 1].at) return end(State::kHome);
      return run(Stage::kReturn, hits_[places_ - 1].at, fast(axis_));
    case Stage::kReturn:
      break;
  }
  return end(State::kHome);
}

Homing::State Homing::seek(std::int32_t at) {
  if (!search_ || found_ == kHits || approaches_ == kApproaches) return end(State::kNotFound);
  if (!seeks_) farthest_ = outward(at, -(axis_.travel + (axis_.travel + 9) / 10));
  seeks_ = true;
  if (axis_.up ? at >= farthest_ : at <= farthest_) return end(State::kNotFound);
  return run(Stage::kSeek, farthest_, fast(axis_));
}

// `active`: also now, after the stop. A switch that was really hit is.
Homing::State Homing::hit(bool active, std::int32_t at) {
  ++found_;
  if (!active) return seek(at);
  const std::int32_t place = caught_at_;
  sure_ = false;
  for (int i = 0; i < places_ && stage_ == Stage::kApproach; ++i) sure_ = sure_ || matches(hits_[i], place);
  keep(place, part_.speed);
  return back_off(place);
}

// Bounce of up to 4 ms and the time between two reads make a hit late: kReads ms.
void Homing::keep(std::int32_t at, std::int32_t speed) { hits_[places_++] = {at, speed * HomeSwitch::kReads / 1000 + 1}; }

// No more than spread() from where the switch can have changed, on both sides. That is `at` to `late` steps outward of it, so
// there is less room inward, after a slow hit too. If there is none, as after a very fast one, only a slow hit can match.
bool Homing::matches(const Place& earlier, std::int32_t at) const {
  const std::int32_t out = axis_.up ? earlier.at - at : at - earlier.at;
  return out <= axis_.spread() && out >= earlier.late - axis_.spread();
}

Homing::State Homing::back_off(std::int32_t from) { return run(Stage::kBackOff, outward(from, axis_.release()), fast(axis_)); }

// The switch is at most release() inward of where it released.
Homing::State Homing::approach() {
  if (approaches_ == kApproaches) return end(State::kNotFound);
  ++approaches_;
  return run(Stage::kApproach, outward(caught_at_, -(axis_.release() + axis_.spread())), slow(axis_));
}

// ---- how long it takes

// Three times back, two approaches and the return. `overrun`: how far behind the hit the motor stands.
std::uint64_t Homing::after_hit(const HomeAxis& axis, std::uint32_t overrun) {
  const std::int32_t high = fast(axis), low = slow(axis);
  const auto release = static_cast<std::uint32_t>(axis.release()), spread = static_cast<std::uint32_t>(axis.spread());
  const std::uint32_t stop = stopping(high, axis.accel);
  return time(overrun + release, high, axis.accel) + 2 * time(stop + release, high, axis.accel) +
         2 * time(stop + release + spread, low, axis.accel) + time(release, high, axis.accel);
}

std::uint64_t Homing::longest(const HomeAxis& axis) {
  const std::int32_t high = fast(axis);
  const auto travel = static_cast<std::uint32_t>(axis.travel + (axis.travel + 9) / 10);
  const auto again = static_cast<std::uint32_t>(axis.release()) + stopping(high, axis.accel);
  // A seek that goes on after a false hit starts at most `again` further out.
  return time(travel, high, axis.accel) + 2 * time(again, high, axis.accel) + after_hit(axis, stopping(high, axis.accel));
}

std::uint64_t Homing::longest_after_hit(const HomeAxis& axis, std::uint32_t steps) {
  // The speed that a move of `steps` gets to: speed^2 = accel * steps, at most 1e5 * 4.3e9.
  const std::uint32_t most = StepRamp::root(std::uint64_t{static_cast<std::uint32_t>(axis.accel)} * steps);
  const std::int32_t speed = most < static_cast<std::uint32_t>(axis.speed) ? static_cast<std::int32_t>(most) : axis.speed;
  const std::uint32_t overrun = stopping(speed, axis.accel);
  const std::uint64_t slowing = time(overrun, speed > 0 ? speed : 1, axis.accel);
  return slowing + after_hit(axis, overrun);
}

}  // namespace upbox
