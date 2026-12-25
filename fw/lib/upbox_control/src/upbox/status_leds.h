// SPDX-License-Identifier: GPL-3.0-or-later
// The green and the red status LED tell the state of the box at a glance (FW-45, the table of #291).
#pragma once

#include <cstdint>

#include "upbox/settings.h"

namespace upbox {

class LedPort {
 public:
  enum class State : std::uint8_t { kDone, kBusy, kFailed };
  virtual void show(bool green, bool red) = 0;  // starts a transfer over the internal I2C bus
  virtual State state() = 0;                    // of that

 protected:
  ~LedPort() = default;
};

class StatusLeds {
 public:
  // What the LEDs show. A new fault needs no code here: it gets its bit in Session::faults().
  struct Condition {
    bool defaults;  // safe mode, or the stored settings are damaged
    bool fault;     // any of `faults` in `:33#`
    bool powered;   // 12 V
    bool host;      // one has identified the box and is still there
  };

  StatusLeds(LedPort& port, const Settings& settings) : port_(port), settings_(settings) {}

  // The main loop calls this all the time, also in safe mode. True while it uses the internal I2C bus. `may_start`:
  // nobody else does.
  bool poll(std::uint32_t now_ms, bool may_start, const Condition& condition);
  bool on_bus() const { return busy_; }

 private:
  // The rows of the table. If several apply, the last one counts.
  enum class Row : std::uint8_t { kHost, kNoHost, kNoPower, kFault, kDefaults };
  struct Lit {
    bool green, red;
    bool operator==(const Lit& other) const { return green == other.green && red == other.red; }
  };

  // Both blinks begin dark, so that a short loss of 12 V, or the time until the first measurement of the input, shows
  // no red.
  static constexpr std::uint32_t kPeriodMs = 2000, kLitMs = 100;
  static constexpr std::uint32_t kFastPeriodMs = 400, kFastLitMs = 200;
  // When the I/O expander did not answer. A bus that hangs takes 60 ms each time, and commands wait for it.
  static constexpr std::uint32_t kRetryMs = 3000;

  static Row row(const Condition& c);
  Lit wanted(std::uint32_t now_ms) const;

  LedPort& port_;
  const Settings& settings_;
  Row row_ = Row::kHost;
  bool begun_ = false;
  std::uint32_t row_ms_ = 0;  // since when row_ applies
  bool busy_ = false;
  bool failed_ = false;       // the last transfer
  std::uint32_t failed_ms_ = 0;
  Lit shown_ = {false, false};  // dark after every start, which resets the I/O expander
};

}  // namespace upbox
