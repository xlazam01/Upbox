// SPDX-License-Identifier: GPL-3.0-or-later
#include "drivers/servo_uart.h"

#include "platform/gpio.h"

namespace upbox {

namespace {

constexpr std::uint32_t kOut = 1U << pins::kServoOut.number;
constexpr std::uint32_t kDriver = 1U << pins::kServoDe.number;
static_assert(pins::kServoOut.port == pins::Port::B && pins::kServoDe.port == pins::Port::C);  // as in release_bus()

// DMA1: channel 1 is that of the ADC. An answer has 22 bytes at most.
DMA_Channel_TypeDef* const kReceive = DMA1_Channel2;
DMA_Channel_TypeDef* const kSend = DMA1_Channel3;
volatile std::uint8_t ring[32];
volatile bool sending = false;

// Right after the last stop bit. FP-14 allows 2 us, so the registers are written directly. PB8 must not stay push-pull: its
// high level would hide the answer.
inline void release_bus() {
  GPIOC->BRR = kDriver;
  GPIOB->OTYPER |= kOut;
  USART3->CR1 = USART_CR1_UE | USART_CR1_RE;
  sending = false;
}

}  // namespace

void ServoUart::start() {
  started_ = true;
  gpio::make_output(pins::kServoDe, false);
  __HAL_RCC_USART3_CLK_ENABLE();
  __HAL_RCC_DMA1_CLK_ENABLE();
  USART3->BRR = HAL_RCC_GetPCLK1Freq() / 1000000;
  USART3->CR3 = USART_CR3_HDSEL | USART_CR3_DMAT | USART_CR3_DMAR | USART_CR3_OVRDIS;
  USART3->CR1 = USART_CR1_UE | USART_CR1_RE;
  gpio::configure(pins::kServoOut, GPIO_MODE_AF_OD, pins::kServoOutAf);
  GPIOB->OSPEEDR |= 2U << (2 * pins::kServoOut.number);  // as the edges were measured (test plan 8.5)

  DMAMUX1_Channel1->CCR = DMA_REQUEST_USART3_RX;  // DMAMUX counts from 0: this is DMA1 channel 2
  kReceive->CPAR = reinterpret_cast<std::uint32_t>(&USART3->RDR);
  kReceive->CMAR = reinterpret_cast<std::uint32_t>(ring);
  kReceive->CNDTR = sizeof ring;
  kReceive->CCR = DMA_CCR_MINC | DMA_CCR_CIRC | DMA_CCR_EN;
  DMAMUX1_Channel2->CCR = DMA_REQUEST_USART3_TX;
  kSend->CPAR = reinterpret_cast<std::uint32_t>(&USART3->TDR);

  // Above all others, for the 2 us of FP-14. It runs once for each packet, for about 1 us.
  HAL_NVIC_SetPriority(static_cast<IRQn_Type>(29), 0, 0);  // USART3, with another name on each MCU
  HAL_NVIC_EnableIRQ(static_cast<IRQn_Type>(29));
}

// The main loop waits, 10 us per byte, because the parts of it that lock the interrupts would make the release late.
void ServoUart::send(const std::uint8_t* packet, std::size_t size) {
  if (!started_) start();
  USART3->CR1 = USART_CR1_UE | USART_CR1_TE;  // the receiver is off, so nothing echoes
  next_ = sizeof ring - kReceive->CNDTR;      // drops what came before
  GPIOB->OTYPER &= ~kOut;
  GPIOC->BSRR = kDriver;
  kSend->CCR = 0;
  kSend->CMAR = reinterpret_cast<std::uint32_t>(packet);
  kSend->CNDTR = size;
  sending = true;
  USART3->ICR = USART_ICR_TCCF;
  USART3->CR1 = USART_CR1_UE | USART_CR1_TE | USART_CR1_TCIE;
  kSend->CCR = DMA_CCR_MINC | DMA_CCR_DIR | DMA_CCR_EN;

  const std::uint32_t since = HAL_GetTick();
  while (sending) {
    if (HAL_GetTick() - since < 3) continue;  // never, unless the USART is broken
    __disable_irq();
    release_bus();
    __enable_irq();
  }
  kSend->CCR = 0;  // the packet belongs to the caller again
}

int ServoUart::receive() {
  if (!started_) return -1;
  const std::size_t end = (sizeof ring - kReceive->CNDTR) % sizeof ring;
  next_ %= sizeof ring;
  if (next_ == end) return -1;
  return ring[next_++];
}

}  // namespace upbox

#ifdef STM32G0B0xx
extern "C" void USART3_4_5_6_IRQHandler(void) {
#else
extern "C" void USART3_4_5_6_LPUART1_IRQHandler(void) {
#endif
  if ((USART3->ISR & USART_ISR_TC) != 0 && upbox::sending) upbox::release_bus();
}
