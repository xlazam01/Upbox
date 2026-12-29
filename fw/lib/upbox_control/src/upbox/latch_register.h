// SPDX-License-Identifier: GPL-3.0-or-later
// The backup register that keeps two things through a reset: the input latch, and the reduction of the dew heating. All
// five registers of the chip are in use, so they share one. It is written in one access, so a reset leaves the old or the
// new value, never a mix.
#pragma once

#include <cstdint>

namespace upbox {

struct LatchRegister {
  static constexpr std::uint32_t kLatched = 0x1A7C4ED5;  // the whole value in firmware that knew no reduction (#339)
  static constexpr std::uint8_t kMostCut = 199;

  bool latched = false;
  std::uint8_t cut = 0;  // 200 minus the limit of both duties together, in %. 0: no reduction

  // The upper 24 bits are the latch, the low 8 the reduction. Without one, the value is that of the older firmware, whose
  // low byte is no valid reduction.
  constexpr std::uint32_t value() const {
    const std::uint32_t none = latched ? kLatched & 0xFF : 0;
    return (latched ? kLatched & ~0xFFU : 0) | (cut != 0 && cut <= kMostCut ? cut : none);
  }
  // Anything else than these two patterns is no value of ours, and means nothing.
  static constexpr LatchRegister read(std::uint32_t value) {
    LatchRegister r;
    r.latched = value >> 8 == kLatched >> 8;
    const std::uint32_t low = value & 0xFF;
    if ((r.latched || value >> 8 == 0) && low <= kMostCut) r.cut = static_cast<std::uint8_t>(low);
    return r;
  }
  // For an update, after which any firmware can start: older firmware does not read a latch with a reduction. So a latch
  // goes without it. Doing this twice changes nothing.
  static constexpr std::uint32_t for_any_firmware(std::uint32_t value) {
    LatchRegister r = read(value);
    if (!r.latched) return value;
    r.cut = 0;
    return r.value();
  }
};

}  // namespace upbox
