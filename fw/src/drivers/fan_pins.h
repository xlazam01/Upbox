// SPDX-License-Identifier: GPL-3.0-or-later
// The Fan Output (REQ-FN): PWM of TIM15 on PA3, the tach on PC11, and the eFuse on the I/O expander.
#pragma once

#include "drivers/expander.h"
#include "platform/gpio.h"
#include "upbox/fan_output.h"

namespace upbox {

class FanPins final : public FanPort {
 public:
  // PA3 high pulls the PWM pin of the fan low, so the duty is inverted (FN-08).
  void set_duty(std::int32_t percent) override {
    if (!started_) start();
    TIM15->CCR2 = static_cast<std::uint32_t>(100 - percent) * kPeriod / 100;
  }
  std::uint32_t tach_edges() const override { return edges_; }

  void switch_supply(bool on) override {
    expander::set(pins::expander_base::kFanEfuseEn, on);
    expander::write_levels();
    directions_next_ = true;
  }
  void read_fault() override {
    constexpr std::uint8_t kPort = pins::expander_base::kFanEfuseFlt >> 3;
    i2c::internal.read(pins::expander_base::kAddress, expander::kInputs + kPort, 1, &inputs_, 1);
  }
  State state() override {
    const i2c::State s = i2c::internal.state();
    if (s == i2c::State::kBusy) return State::kBusy;
    if (s != i2c::State::kDone) {
      directions_next_ = false;
      return State::kFailed;
    }
    if (!directions_next_) return State::kDone;
    directions_next_ = false;
    expander::write_directions();
    return State::kBusy;
  }
  bool fault() const override { return (inputs_ >> (pins::expander_base::kFanEfuseFlt & 7) & 1) == 0; }

  static void count_edge() { edges_ = edges_ + 1; }

 private:
  static constexpr std::uint32_t kPeriod = 2560;  // of 64 MHz: 25 kHz (FN-04)

  void start() {
    started_ = true;
    __HAL_RCC_TIM15_CLK_ENABLE();
    TIM15->ARR = kPeriod - 1;
    TIM15->CCMR1 = TIM_CCMR1_OC2M_2 | TIM_CCMR1_OC2M_1 | TIM_CCMR1_OC2PE;  // PWM mode 1
    TIM15->CCER = TIM_CCER_CC2E;
    TIM15->BDTR = TIM_BDTR_MOE;
    TIM15->EGR = TIM_EGR_UG;
    TIM15->CR1 = TIM_CR1_ARPE | TIM_CR1_CEN;
    gpio::configure(pins::kFanPwm, GPIO_MODE_AF_PP, pins::kFanPwmAf);
    gpio::configure(pins::kFanTach, GPIO_MODE_IT_FALLING);
    HAL_NVIC_SetPriority(EXTI4_15_IRQn, 3, 0);  // as low as the tick, whose ADC pause it must not make longer
    HAL_NVIC_EnableIRQ(EXTI4_15_IRQn);
  }

  static inline volatile std::uint32_t edges_ = 0;
  bool started_ = false;
  bool directions_next_ = false;
  std::uint8_t inputs_ = 0xFF;
};

}  // namespace upbox

extern "C" void EXTI4_15_IRQHandler(void) {
  constexpr std::uint32_t kTach = 1U << upbox::pins::kFanTach.number;
  if ((EXTI->FPR1 & kTach) == 0) return;
  EXTI->FPR1 = kTach;
  upbox::FanPins::count_edge();
}
