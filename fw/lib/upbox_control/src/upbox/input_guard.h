// SPDX-License-Identifier: GPL-3.0-or-later
// Switches the whole 12 V input off: latched after a lasting overcurrent, and held off while the voltage is outside its
// window (FW-13). It takes the Host down too when that runs from the box, so in doubt the input stays on.
#pragma once

#include <cstdint>

#include "upbox/frame.h"
#include "upbox/input.h"
#include "upbox/settings.h"
#include "upbox/trip_store.h"

namespace upbox {

// The hot-swap controller's shutdown, and a memory that lasts through every reset but not through a power-on.
class InputSwitchPort {
 public:
  virtual void switch_off(bool off) = 0;  // false lets the hot-swap controller run by its own limits
  virtual void remember(bool latched) = 0;
  virtual bool remembered() const = 0;  // of the last remember(); false after a power-on

 protected:
  ~InputSwitchPort() = default;
};

class InputGuard {
 public:
  enum class State : std::uint8_t { kNoPower = 0, kOn = 1, kOvercurrent = 2, kVoltage = 3 };  // `:63#`

  InputGuard(InputSwitchPort& port, const InputPort& input, const InputMeter& meter, const Settings& settings,
             EepromPort& eeprom)
      : port_(port), input_(input), meter_(meter), settings_(settings), trip_(eeprom) {}

  void start(bool safe_mode);  // once, before the main loop runs. Safe mode does not measure, so it only keeps a latch

  // The main loop calls this all the time. `powered`: 12 V is there and switched through.
  void poll(std::uint32_t now_ms, bool powered);

  // Stores the current of a new latch. The main loop calls it all the time, but not in safe mode. True while it uses the
  // internal I2C bus. `may_start`: nobody else does.
  bool poll_store(std::uint32_t now_ms, bool may_start) { return trip_.poll(now_ms, may_start); }
  bool on_bus() const { return trip_.on_bus(); }
  bool store_failed() { return trip_.failed(); }  // true once after each value that could not be stored

  State state(bool powered) const;
  bool latched() const { return latched_; }
  bool warning() const { return warning_; }

  // For the control that lowers the current before the latch acts (DewReducer).
  struct Mean {
    std::int32_t ma;
    std::uint32_t over_ms;    // how long it has been above `in.trip_ma`
    std::uint32_t step_ms;    // since the reading before
    std::uint32_t window_ms;  // the time it covers
  };
  // False unless the last poll() had a new reading, and the mean is complete.
  bool mean(Mean& m) const {
    if (new_mean_) m = {mean_ma_, over_ms_, step_ms_, static_cast<std::uint32_t>(mean_)};
    return new_mean_;
  }

  bool last_trip(std::int32_t& ma) const { return trip_.read(ma); }

  protocol::Error release();  // `:64#`

 private:
  // The mean of the current covers whole periods of the Dew Channels, so their pulses count as what they draw on average:
  // as near to 0.2 s as possible, 143 to 250 ms from 5 Hz up, and one period below, up to 1 s.
  static constexpr int kMaxMean = 1000;
  static int mean_ms(int pwm_hz);
  static constexpr std::uint32_t kLatchMs = 2000;  // the mean above `in.trip_ma`
  // The most that one step between two readings counts. While a save keeps the bus, nothing is measured.
  static constexpr std::uint32_t kStepMs = 5;
  // After so long without a reading all starts again. Longer than a save (0.3 s) or some failed readings, and shorter than
  // the 3 s after which SupplyReader asks a silent INA226 again.
  static constexpr std::uint32_t kSilentMs = 1000;

  // The window, and how long the voltage is outside or back inside before the input is switched.
  static constexpr std::int32_t kLowMv = 10000, kHighMv = 15500;
  static constexpr std::int32_t kLowBackMv = 10800, kHighBackMv = 15000;
  static constexpr std::uint32_t kOutsideMs = 2000, kInsideMs = 5000;
  // After an over-voltage the hot-swap controller of some boxes stays off down to here (`ov_window()` in
  // hw/calc/input_protection.py).
  static constexpr std::int32_t kOwnHighMv = 14070;
  static constexpr std::uint32_t kGoneMs = 2000;      // without 12 V: the plug is out
  // The hot-swap controller needs a moment to start (its fault time is 42 ms at most, REQ-IP). That is no loss of 12 V.
  static constexpr std::uint32_t kStartMs = 500;
  static constexpr std::uint32_t kUnknownMs = 10000;  // without a measurement: hold nothing off that nobody sees

  // A condition that every measurement has shown since `since_ms`.
  struct Lasting {
    bool on = false;
    std::uint32_t since_ms = 0;
    bool update(bool now_on, std::uint32_t at_ms, std::uint32_t for_ms) {
      if (now_on && !on) since_ms = at_ms;
      on = now_on;
      return on && at_ms - since_ms >= for_ms;
    }
  };

  void watch_current(std::uint32_t now_ms, bool powered);
  void watch_voltage(std::uint32_t now_ms);
  void forget_current();
  void latch(std::int32_t ma);
  void unlatch();
  void apply();

  InputSwitchPort& port_;
  const InputPort& input_;
  const InputMeter& meter_;
  const Settings& settings_;
  TripStore trip_;
  bool safe_mode_ = true;
  bool latched_ = false;
  bool held_ = false;
  bool warning_ = false;
  bool off_ = false;
  bool starting_ = false;  // the input was just let on
  Lasting start_;

  // One value for each millisecond that counts.
  std::int16_t values_[kMaxMean] = {};
  std::int32_t sum_ = 0;  // at most 1000 * 32768 = 3.3e7
  std::int32_t pwm_hz_ = 0;  // for which mean_ was calculated
  int mean_ = 0, count_ = 0, next_ = 0;
  std::uint32_t over_ms_ = 0;
  bool new_mean_ = false;
  std::int32_t mean_ma_ = 0;
  std::uint32_t step_ms_ = 0;
  bool read_ = false;         // at read_ms_ there was a reading
  std::uint32_t read_ms_ = 0;

  bool measured_ = false;       // at measured_ms_ the voltage was mv_
  std::uint32_t measured_ms_ = 0;
  std::int32_t mv_ = 0;
  Lasting outside_, inside_, gone_, unknown_;
};

}  // namespace upbox
