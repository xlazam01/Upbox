// SPDX-License-Identifier: GPL-3.0-or-later
// STEP and DIR of Stepper Channels 1 and 2 (FW-30): TIM3 channel 1 on PA6, TIM4 channel 2 on PB7, which share an interrupt.
#pragma once

#include "platform/gpio.h"
#include "upbox/stepper.h"

namespace upbox {

class StepTimer final : public StepPort {
 public:
  void open(int channel, bool negative) override;
  void pulse(int channel, bool negative, int count) override;
  std::uint16_t arm(std::uint16_t at, bool edge) override {
    TIM_TypeDef* const timer = timer_;
    timer->CCMR1 = low_;
    const std::uint32_t locked = __get_PRIMASK();  // begin of a move: already
    __disable_irq();
    at = reachable(at, static_cast<std::uint16_t>(timer->CNT));
    *compare_ = at;
    timer->SR = 0;  // of its flags only this one is used
    if (edge) timer->CCMR1 = high_on_match_;
    __set_PRIMASK(locked);
    return at;
  }
  bool take() override {
    if ((timer_->SR & flag_) == 0) return false;
    timer_->SR = 0;
    return true;
  }
  // The counter stops first: after that no edge comes, and the flag tells for certain whether one did.
  bool close() override {
    timer_->CR1 = 0;
    (void)timer_->CR1;
    const bool matched = (timer_->SR & flag_) != 0;
    timer_->CCMR1 = low_;
    timer_->DIER = 0;
    timer_->SR = 0;
    return matched;
  }
  // All interrupts, the tick too: it can switch the coils off. For about 1 us, because FP-14 has 2 us.
  void lock() override { __disable_irq(); }
  void unlock() override { __enable_irq(); }

 private:
  void begin();

  TIM_TypeDef* timer_ = TIM3;
  volatile std::uint32_t* compare_ = &TIM3->CCR1;
  std::uint32_t flag_ = TIM_SR_CC1IF;  // in SR and in DIER
  std::uint32_t low_ = 0, high_on_match_ = 0;  // for CCMR1
  bool started_ = false;
};

}  // namespace upbox
