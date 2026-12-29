// SPDX-License-Identifier: GPL-3.0-or-later
#include "drivers/step_timer.h"

namespace upbox {

namespace {

// OCxM: forced active, forced inactive, and active on match
constexpr std::uint32_t kHigh1 = TIM_CCMR1_OC1M_2 | TIM_CCMR1_OC1M_0, kHigh2 = TIM_CCMR1_OC2M_2 | TIM_CCMR1_OC2M_0;
constexpr std::uint32_t kLow1 = TIM_CCMR1_OC1M_2, kHighOnMatch1 = TIM_CCMR1_OC1M_0;
constexpr std::uint32_t kLow2 = TIM_CCMR1_OC2M_2, kHighOnMatch2 = TIM_CCMR1_OC2M_0;

}  // namespace

static_assert(TIM_DIER_CC1IE == TIM_SR_CC1IF && TIM_DIER_CC2IE == TIM_SR_CC2IF);

void StepTimer::begin() {
  if (started_) return;
  started_ = true;
  __HAL_RCC_TIM3_CLK_ENABLE();
  __HAL_RCC_TIM4_CLK_ENABLE();
  TIM3->CCMR1 = kLow1;
  TIM4->CCMR1 = kLow2;
  TIM3->CCER = TIM_CCER_CC1E;
  TIM4->CCER = TIM_CCER_CC2E;
  TIM_TypeDef* const timers[] = {TIM3, TIM4};
  for (TIM_TypeDef* t : timers) {
    t->PSC = SystemCoreClock / kStepTicksHz - 1;  // APB is not divided
    t->ARR = 0xFFFF;
  }
  gpio::configure(pins::kStep1, GPIO_MODE_AF_PP, pins::kStep1Af);  // both are low from here on
  gpio::configure(pins::kStep2, GPIO_MODE_AF_PP, pins::kStep2Af);
  // Below the release of the servo bus alone. A step may wait 45 us, less than USB, I2C and the tick take together.
  HAL_NVIC_SetPriority(TIM3_TIM4_IRQn, 1, 0);
  HAL_NVIC_EnableIRQ(TIM3_TIM4_IRQn);
}

// The timer only measures the time here. An interrupt makes a pulse longer, never shorter.
void StepTimer::pulse(int channel, bool negative, int count) {
  begin();
  const bool second = channel == 2;
  TIM_TypeDef* const timer = second ? TIM4 : TIM3;
  gpio::write(second ? pins::kDir2 : pins::kDir1, negative);
  timer->DIER = 0;
  timer->EGR = TIM_EGR_UG;  // the counter at 0, with the prescaler
  timer->CR1 = TIM_CR1_CEN;
  constexpr std::uint16_t kHalf = kStepTicksHz / 2000000;  // 0.5 us or a little more; the driver needs 0.1
  for (int i = 0; i < 2 * count; ++i) {
    const auto since = static_cast<std::uint16_t>(timer->CNT);
    timer->CCMR1 = i % 2 == 0 ? (second ? kHigh2 : kHigh1) : (second ? kLow2 : kLow1);
    while (static_cast<std::uint16_t>(timer->CNT - since) < kHalf) {
    }
  }
  timer->CR1 = 0;
  timer->SR = 0;
}

void StepTimer::open(int channel, bool negative) {
  begin();
  const bool second = channel == 2;
  timer_ = second ? TIM4 : TIM3;
  compare_ = second ? &TIM4->CCR2 : &TIM3->CCR1;
  flag_ = second ? TIM_SR_CC2IF : TIM_SR_CC1IF;
  low_ = second ? kLow2 : kLow1;
  high_on_match_ = second ? kHighOnMatch2 : kHighOnMatch1;
  gpio::write(second ? pins::kDir2 : pins::kDir1, negative);
  timer_->EGR = TIM_EGR_UG;  // the counter at 0, with the prescaler
  *compare_ = 0xFFFF;        // no match before arm(), which comes within 8 ms
  timer_->SR = 0;
  timer_->DIER = flag_;
  timer_->CR1 = TIM_CR1_CEN;
}

}  // namespace upbox
