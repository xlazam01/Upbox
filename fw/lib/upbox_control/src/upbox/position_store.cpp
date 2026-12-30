// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/position_store.h"

#include <cstring>

#include "upbox/profile.h"

namespace upbox {

namespace {

constexpr std::uint32_t kMagic = 0x50585055;  // "UPXP"
constexpr std::uint8_t kFormat = 1;
constexpr std::uint16_t kHead = 12;
constexpr int kFormatAt = 4, kCheckAt = 6, kSequenceAt = 8, kSlotSize = 10, kCrcAt = PositionStore::kSize - 4;
constexpr std::uint16_t kTrusted = 1U << 15, kCounted = 1U << 14, kMscnt = 1023;
// So many torn records in a row are looked through for a good one. More are no power cuts, but a broken EEPROM.
constexpr int kMostTorn = 16;
constexpr int kReads = 3;

static_assert(kHead + PositionStore::kChannels * kSlotSize + 2 == kCrcAt, "the record");
static_assert(PositionStore::kAddress + PositionStore::kPages * SettingsStore::kPage == 0x8000, "to the end of the EEPROM");

void put(std::uint8_t* p, std::uint32_t v, int bytes = 4) {
  for (int i = 0; i < bytes; ++i) p[i] = static_cast<std::uint8_t>(v >> (8 * i));
}
std::uint32_t get(const std::uint8_t* p, int bytes = 4) {
  std::uint32_t v = 0;
  for (int i = 0; i < bytes; ++i) v |= std::uint32_t{p[i]} << (8 * i);
  return v;
}
int page_of(std::uint32_t sequence) { return static_cast<int>(sequence % PositionStore::kPages); }
std::uint16_t address_of(int page) {
  return static_cast<std::uint16_t>(PositionStore::kAddress + page * static_cast<int>(SettingsStore::kPage));
}
std::uint16_t check_of(const std::uint8_t* record) {
  std::uint8_t head[kHead];
  std::memcpy(head, record, kHead);
  put(head + kCheckAt, 0, 2);
  return static_cast<std::uint16_t>(crc32(head, kHead));
}

}  // namespace

// ---- at the start

bool PositionStore::fetch(int page, std::uint16_t size) {
  for (int i = 0; i < kReads; ++i) {
    port_.start_read(address_of(page), record_, size);
    EepromPort::State s;
    while ((s = port_.state()) == EepromPort::State::kBusy) {
    }
    if (s == EepromPort::State::kDone) return true;
  }
  return false;
}

bool PositionStore::head_ok() const { return get(record_) == kMagic && get(record_ + kCheckAt, 2) == check_of(record_); }

void PositionStore::load() {
  failed_ = true;
  bool any = false;
  std::uint32_t newest = 0;
  for (int page = 0; page < kPages; ++page) {
    if (!fetch(page, kHead)) return;
    const std::uint32_t sequence = get(record_ + kSequenceAt);
    if (!head_ok() || page_of(sequence) != page) continue;
    if (!any || static_cast<std::int32_t>(sequence - newest) > 0) newest = sequence;
    any = true;
  }
  if (!any) {
    known_ = true;  // a new EEPROM: no position is trusted
    dead_ = failed_ = false;
    return;
  }
  sequence_ = newest;
  for (int back = 0; back < kMostTorn; ++back) {
    const std::uint32_t sequence = newest - static_cast<std::uint32_t>(back);
    if (!fetch(page_of(sequence), kSize)) return;
    // A write that the EEPROM refused left what was there 256 records ago.
    if (!head_ok() || get(record_ + kSequenceAt) != sequence || get(record_ + kCrcAt) != crc32(record_, kCrcAt)) continue;
    if (record_[kFormatAt] != kFormat) break;  // newer firmware moved the motors since
    for (int i = 0; i < kChannels; ++i) {
      const std::uint8_t* p = record_ + kHead + i * kSlotSize;
      written_[i] = {static_cast<std::int32_t>(get(p)), static_cast<std::uint16_t>(get(p + 4, 2)), get(p + 6)};
    }
    // Written again if it is not the newest, so that no later start finds the torn one readable, and if it says that a
    // position is trusted: that shows whether the EEPROM takes a loss of trust.
    for (const Slot& s : written_) proven_ = proven_ && (s.state & kTrusted) == 0;
    known_ = back == 0 && proven_;
    break;
  }
  for (int i = 0; i < kChannels; ++i) wanted_[i] = written_[i];
  dead_ = failed_ = false;
}

PositionStore::Place PositionStore::read(int channel) const {
  const Slot& s = written_[channel - 1];
  Place place;
  place.position = s.position;
  if ((s.state & kTrusted) == 0 || s.axis != axis_crc(settings_, channel)) return place;
  place.trusted = true;
  place.counted = (s.state & kCounted) != 0;
  place.mscnt = s.state & kMscnt;
  return place;
}

// ---- what is to be stored

void PositionStore::keep(int channel, const Place& place) {
  const int i = channel - 1;
  Slot slot;
  slot.position = place.position;
  if (place.trusted) {
    if (stale_[i]) axis_[i] = axis_crc(settings_, channel);
    stale_[i] = false;
    slot.axis = axis_[i];
    slot.state = static_cast<std::uint16_t>(kTrusted | (place.counted ? kCounted | (place.mscnt & kMscnt) : 0));
  }
  if (slot == wanted_[i]) return;
  wanted_[i] = slot;
  try_again();
}

void PositionStore::axis_changed(int channel) { stale_[channel - 1] = true; }

void PositionStore::try_again() {
  attempts_ = 0;
  gave_up_ = false;
}

bool PositionStore::pending() const {
  if (!known_) return true;
  for (int i = 0; i < kChannels; ++i) {
    if (!(wanted_[i] == written_[i])) return true;
  }
  return false;
}

PositionStore::State PositionStore::state(int channel) const {
  if (known_ && wanted_[channel - 1] == written_[channel - 1]) return State::kStored;
  return gave_up_ ? State::kFailed : State::kPending;
}

void PositionStore::start_write() {
  std::memset(record_, 0, kSize);
  put(record_, kMagic);
  record_[kFormatAt] = kFormat;
  put(record_ + kSequenceAt, ++sequence_);
  put(record_ + kCheckAt, check_of(record_), 2);
  for (int i = 0; i < kChannels; ++i) {
    std::uint8_t* p = record_ + kHead + i * kSlotSize;
    put(p, static_cast<std::uint32_t>(wanted_[i].position));
    put(p + 4, wanted_[i].state, 2);
    put(p + 6, wanted_[i].axis);
    written_[i] = wanted_[i];
  }
  put(record_ + kCrcAt, crc32(record_, kCrcAt));
  known_ = false;
  port_.start_write(address_of(page_of(sequence_)), record_, kSize);
}

bool PositionStore::poll(std::uint32_t now_ms, bool may_start) {
  switch (step_) {
    case Step::kIdle:
      if (!pending() || (gave_up_ && (dead_ || now_ms - since_ms_ < kAgainMs))) return false;
      if (dead_) {
        gave_up_ = failed_ = true;
        return false;
      }
      if (!may_start) return false;
      start_write();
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
      port_.start_read(address_of(page_of(sequence_)), check_, kSize);
      step_ = Step::kReading;
      return true;
    case Step::kReading: {
      const EepromPort::State s = port_.state();
      if (s == EepromPort::State::kBusy) return true;
      if (s == EepromPort::State::kFailed || std::memcmp(check_, record_, kSize) != 0) break;
      step_ = Step::kIdle;
      known_ = proven_ = true;
      attempts_ = 0;
      gave_up_ = false;
      return false;
    }
  }
  step_ = Step::kIdle;
  if (++attempts_ >= kAttempts) {
    failed_ = failed_ || attempts_ == kAttempts;  // once, not for each later attempt
    gave_up_ = true;
    unproven_ = unproven_ || !proven_;
    proven_ = true;  // reported
    since_ms_ = now_ms;
  }
  return false;
}

}  // namespace upbox
