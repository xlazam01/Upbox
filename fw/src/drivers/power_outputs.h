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
  void remember(std::uint16_t state) override { boot::remember_outputs(state); }
  bool remembered(std::uint16_t& state) const override { return boot::outputs_before_reset(state); }
  bool sense_uv(int output, std::int32_t& uv) const override { return adc_scan::read_uv(kChannel[output - 1], uv); }
  bool sense_now_uv(int output, std::int32_t& uv) const override {
    return adc_scan::read_now_uv(kChannel[output - 1], uv);
  }
  bool sense_peak_uv(int output, std::int32_t& uv) const override {
    return adc_scan::read_peak_uv(kChannel[output - 1], uv);
  }
  void lock() override { __disable_irq(); }
  void unlock() override { __enable_irq(); }

 private:
  static constexpr std::uint8_t kChannel[PowerOutputs::kCount] = {
      pins::kIsPo6BaseAdcChannel, pins::kIsPo31AdcChannel, pins::kIsPo32AdcChannel};
};

}  // namespace upbox
