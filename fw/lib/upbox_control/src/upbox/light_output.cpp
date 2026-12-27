// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/light_output.h"

#include <algorithm>
#include <cstdlib>
#include <iterator>

namespace upbox {

namespace {
class Lock {
 public:
  explicit Lock(LightPort& port) : port_(port) { port_.lock(); }
  ~Lock() { port_.unlock(); }
  Lock(const Lock&) = delete;
  Lock& operator=(const Lock&) = delete;

 private:
  LightPort& port_;
};
}  // namespace

void LightOutput::tick(bool powered) {
  if (!wanted()) return;
  if (!powered || settings_.value(Key::fp_fitted) == 0) return off();
  if (!ready_ && doubt_ != Doubt::kShort) return;
  std::int32_t uv;
  if (port_.sense_uv(uv)) {
    blind_ticks_ = 0;
    const std::int32_t mv = light_pin_mv(uv);
    if (ready_) return judge(mv);
    dark_[dark_next_] = mv;
    dark_next_ = (dark_next_ + 1) % kDarkTicks;
  } else if (++blind_ticks_ >= kBlindTicks) {
    off();  // neither the cap nor a short can be judged
  }
}

void LightOutput::judge(std::int32_t mv) {
  if (mv > rail_mv_ - kNearRailMv) {
    if (++short_ticks_ < kShortTicks) {
      if (actual_ > 0) limit(mv);  // the cap holds meanwhile, but a dark light does not go on into a short
      return;
    }
    return ++jumps_ >= kJumps ? off() : suspect(Doubt::kShort);
  }
  short_ticks_ = 0;
  nothing_ticks_ = mv < kNothingMv ? nothing_ticks_ + 1 : 0;
  if (nothing_ticks_ >= kNothingTicks) return suspect(Doubt::kNothing);
  if (++calm_ticks_ >= kCalmTicks) jumps_ = calm_ticks_ = 0;
  limit(mv);
}

// Down at once. Up only to what was allowed for a whole second, so that a 12 V that moves does not make the light
// flicker. More current lowers pin 3, which allows more again, so the cap is never exceeded on the way up.
void LightOutput::limit(std::int32_t mv) {
  const std::int32_t target = std::min({set_, settings_.value(Key::fp_light_max), reach_});
  const std::int32_t cap = light_power_cap(mv);
  if (changed_ || std::min(target, cap) < actual_) {
    changed_ = false;
    return apply(std::min(target, cap));
  }
  lowest_ = std::min(lowest_, cap);
  if (++raise_ticks_ < kRaiseTicks) return;
  const std::int32_t next = std::min(target, lowest_);
  if (next > actual_ && (next == target || next * 100 > actual_ * 101)) return apply(next);
  raise_ticks_ = 0;
  lowest_ = kLightMost;
}

void LightOutput::apply(std::int32_t current) {
  actual_ = current;
  raise_ticks_ = 0;
  lowest_ = kLightMost;
  port_.set(light_code(current, scale_, port_.full_code()));
}

void LightOutput::off() {
  port_.set(0);
  set_ = actual_ = 0;
  ready_ = changed_ = doubted_ = false;
  doubt_ = Doubt::kNone;
  jumps_ = calm_ticks_ = 0;
}

// Dark at once, but no fault yet. resolve() finds out what it was.
void LightOutput::suspect(Doubt what) {
  port_.set(0);
  actual_ = 0;
  ready_ = false;
  doubt_ = what;
  doubted_ = true;
  calm_ticks_ = 0;
}

void LightOutput::latch() {
  off();
  fault_ = true;
}

// After a new measurement of the input. While the sink is off the LEDs drop 2.5 V or more, whatever 12 V does, so pin 3
// and the input voltage of the same moment tell a short from a jump. If a loss of 12 V was so brief that no measurement
// shows it, HSWAP_PGD does: it is low when the hot-swap controller starts again, and the tick then switches off.
void LightOutput::resolve(std::uint32_t now_ms) {
  const Lock lock(port_);
  if (doubt_ == Doubt::kNone || doubted_) return;
  if (now_ms - doubt_ms_ >= kGiveUpMs) return off();
  if (static_cast<std::int32_t>(sampled_ms_ - doubt_ms_ - kFreshMs) < 0 || now_ms - sampled_ms_ > kSeenMs) return;
  if (doubt_ == Doubt::kShort) {
    if (*std::min_element(std::begin(dark_), std::end(dark_)) > rail_mv_ - kNearRailMv) return latch();
    doubt_ = Doubt::kNone;
  } else if (rail_mv_ < kLostMv) {
    off();
  } else if (rail_mv_ >= kAmpleMv || now_ms - doubt_ms_ >= kFallMs) {
    latch();
    grounded_ = true;
  }
}

void LightOutput::measure(const InputSample& sample) {
  {
    const Lock lock(port_);
    rail_mv_ = input_mv(sample.bus);
  }
  std::int32_t mv;
  if (!mcu_.supply(mv) || mv <= 0) return;
  if (!measured_ || std::abs(mv - supply_mv_) >= kSupplyStepMv) supply_mv_ = mv;
  gain_ = settings_.value(Key::cal_light);
  const std::uint32_t scale = light_scale(port_.full_code(), port_.ua_per_volt(), gain_, supply_mv_);
  // At most 4095 * 65536 = 2.7e8.
  const auto reach = static_cast<std::int32_t>(port_.full_code() * 65536 / scale);
  measured_ = true;

  const Lock lock(port_);
  reach_ = std::min(reach, kLightMost);
  if (scale == scale_) return;
  scale_ = scale;
  if (actual_ > 0) port_.set(light_code(actual_, scale_, port_.full_code()));
}

bool LightOutput::poll(std::uint32_t now_ms, bool may_start) {
  if (switching_) {
    const LightPort::State s = port_.state();
    if (s == LightPort::State::kBusy) return true;
    switching_ = false;
    unknown_ = s != LightPort::State::kDone;
    supplied_ = switching_to_ && !unknown_;
    since_ms_ = now_ms;
  }
  if (doubted_) {
    doubted_ = false;
    since_ms_ = doubt_ms_ = now_ms;
  }

  const bool on = wanted();  // the tick can switch it off at any moment, but never on
  if (!on) measured_ = false;
  InputSample sample;
  if (on && input_.input(sample) &&
      (!measured_ || sample.at_ms != sampled_ms_ || gain_ != settings_.value(Key::cal_light))) {
    sampled_ms_ = sample.at_ms;
    measure(sample);
  }
  if (on) resolve(now_ms);
  if (on && supplied_ && measured_ && now_ms - since_ms_ >= kSettleMs &&
      static_cast<std::int32_t>(sampled_ms_ - since_ms_ - kFreshMs) >= 0) {
    const Lock lock(port_);
    if (wanted() && !ready_ && !doubted_ && doubt_ == Doubt::kNone) {
      ready_ = changed_ = true;
      short_ticks_ = nothing_ticks_ = blind_ticks_ = 0;
    }
  }

  const bool supply = wanted() && doubt_ != Doubt::kNothing;
  if (!may_start || (unknown_ ? now_ms - since_ms_ < kRetryMs : supply == supplied_)) return false;
  switching_to_ = supply;
  switching_ = true;
  port_.switch_supply(supply);
  return true;
}

LightOutput::Reading LightOutput::read() const {
  const Lock lock(port_);
  const State state = fault_ ? State::kFault : actual_ == 0 ? State::kOff : actual_ < set_ ? State::kLimited : State::kOn;
  return {state, set_, actual_};
}

protocol::Error LightOutput::set(std::int32_t current, bool powered) {
  if (safe_) return protocol::Error::kNotAvailable;
  if (current < 0 || current > settings_.value(Key::fp_light_max)) return protocol::Error::kBadParameter;
  if (current == 0) {
    stop();
    return protocol::Error::kNone;
  }
  if (!powered || settings_.value(Key::fp_fitted) == 0) return protocol::Error::kNotAvailable;
  const Lock lock(port_);
  if (fault_ || blocked_) return protocol::Error::kLatchedFault;
  set_ = current;
  changed_ = true;
  return protocol::Error::kNone;
}

void LightOutput::clear() { fault_ = grounded_ = false; }

void LightOutput::block(bool on) {
  blocked_ = on;
  if (on) stop();
}

void LightOutput::stop() {
  const Lock lock(port_);
  off();
}

}  // namespace upbox
