// SPDX-License-Identifier: GPL-3.0-or-later
// The MCU's own temperature and supply.
#pragma once

#include <cstdint>

#include "upbox/adc.h"

namespace upbox {

class McuPort {
 public:
  // False if it is not measured.
  virtual bool temperature(std::int32_t& tenths) const = 0;  // of the chip, 0.1 °C
  virtual bool supply(std::int32_t& mv) const = 0;

 protected:
  ~McuPort() = default;
};

// In 0.1 °C, from the voltage of the sensor and the factory's 12-bit readings of it at 30 and 130 °C with VDDA = 3.0 V.
// False if that at 30 °C is outside the datasheet (DS13560: 0.742 to 0.785 V, here with some margin). If the slope is
// (2.3 to 2.7 mV/K), the second reading is not usable, and the typical 2.5 mV/K counts.
constexpr bool mcu_temperature(std::int32_t uv, std::uint16_t at_30, std::uint16_t at_130, std::int32_t& tenths) {
  const auto uv_30 = static_cast<std::int32_t>(adc_reference_uv(at_30));
  if (uv_30 < 700000 || uv_30 > 830000) return false;
  std::int32_t per_100_k = static_cast<std::int32_t>(adc_reference_uv(at_130)) - uv_30;
  if (per_100_k < 230000 || per_100_k > 270000) per_100_k = 250000;
  const std::int64_t part = std::int64_t{uv - uv_30} * 1000;  // at most 2.8e9
  tenths = 300 + static_cast<std::int32_t>((part + (part < 0 ? -per_100_k : per_100_k) / 2) / per_100_k);
  return true;
}

}  // namespace upbox
