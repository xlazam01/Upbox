// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/trip_store.h"

#include <cstring>

namespace upbox {

namespace {

constexpr std::uint32_t kMagic = 0x54585055;  // "UPXT"
constexpr std::int32_t kMaxMa = 40000;        // above the largest value of input_ma()

void put(std::uint8_t* p, std::uint32_t v) {
  for (int i = 0; i < 4; ++i) p[i] = static_cast<std::uint8_t>(v >> (8 * i));
}
std::uint32_t get(const std::uint8_t* p) {
  std::uint32_t v = 0;
  for (int i = 0; i < 4; ++i) v |= std::uint32_t{p[i]} << (8 * i);
  return v;
}

}  // namespace

void TripStore::load() {
  known_ = false;
  port_.start_read(kAddress, record_, kSize);
  EepromPort::State s;
  while ((s = port_.state()) == EepromPort::State::kBusy) {
  }
  if (s != EepromPort::State::kDone || get(record_) != kMagic || get(record_ + 8) != crc32(record_, 8)) return;
  const std::uint32_t ma = get(record_ + 4);
  if (ma > static_cast<std::uint32_t>(kMaxMa)) return;
  ma_ = static_cast<std::int32_t>(ma);
  known_ = true;
}

void TripStore::store(std::int32_t ma) {
  ma_ = ma;
  known_ = true;
  attempts_ = 0;
  step_ = Step::kWaiting;
}

bool TripStore::poll(std::uint32_t now_ms, bool may_start) {
  switch (step_) {
    case Step::kIdle:
      return false;
    case Step::kWaiting:
      if (!may_start) return false;
      put(record_, kMagic);
      put(record_ + 4, static_cast<std::uint32_t>(ma_));
      put(record_ + 8, crc32(record_, 8));
      port_.start_write(kAddress, record_, kSize);
      step_ = Step::kWriting;
      return true;
    case Step::kWriting: {
      const EepromPort::State s = port_.state();
      if (s == EepromPort::State::kBusy) return true;
      if (s == EepromPort::State::kFailed) break;
      since_ms_ = now_ms;
      step_ = Step::kCycle;
      return true;
    }
    case Step::kCycle:
      if (now_ms - since_ms_ < SettingsStore::kWriteCycleMs) return true;
      port_.start_read(kAddress, check_, kSize);
      step_ = Step::kReading;
      return true;
    case Step::kReading: {
      const EepromPort::State s = port_.state();
      if (s == EepromPort::State::kBusy) return true;
      if (s == EepromPort::State::kFailed || std::memcmp(check_, record_, kSize) != 0) break;
      step_ = Step::kIdle;
      return false;
    }
  }
  failed_ = ++attempts_ >= kAttempts;
  step_ = failed_ ? Step::kIdle : Step::kWaiting;
  return false;
}

}  // namespace upbox
