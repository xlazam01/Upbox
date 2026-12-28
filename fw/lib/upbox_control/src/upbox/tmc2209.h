// SPDX-License-Identifier: GPL-3.0-or-later
// The motor drivers TMC2209: their registers, the current steps, and their bus, one wire at 115200 baud.
//
// Pages are those of the datasheet, Rev. 1.03 (hw/datasheets).
#pragma once

#include <cstddef>
#include <cstdint>

namespace upbox {

namespace tmc {

// p. 21 to 34. Addresses, and the bits that are used.
constexpr std::uint8_t kGconf = 0x00, kGstat = 0x01, kIfcnt = 0x02, kSlaveconf = 0x03;
constexpr std::uint8_t kIholdIrun = 0x10, kTpowerdown = 0x11, kTpwmthrs = 0x13, kTcoolthrs = 0x14, kVactual = 0x22;
constexpr std::uint8_t kCoolconf = 0x42, kMscnt = 0x6A, kChopconf = 0x6C, kDrvStatus = 0x6F, kPwmconf = 0x70;

constexpr std::uint32_t kGstatReset = 1U << 0, kGstatDrvErr = 1U << 1, kGstatAll = 7;
constexpr std::uint32_t kStatusPrewarning = 1U << 0, kStatusOvertemperature = 1U << 1, kStatusShort = 0xFU << 2;

// 0 to 0xFF, over all bytes before it (p. 17).
std::uint8_t crc(const std::uint8_t* bytes, std::size_t size);

// With `vsense` = 1 a step is 0.180 V / (0.10 + 0.02 ohm) / sqrt(2) / 32 = 33.146 mA RMS (p. 50 and 51), here rounded up.
constexpr std::int32_t kStepUa = 33146;
constexpr std::int32_t kMostRunMa = 1100, kMostHoldMa = 330;  // FW-31
constexpr std::int32_t kLeastStealthMa = 300;                 // below it StealthChop does not regulate well (p. 39)

// The highest IRUN or IHOLD that gives at most `ma`, or -1 if even 0 gives more. The product is at most 1100000.
constexpr int current_step(std::int32_t ma) {
  const std::int32_t steps = ma * 1000 / kStepUa;
  return steps > 32 ? 31 : static_cast<int>(steps) - 1;
}
constexpr int run_step(std::int32_t ma) { return current_step(ma < kMostRunMa ? ma : kMostRunMa); }
constexpr int hold_step(std::int32_t ma) { return current_step(ma < kMostHoldMa ? ma : kMostHoldMa); }

}  // namespace tmc

// The UART and ENN, which both drivers share.
class MotorPort {
 public:
  // Starts to send, and drops what was received before. The bytes must stay until the next call.
  virtual void send(const std::uint8_t* bytes, std::size_t size) = 0;
  // The next byte since then, or -1. The echo of the bytes sent is among them.
  virtual int receive() = 0;
  // ENN low switches on the coils of every driver whose TOFF is not 0. Also called from the 1 ms interrupt.
  virtual void enable(bool on) = 0;

 protected:
  ~MotorPort() = default;
};

// One access at a time. Neither call waits.
class TmcBus {
 public:
  enum class Result : std::uint8_t { kNone, kDone, kFailed };

  explicit TmcBus(MotorPort& port) : port_(port) {}

  // Only while ready(). A write is done when it is sent: whether the driver took it, only IFCNT tells.
  bool ready(std::uint32_t now_ms) const { return !busy_ && now_ms - ended_ms_ >= kGapMs; }
  void read(std::uint32_t now_ms, std::uint8_t driver, std::uint8_t address);
  void write(std::uint32_t now_ms, std::uint8_t driver, std::uint8_t address, std::uint32_t value);

  // Not kNone: once for each access. kFailed: no good answer came.
  Result poll(std::uint32_t now_ms);
  std::uint32_t value() const;  // of the last read

 private:
  // All are counted from a tick that can be 1 ms old. A write takes 0.69 ms, a read 1.25 ms with the pause of 24 bits
  // before the answer (SENDDELAY). A pause of 63 + 12 bits, 0.65 ms, makes a driver forget half a packet (p. 15).
  static constexpr std::uint32_t kWriteMs = 2, kAnswerMs = 4, kGapMs = 2;
  static constexpr std::size_t kLong = 8, kRequest = 4;

  MotorPort& port_;
  bool busy_ = false, reading_ = false;
  std::uint32_t began_ms_ = 0, ended_ms_ = 0;
  std::uint8_t packet_[kLong] = {};
  std::uint8_t window_[kLong] = {};  // the last bytes received, so that the echo and noise pass through
};

}  // namespace upbox
