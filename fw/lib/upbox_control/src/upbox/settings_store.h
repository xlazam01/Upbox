// SPDX-License-Identifier: GPL-3.0-or-later
// Settings in the EEPROM: two copies per scope, each a record with sequence number and CRC (FW-57, FW-58).
//
// Record, little endian: magic u32, format u8, scope u8, length u16, sequence u32, crc u32, then `length`
// bytes of entries: setting number u16, size u8, value (integers 4 bytes, text its characters).
// The CRC-32 covers the record without the crc field.
// A save writes the older copy and leaves the newest alone, so a power cut keeps the old set (FW-51). The page
// with the header goes last: before it, the copy cannot pass for a newer one, whatever it held.
#pragma once

#include <cstddef>
#include <cstdint>

#include "upbox/settings.h"

namespace upbox {

// One transfer at a time. A driver ends every transfer in kDone or kFailed, also when the bus hangs.
class EepromPort {
 public:
  enum class State : std::uint8_t { kDone, kBusy, kFailed };
  virtual void start_read(std::uint16_t address, std::uint8_t* data, std::uint16_t size) = 0;
  // At most one page (64 bytes) and not across a page boundary.
  virtual void start_write(std::uint16_t address, const std::uint8_t* data, std::uint16_t size) = 0;
  virtual State state() = 0;

 protected:
  ~EepromPort() = default;
};

class SettingsStore {
 public:
  static constexpr std::size_t kPage = 64;
  static constexpr std::size_t kHeader = 16;
  static constexpr std::size_t kMaxRecord = 1024;
  static constexpr std::uint32_t kWriteCycleMs = 6;  // AT24C256C tWR 5 ms, plus one tick
  static constexpr std::uint16_t kAddress[2][2] = {{0x0400, 0x1400}, {0x2400, 0x2800}};  // [scope][copy]

  enum class Result : std::uint8_t { kIdle, kBusy, kSaved, kFailed, kCancelled };

  explicit SettingsStore(EepromPort& port) : port_(port) {}

  // At start-up, before the main loop runs: waits for the port. Values that are missing, unknown or out
  // of range keep their defaults. A blank EEPROM is not a fault, a damaged or silent one is.
  void load(Settings& settings);
  bool fault() const { return fault_[0] || fault_[1]; }

  void start_save(const Settings& settings);
  // Only the Rig Profile. If this fails or is cancelled, the copy it wrote is erased, so that the next start
  // finds the old profile even when the last page did reach the EEPROM.
  void start_save_profile(const Settings& settings);
  void cancel_profile();              // no effect once kSaved or kFailed was returned
  Result poll(std::uint32_t now_ms);  // all but kIdle and kBusy are returned once

 private:
  enum class Step : std::uint8_t { kIdle, kWrite, kWriting, kCycle, kReading };
  enum class Copy : std::uint8_t { kValid, kBlank, kDamaged, kSilent };

  Copy read_copy(int scope, int copy, std::uint32_t& sequence);
  bool wait();
  void decode(Settings& settings, Scope scope) const;
  std::size_t encode(const Settings& settings, Scope scope, std::uint32_t sequence);
  void begin_scope(int scope);
  void begin_erase(Result then);

  EepromPort& port_;
  std::uint8_t record_[kMaxRecord];
  std::uint8_t check_[kPage];
  const Settings* source_ = nullptr;
  std::uint32_t sequence_[2] = {0, 0};  // of the newest copy
  std::uint8_t newest_[2] = {1, 1};     // the next save goes to the other copy
  bool fault_[2] = {false, false};
  Step step_ = Step::kIdle;
  int scope_ = 0;
  std::size_t size_ = 0;
  std::size_t offset_ = 0;
  int attempts_ = 0;
  bool profile_only_ = false;
  bool cancel_ = false;
  bool erasing_ = false;
  Result after_erase_ = Result::kIdle;
  std::uint32_t since_ms_ = 0;
};

std::uint32_t crc32(const std::uint8_t* data, std::size_t size, std::uint32_t crc = 0);  // as zlib

}  // namespace upbox
