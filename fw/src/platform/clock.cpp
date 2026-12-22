// SPDX-License-Identifier: GPL-3.0-or-later
#include "platform/clock.h"

#include "stm32g0xx_hal.h"

namespace upbox::clock {

namespace {
bool crystal_ok_ = false;
}  // namespace

bool crystal_ok() { return crystal_ok_; }

void start() {
  HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1);

  // 8 MHz x 24 = 192 MHz; / 3 = 64 MHz core, / 4 = 48 MHz USB.
  RCC_OscInitTypeDef osc = {};
  osc.OscillatorType = RCC_OSCILLATORTYPE_HSE;
  osc.HSEState = RCC_HSE_ON;
  osc.PLL.PLLState = RCC_PLL_ON;
  osc.PLL.PLLSource = RCC_PLLSOURCE_HSE;
  osc.PLL.PLLM = RCC_PLLM_DIV1;
  osc.PLL.PLLN = 24;
  osc.PLL.PLLP = RCC_PLLP_DIV2;
  osc.PLL.PLLQ = RCC_PLLQ_DIV4;
  osc.PLL.PLLR = RCC_PLLR_DIV3;
  crystal_ok_ = HAL_RCC_OscConfig(&osc) == HAL_OK;

  bool pll_ok = crystal_ok_;
  if (!crystal_ok_) {
    RCC_OscInitTypeDef off = {};
    off.OscillatorType = RCC_OSCILLATORTYPE_HSE;
    off.HSEState = RCC_HSE_OFF;
    off.PLL.PLLState = RCC_PLL_NONE;
    HAL_RCC_OscConfig(&off);

    // 16 MHz x 8 = 128 MHz; / 2 = 64 MHz core.
    osc.OscillatorType = RCC_OSCILLATORTYPE_HSI;
    osc.HSEState = RCC_HSE_OFF;
    osc.HSIState = RCC_HSI_ON;
    osc.HSIDiv = RCC_HSI_DIV1;
    osc.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
#if defined(RCC_HSI48_SUPPORT)
    osc.OscillatorType |= RCC_OSCILLATORTYPE_HSI48;
    osc.HSI48State = RCC_HSI48_ON;
#endif
    osc.PLL.PLLSource = RCC_PLLSOURCE_HSI;
    osc.PLL.PLLN = 8;
    osc.PLL.PLLR = RCC_PLLR_DIV2;
    pll_ok = HAL_RCC_OscConfig(&osc) == HAL_OK;
  }

  if (pll_ok) {
    RCC_ClkInitTypeDef clk = {};
    clk.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1;
    clk.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
    clk.AHBCLKDivider = RCC_SYSCLK_DIV1;
    clk.APB1CLKDivider = RCC_HCLK_DIV1;
    HAL_RCC_ClockConfig(&clk, FLASH_LATENCY_2);
  }

  RCC_PeriphCLKInitTypeDef usb = {};
  usb.PeriphClockSelection = RCC_PERIPHCLK_USB;
  usb.UsbClockSelection = RCC_USBCLKSOURCE_PLL;
#if defined(RCC_HSI48_SUPPORT)
  if (!crystal_ok_) {
    usb.UsbClockSelection = RCC_USBCLKSOURCE_HSI48;
    RCC_CRSInitTypeDef crs = {};  // trimmed by the Host's start-of-frame
    __HAL_RCC_CRS_CLK_ENABLE();
    crs.Prescaler = RCC_CRS_SYNC_DIV1;
    crs.Source = RCC_CRS_SYNC_SOURCE_USB;
    crs.Polarity = RCC_CRS_SYNC_POLARITY_RISING;
    crs.ReloadValue = __HAL_RCC_CRS_RELOADVALUE_CALCULATE(48000000, 1000);
    crs.ErrorLimitValue = 34;
    crs.HSI48CalibrationValue = 32;
    HAL_RCCEx_CRSConfig(&crs);
  }
#endif
  HAL_RCCEx_PeriphCLKConfig(&usb);
}

}  // namespace upbox::clock
