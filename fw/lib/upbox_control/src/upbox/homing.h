// SPDX-License-Identifier: GPL-3.0-or-later
// The parts of a homing, and whether the home switch is allowed to be active in any other move (FW-36; #288).
#pragma once

#include <cstdint>

#include "upbox/home_switch.h"

namespace upbox {

// The settings of the channel. They must not change while the motor moves.
struct HomeAxis {
  bool up;              // `home_dir`: home is where positions rise
  std::int32_t home;    // `home_pos`
  std::int32_t travel;  // `max`
  std::int32_t backlash, usteps, speed, accel;

  // Around home the switch can still be active on the way out. At most 100 * 256 + 10000 = 35600. A homing also backs off so
  // far. Error 1 comes although the switch works:
  // - if the motor stands further behind the place where it releases. Each `:75` then moves it this far outward.
  // - if play and hysteresis together are more than this: every time.
  // - if a hit is seen too late: with less than 5 ms of bounce only in a very fast move at 1 microstep, in the simulator above
  //   about 13000 steps/s with the measured hysteresis, and less with more.
  std::int32_t release() const { return 100 * usteps + backlash; }
  // So far apart, two places still count as the same.
  std::int32_t spread() const { return 2 * usteps; }
};

// Where the motor was when a move towards home made the switch active, if one did.
struct HomeHit {
  bool valid = false;
  std::int32_t at = 0;
};

// Every other move of a channel with a home switch: is the switch active where the position does not allow it?
class HomeRule {
 public:
  // Before the first step of the move.
  void start(const HomeAxis& axis, bool trusted, bool active);
  // Before the first step, and then in each tick after that of the switch. `inward`: the last step went towards home, or the
  // first one will. Once false, it stays false: then the move ends, and a homing with `hit()` follows.
  bool allows(const HomeSwitch& sensor, std::int32_t at, bool inward);
  HomeHit hit() const { return hit_; }

 private:
  bool judge(const HomeSwitch& sensor, std::int32_t at, bool inward);

  HomeAxis axis_ = {};
  HomeHit hit_;
  bool trusted_ = false, active_ = false, refused_ = false;
};

// One homing: fast to the switch, back until it releases, slowly to the switch, back until it releases, and by count to the
// place of the slow hit. That place is home only if an earlier hit was there too. Otherwise the switch is approached once more
// (MartinLaza, 2026-12-31, #288: "Accept both").
// So a cable that comes off once, and comes back once or not, at any moment makes no home that is more than 2 full steps off with
// the default settings, as long as the switch bounces for less than 5 ms. That is assumed and not measured. In the simulator it
// was up to 4 full steps at `speed` 20000 and `accel` 100000, and with 8 ms of bounce up to 3.75, and up to 5 at that speed. With a second dropout in the same homing it can be hundreds of full steps off: two false hits in the same place
// look like the switch.
class Homing {
 public:
  enum class State : std::uint8_t {
    kIdle,
    kMoves,     // `part()` is next, or runs
    kHome,      // done: the motor stands at `home_pos`
    kNotFound,  // error 1, and the position is not trusted, also if no step was made
  };
  // A move with the normal ramp. Its `to` is always another place than where the motor stands.
  struct Part {
    std::int32_t to, speed;
  };
  static constexpr std::uint32_t kTurnMs = 40;  // the longest time from the end of a part to the first step of the next one

  // All of these while the motor stands, and next() only after it stood for longer than the filter of the switch. The switch
  // is as `sensor` says now. start() is for `:75`: it searches up to 1.1 times the travel for the switch. start_after() is for a
  // move that turned into a homing, with the hit of its rule: a switch that is not there again is not found.
  // Positions are up to 1.0e9, and a homing goes at most 1.1e7 + 6 * 48400 further.
  State start(const HomeAxis& axis, const HomeSwitch& sensor, std::int32_t at) { return begin(axis, sensor, at, {}, true); }
  State start_after(HomeHit hit, const HomeAxis& axis, const HomeSwitch& sensor, std::int32_t at) {
    return begin(axis, sensor, at, hit, false);
  }
  State next(const HomeSwitch& sensor, std::int32_t at);
  // In each tick after that of the switch, also while the motor stands. True: slow down now. Again true changes nothing.
  bool caught(const HomeSwitch& sensor);
  // The homing ends here, for whatever reason.
  void stop();

  State state() const { return state_; }
  Part part() const { return part_; }

  // The longest time in ms from the first step until the end, turns included.
  static std::uint64_t longest(const HomeAxis& axis);
  // The same for a move of `steps` that turns into a homing: only what comes after the switch was hit.
  static std::uint64_t longest_after_hit(const HomeAxis& axis, std::uint32_t steps);

 private:
  enum class Stage : std::uint8_t { kSeek, kBackOff, kApproach, kReturn };
  struct Place {
    std::int32_t at, late;  // the switch changed up to `late` steps before `at`
  };
  static constexpr int kApproaches = 2;
  static constexpr int kHits = 3;

  static std::int32_t fast(const HomeAxis& axis);
  static std::int32_t slow(const HomeAxis& axis);
  static std::uint64_t after_hit(const HomeAxis& axis, std::uint32_t overrun);

  State begin(const HomeAxis& axis, const HomeSwitch& sensor, std::int32_t at, HomeHit hit, bool search);
  State run(Stage stage, std::int32_t to, std::int32_t speed);
  State end(State state);
  State seek(std::int32_t at);
  State back_off(std::int32_t from);
  State approach();
  State hit(bool active, std::int32_t at);
  void keep(std::int32_t at, std::int32_t speed);
  bool matches(const Place& earlier, std::int32_t at) const;
  std::int32_t outward(std::int32_t from, std::int32_t steps) const { return axis_.up ? from - steps : from + steps; }

  HomeAxis axis_ = {};
  State state_ = State::kIdle;
  Stage stage_ = Stage::kSeek;
  Part part_ = {};
  bool search_ = false;
  bool seeks_ = false;          // `farthest_` is set
  std::int32_t farthest_ = 0;   // where seeking ends
  Place hits_[kHits + 1] = {};  // places where the switch became active on the way in, and still was after the stop
  int places_ = 0;              // in `hits_`
  int found_ = 0;               // hits of the parts, also those that did not last
  int approaches_ = 0;
  bool sure_ = false;           // the last hit was slow, and where an earlier one was

  // The tick writes them while `watching_`, else the main loop.
  volatile bool watching_ = false;
  volatile bool caught_ = false;
  volatile std::int32_t caught_at_ = 0;
};

}  // namespace upbox
