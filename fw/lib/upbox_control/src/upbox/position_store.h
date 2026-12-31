// SPDX-License-Identifier: GPL-3.0-or-later
// Where the motors stand, kept in a ring in the EEPROM, so that with an EEPROM that works a power cut in a move
// leaves no wrong position that counts as right (FW-34, FW-54, IO-01, IO-02; #349).
#pragma once

#include <cstdint>

#include "upbox/settings.h"
#include "upbox/settings_store.h"

namespace upbox {

// Record, little endian, one to a page: magic u32, format u8, 0 u8, check u16, sequence u32, then for each Stepper Channel
// position i32, state u16, axis u32, then 0 u16 and the CRC-32 over all before it. `check` is the low half of the CRC-32 of
// the first 12 bytes with 0 in its place. Every format has these 12 bytes and the CRC where they are.
// state: bit 15 trusted, bit 14 the low ten bits are MSCNT of the driver. axis: axis_crc() of the settings it was set with.
//
// Every attempt to write takes the next sequence number, and page `sequence` mod 256. So the newest page is found by its
// first 12 bytes, and a record that was cut leaves the one before it.
class PositionStore {
 public:
  static constexpr std::uint16_t kAddress = 0x4000;
  static constexpr int kPages = 256, kChannels = 3;
  static constexpr std::uint16_t kSize = 48;
  static constexpr int kAttempts = 3;
  static constexpr std::uint32_t kAgainMs = 10000;  // after three failed ones

  struct Place {
    std::int32_t position = 0;
    bool trusted = false;
    bool counted = false;     // MSCNT is known. Only with `trusted`, as is `mscnt`
    std::uint16_t mscnt = 0;
  };
  enum class State : std::uint8_t { kStored, kPending, kFailed };

  PositionStore(EepromPort& port, const Settings& settings) : port_(port), settings_(settings) {}

  // At start-up, after the settings and before the main loop runs: waits for the port, 74 ms. Without it, as in safe mode,
  // nothing is read or written.
  void load();
  Place read(int channel) const;  // what load() found. Trusted only with the axis settings of now

  // Channel 1 to 3 is there now, and the next poll() stores it if the EEPROM does not say so.
  void keep(int channel, const Place& place);
  void axis_changed(int channel);  // its settings did, or are about to
  void try_again();                // three more attempts for a new move

  State state(int channel) const;  // of the last keep(). kStored: written and read back
  bool settled() const { return step_ == Step::kIdle && (gave_up_ || dead_ || !pending()); }

  // As TripStore::poll().
  bool poll(std::uint32_t now_ms, bool may_start);
  bool on_bus() const { return step_ != Step::kIdle; }
  bool readable() const { return !dead_; }  // else nothing can be stored until the next start
  // True once if load() found a trusted position and no record could be stored since. A loss of trust could then not be
  // stored either, and may be missing in what load() found, so nothing of that counts.
  bool unproven() {
    const bool u = unproven_;
    unproven_ = false;
    return u;
  }
  bool failed() {
    const bool f = failed_;
    failed_ = false;
    return f;
  }

 private:
  enum class Step : std::uint8_t { kIdle, kWriting, kCycle, kReading };
  struct Slot {
    std::int32_t position = 0;
    std::uint16_t state = 0;
    std::uint32_t axis = 0;
    bool operator==(const Slot& o) const { return position == o.position && state == o.state && axis == o.axis; }
  };

  bool fetch(int page, std::uint16_t size);
  bool head_ok() const;
  void start_write();
  bool pending() const;

  EepromPort& port_;
  const Settings& settings_;
  Slot wanted_[kChannels] = {}, written_[kChannels] = {};
  std::uint32_t axis_[kChannels] = {};
  bool stale_[kChannels] = {true, true, true};  // `axis_` has to be calculated again
  bool dead_ = true;    // the ring was not read, so nobody knows which number is the next
  bool known_ = false;  // the newest record says `written_`
  std::uint32_t sequence_ = 0;  // of the last attempt
  std::uint8_t record_[kSize] = {};
  std::uint8_t check_[kSize] = {};
  Step step_ = Step::kIdle;
  int attempts_ = 0;
  bool gave_up_ = false, failed_ = false;
  bool proven_ = true, unproven_ = false;  // `proven_`: nothing trusted waits for a first record since load()
  std::uint32_t since_ms_ = 0;
};

}  // namespace upbox
