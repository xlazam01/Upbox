// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/stepper.h"

#include <atomic>

namespace upbox {

namespace {

struct Keys {
  Key speed, accel, reverse, backlash, run_ma, usteps, max, home, home_dir, home_pos;
};
constexpr Keys kKeys[Stepper::kCount] = {
    {Key::mot_1_speed, Key::mot_1_accel, Key::mot_1_reverse, Key::mot_1_backlash, Key::mot_1_run_ma, Key::mot_1_usteps,
     Key::mot_1_max, Key::mot_1_home, Key::mot_1_home_dir, Key::mot_1_home_pos},
    {Key::mot_2_speed, Key::mot_2_accel, Key::mot_2_reverse, Key::mot_2_backlash, Key::mot_2_run_ma, Key::mot_2_usteps,
     Key::mot_2_max, Key::mot_2_home, Key::mot_2_home_dir, Key::mot_2_home_pos}};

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
  cut_ = true;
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
  if (!unsure_[channel_ - 1] && !moved_) mishaps_[channel_ - 1] = drivers_.mishaps(channel_);
  port_.open(channel_, negative_ != reversed(channel_ - 1));
  port_.lock();
  if (!lost_ && drivers_.enabled()) {
    cut_ = false;
    watching_ = sighted_;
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
  if (homes_ && phase_ == Phase::kPulses && trusted_[channel_ - 1]) distrust(channel_ - 1);  // from its first step on
}

// Under lock(). Without the step that waits, if it is that slow.
void Stepper::slow_down() {
  if (!running_) return;
  if (ramp_.slowest()) {
    if (port_.close() && edge_) sent_ = sent_ + 1;
    complete_ = true;
    running_ = false;
  } else {
    ramp_.halt();
  }
}

// ---- the home switch

void Stepper::look_home() {
  for (int i = 0; i < kCount; ++i) sensors_[i].tick(settings_.value(kKeys[i].home), switches_.high(i + 1), count(i));
  if (!watching_) return;
  const HomeSwitch& sensor = sensors_[channel_ - 1];
  const bool stop = homes_ ? homing_.caught(sensor) : !rule_.allows(sensor, count(channel_ - 1), negative_ != axis_.up);
  if (!stop) return;
  refused_ = !homes_;
  port_.lock();
  slow_down();
  port_.unlock();
}

// The tick of look_home() sees either all of what the main loop writes in between, or nothing of it.
void Stepper::watch(bool on) {
  std::atomic_signal_fence(std::memory_order_seq_cst);
  watching_ = on;
  std::atomic_signal_fence(std::memory_order_seq_cst);
}

// Where the motor is, also during a move.
std::int32_t Stepper::count(int index) const {
  const auto sent = static_cast<std::int32_t>(index == channel_ - 1 ? sent_ : 0);
  return position_[index] + (negative_ ? -sent : sent);
}

HomeAxis Stepper::home_axis(int index) const {
  const Keys& k = kKeys[index];
  return {settings_.value(k.home_dir) != 0, settings_.value(k.home_pos), settings_.value(k.max), settings_.value(k.backlash),
          settings_.value(k.usteps), settings_.value(k.speed), settings_.value(k.accel)};
}

Stepper::Travel Stepper::travel(int channel) const {
  const HomeAxis axis = home_axis(channel - 1);
  if (settings_.value(kKeys[channel - 1].home) == 0) return {0, axis.travel};
  return axis.up ? Travel{0, axis.home} : Travel{axis.home, axis.travel};
}

// ---- the move

void Stepper::regulate(std::uint32_t now_ms, bool powered) {
  count_heat(now_ms);  // first: until now it was as it is
  bool lost = !powered;
  if (lost_) {
    lost_ = false;
    lost = true;
  }
  if (stands_ != 0 && now_ms - stood_ms_ >= kStandMs) {
    drivers_.end_move(stands_, MotorDrivers::Coils::kRest);
    stands_ = 0;
  }
  if (store_.unproven()) {
    if (phase_ == Phase::kWaiting) finish(End::kNotStored, now_ms);
    for (int i = 0; i < kCount; ++i) distrust(i);
  }
  judge_places(now_ms);
  advance(now_ms, lost);
  judge_ends(lost);  // last: `lost` counts for the move that has just ended too, and nobody hears of it again
  note();
}

// A move counts from its command on, also while it waits for the current. A motor at rest counts while it has the run current
// to tune its driver.
void Stepper::count_heat(std::uint32_t now_ms) {
  std::int32_t ma[kCount] = {};
  for (int i = 0; i < kCount; ++i) {
    if (moving(i + 1) || drivers_.rests_at_run(i + 1)) ma[i] = settings_.value(kKeys[i].run_ma);
  }
  heat_.count(now_ms, ma);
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
    const PositionStore::State stored = store_.state(channel_);
    if (stored == PositionStore::State::kFailed) return finish(End::kNotStored, now_ms);
    if (now_ms - began_ms_ >= kStartMs) {
      timeout_ = true;
      return finish(End::kTimeout, now_ms);
    }
    if (!drivers_.ready(channel_) || !drivers_.enabled()) current_ms_ = now_ms;
    if (now_ms - current_ms_ >= kSettleMs && stored == PositionStore::State::kStored) first_part(now_ms);
    return;
  }
  if (running_ && (lost || !drivers_.may_move(channel_))) cut();
  if (refused_ && !homes_ && trusted_[channel_ - 1]) distrust(channel_ - 1);  // now, and not when it stands
  if (running_) return;
  // With a home switch a move ends once its filter has seen where the motor stands.
  if (phase_ == Phase::kTurning || (complete_ && (returns_ || sighted_))) {
    if (lost || lost_ || cut_ || !drivers_.may_move(channel_)) {
      complete_ = false;  // the coils went off in the move, although no step is missing
    } else if (halting_) {
      complete_ = true;
    } else if (phase_ == Phase::kPulses) {
      return stand(now_ms);
    } else {
      if (now_ms - turned_ms_ >= kSettleMs) next_part(now_ms);
      return;
    }
  }
  // The tick can have stopped them after `lost` was read.
  const End cut_by = lost || lost_ ? End::kLost : End::kFault;
  const bool there = !homes_ && !refused_ && count(channel_ - 1) == target_[channel_ - 1];
  finish(!complete_ ? cut_by : there ? End::kDone : End::kHalted, now_ms);
}

// The steps of a part, from where the motor stands.
void Stepper::aim(std::int32_t at, std::int32_t speed) {
  const int i = channel_ - 1;
  negative_ = at < position_[i];
  const std::int32_t distance = negative_ ? position_[i] - at : at - position_[i];  // at most 2e9
  ramp_.start(static_cast<std::uint32_t>(distance), speed, settings_.value(kKeys[i].accel));
}

// A part has ended, and the coils keep the run current until the next one.
void Stepper::stand(std::uint32_t now_ms) {
  moved_ = true;
  count_steps(channel_ - 1);
  complete_ = false;
  turned_ms_ = now_ms;
  phase_ = Phase::kTurning;
}

// The switch counts as it is now, and not as it was at the command.
void Stepper::first_part(std::uint32_t now_ms) {
  if (!sighted_) return begin_pulses();
  const int i = channel_ - 1;
  watch(false);
  if (homes_) return act(homing_.start(axis_, sensors_[i], position_[i]), now_ms);
  rule_.start(axis_, trusted_[i], sensors_[i].active());
  begin_pulses();
}

void Stepper::next_part(std::uint32_t now_ms) {
  const int i = channel_ - 1;
  watch(false);  // first, so that no refusal comes after the question for it
  if (homes_) return act(homing_.next(sensors_[i], position_[i]), now_ms);
  if (refused_) return turn_home(now_ms);
  if (returns_) {
    returns_ = false;
    aim(target_[i], settings_.value(kKeys[i].speed));
    return begin_pulses();
  }
  complete_ = true;
  finish(End::kDone, now_ms);
}

void Stepper::turn_home(std::uint32_t now_ms) {
  const int i = channel_ - 1;
  homes_ = true;
  target_[i] = axis_.home;
  act(homing_.start_after(rule_.hit(), axis_, sensors_[i], position_[i]), now_ms);
}

void Stepper::act(Homing::State state, std::uint32_t now_ms) {
  if (state == Homing::State::kMoves) {
    aim(homing_.part().to, homing_.part().speed);
    return begin_pulses();
  }
  complete_ = true;
  finish(state == Homing::State::kHome ? End::kDone : End::kNoHome, now_ms);
}

// ---- the play

std::int32_t Stepper::play(int index) const {
  const std::int32_t backlash = settings_.value(kKeys[index].backlash);
  return backlash == backlash_[index] ? play_[index] : backlash;
}

std::int32_t Stepper::past(int channel, std::int32_t target) const {
  const int i = channel - 1;
  if (target == position_[i] || target - position_[i] >= play(i)) return target;
  const std::int32_t first = target - settings_.value(kKeys[i].backlash), low = travel(channel).low;
  const std::int32_t past = first < low ? low : first;
  return past < position_[i] ? past : target;
}

// The steps that were sent count as moved, also for the play.
void Stepper::count_steps(int index) {
  port_.lock();  // the tick counts them too
  const auto sent = static_cast<std::int32_t>(sent_);  // at most 2e9
  sent_ = 0;
  position_[index] += negative_ ? -sent : sent;
  port_.unlock();
  std::int32_t& play = play_[index];
  const std::int32_t left = negative_ ? backlash_[index] - play : play;  // until it does not change any more
  const std::int32_t change = sent < left ? sent : left;
  play += negative_ ? change : -change;
}

bool Stepper::reversed(int index) const { return settings_.value(kKeys[index].reverse) != 0; }

void Stepper::distrust(int index) {
  trusted_[index] = false;
  play_[index] = backlash_[index];
}

void Stepper::judge_ends(bool lost) {
  for (int i = 0; i < kCount; ++i) {
    if (!unsure_[i] || (phase_ == Phase::kPulses && channel_ == i + 1)) continue;
    if (lost || drivers_.mishaps(i + 1) != mishaps_[i]) {
      distrust(i);
      unsure_[i] = false;
      end_[i] = lost ? End::kLost : End::kFault;
    } else if (drivers_.fine_until(i + 1, ended_ms_[i])) {
      unsure_[i] = false;
    }
  }
}

// A move that waits was asked for with a trusted position, so it does not go to a wrong place. A homing needs none.
void Stepper::judge_places(std::uint32_t now_ms) {
  for (int i = 0; i < kCount; ++i) {
    const std::uint32_t displaced = drivers_.displaced(i + 1);
    if (displaced == displaced_[i]) continue;
    displaced_[i] = displaced;
    if (trusted_[i] && phase_ == Phase::kWaiting && channel_ == i + 1 && !homes_) finish(End::kFault, now_ms);
    distrust(i);
  }
}

void Stepper::finish(End end, std::uint32_t now_ms) {
  const int i = channel_ - 1;
  watch(false);
  homing_.stop();
  const bool moved = moved_ || sent_ != 0;
  count_steps(i);
  end_[i] = end;
  phase_ = Phase::kNone;
  drivers_.turned(channel_, now_ms, moved, complete_, reversed(i) ? from_[i] - position_[i] : position_[i] - from_[i]);
  no_home_ = no_home_ || end == End::kNoHome;
  if (homes_ && end == End::kDone) {
    position_[i] = target_[i];
    trusted_[i] = true;
  } else if (moved && (homes_ || refused_)) {  // the tick can have refused it just now
    distrust(i);
  }
  if (!moved) {
    drivers_.end_move(channel_, before_);
  } else if (complete_) {
    stands_ = channel_;
    stood_ms_ = ended_ms_[i] = now_ms;
    unsure_[i] = true;
  } else {
    distrust(i);
    unsure_[i] = false;
    drivers_.end_move(channel_, MotorDrivers::Coils::kRest);
  }
  note();
}

// ---- what the EEPROM keeps

void Stepper::restore() {
  store_.load();
  for (int i = 0; i < kCount; ++i) {
    const PositionStore::Place place = store_.read(i + 1);
    position_[i] = target_[i] = place.position;
    trusted_[i] = place.trusted;
    if (place.counted) drivers_.restore(i + 1, place.mscnt);
  }
  note();
}

// From before the first step until the end is sure, the record says where the motor stood before, not trusted. Nor is it while
// nobody knows MSCNT after a move, or whether the motor jumped when its coils got current: a restart would not find that.
void Stepper::note() {
  for (int i = 0; i < kCount; ++i) {
    PositionStore::Place place;
    if (moving(i + 1) || unsure_[i]) {
      place.position = from_[i];
    } else {
      place.position = position_[i];
      place.trusted = trusted_[i] && !drivers_.place_unsure(i + 1);
      if (place.trusted) place.counted = drivers_.place(i + 1, place.mscnt);
    }
    store_.keep(i + 1, place);
  }
}

bool Stepper::settled() const {
  for (int i = 0; i < kCount; ++i) {
    if (unsure_[i] || (trusted_[i] && drivers_.placing(i + 1))) return false;
  }
  return !moving() && store_.settled();
}

// ---- for the commands

protocol::Error Stepper::check(int channel) const {
  const protocol::Error error = lost_ ? protocol::Error::kNotAvailable : drivers_.check(channel);
  return error == protocol::Error::kNone && moving() ? protocol::Error::kBusy : error;
}

bool Stepper::cool_enough(int channel, std::uint64_t ms) const {
  return heat_.allows(channel, settings_.value(kKeys[channel - 1].run_ma), ms);
}

// At most 4e9 steps at 1 step/s: 4e12 ms. With a home switch any move can turn into a homing, at its last step too.
std::uint64_t Stepper::duration(int index, std::int32_t target, std::int32_t past) const {
  const auto apart = [](std::int32_t from, std::int32_t to) { return static_cast<std::uint32_t>(to > from ? to - from : from - to); };
  const auto time = [&](std::int32_t from, std::int32_t to) {
    return StepRamp::milliseconds(apart(from, to), settings_.value(kKeys[index].speed), settings_.value(kKeys[index].accel));
  };
  const std::int32_t position = position_[index];
  const std::uint64_t ms = past == target ? time(position, target) : time(position, past) + kSettleMs + time(past, target);
  if (settings_.value(kKeys[index].home) == 0) return ms;
  return ms + Homing::longest_after_hit(home_axis(index), apart(position, past) + apart(past, target));
}

protocol::Error Stepper::start(int channel, std::int32_t target, std::int32_t past) {
  using protocol::Error;
  if (channel < 1 || channel > kCount || target > kFarthest || target < -kFarthest || past > kFarthest || past < -kFarthest) {
    return Error::kBadParameter;
  }
  const Error error = check(channel);
  const int i = channel - 1;
  if (error != Error::kNone || target == position_[i]) return error;
  if (!cool_enough(channel, duration(i, target, past))) return Error::kThermalLimit;
  launch(channel, target);
  returns_ = past != target && past != position_[i];
  aim(returns_ ? past : target, settings_.value(kKeys[i].speed));
  return Error::kNone;
}

protocol::Error Stepper::home(int channel) {
  using protocol::Error;
  if (channel < 1 || channel > kCount) return Error::kBadParameter;
  const Error error = check(channel);
  if (error != Error::kNone) return error;
  const int i = channel - 1;
  if (settings_.value(kKeys[i].home) == 0) return Error::kNotPossible;
  if (position_[i] > kFarthest || position_[i] < -kFarthest) return Error::kBadParameter;  // after many homings that failed
  const HomeAxis axis = home_axis(i);
  if (!cool_enough(channel, Homing::longest(axis))) return Error::kThermalLimit;
  launch(channel, axis.home);
  homes_ = true;
  return Error::kNone;
}

// It waits for its first step from here on.
void Stepper::launch(int channel, std::int32_t target) {
  const int i = channel - 1;
  before_ = drivers_.coils(channel) == MotorDrivers::Coils::kOff ? MotorDrivers::Coils::kOff : MotorDrivers::Coils::kRest;
  if (stands_ != 0 && stands_ != channel) drivers_.end_move(stands_, MotorDrivers::Coils::kRest);
  stands_ = 0;
  drivers_.drive(channel, MotorDrivers::Coils::kMove);
  channel_ = channel;
  target_[i] = target;
  from_[i] = position_[i];
  play_[i] = play(i);
  backlash_[i] = settings_.value(kKeys[i].backlash);  // stays until the end: a motor that moves keeps its settings
  axis_ = home_axis(i);
  sighted_ = settings_.value(kKeys[i].home) != 0;
  sent_ = 0;
  returns_ = homes_ = refused_ = false;
  complete_ = halting_ = timed_ = moved_ = false;
  phase_ = Phase::kWaiting;
  store_.try_again();
  note();
}

void Stepper::halt(int channel) {
  if (!moving(channel) || halting_) return;
  if (phase_ == Phase::kWaiting) return finish(End::kHalted, 0);
  port_.lock();
  halting_ = true;  // also too late to shorten this part: then no other one follows
  slow_down();
  port_.unlock();
}

protocol::Error Stepper::set_position(int channel, std::int32_t position) {
  if (channel < 1 || channel > kCount || position > kFarthest || position < -kFarthest) return protocol::Error::kBadParameter;
  if (moving(channel)) return protocol::Error::kBusy;
  if (!store_.readable()) return protocol::Error::kEeprom;  // no move is possible, and the next start may find another one
  position_[channel - 1] = target_[channel - 1] = position;
  trusted_[channel - 1] = true;
  unsure_[channel - 1] = false;
  drivers_.accept_place(channel);
  note();
  return protocol::Error::kNone;
}

void Stepper::distrust_position(int channel) {
  store_.axis_changed(channel);
  if (channel > kCount) return;
  distrust(channel - 1);
  note();
}

bool Stepper::take_timeout() {
  const bool timeout = timeout_;
  timeout_ = false;
  return timeout;
}

bool Stepper::take_no_home() {
  const bool no_home = no_home_;
  no_home_ = false;
  return no_home;
}

Stepper::Reading Stepper::read(int channel) const {
  const int i = channel - 1;
  const State state = !moving(channel) ? State::kIdle : halting_ ? State::kHalting : homes_ ? State::kHoming : State::kMoving;
  return {state, count(i), target_[i], trusted_[i], end_[i]};
}

}  // namespace upbox
