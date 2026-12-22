// SPDX-License-Identifier: GPL-3.0-or-later
// Is 12 V present and switched through? HSWAP_PGD alone cannot tell: it is an open drain pulled up to +3V3, so it
// reads high when the hot-swap controller has no supply. The INA226 at 0x40 has to see the input voltage as well.
#pragma once

#include "platform/gpio.h"
#include "platform/i2c_bus.h"

namespace upbox {

class Supply {
 public:
  bool good() const { return input_seen_ && gpio::read(pins::kHswapPgd); }

  // True while it uses the bus. `may_start`: nobody else is using it.
  bool poll(std::uint32_t now_ms, bool may_start) {
    if (reading_) {
      const i2c::State s = i2c::state();
      if (s == i2c::State::kBusy) return true;
      reading_ = false;
      const std::int32_t mv = ((data_[0] << 8) | data_[1]) * 5 / 4;  // 1.25 mV per bit
      input_seen_ = s == i2c::State::kDone && mv >= kPresentMv;
      wait_ms_ = s == i2c::State::kDone ? 100 : 3000;
      since_ms_ = now_ms;
    } else if (may_start && now_ms - since_ms_ >= wait_ms_) {
      i2c::read(kDevice, kBusVoltage, 1, data_, sizeof data_);
      reading_ = true;
    }
    return reading_;
  }

 private:
  static constexpr std::uint8_t kDevice = 0x40;
  static constexpr std::uint8_t kBusVoltage = 0x02;
  static constexpr std::int32_t kPresentMv = 9000;  // below the lowest switch-off level of the input, 9.51 V

  std::uint8_t data_[2] = {};
  bool reading_ = false;
  bool input_seen_ = false;
  std::uint32_t since_ms_ = 0;
  std::uint32_t wait_ms_ = 0;
};

}  // namespace upbox
