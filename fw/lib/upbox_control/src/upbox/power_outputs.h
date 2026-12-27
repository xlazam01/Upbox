// SPDX-License-Identifier: GPL-3.0-or-later
// The Power Outputs of the Base Unit: which are on, at power-up and by command (FW-02, FW-03, FW-08), their currents,
// and what switches them off by itself: overcurrent and the fault signal of the switch (FW-10 to FW-12).
#pragma once

#include <cstdint>

#include "upbox/frame.h"
#include "upbox/settings.h"

namespace upbox {

// The switches, and a memory that lasts through every reset but not through a power-on. In a mask, bit 0 is
// Power Output 1.
class PowerOutputPort {
 public:
  virtual void write(std::uint8_t on) = 0;  // sets the switches
  // The low bits of `state` are the outputs to switch on right after a reset, before remembered() is asked.
  virtual void remember(std::uint16_t state) = 0;
  virtual bool remembered(std::uint16_t& state) const = 0;  // of the last remember(); false after a power-on
  // Voltage on the switch's current-sense resistor: the mean over some 40 ms, to show, and over the last
  // millisecond, to act on: no sample may be older than 1.5 ms. False if it is not measured.
  virtual bool sense_uv(int output, std::int32_t& uv) const = 0;
  // PowerOutputs::tick() asks for both once per output, and all belong to the same millisecond.
  virtual bool sense_now_uv(int output, std::int32_t& uv) const = 0;
  // The highest single sample of those sense_now_uv() takes the mean of.
  virtual bool sense_peak_uv(int output, std::int32_t& uv) const = 0;
  // Keeps PowerOutputs::tick() out while the main loop changes something. Not nested.
  virtual void lock() = 0;
  virtual void unlock() = 0;

 protected:
  ~PowerOutputPort() = default;
};

// Load current of a BTS7008 in mA: `uv` on 1.5 kOhm at 14800 A of load per A of sense current, times the gain
// `cal.po.n` in per mille (REQ-PO, PO-04).
constexpr std::int32_t load_ma(std::int32_t uv, std::int32_t gain) {
  return static_cast<std::int32_t>((std::int64_t{uv} * 148 * gain + 7500000) / 15000000);
}

// The load is above `tenths` / 10 of `trip_ma`. Without a division, for the interrupt. The products reach 5.9e12 and
// 1.35e12, so both need 64 bits.
constexpr bool overload(std::int32_t uv, std::int32_t gain, std::int32_t trip_ma, std::int32_t tenths) {
  return std::int64_t{uv} * 148 * gain * 10 > std::int64_t{trip_ma} * tenths * 15000000;
}

// The highest voltage that is no overload(): overload(uv, ...) is the same as uv > overload_uv(...), to the last uV. In 32
// bits, unsigned: 6000 * 15 * 46875 = 4.2e9 (`tenths` is odd after the loop, at most 15), and the rest times 32 is below
// 37 * 1200 * 32 = 1.5e6. At most 1.6e6 uV.
constexpr std::int32_t overload_uv(std::int32_t gain, std::int32_t trip_ma, std::int32_t tenths) {
  int shift = 3;  // 15000000 / 1480 = 46875 * 8 / 37
  for (; tenths % 2 == 0; tenths /= 2) ++shift;
  const std::uint32_t dividend = static_cast<std::uint32_t>(trip_ma) * static_cast<std::uint32_t>(tenths * 46875);
  const std::uint32_t divisor = 37U * static_cast<std::uint32_t>(gain);
  const std::uint32_t whole = dividend / divisor;
  return static_cast<std::int32_t>((whole << shift) + ((dividend - whole * divisor) << shift) / divisor);
}

// The limits of an output in uV, for the interrupt. They follow a changed setting or gain in the millisecond in which it is
// seen, and cost two comparisons in all others.
template <int kTenths, int kOtherTenths>
class OverloadLimits {
 public:
  void follow(std::int32_t gain, std::int32_t trip_ma) {
    if (gain == gain_ && trip_ma == trip_ma_) return;
    gain_ = gain;
    trip_ma_ = trip_ma;
    limit_ = overload_uv(gain, trip_ma, kTenths);
    other_ = overload_uv(gain, trip_ma, kOtherTenths);
  }
  std::int32_t limit() const { return limit_; }
  std::int32_t other() const { return other_; }

 private:
  std::int32_t gain_ = 0, trip_ma_ = 0;  // no setting can be 0
  std::int32_t limit_ = 0, other_ = 0;
};

// Reading minus level is the current above 1.1 times `trip_ma`, in units of about 2.6 uA. Both fit 32 bits, also for the
// interrupt: 2.0e6 * 1200 = 2.4e9 (unsigned) and 6000 * 111487 = 6.7e8. 111487 is 1.1 * 15e6 / 148, rounded up by 5 ppm.
constexpr std::int32_t slow_reading(std::int32_t uv, std::int32_t gain) {
  return static_cast<std::int32_t>(static_cast<std::uint32_t>(uv) * static_cast<std::uint32_t>(gain) >> 8);
}
constexpr std::int32_t slow_level(std::int32_t trip_ma) {
  return static_cast<std::int32_t>(static_cast<std::uint32_t>(trip_ma) * 111487U >> 8);
}

// A balance after the level went up from `from` to `to`: the same part of its limit, 44 ms of the level. Rounded up to
// 1/32 ms of the level, so that nothing above 0 becomes 0. In 32 bits, unsigned: 1.15e8 * 32 = 3.7e9, and 44 * 32 * 2.6e6 =
// 3.7e9.
constexpr std::int32_t raised_balance(std::int32_t balance, std::int32_t from, std::int32_t to) {
  const std::uint32_t old = static_cast<std::uint32_t>(from);
  return static_cast<std::int32_t>(((static_cast<std::uint32_t>(balance) << 5) + old - 1) / old * static_cast<std::uint32_t>(to) >> 5);
}

class PowerOutputs {
 public:
  static constexpr int kCount = 3;  // 1 is the Host Output; 4 is on the Extension Module

  enum class State : std::uint8_t { kOff = 0, kOn = 1, kOvercurrent = 2, kSwitchFault = 3, kNotAvailable = 4 };  // `:60#`

  PowerOutputs(PowerOutputPort& port, const Settings& settings) : port_(port), settings_(settings) {}

  void start();  // once, after the settings were read

  // Every millisecond, on the box from an interrupt; does nothing before start(). A trip acts here, so a main loop
  // that is busy does not delay it. `powered`: 12 V reaches the switches. `switched`: Board::switched_through(), which
  // shows every loss of 12 V, also right after another one.
  void tick(std::uint32_t now_ms, bool powered, bool switched);

  State state(int output, bool powered) const;
  std::uint8_t latched() const;  // bit 0: Power Output 1 is latched off, also while it waits for a retry
  // 0 while the output is off. False if there is no value: no 12 V, not measured, or the switch signals a fault.
  bool current_ma(int output, bool powered, std::int32_t& ma) const;
  // `force` switches a protected output off. Switching a latched output off only ends its retries.
  protocol::Error set(int output, bool on, bool force, bool powered);
  protocol::Error clear(int output);  // the output stays off, and has all its retries again

 private:
  static constexpr std::uint32_t kFastMs = 10;    // above 1.5 times `trip_ma`
  static constexpr std::uint32_t kSlowMs = 2000;  // above 1.1 times on balance, so gaps do not hide a pulsed overload
  static constexpr std::int32_t kPauseMs = 44;    // without current, after which nothing is left of any balance
  static constexpr std::uint32_t kClearMs = 100;  // IN low, for the switch to forget its own latch (FW-12)
  static constexpr std::uint32_t kRetryMs = 30000;
  static constexpr std::uint8_t kRetries = 3;
  // After a switch-on, until sense_now_uv() has only samples from after it. now_ms_ can be 1 ms old then, so this is
  // at least 2 ms: 1.5 ms of samples and 0.5 ms for the switch to settle.
  static constexpr std::uint32_t kBlankMs = 3;

  // A short can take 12 V down before a stage sees it: the switch opens, 12 V returns, the switch closes, some 200
  // times a second (#326, bench 5.6). So the losses of 12 V that came with a high sample of an output are counted.
  static constexpr int kLosses = 5;
  static constexpr std::uint32_t kLossesMs = 100;   // from the first of them to the last
  static constexpr std::uint32_t kBesideMs = 1;     // between a loss and the sample
  // The switch shows a loss at once, the measurement of the input only when it is read. What one of them shows so soon
  // after the other is the same loss.
  static constexpr std::uint32_t kSameLossMs = 3;
  static constexpr std::uint32_t kSteadyMs = 1000;  // 12 V before the first one, so no start on a weak supply counts
  static constexpr int kLongMs = 2;                 // a high mean for this long is a device that charges

  // From here on the sense voltage is the switch's fault signal, not a load. PO-05 puts it above 2.9 V, and 9 A, the
  // highest trip level, at 0.95 V.
  static constexpr std::int32_t kFaultUv = 2000000;

  // Whether the mean of the last kPauseMs readings in uV, or of all since clear(), is above slow_level(). The sum stays
  // below 8.8e7. The products stay below 2.75e6 * 1200 = 3.3e9 and 44 * 2.6e6 * 8 = 9.2e8.
  class Recent {
   public:
    void clear() { sum_ = count_ = next_ = 0; }
    void add(std::int32_t uv) {
      if (count_ < kPauseMs) {
        ++count_;
      } else {
        sum_ -= readings_[next_];
      }
      readings_[next_] = uv;
      sum_ += uv;
      next_ = next_ + 1 == kPauseMs ? 0 : next_ + 1;
    }
    bool above(std::int32_t gain, std::int32_t level) const {
      return (static_cast<std::uint32_t>(sum_) >> 5) * static_cast<std::uint32_t>(gain) > static_cast<std::uint32_t>(count_ * level) << 3;
    }

   private:
    std::int32_t readings_[kPauseMs];
    std::int32_t sum_ = 0;
    std::int32_t count_ = 0;
    std::int32_t next_ = 0;
  };

  // The times of the last kLosses losses since clear().
  class Losses {
   public:
    void clear() { count_ = 0; }
    void add(std::uint32_t ms) {
      times_[next_] = ms;
      next_ = (next_ + 1) % kLosses;
      if (count_ < kLosses) ++count_;
    }
    int recent(std::uint32_t now_ms) const {
      int n = 0;
      for (int i = 1; i <= count_; ++i) {
        if (now_ms - times_[(next_ + kLosses - i) % kLosses] <= kLossesMs) ++n;
      }
      return n;
    }
    bool enough() const {  // to latch, and close enough together
      return count_ == kLosses && times_[(next_ + kLosses - 1) % kLosses] - times_[next_] <= kLossesMs;
    }

   private:
    std::uint32_t times_[kLosses];
    int count_ = 0;
    int next_ = 0;
  };

  struct Channel {
    std::uint8_t retries = 0;      // used since the last clear; kRetries when there is none to wait for
    bool clearing = false;         // IN stays low, whatever was commanded
    std::uint32_t since_ms = 0;    // on: start of the inrush time. Latched: the trip. Clearing: the clear
    std::uint32_t on_ms = 0;       // the switch-on
    // Of this tick: count_loss() sets them, judge() uses them.
    std::int32_t uv = 0;    // the mean of the last millisecond, 0 if it is not measured
    bool measured = false;
    bool fast = false;      // above the 10 ms stage
    OverloadLimits<15, 20> limits;  // of the 10 ms stage, and of a sample that can take 12 V down
    std::uint32_t below_fast = 0;  // the last time the current was not above the stage
    std::uint32_t empty_ms = 0;    // the last time `balance` was 0. Later by each reading that is missing
    // What the current was above the slow stage, less what it was below, in the units of slow_reading(). At most
    // kPauseMs * 2.6e6 (6 A), and one reading of 9.4e6 on top before the limit acts: 1.3e8.
    std::int32_t balance = 0;
    std::int32_t level = 0;  // slow_level() and the gain at the last reading
    std::int32_t gain = 0;
    Recent recent;  // tells a new load after a loss of 12 V, or a load below a new level, from a pulsed overload
    std::uint32_t high_ms = 0;  // the last high sample, if `high`
    bool high = false;
    bool counted = false;  // the last loss of 12 V, for this output
    int long_ms = 0;       // the mean has been high for so long, up to kLongMs
    Losses losses;
  };

  static constexpr std::uint8_t bit(int output) { return static_cast<std::uint8_t>(1U << (output - 1)); }

  void judge_losses(std::uint32_t now_ms, bool powered, bool switched);
  void count_loss(int output, std::uint32_t now_ms);
  void judge(int output, std::uint32_t now_ms, bool powered);
  void switch_on(int output, std::uint32_t now_ms);
  static void forget_losses(Channel& c);
  void latch(int output, std::uint8_t& kind, std::uint32_t now_ms);
  void write();
  void remember();

  PowerOutputPort& port_;
  const Settings& settings_;
  bool started_ = false;
  bool ticked_ = false;
  std::uint32_t now_ms_ = 0;  // of the last tick
  bool powered_ = false;      // at the last tick
  bool switched_ = false;     // the same
  bool steady_ = false;       // 12 V was there for kSteadyMs once
  bool lost_ = false;         // 12 V was lost at lost_ms_, and outputs can still count it
  bool measured_loss_ = false;  // that loss was shown by the measurement of the input alone
  std::uint32_t powered_ms_ = 0;  // since when it is there
  std::uint32_t lost_ms_ = 0;
  std::uint32_t open_ms_ = 0;     // the last time the switch was open
  std::uint8_t on_ = 0;       // as commanded, without the latched ones
  std::uint8_t overcurrent_ = 0;
  std::uint8_t switch_fault_ = 0;
  Channel channels_[kCount];
};

}  // namespace upbox
