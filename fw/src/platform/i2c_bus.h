// SPDX-License-Identifier: GPL-3.0-or-later
// The internal I2C bus (I2C2, 400 kHz): one interrupt-driven transfer at a time.
#pragma once

#include <cstdint>

namespace upbox::i2c {

enum class State : std::uint8_t { kDone, kBusy, kFailed };

void start();
// `device` is the 7-bit address, `reg_size` 1 or 2 bytes. The data must stay until the transfer ends.
void read(std::uint8_t device, std::uint16_t reg, std::uint8_t reg_size, std::uint8_t* data, std::uint16_t size);
void write(std::uint8_t device, std::uint16_t reg, std::uint8_t reg_size, const std::uint8_t* data,
           std::uint16_t size);
// The same without a register, for devices that take commands.
void send(std::uint8_t device, const std::uint8_t* data, std::uint16_t size);
void receive(std::uint8_t device, std::uint8_t* data, std::uint16_t size);
State state();  // ends a transfer that hangs and frees the bus

}  // namespace upbox::i2c
