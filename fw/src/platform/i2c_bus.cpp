// SPDX-License-Identifier: GPL-3.0-or-later
#include "platform/i2c_bus.h"

#include "platform/gpio.h"

namespace upbox::i2c {

namespace {

constexpr std::uint32_t kTiming400k = 0x7032040A;  // from 64 MHz, as measured in bring-up
constexpr std::uint32_t kTimeoutMs = 60;           // 1 KB takes 24 ms

I2C_HandleTypeDef handle;
bool started = false;
State state_ = State::kDone;
std::uint32_t since_ms = 0;

void pins_to_bus() {
  gpio::configure(pins::kI2cIntScl, GPIO_MODE_AF_OD, pins::kI2cIntSclAf);
  gpio::configure(pins::kI2cIntSda, GPIO_MODE_AF_OD, pins::kI2cIntSdaAf);
}

void wait_5us() {
  for (volatile int i = 0; i < 40; i = i + 1) {
  }
}

// A device that was reset in mid-byte holds SDA low: clock it out, then a STOP.
void free_bus() {
  gpio::write(pins::kI2cIntScl, true);
  gpio::write(pins::kI2cIntSda, true);
  gpio::configure(pins::kI2cIntScl, GPIO_MODE_OUTPUT_OD);
  gpio::configure(pins::kI2cIntSda, GPIO_MODE_OUTPUT_OD);
  for (int i = 0; i < 9 && !gpio::read(pins::kI2cIntSda); ++i) {
    gpio::write(pins::kI2cIntScl, false);
    wait_5us();
    gpio::write(pins::kI2cIntScl, true);
    wait_5us();
  }
  gpio::write(pins::kI2cIntSda, false);
  wait_5us();
  gpio::write(pins::kI2cIntSda, true);
  wait_5us();
}

void begin(HAL_StatusTypeDef started_ok) {
  since_ms = HAL_GetTick();
  state_ = started_ok == HAL_OK ? State::kBusy : State::kFailed;
}

}  // namespace

void start() {
  if (started) HAL_I2C_DeInit(&handle);
  started = true;
  free_bus();
  __HAL_RCC_I2C2_CLK_ENABLE();
  pins_to_bus();
  handle.Instance = I2C2;
  handle.Init.Timing = kTiming400k;
  handle.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  handle.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
  handle.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
  handle.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
  HAL_I2C_Init(&handle);
  HAL_NVIC_SetPriority(I2C2_3_IRQn, 2, 0);
  HAL_NVIC_EnableIRQ(I2C2_3_IRQn);
}

void read(std::uint8_t device, std::uint16_t reg, std::uint8_t reg_size, std::uint8_t* data, std::uint16_t size) {
  begin(HAL_I2C_Mem_Read_IT(&handle, static_cast<std::uint16_t>(device << 1), reg, reg_size, data, size));
}

void write(std::uint8_t device, std::uint16_t reg, std::uint8_t reg_size, const std::uint8_t* data,
           std::uint16_t size) {
  begin(HAL_I2C_Mem_Write_IT(&handle, static_cast<std::uint16_t>(device << 1), reg, reg_size,
                             const_cast<std::uint8_t*>(data), size));
}

void send(std::uint8_t device, const std::uint8_t* data, std::uint16_t size) {
  begin(HAL_I2C_Master_Transmit_IT(&handle, static_cast<std::uint16_t>(device << 1),
                                   const_cast<std::uint8_t*>(data), size));
}

void receive(std::uint8_t device, std::uint8_t* data, std::uint16_t size) {
  begin(HAL_I2C_Master_Receive_IT(&handle, static_cast<std::uint16_t>(device << 1), data, size));
}

State state() {
  if (state_ != State::kBusy) return state_;
  if (HAL_I2C_GetState(&handle) == HAL_I2C_STATE_READY) {
    state_ = HAL_I2C_GetError(&handle) == HAL_I2C_ERROR_NONE ? State::kDone : State::kFailed;
  } else if (HAL_GetTick() - since_ms > kTimeoutMs) {
    start();
    state_ = State::kFailed;
  }
  return state_;
}

}  // namespace upbox::i2c

extern "C" void I2C2_3_IRQHandler(void) {
  if (upbox::i2c::handle.Instance->ISR & (I2C_FLAG_BERR | I2C_FLAG_ARLO | I2C_FLAG_OVR)) {
    HAL_I2C_ER_IRQHandler(&upbox::i2c::handle);
  } else {
    HAL_I2C_EV_IRQHandler(&upbox::i2c::handle);
  }
}
