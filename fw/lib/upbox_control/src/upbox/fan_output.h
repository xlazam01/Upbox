// SPDX-License-Identifier: GPL-3.0-or-later
// The Fan Output: a 4-wire fan that cools the box, behind an eFuse (REQ-FN, FN-08). It has no command to switch it: the
// temperature of the MCU does.
#pragma once

#include <cstdint>

#include "upbox/mcu.h"
#include "upbox/settings.h"

namespace upbox {

class FanPort {
 public:
  enum class State : std::uint8_t { kDone, kBusy, kFailed };
  virtual void set_duty(std::int32_t percent) = 0;  // as the fan sees it, 100 is full speed
  virtual std::uint32_t tach_edges() const = 0;     // counted since the start, wraps
  // Each starts a transfer over the internal I2C bus.
  virtual void switch_supply(bool on) = 0;
  virtual void read_fault() = 0;
  virtual State state() = 0;       // of that
  virtual bool fault() const = 0;  // the eFuse signalled one at the last read_fault()

 protected:
  ~FanPort() = default;
};

// Two pulses per turn (FN-06). The product is at most 65535 * 30000 = 2.0e9: more edges are no fan.
constexpr std::int32_t fan_rpm(std::uint32_t edges, std::uint32_t ms) {
  return ms == 0 ? 0 : static_cast<std::int32_t>((edges > 65535 ? 65535 : edges) * 30000 / ms);
}

// The ramp from `min` at `start` to 100 % at `full`, temperatures in 0.1 °C. The product is at most 100 * 600.
constexpr std::int32_t fan_duty(std::int32_t tenths, std::int32_t start, std::int32_t full, std::int32_t min) {
  if (tenths >= full) return 100;
  if (tenths <= start) return min;
  return min + ((100 - min) * (tenths - start) + (full - start) / 2) / (full - start);
}

class FanOutput {
 public:
  enum class State : std::uint8_t { kNotFitted = 0, kIdle = 1, kRunning = 2, kStalled = 3, kFailed = 4 };  // `:88#`
  struct Reading {
    State state;
    std::int32_t duty;  // applied now, 0 while the supply is off
    bool measured;      // false in the first second of a start
    std::int32_t rpm;
  };

  FanOutput(FanPort& port, const Settings& settings, const McuPort& mcu)
      : port_(port), settings_(settings), mcu_(mcu) {}

  // Once, after the settings were read. In safe mode they were not, and the fan stays off (FW-05).
  void start(bool safe) { safe_ = safe; }

  // Every millisecond, on the box from an interrupt: sees a loss of 12 V that the main loop misses.
  void tick(bool powered) {
    if (!powered) lost_ = true;
  }
  // tick() saw such a loss since the last call: for the main loop alone, and no work for the interrupt.
  bool take_loss() {
    const bool lost = lost_ || noticed_;
    noticed_ = false;
    return lost;
  }

  // The main loop calls this all the time. True while it uses the internal I2C bus. `may_start`: nobody else does.
  bool poll(std::uint32_t now_ms, bool may_start, bool powered);
  bool on_bus() const { return transfer_ != Transfer::kNone; }

  Reading read() const;
  bool faulty() const { return fitted() && (alarm_ || failed_); }
  void clear();  // also when `fan.fitted` is set to 0

 private:
  enum class Transfer : std::uint8_t { kNone, kOn, kOff, kFault };

  static constexpr std::uint32_t kRegulateMs = 1000;
  static constexpr std::int32_t kHysteresis = 20;      // 0.1 °C below `fan.start` it goes off
  static constexpr std::uint32_t kBlindMs = 10000;     // so long without a temperature, then full speed
  // A start: full speed, because `fan.min` may not start a fan, until it has turned for kTurnedMs. A fan that still turned
  // when its 12 V came back took 4.8 s on the bench, and gave some pulses from coasting before.
  static constexpr std::uint32_t kStartLeastMs = 4000, kStartMostMs = 10000;
  static constexpr std::uint32_t kTurnedMs = 2000;
  static constexpr std::uint32_t kSampleMs = 100;
  static constexpr int kSamples = 11;                  // the speed is the mean over the 1 s between the first and last
  static constexpr std::uint32_t kStallMs = 2000;      // after the start
  static constexpr int kRestarts = 3;
  static constexpr std::uint32_t kPauseMs = 10000;     // off before a restart, as in the ten cold starts of test plan 7.3
  static constexpr std::uint32_t kFaultReadMs = 20;    // the eFuse signals 110 ms or longer, then tries again by itself
  // The eFuse also signals when 12 V goes down in front of a turning fan (reverse current), and the box can see that loss
  // 100 ms late. Only a fault with 12 V before and after counts.
  static constexpr std::uint32_t kConfirmMs = 250;
  static constexpr std::uint32_t kRetryMs = 100;       // when the I/O expander did not answer

  bool fitted() const { return !safe_ && settings_.value(Key::fan_fitted) != 0; }
  void finish(std::uint32_t now_ms);
  void regulate(std::uint32_t now_ms);
  void watch(std::uint32_t now_ms);
  void judge(std::uint32_t now_ms);
  void begin(std::uint32_t now_ms);
  void switched_off();
  void apply(std::int32_t duty);
  void fail(bool tripped);
  void forget();

  FanPort& port_;
  const Settings& settings_;
  const McuPort& mcu_;
  bool safe_ = false;
  bool noticed_ = false;  // poll() took `lost_`, take_loss() has not told it yet

  // From the temperature.
  bool warm_ = false;
  std::int32_t target_ = 0;
  bool begun_ = false, regulated_ = false;
  std::uint32_t regulated_ms_ = 0, seen_ms_ = 0;  // seen: the last temperature

  // The supply.
  Transfer transfer_ = Transfer::kNone;
  bool on_ = false;
  bool unknown_ = false;  // the last switching failed
  std::uint32_t since_ms_ = 0;  // the last switching, or 12 V came back
  std::uint32_t fault_read_ms_ = 0;
  int faults_seen_ = 0;  // in a row
  bool powered_ = false;
  volatile bool lost_ = false;  // set by the tick

  // While it is on.
  bool starting_ = false;
  bool turning_ = false;  // in the start, without a break
  std::uint32_t turning_ms_ = 0;  // since when
  std::int32_t duty_ = 0;
  struct Sample {
    std::uint32_t ms, edges;
  };
  Sample samples_[kSamples] = {};
  int next_ = 0, count_ = 0;
  std::int32_t rpm_ = 0;
  bool measured_ = false;
  bool slow_ = false;
  std::uint32_t slow_ms_ = 0;  // since when

  // Faults, kept until clear() or a start of the box.
  bool alarm_ = false;    // it stood still or tripped, and has not turned since
  bool failed_ = false;   // no restart is left
  bool again_ = false;    // it was cleared then: the next poll begins a new start
  bool tripped_ = false;  // the last fault was the eFuse
  int restarts_ = 0;
  bool restarting_ = false;  // a restart that has not shown yet whether it helped
  bool doubt_ = false;       // the eFuse signalled, kConfirmMs are not over
  std::uint32_t doubt_ms_ = 0;
  bool pause_ = false;  // kPauseMs since since_ms_ have to pass
};

}  // namespace upbox
