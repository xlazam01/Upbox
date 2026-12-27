// SPDX-License-Identifier: GPL-3.0-or-later
// The INA226 at the input: voltage and current of the 12 V supply. Is 12 V present and switched through? HSWAP_PGD
// alone cannot tell: it is an open drain pulled up to +3V3, so it reads high when the hot-swap controller has no
// supply. The INA226 has to see the input voltage as well.
#pragma once

#include "platform/gpio.h"
#include "platform/i2c_bus.h"
#include "upbox/supply_reader.h"

namespace upbox {

class Ina226 final : public Ina226Port {
 public:
  void start_read(std::uint8_t reg, std::uint8_t data[2]) override { i2c::internal.read(kDevice, reg, 1, data, 2); }
  void start_write(std::uint8_t reg, const std::uint8_t data[2]) override {
    i2c::internal.write(kDevice, reg, 1, data, 2);
  }
  State state() override {
    switch (i2c::internal.state()) {
      case i2c::State::kDone: return State::kDone;
      case i2c::State::kBusy: return State::kBusy;
      default: return State::kFailed;
    }
  }

 private:
  static constexpr std::uint8_t kDevice = 0x40;
};

class Supply {
 public:
  bool good() const { return reader_.input_seen() && switched(); }
  static bool switched() { return gpio::read(pins::kHswapPgd); }
  bool sample(InputSample& s) const { return reader_.sample(s); }
  bool shunt(ShuntReading& r) const { return reader_.shunt(r); }
  bool on_bus() const { return reader_.on_bus(); }
  bool poll(std::uint32_t now_ms, bool may_start) { return reader_.poll(now_ms, may_start); }

 private:
  Ina226 ina226_;
  SupplyReader reader_{ina226_};
};

}  // namespace upbox
