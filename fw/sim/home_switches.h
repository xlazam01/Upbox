// SPDX-License-Identifier: GPL-3.0-or-later
// The home switches of the simulator, each behind a drive with play. The unit tests use them too.
#pragma once

#include <algorithm>
#include <cstdint>

#include "upbox/home_switch.h"

namespace sim {

// Places are in 1/256 of a full step, as Tmc2209::shaft.
struct HomeContact {
  bool opens = false;  // at home; else it closes there
  bool up = false;     // home is where the shaft counts up
  std::int64_t edge = 0;           // where the load operates the switch
  std::int64_t hysteresis = 3200;  // it releases that far out: 200 steps of 1/16, measured on the Esprit focuser (test plan 6.10)
  std::int64_t play = 0;           // between the motor and the load
  int bounce_ms = 0;               // after each change the level is random for so long; not measured
  bool cable_off = false;
  bool flipped = false;            // a false read

  // A switch for a motor that stands at `shaft`: it operates `steps` full steps from there. Below 0 is where the shaft counts
  // down.
  void fit(bool opens_there, std::int64_t shaft, int steps) {
    opens = opens_there;
    up = steps > 0;
    edge = shaft + std::int64_t{steps} * 256;
    cable_off = false;
    place(shaft, false);
  }
  // The motor stands at `shaft`, and all of the play is taken out inward or outward. `held`: the load comes from the switch,
  // so that it can still be operated.
  void place(std::int64_t shaft, bool inward, bool held = false) {
    load_ = inward ? out(shaft) + play : out(shaft);
    operated_ = load_ <= out(edge) || (held && load_ < out(edge) + hysteresis);
    bouncing_ = 0;
  }
  // Every millisecond.
  void step(std::int64_t shaft) {
    // The motor pushes the load outward at once, and inward only once the play is used up.
    load_ = std::min(std::max(load_, out(shaft)), out(shaft) + play);
    const bool operated = load_ <= out(edge) || (operated_ && load_ < out(edge) + hysteresis);
    if (operated != operated_) bouncing_ = bounce_ms;
    operated_ = operated;
    noisy_ = bouncing_ > 0;
    if (noisy_) --bouncing_;
    seed_ = seed_ * 1664525U + 1013904223U;
  }
  bool high() const {
    if (cable_off) return true;
    const bool operated = noisy_ ? (seed_ >> 16 & 1) != 0 : operated_;
    return (operated == opens) != flipped;
  }
  // Where the motor is when it operates the switch on the way in.
  std::int64_t home() const { return up ? edge + play : edge - play; }

 private:
  std::int64_t out(std::int64_t place) const { return up ? -place : place; }  // larger is further from home

  std::int64_t load_ = 0;  // as out()
  bool operated_ = false, noisy_ = false;
  int bouncing_ = 0;
  std::uint32_t seed_ = 288;
};

class HomeSwitches final : public upbox::HomeSwitchPort {
 public:
  HomeContact contact[2];

  HomeSwitches() {  // no switch is connected
    for (HomeContact& c : contact) c.cable_off = true;
  }
  // Every millisecond, with the place of both motors.
  void step(std::int64_t shaft1, std::int64_t shaft2) { contact[0].step(shaft1), contact[1].step(shaft2); }

  bool high(int channel) const override { return contact[channel - 1].high(); }
};

}  // namespace sim
