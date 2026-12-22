// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include "stm32g0xx_hal.h"
#include "upbox_pins.h"

namespace upbox::gpio {

inline GPIO_TypeDef* port(const pins::Pin& p) {
  switch (p.port) {
    case pins::Port::A: return GPIOA;
    case pins::Port::B: return GPIOB;
    case pins::Port::C: return GPIOC;
    case pins::Port::D: return GPIOD;
    default: return GPIOF;
  }
}
inline std::uint16_t mask(const pins::Pin& p) { return static_cast<std::uint16_t>(1U << p.number); }

inline void write(const pins::Pin& p, bool high) {
  HAL_GPIO_WritePin(port(p), mask(p), high ? GPIO_PIN_SET : GPIO_PIN_RESET);
}
inline bool read(const pins::Pin& p) { return HAL_GPIO_ReadPin(port(p), mask(p)) == GPIO_PIN_SET; }

inline void configure(const pins::Pin& p, std::uint32_t mode, std::uint8_t alternate = 0) {
  GPIO_InitTypeDef g = {};
  g.Pin = mask(p);
  g.Mode = mode;
  g.Pull = GPIO_NOPULL;
  g.Speed = GPIO_SPEED_FREQ_LOW;
  g.Alternate = alternate;
  HAL_GPIO_Init(port(p), &g);
}
// The level first, so the pin never shows the other one.
inline void make_output(const pins::Pin& p, bool high) {
  write(p, high);
  configure(p, GPIO_MODE_OUTPUT_PP);
}

}  // namespace upbox::gpio
