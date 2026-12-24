// SPDX-License-Identifier: GPL-3.0-or-later
// The INA226 at the input: voltage and current of the 12 V supply. Is 12 V present and switched through? HSWAP_PGD
// alone cannot tell: it is an open drain pulled up to +3V3, so it reads high when the hot-swap controller has no
// supply. The INA226 has to see the input voltage as well.
#pragma once

#include "platform/gpio.h"
#include "platform/i2c_bus.h"
#include "upbox/input.h"

namespace upbox {

class Supply {
 public:
  bool good() const { return input_seen_ && gpio::read(pins::kHswapPgd); }

  bool sample(InputSample& s) const {
    if (measured_) s = sample_;
    return measured_;
  }

  // True while it uses the bus. `may_start`: nobody else is using it. The INA226 measures by itself, in its state
  // after a power-on: 1.1 ms for each of the two values, without a mean.
  bool poll(std::uint32_t now_ms, bool may_start) {
    if (step_ == Step::kIdle) {
      if (may_start && now_ms - since_ms_ >= wait_ms_) read(Step::kBus, kBusVoltage);
      return step_ != Step::kIdle;
    }
    const i2c::State s = i2c::state();
    if (s == i2c::State::kBusy) return true;
    const auto value = static_cast<std::uint16_t>(data_[0] << 8 | data_[1]);
    const bool ok = s == i2c::State::kDone;
    if (step_ == Step::kBus) {
      input_seen_ = ok && input_mv(value) >= kPresentMv;
      if (ok) {
        bus_ = value;
        read(Step::kShunt, kShuntVoltage);
        return true;
      }
    }
    measured_ = ok;
    if (ok) sample_ = {static_cast<std::int16_t>(value), bus_};
    wait_ms_ = ok ? 100 : 3000;
    since_ms_ = now_ms;
    step_ = Step::kIdle;
    return false;
  }

 private:
  static constexpr std::uint8_t kDevice = 0x40;
  static constexpr std::uint8_t kShuntVoltage = 0x01;
  static constexpr std::uint8_t kBusVoltage = 0x02;
  static constexpr std::int32_t kPresentMv = 9000;  // below the lowest switch-off level of the input, 9.51 V

  enum class Step : std::uint8_t { kIdle, kBus, kShunt };

  void read(Step step, std::uint8_t reg) {
    i2c::read(kDevice, reg, 1, data_, sizeof data_);
    step_ = step;
  }

  std::uint8_t data_[2] = {};
  Step step_ = Step::kIdle;
  std::uint16_t bus_ = 0;
  InputSample sample_ = {};
  bool measured_ = false;
  bool input_seen_ = false;
  std::uint32_t since_ms_ = 0;
  std::uint32_t wait_ms_ = 0;
};

}  // namespace upbox
