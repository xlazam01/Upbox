// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/tmc2209.h"

#include <algorithm>
#include <iterator>

namespace upbox {

namespace {
constexpr std::uint8_t kSync = 0x05, kHost = 0xFF, kWriteBit = 0x80;  // p. 15 and 16
}  // namespace

std::uint8_t tmc::crc(const std::uint8_t* bytes, std::size_t size) {
  std::uint8_t crc = 0;
  for (std::size_t i = 0; i < size; ++i) {
    std::uint8_t byte = bytes[i];
    for (int bit = 0; bit < 8; ++bit, byte = static_cast<std::uint8_t>(byte >> 1)) {
      const bool one = ((crc >> 7) ^ (byte & 1)) != 0;
      crc = static_cast<std::uint8_t>(crc << 1 ^ (one ? 0x07 : 0));
    }
  }
  return crc;
}

void TmcBus::read(std::uint32_t now_ms, std::uint8_t driver, std::uint8_t address) {
  packet_[0] = kSync;
  packet_[1] = driver;
  packet_[2] = address;
  packet_[3] = tmc::crc(packet_, kRequest - 1);
  std::fill(std::begin(window_), std::end(window_), std::uint8_t{0});
  busy_ = reading_ = true;
  began_ms_ = now_ms;
  port_.send(packet_, kRequest);
}

void TmcBus::write(std::uint32_t now_ms, std::uint8_t driver, std::uint8_t address, std::uint32_t value) {
  packet_[0] = kSync;
  packet_[1] = driver;
  packet_[2] = address | kWriteBit;
  for (int i = 0; i < 4; ++i) packet_[3 + i] = static_cast<std::uint8_t>(value >> (24 - 8 * i));
  packet_[7] = tmc::crc(packet_, kLong - 1);
  busy_ = true;
  reading_ = false;
  began_ms_ = now_ms;
  port_.send(packet_, kLong);
}

TmcBus::Result TmcBus::poll(std::uint32_t now_ms) {
  if (!busy_) return Result::kNone;
  if (!reading_) {
    if (now_ms - began_ms_ < kWriteMs) return Result::kNone;
    busy_ = false;
    ended_ms_ = now_ms;
    return Result::kDone;
  }
  // The bytes before the time: they can have waited longer for this call than the driver took. More than these are no
  // answer, so that a disturbed bus cannot keep the main loop.
  for (int i = 0; i < 32; ++i) {
    const int byte = port_.receive();
    if (byte < 0) break;
    std::copy(window_ + 1, window_ + kLong, window_);
    window_[kLong - 1] = static_cast<std::uint8_t>(byte);
    if (window_[0] != kSync || window_[1] != kHost || window_[2] != packet_[2] ||
        window_[7] != tmc::crc(window_, kLong - 1)) {
      continue;
    }
    busy_ = false;
    ended_ms_ = now_ms;
    return Result::kDone;
  }
  if (now_ms - began_ms_ < kAnswerMs) return Result::kNone;
  busy_ = false;
  ended_ms_ = now_ms;
  return Result::kFailed;
}

std::uint32_t TmcBus::value() const {
  return static_cast<std::uint32_t>(window_[3]) << 24 | static_cast<std::uint32_t>(window_[4]) << 16 |
         static_cast<std::uint32_t>(window_[5]) << 8 | window_[6];
}

}  // namespace upbox
