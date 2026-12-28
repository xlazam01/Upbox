// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/servo_bus.h"

#include <algorithm>
#include <iterator>

namespace upbox {

namespace {
constexpr std::uint8_t kHeader = 0xFF;
constexpr std::uint8_t kPing = 1, kRead = 2, kWrite = 3;  // [P] p. 4
}  // namespace

bool ServoBus::ping(std::uint32_t now_ms, std::uint8_t id) { return exchange(now_ms, id, kPing, nullptr, 0, 0); }

bool ServoBus::read(std::uint32_t now_ms, std::uint8_t id, std::uint8_t address, std::uint8_t size) {
  const std::uint8_t parameters[] = {address, size};
  return size <= kMaxData && exchange(now_ms, id, kRead, parameters, 2, size);
}

bool ServoBus::write(std::uint32_t now_ms, std::uint8_t id, std::uint8_t address, const std::uint8_t* data,
                     std::uint8_t size) {
  if (size > kMaxData) return false;
  std::uint8_t parameters[1 + kMaxData] = {address};
  std::copy(data, data + size, parameters + 1);
  return exchange(now_ms, id, kWrite, parameters, 1U + size, 0);
}

bool ServoBus::exchange(std::uint32_t now_ms, std::uint8_t id, std::uint8_t instruction, const std::uint8_t* parameters,
                        std::size_t count, std::size_t answer) {
  if (!ready(now_ms)) return false;
  std::uint8_t packet[kFrame + 1 + kMaxData] = {kHeader, kHeader, id, static_cast<std::uint8_t>(count + 2), instruction};
  std::copy(parameters, parameters + count, packet + 5);
  packet[5 + count] = servo_checksum(packet + 2, count + 3);

  id_ = id;
  size_ = kFrame + answer;
  std::fill(std::begin(window_), std::end(window_), std::uint8_t{0});
  waiting_ = true;
  sent_ms_ = now_ms;
  port_.send(packet, kFrame + count);
  return true;
}

bool ServoBus::complete() const {
  return window_[0] == kHeader && window_[1] == kHeader && window_[2] == id_ && window_[3] == size_ - 4 &&
         window_[size_ - 1] == servo_checksum(window_ + 2, size_ - 3);
}

ServoBus::Result ServoBus::poll(std::uint32_t now_ms) {
  if (!waiting_) return Result::kNone;
  // The bytes first: they can have waited longer for this call than the servo took. More than these are no answer, and
  // end here, so that a disturbed bus cannot keep the main loop.
  for (int i = 0; i < 64; ++i) {
    const int byte = port_.receive();
    if (byte < 0) break;
    std::copy(window_ + 1, window_ + size_, window_);
    window_[size_ - 1] = static_cast<std::uint8_t>(byte);
    if (!complete()) continue;
    waiting_ = false;
    unanswered_ = 0;
    wait_ms_ = kGapMs;
    return Result::kAnswered;
  }
  if (now_ms - sent_ms_ < kAnswerMs) return Result::kNone;
  waiting_ = false;
  ++unanswered_;
  wait_ms_ = kPauseMs;
  return Result::kUnanswered;
}

void ServoBus::retry() {
  waiting_ = false;
  unanswered_ = 0;
  wait_ms_ = kRestMs;
}

}  // namespace upbox
