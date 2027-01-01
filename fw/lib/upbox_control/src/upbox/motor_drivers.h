// SPDX-License-Identifier: GPL-3.0-or-later
// Stepper Channels 1 and 2 without their motion (stepper.h): the supply behind one eFuse, both TMC2209 and the current of
// the coils (REQ-ST, FW-31, FW-38).
#pragma once

#include <cstdint>

#include "upbox/frame.h"
#include "upbox/input.h"
#include "upbox/settings.h"
#include "upbox/tmc2209.h"

namespace upbox {

// The eFuse in front of both drivers. Each call starts a transfer over the internal I2C bus.
class MotorSupplyPort {
 public:
  enum class State : std::uint8_t { kDone, kBusy, kFailed };
  virtual void switch_on(bool on) = 0;
  virtual void read_fault() = 0;
  virtual State state() = 0;       // of that
  virtual bool fault() const = 0;  // the eFuse signalled one at the last read_fault()

 protected:
  ~MotorSupplyPort() = default;
};

// The step pulses, as the drivers see them.
class StepStop {
 public:
  virtual void cut() = 0;  // no step comes after this. Also from the 1 ms interrupt
  // So many edges on STEP that no position counts, at 256 microsteps. MSCNT goes up if `pulses` > 0. False: not now, a motor
  // moves.
  virtual bool set_back(int channel, int pulses) = 0;

 protected:
  ~StepStop() = default;
};

class MotorDrivers {
 public:
  static constexpr int kCount = 2;
  // kRest: hold, or no current if `hold_ma` is below the smallest step. kMove: the run current, also between two steps: with
  // the hold current the driver would go down to it before the next step below 5.7 steps/s.
#ifdef UPBOX_COIL  // env g0b1_coil, for the bench: kRun is the run current at rest, for kRunMs, then kRest
  enum class Coils : std::uint8_t { kOff, kRest, kMove, kRun };
  static constexpr std::uint32_t kRunMs = 10000;
#else
  enum class Coils : std::uint8_t { kOff, kRest, kMove };
#endif
  struct Reading {
    bool known;                // else the next four are 0: no supply, not fitted, or no answer
    std::int32_t temperature;  // the highest limit passed: 0, 120, 143, 150 or 157 °C
    bool prewarning;
    std::uint16_t position;    // MSCNT: 0 to 1023 in four full steps, and 0 after a reset
    bool was_reset;            // since clear(): it lost its registers, and its coils went off
  };

  MotorDrivers(MotorSupplyPort& supply, MotorPort& port, const Settings& settings, const InputPort& input, StepStop& steps)
      : supply_(supply), port_(port), bus_(port), settings_(settings), input_(input), steps_(steps) {}

  // At once after a change of the settings: what they switch off stays off, also if the next command of the same packet
  // changes them back. regulate() does it too.
  void settle();

  // Once, after the settings were read. In safe mode they were not, and the drivers stay off (FW-05).
  void start(bool safe) { safe_ = safe; }

  // Every millisecond, from an interrupt: a loss of 12 V switches the coils off, and only the main loop lets them come
  // back. ENN goes low only here, so that such a loss cannot come between the decision and the pin.
  void tick(bool powered) {
    if (!powered) lost_ = true;
    enable(allowed_ && !lost_);
  }

  // The main loop calls both all the time. `powered`: 12 V is there. poll() is true while it uses the internal I2C bus.
  // `may_start`: nobody else does.
  void regulate(std::uint32_t now_ms, bool powered);
  bool poll(std::uint32_t now_ms, bool may_start);
  bool on_bus() const { return transfer_ != Transfer::kNone; }

  // Channel 1 or 2. The coils follow later: ready() is true once they carry their current and the driver is tuned to it.
  // They go off for good with a fault, also with that of the other channel if its driver cannot be told to switch off,
  // a reset of the driver, stop(), `fitted` = 0, and at rest with `hold_ma` below the smallest step or after `idle_off`. They
  // come back after a loss of 12 V that the driver survived.
  protocol::Error drive(int channel, Coils coils);
  protocol::Error check(int channel) const;  // what drive() would answer
  bool ready(int channel) const;
  bool fitted(int channel) const { return connected(channel - 1); }  // and not in safe mode
  bool current(int channel) const { return enabled_ && channels_[channel - 1].live; }  // in its coils
  // And that is the run current although it rests: StealthChop is being tuned, as when the coils come back after a loss of
  // 12 V, when 12 V rises and after a change of `run_ma`.
  bool rests_at_run(int channel) const;

  // For the mover. ENN is low:
  bool enabled() const { return enabled_; }
  Coils coils(int channel) const { return channels_[channel - 1].coils; }
  // kMove is still what the channel is to do, and its driver has not reported anything against it.
  bool may_move(int channel) const {
    const Channel& c = channels_[channel - 1];
    return c.coils == Coils::kMove && !c.trouble && connected(channel - 1);
  }
  void end_move(int channel, Coils to);  // from kMove to kRest or kOff. Does nothing if a fault was faster
  // A driver reports late, and so does the input. Counts what can have cost steps: a fault, also of the supply, a
  // reset, a loss of 12 V, or the supply off before it was looked at.
  std::uint32_t mishaps(int channel) const { return channels_[channel - 1].mishaps; }
  // The steps of a move begin, or have ended. `stepped`: at least one was sent. `complete`: none was cut, and `net` is their
  // sum, up with DIR high. MSCNT has to agree.
  void turning(int channel) {
    channels_[channel - 1].turning = true;
    mover_ = channel - 1;
  }
  void turned(int channel, std::uint32_t now_ms, bool stepped, bool complete, std::int32_t net);
  // How often the driver forgot where its motor stands and could not be set back: the motor can jump by up to two full
  // steps when its coils come on. Or MSCNT was not what the steps sent make it.
  std::uint32_t displaced(int channel) const { return channels_[channel - 1].displaced; }
  // Nothing of the mishaps, nor a loss of 12 V, was there until `ms`: all of them were looked at since, and so was the
  // place of the motor.
  bool fine_until(int channel, std::uint32_t ms) const;

  // Where the motor stands, as MSCNT of its driver. Before the first look, what it was when the box stopped: a driver that
  // was reset since is set back to it, and one that was not has to show it.
  void restore(int channel, std::uint16_t mscnt);
  bool place(int channel, std::uint16_t& mscnt) const;  // false: not known
  // It moved since. Or current was let into the coils, and the driver has not said yet whether a reset came before that.
  bool place_unsure(int channel) const { return channels_[channel - 1].place == Place::kUnknown || channels_[channel - 1].exposed; }
  bool placing(int channel) const;  // so, and the box is about to find it
  // The user has just said where the motor stands: whatever MSCNT is now, it is right.
  void accept_place(int channel);

  Reading read(int channel) const;
  bool supply_faulty() const { return supply_fault_; }
  bool fed_back() const { return fed_back_; }  // that fault most likely came from a motor. Never without it
  bool faulty(int channel) const { return channels_[channel - 1].fault; }
  bool take_failure();  // true once after a driver fault
  void clear();         // the faults and `was_reset`
  void stop(int channel);  // coils off
  void stop() { stop(1), stop(2); }
#ifdef UPBOX_COIL
  int first_gstat(int channel) const { return channels_[channel - 1].first_gstat; }  // since the box switched the supply off, or -1
  protocol::Error bench_pulses(int channel, int pulses);  // sets it back to somewhere else, 1/256 of a full step each
#endif

 private:
  enum class Transfer : std::uint8_t { kNone, kOn, kOff, kFault };
  // One look at a driver, and what it is to be told.
  enum class Step : std::uint8_t { kNone, kGstat, kStatus, kPosition, kCountBefore, kClear, kReset, kWrite, kResetAfter, kCountAfter, kGconf, kChopconf };

  // The order of writing. CHOPCONF, which switches the coils, goes first to switch them off and last to switch them on.
  // GCONF comes after the current: before it, the current follows VREF, which is at ground, and is 0. After a reset too, and
  // then TOFF is 3. So the GCONF that ends this is written only for coils that are to have current, between two looks for a
  // reset. It is the only write that can let current into a driver that was reset.
  static constexpr int kRegisters = 11;
  static constexpr std::uint8_t kAddress[kRegisters] = {
      tmc::kChopconf, tmc::kSlaveconf, tmc::kIholdIrun, tmc::kTpowerdown, tmc::kTpwmthrs, tmc::kTcoolthrs,
      tmc::kCoolconf, tmc::kVactual,   tmc::kPwmconf,   tmc::kGconf,      tmc::kChopconf};
  static constexpr int kCurrent = 2, kMode = 9, kLast = kRegisters - 1;
  struct Registers {
    std::uint32_t value[kRegisters];
  };
  // MSCNT when the motor stood last, which a reset of the driver puts to 0. kNever: not looked at since the start of the
  // box, which did not move it either. kUnknown: it moved, and was not looked at since.
  enum class Place : std::uint8_t { kNever, kUnknown, kKnown };

  struct Channel {
    Coils coils = Coils::kOff;
    std::uint32_t rested_ms = 0;  // in kRest, up to the longest `idle_off`, so that it does not wrap
    Registers written = {}, writing = {};
    bool known = false;       // `written` is in the driver
    bool gconf_known = false;  // GCONF is `gconf`, also after another write failed: writing it again would let current in
    std::uint32_t gconf = 0;
    bool configured = false;  // it was, since the supply was switched on: a reset is news
    bool clear_flags = false;
    std::uint32_t flags = 0;  // of GSTAT, as this look has read them
    bool checked = false;     // looked at since 12 V came
    bool cleared = false;     // the fault, and not looked at since: what it reports is old
    bool live = false;        // the driver has confirmed that its bridges are on
    bool maybe_live = false;  // or was told so, and has not confirmed that they are off
    bool arming = false;      // the current no longer follows VREF, and nothing after that is confirmed: ENN does not go low
    bool exposed = false;     // so while ENN was low, and GSTAT not read since. If that shows a reset, it can have come
                              // before the write: then the coils had current at a wrong place. Also after a loss of 12 V
#ifdef UPBOX_COIL
    std::uint32_t run_ms = 0;
    int first_gstat = -1;
#endif
    std::uint32_t mishaps = 0;
    std::uint32_t look_ms = 0, looked_ms = 0;  // when this look began, and the last one that worked
    std::uint32_t due_ms = 0;
    Place place = Place::kNever;
    std::uint16_t where = 0;  // kKnown
    std::uint16_t seen = 0;   // `unsure`: read once, and a reset can have come before that
    bool unsure = false;
    bool counted = false;     // kUnknown: MSCNT has to be `expected`, less than one step of `step` counts away, because the
                              // driver may round its first step after a change of `usteps`
    std::uint16_t expected = 0, step = 0;
    bool accept = false;
    bool turning = false;
    bool back = false;        // to be set back: the bridges stay off, and it has 256 microsteps
    bool pushed = false;      // the pulses for that were sent
    bool doubted = false;     // and MSCNT was wrong after them, once
    std::uint32_t stepped_ms = 0;  // the last edge on STEP
    std::uint32_t displaced = 0;
    int failures = 0;         // in a row
    std::uint32_t failed_ms = 0;
    bool trouble = false;     // it reports a short or overtemperature: a fault, or 12 V went away
    std::uint32_t trouble_ms = 0;
    // StealthChop measures the coil at rest at the run current. The result holds for that current and that voltage.
    bool tuned = false, tuning = false;
    std::uint32_t tuning_ms = 0;
    int tuned_step = 0;
    std::int32_t tuned_mv = 0;
    std::uint32_t status = 0;
    std::uint16_t position = 0;
    // `silent`: it did not answer although 12 V was there. A fault only once the supply is known to be fine.
    bool silent = false;
    // Kept until clear() or a start of the box.
    bool fault = false, was_reset = false;
  };

  static constexpr std::uint32_t kSettleMs = 200;  // from the supply to the first packet: VMOT rises in 116 ms at most
  // So long off before it comes on again, unless 12 V went away, so that a driver that does not answer forgets its registers
  // and has no current then (FW-38). The supply needs 0.24 s from 12 V to 3.6 V (measured, #550), and 0.82 s at most from
  // 15.5 V to 3.0 V (calculated, with an assumed lowest current of the drivers and an assumed lowest reset level).
  static constexpr std::uint32_t kOffMs = 1000;
  static constexpr std::uint32_t kReadMs = 200;    // between two looks at a driver
  static constexpr std::uint32_t kAgainMs = 10;    // after a bad answer
  static constexpr int kTries = 3;
  // The driver spreads a step over the time of the one before, up to 2^20 clocks, 92 ms at 11.4 MHz (datasheet p. 62).
  // MSCNT is read after that.
  static constexpr std::uint32_t kStillMs = 100;
  static constexpr std::uint32_t kTuneMs = 160;    // more than 130 ms at rest (datasheet p. 36)
  // The eFuse signals a fault for 110 ms, then tries again by itself. Also a reverse current, while VMOT is above 12 V.
  static constexpr std::uint32_t kFaultReadMs = 50, kFaultAgainMs = 10;
  static constexpr int kFaultReads = 2;             // in a row (FW-38)
  // So many without a signal after a driver failed, kFaultReadMs apart, and the supply is not to blame: in a lasting
  // short the eFuse is silent only while it tries again, until it is too hot.
  static constexpr int kQuietReads = 2;
  // A motor that feeds current back makes the eFuse signal too (#548). With everything off its driver still has a supply: the
  // capacitors keep it for 37 ms at least (calculated). An overload empties them in 2 ms. So GSTAT is read once in between, if
  // the motor had steps so shortly before the signal, and the supply went off so soon after it.
  static constexpr std::uint32_t kMovedMs = 60, kPromptMs = 20, kAskFromMs = 10, kAskUntilMs = 30;
  static constexpr std::uint32_t kConfirmMs = 150;  // a loss of 12 V shows up to 100 ms late
  static constexpr std::uint32_t kRetryMs = 100;    // when the I/O expander did not answer
  static constexpr int kLosses = 3;                 // of 12 V in a row, each so soon after the supply came on
  static constexpr std::uint32_t kSoonMs = 1000;

  bool connected(int index) const;
  bool wanted(std::uint32_t now_ms) const;
  bool moved_lately(std::uint32_t now_ms) const;
  void ask(std::uint32_t now_ms, TmcBus::Result result);
  bool powered_after(std::uint32_t event_ms) const;
  bool supply_fine_after(std::uint32_t event_ms) const;
  bool stealth(int index) const;
  bool energized(int index) const;  // as `coils` and the settings want it
  Registers registers(int index) const;
  bool outdated(int index) const;
  void enable(bool on) {
    if (!on) {
      steps_.cut();  // first: a step without current would be lost
      enabled_ = false;
    }
    port_.enable(on);
    if (on) enabled_ = true;
  }
  void report_trouble(std::uint32_t now_ms, Channel& c);
  void coils_off();
  void lose(std::uint32_t now_ms);
  void break_off();
  void forget(bool retry = false);
  bool stuck(int index) const;
  void judge(std::uint32_t now_ms);
  void tune(std::uint32_t now_ms, int index);
  bool may_enable(std::uint32_t now_ms) const;
  void talk(std::uint32_t now_ms);
  void go(std::uint32_t now_ms, Step step);
  void answered(std::uint32_t now_ms);
  void next_write();
  void see_place(Channel& c);
  void set_back(Channel& c);
  std::uint32_t next_look(std::uint32_t now_ms, const Channel& c) const;
  void failed(std::uint32_t now_ms);
  void finish(std::uint32_t now_ms);

  MotorSupplyPort& supply_;
  MotorPort& port_;
  TmcBus bus_;
  const Settings& settings_;
  const InputPort& input_;
  StepStop& steps_;
  bool safe_ = false;
  bool begun_ = false;
  std::uint32_t regulated_ms_ = 0;

  volatile bool allowed_ = false;  // written by the main loop alone
  volatile bool lost_ = false;     // set by the tick
  volatile bool enabled_ = false;

  Transfer transfer_ = Transfer::kNone;
  bool on_ = false;
  bool unknown_ = false;           // the last switching failed
  bool for_good_ = false;          // it goes off, and not because 12 V did
  std::uint32_t switched_ms_ = 0;  // the last switching
  std::uint32_t off_ms_ = 0;       // it went off, and 12 V was there
  std::uint32_t since_ms_ = 0;     // the drivers have their supply since then
  bool powered_ = false;
  std::uint32_t fault_read_ms_ = 0;
  int faults_seen_ = 0;  // in a row
  int quiet_reads_ = 0;  // in a row, up to kQuietReads
  std::uint32_t quiet_ms_[kQuietReads] = {};  // when they began, the oldest first
  bool doubt_ = false;   // the eFuse signalled: a fault, or 12 V went away
  std::uint32_t doubt_ms_ = 0;
  // Whether the driver of the motor that moved last outlives its supply. kAlive: it does. Belongs to `doubt_`.
  enum class Check : std::uint8_t { kNone, kSwitching, kWaiting, kAsked, kAlive };
  Check check_ = Check::kNone;
  std::uint32_t check_ms_ = 0;  // the supply went off
  int mover_ = 0;
  int losses_ = 0;
  bool supply_fault_ = false, fed_back_ = false;
  bool locked_ = false;  // until clear(): the fault of a driver that could not be told to switch off
  bool purge_ = false;  // the supply has to go off once, so that a silent driver forgets that its bridges are on
  bool failure_ = false;

  Channel channels_[kCount];
  int visited_ = 0;  // the driver that `step_` is about, or was
  Step step_ = Step::kNone;
  int next_register_ = 0;
  std::uint8_t count_ = 0;  // what IFCNT has to show
};

}  // namespace upbox
