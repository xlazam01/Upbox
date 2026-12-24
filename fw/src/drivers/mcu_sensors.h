// SPDX-License-Identifier: GPL-3.0-or-later
// The temperature sensor and the supply of the MCU, on the ADC scan.
#pragma once

#include "drivers/adc_scan.h"
#include "stm32g0xx_ll_adc.h"
#include "upbox/mcu.h"

namespace upbox {

class McuSensors final : public McuPort {
 public:
  bool temperature(std::int32_t& tenths) const override {
    static_assert(TEMPSENSOR_CAL_VREFANALOG == 3000 && TEMPSENSOR_CAL1_TEMP == 30 && TEMPSENSOR_CAL2_TEMP == 130);
    std::int32_t uv;
    return adc_scan::filled() && adc_scan::read_uv(adc_scan::kMcuTemperature, uv) &&
           mcu_temperature(uv, *TEMPSENSOR_CAL1_ADDR, *TEMPSENSOR_CAL2_ADDR, tenths);
  }
  bool supply(std::int32_t& mv) const override { return adc_scan::read_supply_mv(mv); }
};

}  // namespace upbox
