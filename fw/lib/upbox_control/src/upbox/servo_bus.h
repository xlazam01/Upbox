// SPDX-License-Identifier: GPL-3.0-or-later
// The bus of the STS3215 servo: one packet to it, one answer back, at 1 Mbit/s on one wire (FP-14, FW-43).
//
// [P] Feetech, Communication Protocol User Manual, EN 191218-0923 (files.waveshare.com). [M] Waveshare, ST Servo Memory
// Map (docs.waveshare.com). [S] Feetech, ST-3215-C047 specification A/0 (hw/datasheets).
#pragma once

#include <cstddef>
#include <cstdint>

namespace upbox {

class ServoPort {
 public:
  // Puts a packet on the bus and returns when the bus is free for the answer: after 10 us per byte, [S] 7-2.
  virtual void send(const std::uint8_t* packet, std::size_t size) = 0;
  // The next byte that came after the last send(), or -1. Never a byte of send() itself: the echo of a ping looks like the
  // answer of a servo that reports an error.
  virtual int receive() = 0;

 protected:
  ~ServoPort() = default;
};

// Of the bytes from the ID to the last parameter, [P] p. 3.
constexpr std::uint8_t servo_checksum(const std::uint8_t* from, std::size_t size) {
  unsigned sum = 0;
  for (std::size_t i = 0; i < size; ++i) sum += from[i];
  return static_cast<std::uint8_t>(~sum);
}

// The only way to the servo. After kTries packets in a row without a good answer it sends nothing until retry(), and
// then not before kRestMs: 12 V on the signal wire looks like a silent servo and heats the bus driver (FP-12).
class ServoBus {
 public:
  enum class Result : std::uint8_t { kNone, kAnswered, kUnanswered };

  static constexpr int kTries = 3;
  static constexpr std::size_t kMaxData = 16;
  // The answer began 28 us after the packet on the bench (test plan 8.5) and takes 0.22 ms at most. Counted from a tick
  // that can be 1 ms old.
  static constexpr std::uint32_t kAnswerMs = 4;
  static constexpr std::uint32_t kGapMs = 5;      // between two packets
  static constexpr std::uint32_t kPauseMs = 100;  // after one without an answer: a disturbance is over then
  static constexpr std::uint32_t kRestMs = 1000;  // after a stop, however often retry() is called

  explicit ServoBus(ServoPort& port) : port_(port) {}

  bool ready(std::uint32_t now_ms) const { return !waiting_ && !stopped() && now_ms - sent_ms_ >= wait_ms_; }
  // Each sends one packet. False, and nothing is sent, if it is not ready() or there is too much data.
  bool ping(std::uint32_t now_ms, std::uint8_t id);
  bool read(std::uint32_t now_ms, std::uint8_t id, std::uint8_t address, std::uint8_t size);
  bool write(std::uint32_t now_ms, std::uint8_t id, std::uint8_t address, const std::uint8_t* data, std::uint8_t size);

  // The main loop calls this all the time. Not kNone: once for each packet, when its answer came or is overdue.
  Result poll(std::uint32_t now_ms);

  // Of the last answer. The bits of the status are [M] 2.1: voltage, encoder, temperature, current, bit 5 overload.
  std::uint8_t status() const { return window_[4]; }
  const std::uint8_t* data() const { return window_ + 5; }

  bool stopped() const { return unanswered_ >= kTries; }
  std::uint32_t sent_ms() const { return sent_ms_; }  // the last packet
  // The user wants to try again.
  void retry();

 private:
  static constexpr std::size_t kFrame = 6;  // FF FF, ID, length, instruction or status, checksum: [P] p. 2 and 3

  bool exchange(std::uint32_t now_ms, std::uint8_t id, std::uint8_t instruction, const std::uint8_t* parameters,
                std::size_t count, std::size_t answer);
  bool complete() const;

  ServoPort& port_;
  bool waiting_ = false;  // for the answer
  int unanswered_ = 0;    // in a row
  std::uint32_t sent_ms_ = 0, wait_ms_ = 0;
  std::uint8_t id_ = 0;
  std::size_t size_ = kFrame;                     // of the answer
  std::uint8_t window_[kFrame + kMaxData] = {};  // the last `size_` bytes received, so noise before an answer passes through
};

}  // namespace upbox
