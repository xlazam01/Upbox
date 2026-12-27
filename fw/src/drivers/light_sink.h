// SPDX-License-Identifier: GPL-3.0-or-later
// The LED current sink of the Flat Panel Port (REQ-FP): its setpoint on PA4 and its supply. The voltage on pin 3 comes
// from adc_scan.
#pragma once

#include "drivers/adc_scan.h"
#include "drivers/expander.h"
#include "drivers/panel_supply.h"
#include "platform/gpio.h"
#include "upbox/light_output.h"

namespace upbox {

class LightSink final : public LightPort {
 public:
#ifdef DAC1
  // 5.6 kOhm / (11.7 + 100 + 5.6 kOhm) on 1 Ohm: the output resistance of the DAC without its buffer counts. The buffer
  // stops 0.2 V short of each rail, so it could not set 1 mA (FP-14).
  std::uint32_t ua_per_volt() const override { return 47741; }
  std::uint32_t full_code() const override { return 4095; }
  void set(std::uint16_t code) override {
    if (code == 0) {
      DAC1->CR = 0;  // PA4 floats, and the divider pulls the setpoint down
      return;
    }
    if ((DAC1->CR & DAC_CR_EN1) == 0) {
      __HAL_RCC_DAC1_CLK_ENABLE();
      gpio::configure(pins::kLightSet, GPIO_MODE_ANALOG);
      DAC1->MCR = DAC_MCR_MODE1_1;  // to the pin, buffer off; written while the channel is off
      DAC1->DHR12R1 = code;
      DAC1->CR = DAC_CR_EN1;
    }
    DAC1->DHR12R1 = code;  // without a trigger it counts at once
  }
#else
  // The G0B0 has no DAC: 42.7 kHz PWM through the same filter (ADR 0010, FP-07 wants 40 kHz). One step is 0.12 mA, so
  // 1 mA can be 6 % wrong.
  std::uint32_t ua_per_volt() const override { return 53030; }  // 5.6 kOhm / (100 + 5.6 kOhm) on 1 Ohm
  std::uint32_t full_code() const override { return kPeriod; }
  void set(std::uint16_t code) override {
    if (code == 0) {
      gpio::configure(pins::kLightSet, GPIO_MODE_ANALOG);
      on_ = false;
      return;
    }
    __HAL_RCC_TIM14_CLK_ENABLE();
    TIM14->ARR = kPeriod - 1;
    TIM14->CCR1 = code;
    if (on_) return;
    TIM14->CCMR1 = TIM_CCMR1_OC1M_2 | TIM_CCMR1_OC1M_1 | TIM_CCMR1_OC1PE;  // PWM mode 1
    TIM14->CCER = TIM_CCER_CC1E;
    TIM14->BDTR = TIM_BDTR_MOE;
    TIM14->EGR = TIM_EGR_UG;
    TIM14->CR1 = TIM_CR1_ARPE | TIM_CR1_CEN;
    gpio::configure(pins::kLightSet, GPIO_MODE_AF_PP, GPIO_AF4_TIM14);
    on_ = true;
  }
#endif

  bool sense_uv(std::int32_t& uv) override { return adc_scan::convert_light(uv); }

  void switch_supply(bool on) override {
    panel_supply::for_light = on;
    panel_supply::set();
    expander::set(pins::expander_base::kLightEn, on);
    expander::write_levels();
    directions_next_ = true;
  }
  State state() override {
    const i2c::State s = i2c::internal.state();
    if (s == i2c::State::kBusy) return State::kBusy;
    if (s != i2c::State::kDone) return State::kFailed;
    if (!directions_next_) return State::kDone;
    directions_next_ = false;
    expander::write_directions();
    return State::kBusy;
  }

  void lock() override { __disable_irq(); }
  void unlock() override { __enable_irq(); }

 private:
#ifndef DAC1
  static constexpr std::uint32_t kPeriod = 1500;  // of 64 MHz
  bool on_ = false;
#endif
  bool directions_next_ = false;
};

}  // namespace upbox
