// SPDX-License-Identifier: GPL-3.0-or-later
// The input current at the last overcurrent latch, kept in the EEPROM (FW-16).
#pragma once

#include <cstdint>

#include "upbox/settings_store.h"

namespace upbox {

// Record, little endian: magic u32, mA u32, crc u32 over both. It lies in one page, so one write takes 0.4 ms on the bus
// and 5 ms in the EEPROM. A power cut in these leaves no value, not a wrong one.
class TripStore {
 public:
  static constexpr std::uint16_t kAddress = 0x0040;  // a page of its own
  static constexpr std::uint16_t kSize = 12;

  explicit TripStore(EepromPort& port) : port_(port) {}

  void load();  // at start-up, before the main loop runs: waits for the port
  bool read(std::int32_t& ma) const {
    if (known_) ma = ma_;
    return known_;
  }

  void store(std::int32_t ma);  // read() has it at once
  // All the time. True while it uses the bus, also while the EEPROM writes, because nobody can use that then.
  // `may_start`: nobody else uses the bus.
  bool poll(std::uint32_t now_ms, bool may_start);
  bool on_bus() const { return step_ > Step::kWaiting; }
  bool failed() {
    const bool f = failed_;
    failed_ = false;
    return f;
  }

 private:
  enum class Step : std::uint8_t { kIdle, kWaiting, kWriting, kCycle, kReading };
  static constexpr int kAttempts = 3;

  EepromPort& port_;
  bool known_ = false;
  std::int32_t ma_ = 0;
  std::uint8_t record_[kSize] = {};
  std::uint8_t check_[kSize] = {};
  Step step_ = Step::kIdle;
  int attempts_ = 0;
  bool failed_ = false;
  std::uint32_t since_ms_ = 0;
};

}  // namespace upbox
