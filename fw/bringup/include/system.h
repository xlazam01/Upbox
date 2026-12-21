// SPDX-License-Identifier: GPL-3.0-or-later
#ifndef SYSTEM_H
#define SYSTEM_H

#include "stm32g0xx_hal.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
  uint8_t hse_ok;         // HSE (Y801) started and drives the PLL
  uint32_t hse_start_us;  // time HAL_RCC_OscConfig took (HSE ready + PLL lock), us
  uint32_t sysclk_hz;
} ClockState;

void sys_check_dfu_request(void);  // first thing in main(): jumps to the ROM bootloader if flagged
void sys_enter_dfu(void);          // set the flag and reset; does not return
void sys_clock_init(void);
const ClockState *sys_clock_state(void);

#ifdef __cplusplus
}
#endif

#endif  // SYSTEM_H
