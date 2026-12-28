// SPDX-License-Identifier: GPL-3.0-or-later
#include "drivers/tmc_uart.h"

#include "platform/gpio.h"

namespace upbox {

namespace {

// DMA1: channel 1 is that of the ADC, 2 and 3 are those of the servo bus. A request and its answer have 12 bytes.
DMA_Channel_TypeDef* const kReceive = DMA1_Channel4;
DMA_Channel_TypeDef* const kSend = DMA1_Channel5;
volatile std::uint8_t ring[32];

}  // namespace

void TmcUart::start() {
  started_ = true;
  __HAL_RCC_USART2_CLK_ENABLE();
  __HAL_RCC_DMA1_CLK_ENABLE();
  // Open drain, with the 4.7 k pull-up of the board: a driver that answers never works against a high level of the MCU.
  gpio::configure(pins::kTmcUart, GPIO_MODE_AF_OD, pins::kTmcUartAf);
  USART2->BRR = (HAL_RCC_GetPCLK1Freq() + 57600) / 115200;
  USART2->CR3 = USART_CR3_HDSEL | USART_CR3_DMAT | USART_CR3_DMAR | USART_CR3_OVRDIS;
  USART2->CR1 = USART_CR1_UE | USART_CR1_TE | USART_CR1_RE;  // both all the time: the echo is received too

  DMAMUX1_Channel3->CCR = DMA_REQUEST_USART2_RX;  // DMAMUX counts from 0: this is DMA1 channel 4
  kReceive->CPAR = reinterpret_cast<std::uint32_t>(&USART2->RDR);
  kReceive->CMAR = reinterpret_cast<std::uint32_t>(ring);
  kReceive->CNDTR = sizeof ring;
  kReceive->CCR = DMA_CCR_MINC | DMA_CCR_CIRC | DMA_CCR_EN;
  DMAMUX1_Channel4->CCR = DMA_REQUEST_USART2_TX;
  kSend->CPAR = reinterpret_cast<std::uint32_t>(&USART2->TDR);
}

void TmcUart::send(const std::uint8_t* bytes, std::size_t size) {
  if (!started_) start();
  next_ = sizeof ring - kReceive->CNDTR;  // drops what came before
  kSend->CCR = 0;
  kSend->CMAR = reinterpret_cast<std::uint32_t>(bytes);
  kSend->CNDTR = size;
  kSend->CCR = DMA_CCR_MINC | DMA_CCR_DIR | DMA_CCR_EN;
}

int TmcUart::receive() {
  if (!started_) return -1;
  const std::size_t end = (sizeof ring - kReceive->CNDTR) % sizeof ring;
  next_ %= sizeof ring;
  if (next_ == end) return -1;
  return ring[next_++];
}

void TmcUart::enable(bool on) { gpio::write(pins::kEnnBase, !on); }

}  // namespace upbox
