// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/reply.h"

namespace upbox {

Reply& Reply::text(const char* s) {
  while (*s != '\0' && size_ < sizeof buffer_) buffer_[size_++] = *s++;
  return *this;
}

Reply& Reply::number(std::int32_t v) {
  char digits[12];
  std::size_t at = sizeof digits;
  digits[--at] = '\0';
  std::uint32_t u = v < 0 ? 0U - static_cast<std::uint32_t>(v) : static_cast<std::uint32_t>(v);
  do {
    digits[--at] = static_cast<char>('0' + u % 10);
    u /= 10;
  } while (u != 0);
  if (v < 0) digits[--at] = '-';
  return text(digits + at);
}

Reply& Reply::hex(std::uint32_t v, int min_digits) {
  char digits[9];
  std::size_t at = sizeof digits;
  digits[--at] = '\0';
  int written = 0;
  do {
    digits[--at] = "0123456789ABCDEF"[v & 0xF];
    v >>= 4;
    ++written;
  } while (at > 0 && (v != 0 || written < min_digits));
  return text(digits + at);
}

}  // namespace upbox
