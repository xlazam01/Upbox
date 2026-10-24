// SPDX-License-Identifier: GPL-3.0-or-later
//
// UpBox firmware entry point: a cooperative superloop with no RTOS (ADR 0001).

#include "stm32g0xx_hal.h"

extern "C" void SysTick_Handler(void) { HAL_IncTick(); }

int main() {
  if (HAL_Init() != HAL_OK) {
    while (true) {
    }
  }

  while (true) {
  }
}
