// SPDX-License-Identifier: GPL-3.0-or-later
// AT24C256C on the internal bus.
#pragma once

#include "platform/i2c_bus.h"
#include "upbox/settings_store.h"

namespace upbox {

class Eeprom final : public EepromPort {
 public:
  void start_read(std::uint16_t address, std::uint8_t* data, std::uint16_t size) override {
    i2c::internal.read(kDevice, address, 2, data, size);
  }
  void start_write(std::uint16_t address, const std::uint8_t* data, std::uint16_t size) override {
    i2c::internal.write(kDevice, address, 2, data, size);
  }
  State state() override {
    switch (i2c::internal.state()) {
      case i2c::State::kDone: return State::kDone;
      case i2c::State::kBusy: return State::kBusy;
      default: return State::kFailed;
    }
  }

 private:
  static constexpr std::uint8_t kDevice = 0x50;
};

}  // namespace upbox
