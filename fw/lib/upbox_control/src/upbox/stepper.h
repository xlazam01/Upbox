// SPDX-License-Identifier: GPL-3.0-or-later
// The one move that may run: its step pulses, how it ends, and where each motor stands (FW-30, FW-32, FW-34, FW-37; #347).
#pragma once

#include <cstdint>

#include "upbox/frame.h"
#include "upbox/motor_drivers.h"
#include "upbox/move_heat.h"
#include "upbox/position_store.h"
#include "upbox/settings.h"
#include "upbox/step_ramp.h"

namespace upbox {

// The step timers. The hardware makes the edge, so a late interrupt cannot move it, and the edge after it waits for that
// interrupt, so none goes uncounted.
class StepPort {
 public:
  // The counter of this channel starts, 16 bits at kStepTicksHz. STEP is low. `negative`: the level of DIR.
  virtual void open(int channel, bool negative) = 0;
  // All of the open channel. Ends the pulse before. When the counter gets to `at`, the interrupt comes, and with it a rising
  // edge on STEP if `edge`. Too late for `at`: as soon as possible. Returns when. One call, because each costs the
  // interrupt 0.2 us.
  virtual std::uint16_t arm(std::uint16_t at, bool edge) = 0;
  // In the interrupt: true once for each arm().
  virtual bool take() = 0;
  // No edge comes after this, and STEP is low. True if the counter got to `at` and take() did not see it.
  virtual bool close() = 0;
  // Not while a channel is open: up to 512 edges on STEP, 1 us apart, which nobody counts. It waits for them.
  virtual void pulse(int channel, bool negative, int count) = 0;
  // Keeps the interrupt away, and that of the tick too. Not nested.
  virtual void lock() = 0;
  virtual void unlock() = 0;

 protected:
  // A longer wait goes in parts, so more than this ahead means that it has passed, by up to 3 ms.
  static constexpr std::uint16_t kLongest = 40000;
  static constexpr std::uint16_t kAhead = 16;  // 2 us from reading the counter until the edge is armed
  // For arm(), with all interrupts locked from reading `now` on.
  static std::uint16_t reachable(std::uint16_t at, std::uint16_t now) {
    const auto ahead = static_cast<std::uint16_t>(at - now);
    return ahead < kAhead || ahead > kLongest ? static_cast<std::uint16_t>(now + kAhead) : at;
  }
  ~StepPort() = default;
  friend class Stepper;
};

class Stepper final : public StepStop {
 public:
  static constexpr int kCount = MotorDrivers::kCount;
  static constexpr std::int32_t kFarthest = 1000000000;  // so no sum of two positions passes 32 bits
  static constexpr std::uint32_t kSettleMs = 20;  // from the current to the first step, and at the turn: the rotor swings (assumed)

  enum class State : std::uint8_t { kIdle = 1, kMoving = 2, kHalting = 4 };  // as in `:70`
  // Why the last move ended. kLost: 12 V went away. kNotStored: before its first step, as the EEPROM did not take the note.
  enum class End : std::uint8_t { kNone, kDone, kHalted, kLost, kFault, kTimeout, kNotStored };
  struct Reading {
    State state;
    std::int32_t position, target;  // `target` is that of the last move
    bool trusted;                   // can go later than its cause: PROTOCOL, "Driver reset at rest" and "Details of moves"
    End end;                        // of the last move
  };

  Stepper(StepPort& port, MotorDrivers& drivers, const Settings& settings, PositionStore& store)
      : port_(port), drivers_(drivers), settings_(settings), store_(store) {}

  // Once, after the settings were read, but not in safe mode: where the motors stood when the box stopped.
  void restore();

  // What start() answers for channel 1 or 2, whatever the target: first what waiting does not cure.
  protocol::Error check(int channel) const;
  // Channel 1 or 2. The state is kMoving at once; the first step waits until the coils carry their current and the EEPROM says
  // that the position is not trusted. Refused while any motor moves, and if it would heat the box too much (ST-14). The
  // position need not be trusted. To where it stands already: no move, and the coils stay as they are.
  protocol::Error start(int channel, std::int32_t target) { return start(channel, target, target); }
  // May this channel have its run current for a motion of `ms`, from its first step to its last, with the turns in it? One
  // that start() does not see as a whole, as a homing, has to ask for all of it before its first part.
  bool cool_enough(int channel, std::uint64_t ms) const;
  // First to `past`, then to `target`: one move, and a halt in either part ends it.
  protocol::Error start(int channel, std::int32_t target, std::int32_t past);
  // Where a move has to go first, so that it ends outward with all the play of `mot.n.backlash` taken out, as far as 0 lets
  // it. `target` if it need not.
  std::int32_t past(int channel, std::int32_t target) const;
  // Slows down. A move without a step yet ends at once.
  void halt(int channel);
  void halt() { halt(channel_); }
  protocol::Error set_position(int channel, std::int32_t position);  // trusted from now on

  Reading read(int channel) const;
  bool moving() const { return phase_ != Phase::kNone; }
  bool moving(int channel) const { return moving() && channel == channel_; }
  // 1 to 3. Its settings changed, or are about to.
  void distrust_position(int channel);
  // Every position is stored, or cannot be. Until then a restart could lose one.
  bool settled() const;
  bool take_timeout();  // true once after a move that could not start in time

  const MoveHeat& heat() const { return heat_; }  // for the tests

  // The interrupt of the port.
  void on_timer();
  // Every millisecond, from an interrupt.
  void tick(bool powered) {
    if (powered) return;
    lost_ = true;
    cut();
  }
  // MotorDrivers calls it before it switches the coils off, from its tick too.
  void cut() override;
  bool set_back(int channel, int pulses) override;  // it calls this one from the main loop
  // The main loop calls it all the time, after that of the drivers.
  void regulate(std::uint32_t now_ms, bool powered);

  std::uint32_t late() const { return late_; }  // steps since the start of the box that came too late

 private:
  enum class Phase : std::uint8_t { kNone, kWaiting, kPulses, kTurning };  // kTurning: between the two parts

  static constexpr std::uint32_t kStartMs = 3000;   // until the first step, else the move ends with error 2
  static constexpr std::uint32_t kStandMs = 50;     // the run current after the last step, for the same reason
  // The counter has 16 bits, so a longer wait goes in parts. The last one is never short.
  static constexpr std::uint32_t kLongest = StepPort::kLongest, kPart = 32768;

  void arm_next();
  void begin_pulses();
  void aim(std::int32_t at);
  void turn(std::uint32_t now_ms);
  void finish(End end, std::uint32_t now_ms);
  void count_heat(std::uint32_t now_ms);
  std::uint64_t duration(int index, std::int32_t target, std::int32_t past) const;

  // Shared with the interrupts, and written under lock() outside that of the timer. First, because short offsets save that
  // interrupt 1 us.
  volatile bool running_ = false;
  bool edge_ = false;           // the part that runs ends with a step
  volatile bool complete_ = false;
  volatile bool halting_ = false;
  volatile bool lost_ = false;  // set by the tick
  volatile bool cut_ = false;   // the coils were off since the steps began
  std::uint16_t at_ = 0;
  std::uint32_t wait_ = 0;      // after the part that runs
  volatile std::uint32_t sent_ = 0;
  volatile std::uint32_t late_ = 0;
  StepRamp ramp_;

  StepPort& port_;
  MotorDrivers& drivers_;
  const Settings& settings_;
  PositionStore& store_;
  MoveHeat heat_;

  void advance(std::uint32_t now_ms, bool lost);
  // Faults of a driver and losses of 12 V show late, so the end of a move is sure only once both were looked at again.
  void judge_ends(bool lost);
  void judge_places(std::uint32_t now_ms);
  void distrust(int index);
  void note();
  void count_steps(int index);
  bool reversed(int index) const;
  std::int32_t play(int index) const;

  Phase phase_ = Phase::kNone;
  int channel_ = 1;
  std::int32_t position_[kCount] = {};  // without the steps of the move that runs
  std::int32_t target_[kCount] = {};
  std::int32_t from_[kCount] = {};      // before the move that runs, or is not sure yet
  bool trusted_[kCount] = {};
  End end_[kCount] = {};
  bool unsure_[kCount] = {};
  std::uint32_t ended_ms_[kCount] = {};
  std::uint32_t mishaps_[kCount] = {};  // of the driver, before the first step that is not sure yet
  std::uint32_t displaced_[kCount] = {};  // as the drivers counted it
  // The steps outward until the play is taken out, 0 to `backlash_`. That is the setting it was counted with: with another
  // one, after a start of the box and with the trust gone nobody knows, and then it is all of the play.
  std::int32_t play_[kCount] = {}, backlash_[kCount] = {};
  bool negative_ = false;
  bool returns_ = false;        // this part goes past the target
  bool moved_ = false;          // the first part is counted in position_
  std::uint32_t turned_ms_ = 0;
  bool timed_ = false;          // `began_ms_` is set
  std::uint32_t began_ms_ = 0;
  std::uint32_t current_ms_ = 0;  // the coils carry their current since then
  MotorDrivers::Coils before_ = MotorDrivers::Coils::kOff;  // the coils before the move
  int stands_ = 0;              // this channel keeps the run current for kStandMs
  std::uint32_t stood_ms_ = 0;
  bool timeout_ = false;
};

}  // namespace upbox
