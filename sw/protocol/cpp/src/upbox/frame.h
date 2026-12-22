// SPDX-License-Identifier: MIT
// UpBox serial protocol, docs/PROTOCOL.md: constants and the command framing. No heap, no dependencies.
#pragma once

#include <cstddef>
#include <cstdint>

namespace upbox::protocol {

inline constexpr int kVersion = 1;
inline constexpr char kPrefix[] = "UPBOX";
inline constexpr std::size_t kMaxCommand = 62;  // characters between ':' and '#'

enum class Error : std::uint8_t {
  kNone = 0,
  kHomeTimeout = 1,
  kMoveTimeout = 2,
  kEeprom = 4,
  kDriver = 5,
  kBadParameter = 7,
  kBusy = 8,
  kNotCalibrated = 9,
  kUnknownCommand = 10,
  kBadFormat = 11,
  kNotPossible = 12,
  kStalled = 13,
  kNoSensor = 14,
  kNotIdentified = 16,
  kPositionNotTrusted = 17,
  kProtected = 18,
  kNotAvailable = 19,
  kProfileRefused = 20,
  kLatchedFault = 21,
  kSettingConflict = 22,
  kThermalLimit = 23,
};

// Finds `:...#` in a byte stream. Bytes outside a command are ignored and a ':' inside one restarts it.
class FrameParser {
 public:
  enum class Event : std::uint8_t {
    kNone,
    kCommand,  // number() and params() are valid until the next feed()
    kBad,      // complete, but too long, not printable, or without a two-digit number
  };

  Event feed(std::uint8_t byte);
  void reset() { active_ = false; }

  int number() const { return number_; }
  // Parameters without the separator that may follow the number. NUL terminated.
  const char* params() const { return params_; }

 private:
  char buffer_[kMaxCommand + 1] = {};
  std::size_t length_ = 0;
  bool active_ = false;
  bool bad_ = false;
  int number_ = 0;
  const char* params_ = buffer_;
};

// Whole text as a decimal number with optional sign. False if empty, malformed or outside 32 bits.
bool parse_int(const char* text, std::int32_t& value);

}  // namespace upbox::protocol
