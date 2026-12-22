// SPDX-License-Identifier: GPL-3.0-or-later
// Clocks and the ROM-bootloader (USB DFU) entry for the bring-up firmware.

#include "system.h"

// ---- DFU entry: flag in a TAMP backup register + reset ----------------------
// The other boards keep the flag at the top of SRAM; the TAMP backup registers survive a system
// reset without a linker-script change, so they hold it here. Checked before any clock or HAL
// set-up, so the ROM bootloader starts with every peripheral in its reset state.

#define SYSTEM_MEMORY 0x1FFF0000UL
#define DFU_MAGIC 0xB00710ADUL

static void backup_access(void) {
  RCC->APBENR1 |= RCC_APBENR1_PWREN | RCC_APBENR1_RTCAPBEN;
  (void)RCC->APBENR1;
  PWR->CR1 |= PWR_CR1_DBP;
}

void sys_check_dfu_request(void) {
  RCC->APBENR1 |= RCC_APBENR1_PWREN | RCC_APBENR1_RTCAPBEN;
  (void)RCC->APBENR1;
  if (TAMP->BKP0R != DFU_MAGIC || TAMP->BKP1R != ~DFU_MAGIC) return;
  backup_access();
  TAMP->BKP0R = 0;
  TAMP->BKP1R = 0;

  RCC->APBENR2 |= RCC_APBENR2_SYSCFGEN;
  (void)RCC->APBENR2;
  SYSCFG->CFGR1 = (SYSCFG->CFGR1 & ~SYSCFG_CFGR1_MEM_MODE) | (0x01UL << SYSCFG_CFGR1_MEM_MODE_Pos);
  SCB->VTOR = SYSTEM_MEMORY;
  __DSB();
  __ISB();
  uint32_t sp = *(volatile uint32_t *)SYSTEM_MEMORY;
  void (*bootloader)(void) = (void (*)(void))(*(volatile uint32_t *)(SYSTEM_MEMORY + 4));
  __set_MSP(sp);
  bootloader();
  while (1) {
  }
}

void sys_enter_dfu(void) {
  backup_access();
  TAMP->BKP0R = DFU_MAGIC;
  TAMP->BKP1R = ~DFU_MAGIC;
  __DSB();
  NVIC_SystemReset();
}

// ---- Clocks ------------------------------------------------------------------

static ClockState clock_state;

const ClockState *sys_clock_state(void) { return &clock_state; }

// Microseconds from SysTick while the core still runs on HSI16 (SysTick reload = 16000 - 1).
static uint32_t micros_hsi16(void) {
  uint32_t ms, val;
  do {
    ms = HAL_GetTick();
    val = SysTick->VAL;
  } while (ms != HAL_GetTick());
  return ms * 1000U + (SysTick->LOAD - val) / 16U;
}

// HSE 8 MHz (Y801) -> PLL: VCO 192 MHz, R /3 = 64 MHz SYSCLK, Q /4 = 48 MHz USB.
// If the HSE does not start, HSI16 -> PLL 64 MHz and USB from HSI48 trimmed by CRS on USB SOF,
// so the console still comes up and can report the failure.
void sys_clock_init(void) {
  RCC_OscInitTypeDef osc = {0};
  RCC_ClkInitTypeDef clk = {0};
  RCC_PeriphCLKInitTypeDef pclk = {0};

  HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1);

  uint32_t t0 = micros_hsi16();
  osc.OscillatorType = RCC_OSCILLATORTYPE_HSE;
  osc.HSEState = RCC_HSE_ON;
  osc.PLL.PLLState = RCC_PLL_ON;
  osc.PLL.PLLSource = RCC_PLLSOURCE_HSE;
  osc.PLL.PLLM = RCC_PLLM_DIV1;
  osc.PLL.PLLN = 24;
  osc.PLL.PLLP = RCC_PLLP_DIV2;
  osc.PLL.PLLQ = RCC_PLLQ_DIV4;
  osc.PLL.PLLR = RCC_PLLR_DIV3;
  HAL_StatusTypeDef hse = HAL_RCC_OscConfig(&osc);
  clock_state.hse_start_us = micros_hsi16() - t0;
  clock_state.hse_ok = (hse == HAL_OK);

  if (!clock_state.hse_ok) {
    RCC_OscInitTypeDef off = {0};
    off.OscillatorType = RCC_OSCILLATORTYPE_HSE;
    off.HSEState = RCC_HSE_OFF;
    off.PLL.PLLState = RCC_PLL_NONE;
    HAL_RCC_OscConfig(&off);

    osc.OscillatorType = RCC_OSCILLATORTYPE_HSI | RCC_OSCILLATORTYPE_HSI48;
    osc.HSIState = RCC_HSI_ON;
    osc.HSIDiv = RCC_HSI_DIV1;
    osc.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
    osc.HSI48State = RCC_HSI48_ON;
    osc.HSEState = RCC_HSE_OFF;
    osc.PLL.PLLSource = RCC_PLLSOURCE_HSI;
    osc.PLL.PLLN = 8;               // 16 MHz x 8 = 128 MHz VCO
    osc.PLL.PLLR = RCC_PLLR_DIV2;   // 64 MHz
    osc.PLL.PLLQ = RCC_PLLQ_DIV2;   // unused
    HAL_RCC_OscConfig(&osc);
  }

  clk.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1;
  clk.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
  clk.AHBCLKDivider = RCC_SYSCLK_DIV1;
  clk.APB1CLKDivider = RCC_HCLK_DIV1;
  HAL_RCC_ClockConfig(&clk, FLASH_LATENCY_2);

  pclk.PeriphClockSelection = RCC_PERIPHCLK_USB | RCC_PERIPHCLK_ADC;
  pclk.UsbClockSelection = clock_state.hse_ok ? RCC_USBCLKSOURCE_PLL : RCC_USBCLKSOURCE_HSI48;
  pclk.AdcClockSelection = RCC_ADCCLKSOURCE_SYSCLK;
  HAL_RCCEx_PeriphCLKConfig(&pclk);

  if (!clock_state.hse_ok) {
    RCC_CRSInitTypeDef crs = {0};
    __HAL_RCC_CRS_CLK_ENABLE();
    crs.Prescaler = RCC_CRS_SYNC_DIV1;
    crs.Source = RCC_CRS_SYNC_SOURCE_USB;
    crs.Polarity = RCC_CRS_SYNC_POLARITY_RISING;
    crs.ReloadValue = __HAL_RCC_CRS_RELOADVALUE_CALCULATE(48000000, 1000);
    crs.ErrorLimitValue = 34;
    crs.HSI48CalibrationValue = 32;
    HAL_RCCEx_CRSConfig(&crs);
  }
  clock_state.sysclk_hz = HAL_RCC_GetSysClockFreq();
}
