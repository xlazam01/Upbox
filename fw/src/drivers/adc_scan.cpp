// SPDX-License-Identifier: GPL-3.0-or-later
#include "drivers/adc_scan.h"

#include <algorithm>
#include <cstddef>
#include <iterator>

#include "platform/gpio.h"
#include "stm32g0xx_ll_adc.h"
#include "upbox/adc.h"

namespace upbox::adc_scan {

namespace {

constexpr std::uint8_t kVrefint = 13;

// The fixed sequencer converts in ascending channel order, whatever the order of configuration. The configurable
// one cannot reach channels 15 to 18. A new channel goes in here and its pin into kPins. A scan of 8 channels
// still runs at 2.9 kHz.
constexpr std::uint8_t kChannels[] = {pins::kIsPo31AdcChannel, pins::kIsPo6BaseAdcChannel, kVrefint,
                                      pins::kIsPo32AdcChannel};
constexpr pins::Pin kPins[] = {pins::kIsPo31, pins::kIsPo6Base, pins::kIsPo32};

constexpr bool ascending() {
  for (std::size_t i = 1; i < std::size(kChannels); ++i) {
    if (kChannels[i - 1] >= kChannels[i]) return false;
  }
  return true;
}
static_assert(ascending());

constexpr std::size_t kScans = 256;
constexpr std::size_t kNewest = 6;  // 1.04 ms at 5780 scans/s, so a reader every millisecond misses none.
// With the scan in progress the oldest sample is 1.21 ms old. More channels need fewer scans: 1.5 ms is the limit.
volatile std::uint16_t ring[kScans][std::size(kChannels)];

ADC_HandleTypeDef hadc;
DMA_HandleTypeDef hdma;
bool started = false;

bool running() {
  return started && (hdma.Instance->CCR & DMA_CCR_EN) != 0 && LL_ADC_REG_IsConversionOngoing(ADC1) != 0;
}

bool slot_of(std::uint8_t channel, std::size_t& slot) {
  for (slot = 0; slot < std::size(kChannels); ++slot) {
    if (kChannels[slot] == channel) return true;
  }
  return false;
}

// Of `count` scans in the ring from `first` on. All 256 sum to at most 256 * 4 * 4095 = 4.2e6.
std::uint32_t sum(std::size_t slot, std::size_t first, std::size_t count) {
  std::uint32_t s = 0;
  for (std::size_t i = 0; i < count; ++i) s += ring[(first + i) % kScans][slot];
  return s;
}

bool read(std::uint8_t channel, std::size_t first, std::size_t count, std::int32_t& uv) {
  std::size_t slot, reference;
  if (!running() || !slot_of(channel, slot) || !slot_of(kVrefint, reference)) return false;
  const std::uint32_t reference_sum = sum(reference, first, count);
  if (reference_sum == 0) return false;  // the first scan is not complete
  static_assert(VREFINT_CAL_VREF == 3000);  // adc_uv() counts on it
  uv = adc_uv(sum(slot, first, count), reference_sum, *VREFINT_CAL_ADDR);
  return true;
}

std::size_t first_of_newest() {
  // CNDTR counts the values still to write in this lap, so this is the scan that is being written.
  const std::size_t current = (sizeof ring / sizeof ring[0][0] - hdma.Instance->CNDTR) / std::size(kChannels);
  return current + kScans - kNewest;
}

}  // namespace

bool start() {
  for (const pins::Pin& p : kPins) gpio::configure(p, GPIO_MODE_ANALOG);
  __HAL_RCC_ADC_CLK_ENABLE();
  __HAL_RCC_DMA1_CLK_ENABLE();

  hdma.Instance = DMA1_Channel1;
  hdma.Init.Request = DMA_REQUEST_ADC1;
  hdma.Init.Direction = DMA_PERIPH_TO_MEMORY;
  hdma.Init.PeriphInc = DMA_PINC_DISABLE;
  hdma.Init.MemInc = DMA_MINC_ENABLE;
  hdma.Init.PeriphDataAlignment = DMA_PDATAALIGN_HALFWORD;
  hdma.Init.MemDataAlignment = DMA_MDATAALIGN_HALFWORD;
  hdma.Init.Mode = DMA_CIRCULAR;
  hdma.Init.Priority = DMA_PRIORITY_HIGH;
  if (HAL_DMA_Init(&hdma) != HAL_OK) return false;

  // 64 MHz / 4 = 16 MHz. One result: 4 samples of 160.5 + 12.5 cycles = 43 µs. VREFINT needs 4 µs of sampling.
  hadc.Instance = ADC1;
  hadc.Init.ClockPrescaler = ADC_CLOCK_ASYNC_DIV4;
  hadc.Init.Resolution = ADC_RESOLUTION_12B;
  hadc.Init.DataAlign = ADC_DATAALIGN_RIGHT;
  hadc.Init.ScanConvMode = ADC_SCAN_SEQ_FIXED;
  hadc.Init.EOCSelection = ADC_EOC_SINGLE_CONV;
  hadc.Init.ContinuousConvMode = ENABLE;
  hadc.Init.NbrOfConversion = 1;  // the fixed sequencer does not use it
  hadc.Init.ExternalTrigConv = ADC_SOFTWARE_START;
  hadc.Init.ExternalTrigConvEdge = ADC_EXTERNALTRIGCONVEDGE_NONE;
  hadc.Init.DMAContinuousRequests = ENABLE;
  hadc.Init.Overrun = ADC_OVR_DATA_OVERWRITTEN;
  hadc.Init.SamplingTimeCommon1 = ADC_SAMPLETIME_160CYCLES_5;
  hadc.Init.SamplingTimeCommon2 = ADC_SAMPLETIME_160CYCLES_5;
  hadc.Init.OversamplingMode = ENABLE;
  hadc.Init.Oversampling.Ratio = ADC_OVERSAMPLING_RATIO_4;
  hadc.Init.Oversampling.RightBitShift = ADC_RIGHTBITSHIFT_NONE;  // the sum of 4 samples, 14 bits
  hadc.Init.Oversampling.TriggeredMode = ADC_TRIGGEREDMODE_SINGLE_TRIGGER;
  hadc.Init.TriggerFrequencyMode = ADC_TRIGGER_FREQ_HIGH;
  if (HAL_ADC_Init(&hadc) != HAL_OK) return false;
  __HAL_LINKDMA(&hadc, DMA_Handle, hdma);
  if (HAL_ADCEx_Calibration_Start(&hadc) != HAL_OK) return false;

  for (const std::uint8_t channel : kChannels) {
    ADC_ChannelConfTypeDef c = {};
    c.Channel = channel == kVrefint ? ADC_CHANNEL_VREFINT : __LL_ADC_DECIMAL_NB_TO_CHANNEL(channel);
    c.Rank = ADC_RANK_CHANNEL_NUMBER;
    c.SamplingTime = ADC_SAMPLINGTIME_COMMON_1;
    if (HAL_ADC_ConfigChannel(&hadc, &c) != HAL_OK) return false;
  }

  // The HAL also enables interrupts of the ADC and the DMA. They stay disabled in the NVIC.
  auto* const to = const_cast<std::uint16_t*>(&ring[0][0]);
  started = HAL_ADC_Start_DMA(&hadc, reinterpret_cast<std::uint32_t*>(to), sizeof ring / sizeof ring[0][0]) == HAL_OK;
  return started;
}

bool read_uv(std::uint8_t channel, std::int32_t& uv) { return read(channel, 0, kScans, uv); }

bool read_now_uv(std::uint8_t channel, std::int32_t& uv) {
  return running() && read(channel, first_of_newest(), kNewest, uv);
}

bool read_peak_uv(std::uint8_t channel, std::int32_t& uv) {
  std::size_t slot, reference;
  if (!running() || !slot_of(channel, slot) || !slot_of(kVrefint, reference)) return false;
  const std::size_t first = first_of_newest();
  const std::uint32_t reference_sum = sum(reference, first, kNewest);
  if (reference_sum == 0) return false;
  std::uint32_t peak = 0;
  for (std::size_t i = 0; i < kNewest; ++i) peak = std::max<std::uint32_t>(peak, ring[(first + i) % kScans][slot]);
  uv = adc_uv(peak * kNewest, reference_sum, *VREFINT_CAL_ADDR);
  return true;
}

#ifdef UPBOX_SCAN_RATE
std::uint32_t rate(std::uint32_t now_ms) {
  static std::uint32_t since = 0, laps = 0, result = 0;
  if (running() && (DMA1->ISR & DMA_ISR_TCIF1) != 0) {  // once per lap of the ring
    DMA1->IFCR = DMA_IFCR_CTCIF1;
    if (since == 0) {
      since = now_ms;
      laps = 0;
    } else {
      ++laps;
      if (now_ms - since >= 5000) {
        result = laps * kScans * 1000U / (now_ms - since);
        since = 0;
      }
    }
  }
  return result;
}
#endif

}  // namespace upbox::adc_scan
