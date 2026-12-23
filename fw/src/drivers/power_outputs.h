// SPDX-License-Identifier: GPL-3.0-or-later
// The three BTS7008 behind the Power Outputs: their IN pins, whose state boot keeps through a reset, and their
// current-sense outputs.
#pragma once

#include "drivers/adc_scan.h"
#include "platform/boot.h"
#include "platform/gpio.h"
#include "upbox/power_outputs.h"

namespace upbox {

class PowerOutputPins final : public PowerOutputPort {
 public:
  // DEN switches the sense outputs on, of the Dew Channels too. It stays on: its falling edge can clear a latched fault.
  void start_sense() {
    adc_scan::start();  // if it fails, there are no currents and the outputs still work
    gpio::write(pins::kDenBase, true);
  }

  void write(std::uint8_t on) override { boot::set_outputs(on); }
  bool remembered(std::uint8_t& on) const override { return boot::outputs_before_reset(on); }
  bool sense_uv(int output, std::int32_t& uv) const override {
    constexpr std::uint8_t kChannel[kCount] = {pins::kIsPo6BaseAdcChannel, pins::kIsPo31AdcChannel,
                                               pins::kIsPo32AdcChannel};
    return adc_scan::read_uv(kChannel[output - 1], uv);
  }

 private:
  static constexpr int kCount = PowerOutputs::kCount;
};

}  // namespace upbox
