// SPDX-License-Identifier: GPL-3.0-or-later
// AT24C256C stand-in: page rule enforced, faults on demand.
#pragma once

#include <unity.h>

#include <cstring>
#include <functional>
#include <vector>

#include "upbox/settings_store.h"

struct FakeEeprom : upbox::EepromPort {
  std::vector<std::uint8_t> memory = std::vector<std::uint8_t>(32768, 0xFF);
  bool silent = false;       // no answer at all
  bool protect = false;      // accepts writes but does not store them
  int fail_writes = 0;       // the next n writes are refused
  int fail_reads_from = 0x10000;  // reads at this address and above are refused
  int cut_after_writes = -1; // power loss: later writes do nothing
  int writes = 0;
  int busy_polls = 2;        // state() answers busy this often
  int reads = 0;
  std::function<void(std::uint16_t, const std::uint8_t*, std::uint16_t)> before_write;  // the memory is still the old one

  void start_read(std::uint16_t address, std::uint8_t* data, std::uint16_t size) override {
    ++reads;
    const bool ok = !silent && address < fail_reads_from;
    begin(ok);
    if (ok) std::memcpy(data, &memory.at(address), size);
  }
  void start_write(std::uint16_t address, const std::uint8_t* data, std::uint16_t size) override {
    TEST_ASSERT_EQUAL_INT(address / 64, (address + size - 1) / 64);
    if (fail_writes > 0) {
      --fail_writes;
      begin(false);
      return;
    }
    begin(!silent);
    if (silent || protect || (cut_after_writes >= 0 && writes >= cut_after_writes)) return;
    if (before_write) before_write(address, data, size);
    std::memcpy(&memory.at(address), data, size);
    ++writes;
  }
  State state() override {
    if (left_ > 0) {
      --left_;
      return State::kBusy;
    }
    return ok_ ? State::kDone : State::kFailed;
  }

 private:
  void begin(bool ok) {
    ok_ = ok;
    left_ = busy_polls;
  }
  bool ok_ = true;
  int left_ = 0;
};
