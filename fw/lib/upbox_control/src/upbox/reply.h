// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <cstddef>
#include <cstdint>

namespace upbox {

// One line of text, built without heap or printf.
class Reply {
 public:
  Reply& text(const char* s);
  Reply& number(std::int32_t v);
  Reply& hex(std::uint32_t v, int min_digits = 1);
  Reply& comma() { return text(","); }
  const char* data() const { return buffer_; }
  std::size_t size() const { return size_; }

 private:
  char buffer_[160];
  std::size_t size_ = 0;
};

}  // namespace upbox
