// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/settings_store.h"

#include <cstring>

#include "upbox/profile.h"

namespace upbox {

namespace {

constexpr std::uint32_t kMagic = 0x53585055;  // "UPXS"
constexpr std::uint8_t kFormat = 1;
constexpr std::size_t kCrcAt = 12;
constexpr int kAttempts = 3;

// Entry of the loaded profile: revision u32, crc u32, modified u8, then the name.
constexpr std::uint16_t kProfileEntry = 0xFF00;
constexpr std::size_t kProfileFixed = 9;

void put16(std::uint8_t* p, std::uint16_t v) {
  p[0] = static_cast<std::uint8_t>(v);
  p[1] = static_cast<std::uint8_t>(v >> 8);
}
void put32(std::uint8_t* p, std::uint32_t v) {
  put16(p, static_cast<std::uint16_t>(v));
  put16(p + 2, static_cast<std::uint16_t>(v >> 16));
}
std::uint16_t get16(const std::uint8_t* p) { return static_cast<std::uint16_t>(p[0] | (p[1] << 8)); }
std::uint32_t get32(const std::uint8_t* p) {
  return get16(p) | (static_cast<std::uint32_t>(get16(p + 2)) << 16);
}

std::uint32_t record_crc(const std::uint8_t* record, std::size_t length) {
  return crc32(record + SettingsStore::kHeader, length, crc32(record, kCrcAt));
}

}  // namespace

std::uint32_t crc32(const std::uint8_t* data, std::size_t size, std::uint32_t crc) {
  crc = ~crc;
  for (std::size_t i = 0; i < size; ++i) {
    crc ^= data[i];
    for (int b = 0; b < 8; ++b) crc = (crc >> 1) ^ ((crc & 1U) ? 0xEDB88320U : 0U);
  }
  return ~crc;
}

bool SettingsStore::wait() {
  EepromPort::State s;
  while ((s = port_.state()) == EepromPort::State::kBusy) {
  }
  return s == EepromPort::State::kDone;
}

SettingsStore::Copy SettingsStore::read_copy(int scope, int copy, std::uint32_t& sequence) {
  const std::uint16_t address = kAddress[scope][copy];
  port_.start_read(address, record_, kHeader);
  if (!wait()) return Copy::kSilent;
  bool blank = true;
  for (std::size_t i = 0; i < kHeader; ++i) blank = blank && record_[i] == 0xFF;
  if (blank) return Copy::kBlank;

  const std::size_t length = get16(record_ + 6);
  if (get32(record_) != kMagic || record_[4] != kFormat || record_[5] != scope || length > kMaxRecord - kHeader) {
    return Copy::kDamaged;
  }
  if (length > 0) {
    port_.start_read(static_cast<std::uint16_t>(address + kHeader), record_ + kHeader,
                     static_cast<std::uint16_t>(length));
    if (!wait()) return Copy::kSilent;
  }
  if (get32(record_ + kCrcAt) != record_crc(record_, length)) return Copy::kDamaged;
  sequence = get32(record_ + 8);
  return Copy::kValid;
}

void SettingsStore::load(Settings& settings) {
  for (int scope = 0; scope < 2; ++scope) {
    fault_[scope] = false;
    std::uint32_t sequence[2] = {0, 0};
    const Copy a = read_copy(scope, 0, sequence[0]);
    const Copy b = read_copy(scope, 1, sequence[1]);
    if (a != Copy::kValid && b != Copy::kValid) {
      if (a != Copy::kBlank || b != Copy::kBlank) fault_[scope] = true;
      continue;
    }
    int best = (a == Copy::kValid) ? 0 : 1;
    if (a == Copy::kValid && b == Copy::kValid) {
      best = static_cast<std::int32_t>(sequence[1] - sequence[0]) > 0 ? 1 : 0;
    }
    newest_[scope] = static_cast<std::uint8_t>(best);
    sequence_[scope] = sequence[best];
    // record_ holds copy 1 now; read copy 0 again if that is the one.
    if (best == 0 && read_copy(scope, 0, sequence[0]) != Copy::kValid) {
      fault_[scope] = true;
      continue;
    }
    decode(settings, static_cast<Scope>(scope));
  }
}

void SettingsStore::decode(Settings& settings, Scope scope) const {
  const std::uint8_t* p = record_ + kHeader;
  const std::uint8_t* const end = p + get16(record_ + 6);
  bool as_loaded = false;
  while (end - p >= 3) {
    const std::uint16_t number = get16(p);
    const std::size_t size = p[2];
    p += 3;
    if (static_cast<std::size_t>(end - p) < size) break;
    Key key;
    if (number == kProfileEntry && scope == Scope::kProfile) {
      ProfileInfo info;
      if (size > kProfileFixed && size <= kProfileFixed + kMaxProfileName) {
        info.revision = static_cast<std::int32_t>(get32(p));
        info.crc = get32(p + 4);
        std::memcpy(info.name, p + kProfileFixed, size - kProfileFixed);
        if (info.revision > 0 && valid_text(info.name, 1, kMaxProfileName)) {
          settings.profile = info;
          as_loaded = p[8] == 0;
        }
      }
    } else if (find_setting(number, key) && setting_def(key).scope == scope) {
      if (setting_def(key).type == Type::kText) {
        char text[kMaxText + 1];
        if (size <= kMaxText) {
          std::memcpy(text, p, size);
          text[size] = '\0';
          as_loaded = settings.set_text(key, text) && as_loaded;
        }
      } else if (size == 4) {
        as_loaded = settings.set_value(key, static_cast<std::int32_t>(get32(p))) && as_loaded;
      }
    }
    p += size;
  }
  // Firmware with more settings than the one that saved gets another CRC for the same profile.
  if (as_loaded) settings.profile.crc = profile_crc(settings);
}

std::size_t SettingsStore::encode(const Settings& settings, Scope scope, std::uint32_t sequence) {
  std::uint8_t* p = record_ + kHeader;
  const ProfileInfo& info = settings.profile;
  if (scope == Scope::kProfile && info.revision != 0) {
    const std::size_t length = std::strlen(info.name);
    put16(p, kProfileEntry);
    p[2] = static_cast<std::uint8_t>(kProfileFixed + length);
    put32(p + 3, static_cast<std::uint32_t>(info.revision));
    put32(p + 7, info.crc);
    p[11] = profile_modified(settings) ? 1 : 0;
    std::memcpy(p + 12, info.name, length);
    p += 12 + length;
  }
  for (std::size_t i = 0; i < kSettingCount; ++i) {
    const Key key = static_cast<Key>(i);
    const SettingDef& d = setting_def(key);
    if (d.scope != scope) continue;
    const bool text = d.type == Type::kText;
    const std::size_t size = text ? std::strlen(settings.text(key)) : 4;
    if (static_cast<std::size_t>(record_ + kMaxRecord - p) < 3 + size) return 0;
    put16(p, d.number);
    p[2] = static_cast<std::uint8_t>(size);
    if (text) {
      std::memcpy(p + 3, settings.text(key), size);
    } else {
      put32(p + 3, static_cast<std::uint32_t>(settings.value(key)));
    }
    p += 3 + size;
  }
  const std::size_t length = static_cast<std::size_t>(p - record_) - kHeader;
  put32(record_, kMagic);
  record_[4] = kFormat;
  record_[5] = static_cast<std::uint8_t>(scope);
  put16(record_ + 6, static_cast<std::uint16_t>(length));
  put32(record_ + 8, sequence);
  put32(record_ + kCrcAt, record_crc(record_, length));
  return kHeader + length;
}

void SettingsStore::begin_scope(int scope) {
  scope_ = scope;
  size_ = encode(*source_, static_cast<Scope>(scope), sequence_[scope] + 1);
  offset_ = size_ > kPage ? kPage : 0;  // page 0 last
  attempts_ = 0;
  step_ = Step::kWrite;
}

// Overwrites the header of the copy that was being written, which makes it a blank one.
void SettingsStore::begin_erase(Result then) {
  std::memset(record_, 0xFF, kPage);
  size_ = kPage;
  offset_ = 0;
  attempts_ = 0;
  erasing_ = true;
  after_erase_ = then;
  step_ = Step::kWrite;
}

void SettingsStore::start_save(const Settings& settings) {
  source_ = &settings;
  profile_only_ = cancel_ = erasing_ = false;
  begin_scope(0);
}

void SettingsStore::start_save_profile(const Settings& settings) {
  start_save(settings);
  profile_only_ = true;
}

void SettingsStore::cancel_profile() { cancel_ = profile_only_ && step_ != Step::kIdle; }

SettingsStore::Result SettingsStore::poll(std::uint32_t now_ms) {
  const int target = 1 - newest_[scope_];
  const std::uint16_t address = static_cast<std::uint16_t>(kAddress[scope_][target] + offset_);
  const std::uint16_t chunk = static_cast<std::uint16_t>(size_ - offset_ < kPage ? size_ - offset_ : kPage);
  bool failed = size_ == 0;

  switch (step_) {
    case Step::kIdle:
      return Result::kIdle;
    case Step::kWrite:
      if (failed) break;
      if (cancel_ && !erasing_) {
        begin_erase(Result::kCancelled);
        return Result::kBusy;
      }
      port_.start_write(address, record_ + offset_, chunk);
      step_ = Step::kWriting;
      return Result::kBusy;
    case Step::kWriting: {
      const EepromPort::State s = port_.state();
      if (s == EepromPort::State::kBusy) return Result::kBusy;
      failed = s == EepromPort::State::kFailed;
      if (failed) break;
      since_ms_ = now_ms;
      step_ = Step::kCycle;
      return Result::kBusy;
    }
    case Step::kCycle:
      if (now_ms - since_ms_ < kWriteCycleMs) return Result::kBusy;
      port_.start_read(address, check_, chunk);
      step_ = Step::kReading;
      return Result::kBusy;
    case Step::kReading: {
      const EepromPort::State s = port_.state();
      if (s == EepromPort::State::kBusy) return Result::kBusy;
      failed = s == EepromPort::State::kFailed || std::memcmp(check_, record_ + offset_, chunk) != 0;
      break;
    }
  }

  if (failed) {
    if (size_ != 0 && ++attempts_ < kAttempts) {
      step_ = Step::kWrite;
      return Result::kBusy;
    }
    fault_[scope_] = true;
    if (profile_only_ && !erasing_) {
      begin_erase(Result::kFailed);
      return Result::kBusy;
    }
    step_ = Step::kIdle;
    return Result::kFailed;
  }

  attempts_ = 0;
  if (offset_ != 0) {
    offset_ += chunk;
    if (offset_ >= size_) offset_ = 0;
    step_ = Step::kWrite;
    return Result::kBusy;
  }
  if (erasing_) {
    step_ = Step::kIdle;
    return after_erase_;
  }
  if (cancel_) {
    begin_erase(Result::kCancelled);
    return Result::kBusy;
  }
  newest_[scope_] = static_cast<std::uint8_t>(target);
  ++sequence_[scope_];
  fault_[scope_] = false;
  if (scope_ == 0 && !profile_only_) {
    begin_scope(1);
    return Result::kBusy;
  }
  step_ = Step::kIdle;
  return Result::kSaved;
}

}  // namespace upbox
