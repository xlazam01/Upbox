// SPDX-License-Identifier: GPL-3.0-or-later
#include "platform/boot.h"

#include <cstddef>
#include <initializer_list>
#include <iterator>

#include "platform/gpio.h"
#include "upbox/latch_register.h"

namespace upbox::boot {

namespace {

constexpr std::uint32_t kSystemMemory = 0x1FFF0000;
constexpr std::uint32_t kBootloaderRequest = 0xB00710AD;

// TAMP backup registers: they survive every reset, but not a power-on. The bring-up firmware uses 0 and 1 the
// same way. A register that lost its content never matches a request.
volatile std::uint32_t& bootloader_request() { return TAMP->BKP0R; }
volatile std::uint32_t& bootloader_request_check() { return TAMP->BKP1R; }
// The marker in the low 7 bits, kSafeRun, the state of the Dew Channels in the next 22 bits, and kDewKnown in the highest two.
volatile std::uint32_t& marker_register() { return TAMP->BKP2R; }
volatile std::uint32_t& latch_register() { return TAMP->BKP3R; }  // LatchRegister
volatile std::uint32_t& outputs_register() { return TAMP->BKP4R; }  // the last one: low half the state, high half ~state

std::uint8_t reset_flags_ = 0;
std::uint8_t last_marker_ = 0;
bool safe_run_before_ = false;
LatchRegister latch_before_;
std::uint16_t outputs_before_ = 0;
bool outputs_known_ = false;
bool power_on_ = false;
std::uint32_t dew_before_ = 0;

constexpr std::uint32_t kMarkerMask = 0x7F;
constexpr std::uint32_t kSafeRun = 0x80;  // this run is in safe mode
constexpr int kDewAt = 8;
constexpr std::uint32_t kDewMask = 0x3FFFFFU << kDewAt;
constexpr std::uint32_t kDewKnown = 2U << 30, kDewKnownMask = 3U << 30;

constexpr pins::Pin kOutputPins[] = {pins::kInPo6Base, pins::kInPo31, pins::kInPo32};
constexpr pins::Pin kDewPins[] = {pins::kInDew1, pins::kInDew2};

// The main loop writes the marker, and the interrupt the state of the Dew Channels.
void write_marker_register(std::uint32_t bits, std::uint32_t mask) {
  const std::uint32_t masked = __get_PRIMASK();
  __disable_irq();
  marker_register() = (marker_register() & ~mask) | bits;
  __set_PRIMASK(masked);
}

// Both are written in the main loop, and the reduction also in the interrupt.
template <typename Change>
void change_latch_register(Change change) {
  const std::uint32_t masked = __get_PRIMASK();
  __disable_irq();
  LatchRegister r = LatchRegister::read(latch_register());
  change(r);
  latch_register() = r.value();
  __set_PRIMASK(masked);
}

// Read before anything writes the register. A power-on counts even if the register survived it.
void read_outputs_before_reset() {
  const std::uint32_t r = outputs_register();
  const std::uint16_t state = static_cast<std::uint16_t>(r);
  outputs_known_ = (RCC->CSR & RCC_CSR_PWRRSTF) == 0 && (r >> 16) == static_cast<std::uint16_t>(~state);
  outputs_before_ = state;

  power_on_ = (RCC->CSR & RCC_CSR_PWRRSTF) != 0;
  const std::uint32_t m = marker_register();
  if (!power_on_ && (m & kDewKnownMask) == kDewKnown) {
    dew_before_ = (m & kDewMask) >> kDewAt;
  } else {
    marker_register() = m & 0xFF;
  }
}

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
  // Before the request is cleared: a reset in between then comes here again. Not in restart(): a watchdog reset between
  // the two writes there would start safe mode without the reduction.
  latch_register() = LatchRegister::for_any_firmware(latch_register());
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

  // 2: an input that was latched off stays off. 3: the Power Outputs return to their state
  // before a reset, so they drop as briefly as possible. Otherwise only the Host Output is on (FW-02, FW-03).
  // Unplugging the box releases the latch and ends a reduction of the dew heating, also if the register survived it.
  if ((RCC->CSR & RCC_CSR_PWRRSTF) == 0) latch_before_ = LatchRegister::read(latch_register());
  latch_register() = latch_before_.value();
  gpio::make_output(pins::kHswapUvloLatch, latch_before_.latched);
  read_outputs_before_reset();
  const std::uint16_t on = outputs_known_ ? outputs_before_ : 1;
  for (std::size_t i = 0; i < std::size(kOutputPins); ++i) gpio::make_output(kOutputPins[i], (on >> i & 1) != 0);

  // 4: the watchdog.
  reset_flags_ = static_cast<std::uint8_t>(RCC->CSR >> 24);
  RCC->CSR |= RCC_CSR_RMVF;
  const std::uint32_t before = marker_register();
  last_marker_ = static_cast<std::uint8_t>(before & kMarkerMask);
  safe_run_before_ = (before & kSafeRun) != 0;
  write_marker_register(safe_mode() ? kSafeRun : 0, kSafeRun);
  mark(Marker::kStart);
  start_watchdog();

  // Everything else off, until its module takes the pin over. SWD (PA13, PA14) is never touched (MC-06).
  for (const pins::Pin& p :
       {pins::kInDew1, pins::kInDew2, pins::kInDew3, pins::kInDew4, pins::kInPo6Ext,
        pins::kDenBase, pins::kDenExt, pins::kStepEfuseEnExt, pins::kDir1, pins::kDir2, pins::kDir3, pins::kStep1,
        pins::kStep2, pins::kStep3, pins::kServoDe, pins::kFanPwm}) {
    gpio::make_output(p, false);
  }
  gpio::make_output(pins::kEnnBase, true);  // TMC2209 off
  gpio::make_output(pins::kEnnExt, true);
  gpio::configure(pins::kHswapPgd, GPIO_MODE_INPUT);
}

void mark(Marker marker) { write_marker_register(static_cast<std::uint32_t>(marker), kMarkerMask); }

void feed_watchdog() { IWDG->KR = 0xAAAA; }

std::uint8_t reset_flags() { return reset_flags_; }
std::uint8_t last_marker() { return last_marker_; }
bool safe_mode() { return (reset_flags_ & (RCC_CSR_IWDGRSTF >> 24)) != 0; }
bool safe_mode_failed() { return safe_mode() && safe_run_before_; }

void set_outputs(std::uint8_t on) {
  for (std::size_t i = 0; i < std::size(kOutputPins); ++i) gpio::write(kOutputPins[i], (on >> i & 1) != 0);
}

void remember_outputs(std::uint16_t state) {
  outputs_register() = state | static_cast<std::uint32_t>(static_cast<std::uint16_t>(~state)) << 16;
}

bool outputs_before_reset(std::uint16_t& state) {
  if (outputs_known_) state = outputs_before_;
  return outputs_known_;
}

void switch_input_off(bool off) { gpio::write(pins::kHswapUvloLatch, off); }
void remember_input_latch(bool latched) {
  change_latch_register([latched](LatchRegister& r) { r.latched = latched; });
}
bool input_latched_before_reset() { return latch_before_.latched; }

void set_dew(std::uint8_t on) {
  for (std::size_t i = 0; i < std::size(kDewPins); ++i) gpio::write(kDewPins[i], (on >> i & 1) != 0);
}

void remember_dew(std::uint32_t state) {
  write_marker_register((state << kDewAt & kDewMask) | kDewKnown, kDewMask | kDewKnownMask);
}

bool dew_before_reset(std::uint32_t& state) {
  if (!power_on_) state = dew_before_;
  return !power_on_;
}

void remember_dew_cut(std::uint8_t cut) {
  change_latch_register([cut](LatchRegister& r) { r.cut = cut; });
}
std::uint8_t dew_cut_before_reset() { return latch_before_.cut; }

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
