// SPDX-License-Identifier: GPL-3.0-or-later
// The two I2C buses. On each, one interrupt-driven transfer at a time.
#pragma once

#include <cstdint>

#include "stm32g0xx_hal.h"
#include "upbox_pins.h"

namespace upbox::i2c {

enum class State : std::uint8_t { kDone, kBusy, kFailed };

class Bus {
 public:
  struct Pins {
    pins::Pin scl, sda;
    std::uint8_t scl_af, sda_af;
  };
  constexpr Bus(std::uintptr_t instance, const Pins& pins, std::uint32_t timing)
      : instance_(instance), pins_(pins), timing_(timing) {}

  void start();  // also again, to recover it; takes some 0.1 ms
  // `device` is the 7-bit address, `reg_size` 1 or 2 bytes. The data must stay until the transfer ends.
  void read(std::uint8_t device, std::uint16_t reg, std::uint8_t reg_size, std::uint8_t* data, std::uint16_t size);
  void write(std::uint8_t device, std::uint16_t reg, std::uint8_t reg_size, const std::uint8_t* data,
             std::uint16_t size);
  // The same without a register, for devices that take commands.
  void send(std::uint8_t device, const std::uint8_t* data, std::uint16_t size);
  void receive(std::uint8_t device, std::uint8_t* data, std::uint16_t size);
  State state();  // ends a transfer that hangs and frees the bus

  void interrupt();

 private:
  void free_bus();
  void begin(HAL_StatusTypeDef started_ok);

  const std::uintptr_t instance_;
  const Pins pins_;
  const std::uint32_t timing_;
  I2C_HandleTypeDef handle_ = {};
  bool started_ = false;
  State state_ = State::kDone;
  std::uint32_t since_ms_ = 0;
};

extern Bus internal;  // I2C2, 400 kHz
extern Bus ambient;   // I2C3, 100 kHz: the cable to the Ambient Sensor

}  // namespace upbox::i2c
