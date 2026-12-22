// SPDX-License-Identifier: MIT
#include "upbox/frame.h"

namespace upbox::protocol {

namespace {
bool is_digit(char c) { return c >= '0' && c <= '9'; }
}  // namespace

FrameParser::Event FrameParser::feed(std::uint8_t byte) {
  if (byte == ':') {
    active_ = true;
    bad_ = false;
    length_ = 0;
    return Event::kNone;
  }
  if (!active_) return Event::kNone;
  if (byte != '#') {
    if (length_ >= kMaxCommand || byte < 0x20 || byte > 0x7E) {
      bad_ = true;
    } else {
      buffer_[length_++] = static_cast<char>(byte);
    }
    return Event::kNone;
  }

  active_ = false;
  buffer_[length_] = '\0';
  if (bad_ || length_ < 2 || !is_digit(buffer_[0]) || !is_digit(buffer_[1])) return Event::kBad;
  number_ = (buffer_[0] - '0') * 10 + (buffer_[1] - '0');
  params_ = buffer_ + 2;
  if (*params_ == ' ' || *params_ == ',') ++params_;
  return Event::kCommand;
}

bool parse_int(const char* text, std::int32_t& value) {
  const bool negative = *text == '-';
  if (*text == '-' || *text == '+') ++text;
  if (*text == '\0') return false;
  std::int64_t v = 0;
  for (; *text != '\0'; ++text) {
    if (!is_digit(*text)) return false;
    v = v * 10 + (*text - '0');
    if (v > 0x80000000LL) return false;
  }
  if (negative) v = -v;
  if (v > INT32_MAX) return false;
  value = static_cast<std::int32_t>(v);
  return true;
}

}  // namespace upbox::protocol
