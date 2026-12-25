// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/light_output.h"

#include <algorithm>
#include <cstdlib>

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
  if (!ready_) return;
  std::int32_t uv;
  if (port_.sense_uv(uv)) {
    blind_ticks_ = 0;
    judge(light_pin_mv(uv));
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
    return suspect_ ? latch() : doubt();
  }
  short_ticks_ = 0;
  suspect_ = false;
  nothing_ticks_ = mv < kNothingMv ? nothing_ticks_ + 1 : 0;
  if (nothing_ticks_ >= kNothingTicks) return latch();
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
  port_.set(light_code(current, scale_));
}

void LightOutput::off() {
  port_.set(0);
  set_ = actual_ = 0;
  ready_ = changed_ = suspect_ = doubted_ = false;
}

// Dark at once, but no fault yet: 12 V may have jumped up since the box measured it. The light goes on if pin 3 is not
// near a new measurement.
void LightOutput::doubt() {
  port_.set(0);
  actual_ = 0;
  ready_ = false;
  suspect_ = doubted_ = true;
}

void LightOutput::latch() {
  off();
  fault_ = true;
}

void LightOutput::measure() {
  InputSample sample;
  std::int32_t mv;
  if (!input_.input(sample) || !mcu_.supply(mv) || mv <= 0) return;
  if (!measured_ || std::abs(mv - supply_mv_) >= kSupplyStepMv) supply_mv_ = mv;
  gain_ = settings_.value(Key::cal_light);
  const std::uint32_t scale = light_scale(port_.ua_per_volt(), gain_, supply_mv_);
  // At most 4095 * 65536 = 2.7e8.
  const auto reach = static_cast<std::int32_t>(LightPort::kFullCode * 65536 / scale);
  measured_ = true;

  const Lock lock(port_);
  rail_mv_ = input_mv(sample.bus);
  reach_ = std::min(reach, kLightMost);
  if (scale == scale_) return;
  scale_ = scale;
  if (actual_ > 0) port_.set(light_code(actual_, scale_));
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
    since_ms_ = now_ms;
  }

  const bool on = wanted();  // the tick can switch it off at any moment, but never on
  if (!on) measured_ = false;
  if (on && (!measured_ || now_ms - measured_ms_ >= kMeasureMs || gain_ != settings_.value(Key::cal_light))) {
    measured_ms_ = now_ms;
    measure();
  }
  if (on && supplied_ && measured_ && now_ms - since_ms_ >= kSettleMs) {
    const Lock lock(port_);
    if (wanted() && !ready_ && !doubted_) {
      ready_ = changed_ = true;
      short_ticks_ = nothing_ticks_ = blind_ticks_ = 0;
    }
  }

  if (!may_start || (unknown_ ? now_ms - since_ms_ < kRetryMs : on == supplied_)) return false;
  switching_to_ = on;
  switching_ = true;
  port_.switch_supply(on);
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
  if (fault_) return protocol::Error::kLatchedFault;
  set_ = current;
  changed_ = true;
  return protocol::Error::kNone;
}

void LightOutput::clear() { fault_ = false; }

void LightOutput::stop() {
  const Lock lock(port_);
  off();
}

}  // namespace upbox
