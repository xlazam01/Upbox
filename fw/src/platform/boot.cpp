// SPDX-License-Identifier: GPL-3.0-or-later
#include "platform/boot.h"

#include <initializer_list>

#include "platform/gpio.h"

namespace upbox::boot {

namespace {

constexpr std::uint32_t kSystemMemory = 0x1FFF0000;
constexpr std::uint32_t kBootloaderRequest = 0xB00710AD;
constexpr std::uint32_t kInputLatched = 0x1A7C4ED5;

// TAMP backup registers: they survive every reset, but not a power-on. The bring-up firmware uses 0 and 1 the
// same way. A register that lost its content never matches a request.
volatile std::uint32_t& bootloader_request() { return TAMP->BKP0R; }
volatile std::uint32_t& bootloader_request_check() { return TAMP->BKP1R; }
volatile std::uint32_t& marker_register() { return TAMP->BKP2R; }
volatile std::uint32_t& input_latch() { return TAMP->BKP3R; }  // set by the input guard (#23)

std::uint8_t reset_flags_ = 0;
std::uint8_t last_marker_ = 0;

void open_backup_registers() {
  RCC->APBENR1 |= RCC_APBENR1_PWREN | RCC_APBENR1_RTCAPBEN;
  (void)RCC->APBENR1;
  PWR->CR1 |= PWR_CR1_DBP;
}

// 32 kHz LSI (34 kHz at most, 29.5 at least) / 32: 0.75 to 0.87 s.
void start_watchdog() {
  DBG->APBFZ1 |= DBG_APB_FZ1_DBG_IWDG_STOP;
  IWDG->KR = 0xCCCC;
  IWDG->KR = 0x5555;
  IWDG->PR = IWDG_PR_PR_1 | IWDG_PR_PR_0;
  IWDG->RLR = 800;
  for (std::uint32_t i = 0; i < 100000 && IWDG->SR != 0; ++i) {
  }
  IWDG->KR = 0xAAAA;
}

}  // namespace

void enter_bootloader_if_requested() {
  // The ROM bootloader starts new firmware with a jump: its vector table, clocks and enabled interrupts are still
  // there, and our first interrupt would run ROM code. A reset gives the state the rest of the start-up expects.
  if (SCB->VTOR != 0 || RCC->APBENR1 != 0) NVIC_SystemReset();

  open_backup_registers();
  if (bootloader_request() != kBootloaderRequest || bootloader_request_check() != ~kBootloaderRequest) return;
  bootloader_request() = 0;
  bootloader_request_check() = 0;

  // Every peripheral is still in its reset state, as the ROM expects.
  RCC->APBENR2 |= RCC_APBENR2_SYSCFGEN;
  (void)RCC->APBENR2;
  SYSCFG->CFGR1 = (SYSCFG->CFGR1 & ~SYSCFG_CFGR1_MEM_MODE) | SYSCFG_CFGR1_MEM_MODE_0;
  SCB->VTOR = kSystemMemory;
  __DSB();
  __ISB();
  const std::uint32_t stack = *reinterpret_cast<volatile std::uint32_t*>(kSystemMemory);
  const auto entry = reinterpret_cast<void (*)()>(*reinterpret_cast<volatile std::uint32_t*>(kSystemMemory + 4));
  __set_MSP(stack);
  entry();
  while (true) {
  }
}

void safe_start() {
  // The order is FW-01's. 1: release the UCPD pull-downs on PA8, PB15, PD0 and PD2 (MC-16).
  RCC->APBENR2 |= RCC_APBENR2_SYSCFGEN;
  (void)RCC->APBENR2;
  SYSCFG->CFGR1 |= SYSCFG_CFGR1_UCPD1_STROBE | SYSCFG_CFGR1_UCPD2_STROBE;

  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();
  __HAL_RCC_GPIOC_CLK_ENABLE();
  __HAL_RCC_GPIOD_CLK_ENABLE();
  __HAL_RCC_GPIOF_CLK_ENABLE();

  // 2: an input that was latched off stays off. 3: the Host Output stays on (FW-02).
  gpio::make_output(pins::kHswapUvloLatch, input_latch() == kInputLatched);
  gpio::make_output(pins::kInPo6Base, true);

  // 4: the watchdog.
  reset_flags_ = static_cast<std::uint8_t>(RCC->CSR >> 24);
  RCC->CSR |= RCC_CSR_RMVF;
  last_marker_ = static_cast<std::uint8_t>(marker_register());
  mark(Marker::kStart);
  start_watchdog();

  // Everything else off, until its module takes the pin over. SWD (PA13, PA14) is never touched (MC-06).
  for (const pins::Pin& p :
       {pins::kInPo31, pins::kInPo32, pins::kInDew1, pins::kInDew2, pins::kInDew3, pins::kInDew4, pins::kInPo6Ext,
        pins::kDenBase, pins::kDenExt, pins::kStepEfuseEnExt, pins::kDir1, pins::kDir2, pins::kDir3, pins::kStep1,
        pins::kStep2, pins::kStep3, pins::kServoDe, pins::kFanPwm}) {
    gpio::make_output(p, false);
  }
  gpio::make_output(pins::kEnnBase, true);  // TMC2209 off
  gpio::make_output(pins::kEnnExt, true);
  gpio::configure(pins::kHswapPgd, GPIO_MODE_INPUT);
}

void mark(Marker marker) { marker_register() = static_cast<std::uint32_t>(marker); }

void feed_watchdog() { IWDG->KR = 0xAAAA; }

std::uint8_t reset_flags() { return reset_flags_; }
std::uint8_t last_marker() { return last_marker_; }
bool safe_mode() { return (reset_flags_ & (RCC_CSR_IWDGRSTF >> 24)) != 0; }

void restart(bool into_bootloader) {
  if (into_bootloader) {
    bootloader_request() = kBootloaderRequest;
    bootloader_request_check() = ~kBootloaderRequest;
  }
  __DSB();
  NVIC_SystemReset();
  while (true) {
  }
}

}  // namespace upbox::boot
