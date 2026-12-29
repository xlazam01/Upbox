// SPDX-License-Identifier: GPL-3.0-or-later
// The two BTS7008 behind the Dew Channels of the Base Unit. PowerOutputPins::start_sense() starts their current sense.
#pragma once

#include "drivers/adc_scan.h"
#include "platform/boot.h"
#include "upbox/dew_channels.h"
#include "upbox/latch_register.h"

namespace upbox {

class DewChannelPins final : public DewChannelPort {
 public:
  void write(std::uint8_t on) override { boot::set_dew(on); }
  void remember(std::uint32_t state) override {
    static_assert(DewChannels::kStateBits <= 22);
    boot::remember_dew(state);
  }
  bool remembered(std::uint32_t& state) const override { return boot::dew_before_reset(state); }
  void remember_cut(std::uint8_t cut) override {
    static_assert(DewChannels::kMostTotal - 1 == LatchRegister::kMostCut);
    boot::remember_dew_cut(cut);
  }
  std::uint8_t remembered_cut() const override { return boot::dew_cut_before_reset(); }
  bool sense_uv(std::uint8_t channels, std::int32_t (&uv)[kCount]) override {
    static_assert(kCount == adc_scan::kDewChannels);
    return adc_scan::convert_dew(channels, uv);
  }
  void lock() override { __disable_irq(); }
  void unlock() override { __enable_irq(); }
};

}  // namespace upbox
