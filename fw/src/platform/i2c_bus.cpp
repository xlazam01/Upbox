// SPDX-License-Identifier: GPL-3.0-or-later
#include "platform/i2c_bus.h"

#include "platform/gpio.h"

namespace upbox::i2c {

namespace {

// From 64 MHz, as measured in bring-up.
constexpr std::uint32_t kTiming400k = 0x7032040A;
constexpr std::uint32_t kTiming100k = 0xF0420F13;
constexpr std::uint32_t kTimeoutMs = 60;  // 1 KB takes 24 ms at 400 kHz

void wait_5us() {
  for (volatile int i = 0; i < 40; i = i + 1) {
  }
}

}  // namespace

Bus internal(I2C2_BASE, {pins::kI2cIntScl, pins::kI2cIntSda, pins::kI2cIntSclAf, pins::kI2cIntSdaAf}, kTiming400k);
Bus ambient(I2C3_BASE, {pins::kI2cAmbScl, pins::kI2cAmbSda, pins::kI2cAmbSclAf, pins::kI2cAmbSdaAf}, kTiming100k);

// A device that was reset in mid-byte holds SDA low: clock it out, then a STOP.
void Bus::free_bus() {
  gpio::write(pins_.scl, true);
  gpio::write(pins_.sda, true);
  gpio::configure(pins_.scl, GPIO_MODE_OUTPUT_OD);
  gpio::configure(pins_.sda, GPIO_MODE_OUTPUT_OD);
  for (int i = 0; i < 9 && !gpio::read(pins_.sda); ++i) {
    gpio::write(pins_.scl, false);
    wait_5us();
    gpio::write(pins_.scl, true);
    wait_5us();
  }
  gpio::write(pins_.sda, false);
  wait_5us();
  gpio::write(pins_.sda, true);
  wait_5us();
}

void Bus::begin(HAL_StatusTypeDef started_ok) {
  since_ms_ = HAL_GetTick();
  state_ = started_ok == HAL_OK ? State::kBusy : State::kFailed;
}

void Bus::start() {
  if (started_) HAL_I2C_DeInit(&handle_);
  started_ = true;
  free_bus();
  __HAL_RCC_I2C2_CLK_ENABLE();
  __HAL_RCC_I2C3_CLK_ENABLE();
  gpio::configure(pins_.scl, GPIO_MODE_AF_OD, pins_.scl_af);
  gpio::configure(pins_.sda, GPIO_MODE_AF_OD, pins_.sda_af);
  handle_.Instance = reinterpret_cast<I2C_TypeDef*>(instance_);
  handle_.Init.Timing = timing_;
  handle_.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  handle_.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
  handle_.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
  handle_.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
  HAL_I2C_Init(&handle_);
  HAL_NVIC_SetPriority(I2C2_3_IRQn, 2, 0);
  HAL_NVIC_EnableIRQ(I2C2_3_IRQn);
}

void Bus::read(std::uint8_t device, std::uint16_t reg, std::uint8_t reg_size, std::uint8_t* data,
               std::uint16_t size) {
  begin(HAL_I2C_Mem_Read_IT(&handle_, static_cast<std::uint16_t>(device << 1), reg, reg_size, data, size));
}

void Bus::write(std::uint8_t device, std::uint16_t reg, std::uint8_t reg_size, const std::uint8_t* data,
                std::uint16_t size) {
  begin(HAL_I2C_Mem_Write_IT(&handle_, static_cast<std::uint16_t>(device << 1), reg, reg_size,
                             const_cast<std::uint8_t*>(data), size));
}

void Bus::send(std::uint8_t device, const std::uint8_t* data, std::uint16_t size) {
  begin(HAL_I2C_Master_Transmit_IT(&handle_, static_cast<std::uint16_t>(device << 1),
                                   const_cast<std::uint8_t*>(data), size));
}

void Bus::receive(std::uint8_t device, std::uint8_t* data, std::uint16_t size) {
  begin(HAL_I2C_Master_Receive_IT(&handle_, static_cast<std::uint16_t>(device << 1), data, size));
}

State Bus::state() {
  if (state_ != State::kBusy) return state_;
  if (HAL_I2C_GetState(&handle_) == HAL_I2C_STATE_READY) {
    state_ = HAL_I2C_GetError(&handle_) == HAL_I2C_ERROR_NONE ? State::kDone : State::kFailed;
  } else if (HAL_GetTick() - since_ms_ > kTimeoutMs) {
    start();
    state_ = State::kFailed;
  }
  return state_;
}

void Bus::interrupt() {
  if (handle_.Instance == nullptr) return;  // not started yet, its clock is off
  if (handle_.Instance->ISR & (I2C_FLAG_BERR | I2C_FLAG_ARLO | I2C_FLAG_OVR)) {
    HAL_I2C_ER_IRQHandler(&handle_);
  } else {
    HAL_I2C_EV_IRQHandler(&handle_);
  }
}

}  // namespace upbox::i2c

extern "C" void I2C2_3_IRQHandler(void) {  // both buses share it
  upbox::i2c::internal.interrupt();
  upbox::i2c::ambient.interrupt();
}
