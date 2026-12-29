// SPDX-License-Identifier: GPL-3.0-or-later
// The Dew Channels of the Base Unit: their PWM (FW-20), their currents, the limit of their duties together (FW-14), and
// what switches them off by itself: overcurrent, the fault signal of the switch, and a strap that takes 12 V down (FW-10
// to FW-12).
#pragma once

#include <cstdint>

#include "upbox/frame.h"
#include "upbox/power_outputs.h"
#include "upbox/settings.h"

namespace upbox {

// The switches, which are the same as those of the Power Outputs, and a memory that lasts through every reset but not
// through a power-on. In a mask, bit 0 is Dew Channel 1.
class DewChannelPort {
 public:
  static constexpr int kCount = 2;
  virtual void write(std::uint8_t on) = 0;  // sets the switches
  virtual void remember(std::uint32_t state) = 0;  // kStateBits
  // Of the last remember(), 0 if that is lost. False after a power-on.
  virtual bool remembered(std::uint32_t& state) const = 0;
  // The reduction, 0 (none) to kMostTotal - 1, beside the state and as lasting. 0 after a power-on, or if it is lost.
  virtual void remember_cut(std::uint8_t cut) = 0;
  virtual std::uint8_t remembered_cut() const = 0;
  // Measures the current-sense voltage of the channels in the mask now, once. For the tick only. False: no value.
  virtual bool sense_uv(std::uint8_t channels, std::int32_t (&uv)[kCount]) = 0;
  // Keeps DewChannels::tick() out while the main loop changes something. Not nested.
  virtual void lock() = 0;
  virtual void unlock() = 0;

 protected:
  ~DewChannelPort() = default;
};

class DewChannels {
 public:
  static constexpr int kCount = DewChannelPort::kCount;  // 3 and 4 are on the Extension Module
  static constexpr int kStateBits = 11 * kCount;
  static constexpr int kMostTotal = 100 * kCount;

  enum class Mode : std::uint8_t { kOff = 0, kManual = 1, kAutomatic = 2 };  // `:65#`
  using State = PowerOutputs::State;

  DewChannels(DewChannelPort& port, const Settings& settings) : port_(port), settings_(settings) {}

  // Once, after the settings were read. `safe`: they were not (FW-05), so `dew.n.max` is not known. No channel then gets
  // more than the duty that was kept, which was allowed before the reset, nor more than its share of the reduction. And
  // nobody measures the input, so a channel that is reduced gets more only by a command for itself.
  void start(bool safe);

  // Every millisecond, on the box from an interrupt; does nothing before start(). `powered`: 12 V reaches the switches.
  void tick(std::uint32_t now_ms, bool powered);

  State state(int channel, bool powered) const;
  Mode mode(int channel) const { return channels_[channel - 1].mode; }
  // For the automatic control: the duty of the automatic mode, within the limits of the channel, before any reduction.
  int automatic(int channel) const;
  void set_automatic(int channel, int duty);  // does nothing in another mode
  // How often the automatic mode was entered since the start. A command that finds it running does not count.
  std::uint32_t automatic_starts(int channel) const { return channels_[channel - 1].starts; }
  bool can_heat(int channel) const;           // with 12 V: it is not waiting for anything
  int duty(int channel, bool powered) const;  // now applied, in %. 0 while the channel does not heat
  int manual(int channel) const;              // as commanded: before every limit, and also in another mode
  std::uint8_t latched() const;  // bit 0: Dew Channel 1 is latched off

  // The limit of both duties together (FW-14), in %. When they want more, each gets the same share of what it wants, but
  // at least 1 %. What was commanded stays as it is.
  int total_limit() const { return total_; }
  void limit_total(int percent);        // 1 to kMostTotal, which is no limit
  bool reduced(int channel) const;      // it gets less than it wants, or will when it heats again
  struct Heat {
    int duty;                 // of both together, now applied, in %
    int least;                // what the lowest limit leaves of that
    bool waits;               // one that is on does not heat now, see duty()
    std::int32_t ma_percent;  // the current of each times its duty. One whose current is not known counts 0
  };
  Heat heat() const;

  // The current in the on-time. 0 while the channel does not heat. False if there is no value: no 12 V, not measured
  // (yet).
  bool current_ma(int channel, bool powered, std::int32_t& ma) const;

  static constexpr int kSameDuty = -1;
  protocol::Error set(int channel, Mode mode, int duty, bool powered);
  protocol::Error clear(int channel);  // the channel stays off

 private:
  // Times of a current count only the on-time.
  static constexpr int kFastMs = 10;    // above 1.5 times `trip_ma`
  static constexpr int kSlowMs = 2000;  // the mean of the last readings above 1.1 times
  static constexpr int kMean = 44;      // readings, one per millisecond
  static constexpr int kBlankMs = 3;    // after a switch-on by command (FW-11)
  static constexpr std::uint32_t kClearMs = 101;      // IN low for 100 ms (FW-12). now_ms_ can be 1 ms old at a clear
  static constexpr std::int32_t kFaultUv = 2000000;  // the fault signal of the switch, see PowerOutputs

  // A shorted strap can take 12 V down before its current is seen: pulses of 60 us, some 200 a second. So every loss
  // of 12 V near an on-time puts all channels off, and the suspects then show one by one whether 12 V holds. The
  // Host Output, which charges its device after each loss, sees too few of them to be latched for it.
  static constexpr int kLosses = 3;                 // in a row, to latch
  static constexpr std::uint32_t kPauseMs = 200;    // of 12 V without a break, after a loss
  static constexpr std::uint32_t kSteadyMs = 1000;  // 12 V before the first loss that counts

  static constexpr int kPeriod = 1000;  // the phase in one period of the PWM. It grows by `dew.pwm_hz` per millisecond

  struct Channel {
    Mode mode = Mode::kOff;   // as commanded
    bool clearing = false;    // IN stays low, whatever was commanded
    std::uint8_t duty = 0;    // of the manual mode, as commanded, also in another mode
    std::uint8_t automatic = 0;  // the duty of the automatic mode
    std::uint32_t starts = 0;    // of the automatic mode, by command
    std::uint8_t limit = 100;  // below 100 only in safe mode
    // Below 100 only in safe mode: the most after a command, which is its part of the reduction at the start, for one that
    // was off the part it would have had; and the most now, which goes down with every duty the other one leaves it.
    std::uint8_t share = 100, most = 100;
    std::uint8_t kept = 0;     // the duty in the last remember()
    std::uint32_t clear_ms = 0;
    int phase = 0;
    int credit = 0;  // on-time that is due, in the unit of the phase
    int losses = 0;  // of 12 V in a row; above 0 the channel is a suspect
    int blank = 0;   // on-time since the switch-on, up to kBlankMs
    int fast_ms = 0, slow_ms = 0;  // on-time above the stage
    std::int32_t readings[kMean];
    std::int32_t sum = 0;  // below kMean * kFaultUv = 8.8e7
    int count = 0, next = 0;
    OverloadLimits<15, 11> limits;  // of the two stages
  };

  static constexpr std::uint8_t bit(int channel) { return static_cast<std::uint8_t>(1U << (channel - 1)); }
  int limited(const Channel& c, int duty) const;
  int allowed(const Channel& c) const {  // its duty within the limits, also while off
    return limited(c, c.mode == Mode::kAutomatic ? c.automatic : c.duty);
  }
  int wanted(int channel) const {  // before the reduction
    return channels_[channel - 1].mode != Mode::kOff ? allowed(channels_[channel - 1]) : 0;
  }
  // What a reset now leaves of that: remember() keeps a channel that is being cleared as off.
  int stays(int channel) const { return channels_[channel - 1].clearing ? 0 : wanted(channel); }
  int part(int channel, int total, bool next = false) const;
  int applied(int channel) const;
  bool heats(int channel) const { return wanted(channel) > 0; }  // the reduction never goes to 0 %
  // Off for now, although it is on: until 12 V is steady after a start, after a loss of 12 V, or because it is being
  // cleared. Without the first, a strap that is shorted at the start would take 12 V down for ever and never latch.
  bool held(int channel) const {
    return (!steady_ && !safe_) || paused_ || (trial_ != 0 && trial_ != channel) || channels_[channel - 1].clearing;
  }

  void judge();
  void judge(int channel, std::int32_t uv);
  void watch_supply(bool powered);
  void next_trial();
  void align(int channel);
  void drive(bool powered);
  static void forget(Channel& c);
  void latch(int channel, std::uint8_t& kind);
  void remember();
  void hold_down();
  int kept_total() const;
  void remember_total(int total);

  DewChannelPort& port_;
  const Settings& settings_;
  bool started_ = false;
  bool safe_ = false;
  std::uint32_t now_ms_ = 0;  // of the last tick
  Channel channels_[kCount];
  int total_ = kMostTotal;       // the limit of all duties together
  int total_kept_ = kMostTotal;  // the last one the port got
  std::uint8_t overcurrent_ = 0;
  std::uint8_t switch_fault_ = 0;
  std::uint8_t pins_ = 0;    // since the last tick
  std::uint8_t before_ = 0;  // in the millisecond before that
  bool measured_ = false;    // the last reading

  bool powered_ = false;          // at the last tick
  bool steady_ = false;           // 12 V was there for kSteadyMs once
  std::uint32_t powered_ms_ = 0;  // since when it is there
  bool paused_ = false;           // since pause_ms_, after a loss
  std::uint32_t pause_ms_ = 0;
  int trial_ = 0;       // the suspect that may be on now, alone; 0: no suspects
  bool tried_ = false;  // it was on, since tried_ms_
  std::uint32_t tried_ms_ = 0;
};

}  // namespace upbox
