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
// one cannot reach channels 15 to 18. A new channel goes in here and its pin into kPins.
constexpr std::uint8_t kChannels[] = {pins::kDewProbe2AdcChannel, pins::kDewProbe1AdcChannel,
                                      pins::kIsPo31AdcChannel, pins::kIsPo6BaseAdcChannel, kMcuTemperature,
                                      kVrefint, pins::kIsPo32AdcChannel};
constexpr pins::Pin kPins[] = {pins::kDewProbe2, pins::kDewProbe1, pins::kIsPo31, pins::kIsPo6Base, pins::kIsPo32};

constexpr bool ascending() {
  for (std::size_t i = 1; i < std::size(kChannels); ++i) {
    if (kChannels[i - 1] >= kChannels[i]) return false;
  }
  return true;
}
static_assert(ascending());

// The sampling times in half cycles of 64 MHz / 4 = 16 MHz. The current-sense inputs need the longer one: the sample
// capacitor brings the voltage of the channel before to their 220 pF, which then settle through 5.2 kOhm. That leaves
// 6 mA at most, but 36 mA with the shorter one. The probes have 100 nF.
constexpr std::size_t kProbeSampling = 79, kSampling = 159;
constexpr std::size_t kProbes = 2;
constexpr bool is_probe(std::uint8_t channel) {
  return channel == pins::kDewProbe1AdcChannel || channel == pins::kDewProbe2AdcChannel;
}
constexpr std::size_t ns(std::size_t half_cycles) { return half_cycles * 500 / 16; }
static_assert(ns(kProbeSampling) >= 1129);  // for a source of 15 kOhm (REQ-MCU MC-07)
static_assert(ns(kSampling) >= 4000);       // for VREFINT, DS13560
// DS13560 asks for 5 us for the temperature sensor and this is 0.6 % less. The next longer time is 10 us, for all the
// current-sense inputs too, and a scan would take 242 us. The sensor is behind a buffer and changes slowly.
static_assert(ns(kSampling) >= 4950);
// One result is the sum of 4 samples, each with 12.5 more cycles for the conversion: 13 µs for a probe, 23 µs for the
// others. That makes 7092 scans per second.
constexpr std::size_t kScanNs =
    4 * (ns(kProbeSampling + 25) * kProbes + ns(kSampling + 25) * (std::size(kChannels) - kProbes));
// The current pulses of a short that takes 12 V down last only 60 µs, and FW-10 has to see them: no scan may be longer
// than the one its rule was tested with (#326).
static_assert(kScanNs <= 173000);

constexpr std::size_t kScans = 312;  // 44 ms, as FW-10 and PROTOCOL say
static_assert(kScans * kScanNs >= 43500000 && kScans * kScanNs < 44500000);
constexpr std::size_t kNewest = 8;
static_assert(kNewest * kScanNs >= 1000000);        // a reader every millisecond misses none
static_assert((kNewest + 1) * kScanNs <= 1500000);  // the oldest sample, with the scan in progress
volatile std::uint16_t ring[kScans][std::size(kChannels)];

ADC_HandleTypeDef hadc;
DMA_HandleTypeDef hdma;
bool started = false;
std::uint32_t reference_uv = 0;  // VREFINT, set by start()

bool running() {
  return started && (hdma.Instance->CCR & DMA_CCR_EN) != 0 && LL_ADC_REG_IsConversionOngoing(ADC1) != 0;
}

// The place of a channel in a scan, for the 19 channels of the ADC. A table, because the interrupt asks often.
struct Slots {
  std::uint8_t of[19] = {};
  constexpr Slots() {
    for (std::uint8_t& s : of) s = std::size(kChannels);
    for (std::size_t i = 0; i < std::size(kChannels); ++i) of[kChannels[i]] = static_cast<std::uint8_t>(i);
  }
};
constexpr Slots kSlots;
constexpr std::size_t kReference = kSlots.of[kVrefint];

bool slot_of(std::uint8_t channel, std::size_t& slot) {
  slot = kSlots.of[channel];
  return slot < std::size(kChannels);
}

// Calls `use` with every value of `count` scans from `first` on, in two runs if the ring ends between them. No `%` per
// value: that is a division in software here, too slow for the interrupt.
template <typename Use>
void each(std::size_t slot, std::size_t first, std::size_t count, Use use) {
  const std::size_t to_end = std::min(count, kScans - first);
  const auto run = [&](const volatile std::uint16_t* p, std::size_t scans) {
    for (const auto* const end = p + scans * std::size(kChannels); p != end; p += std::size(kChannels)) use(*p);
  };
  run(&ring[0][0] + first * std::size(kChannels) + slot, to_end);
  run(&ring[0][0] + slot, count - to_end);
}

// All 312 scans sum to at most 312 * 4 * 4095 = 5.1e6.
std::uint32_t sum(std::size_t slot, std::size_t first, std::size_t count) {
  std::uint32_t s = 0;
  each(slot, first, count, [&s](std::uint16_t v) { s += v; });
  return s;
}

bool read(std::uint8_t channel, std::size_t first, std::size_t count, std::int32_t& uv) {
  std::size_t slot;
  if (!running() || !slot_of(channel, slot)) return false;
  const std::uint32_t reference_sum = sum(kReference, first, count);
  if (reference_sum == 0) return false;  // the first scan is not complete
  uv = adc_uv(sum(slot, first, count), reference_sum, reference_uv);
  return true;
}

std::size_t first_of_newest() {
  // CNDTR counts the values still to write in this lap, so this is the scan that is being written.
  const std::size_t current = (sizeof ring / sizeof ring[0][0] - hdma.Instance->CNDTR) / std::size(kChannels);
  return current >= kNewest ? current - kNewest : current + kScans - kNewest;
}

}  // namespace

bool start() {
  for (const pins::Pin& p : kPins) gpio::configure(p, GPIO_MODE_ANALOG);
  __HAL_RCC_ADC_CLK_ENABLE();
  __HAL_RCC_DMA1_CLK_ENABLE();

  static_assert(VREFINT_CAL_VREF == 3000);  // adc_reference_uv() counts on it
  reference_uv = adc_reference_uv(*VREFINT_CAL_ADDR);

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

  hadc.Instance = ADC1;
  hadc.Init.ClockPrescaler = ADC_CLOCK_ASYNC_DIV4;  // 16 MHz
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
  hadc.Init.SamplingTimeCommon1 = ADC_SAMPLETIME_39CYCLES_5;  // kProbeSampling
  hadc.Init.SamplingTimeCommon2 = ADC_SAMPLETIME_79CYCLES_5;  // kSampling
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
    c.Channel = channel == kVrefint          ? ADC_CHANNEL_VREFINT
                : channel == kMcuTemperature ? ADC_CHANNEL_TEMPSENSOR
                                             : __LL_ADC_DECIMAL_NB_TO_CHANNEL(channel);
    c.Rank = ADC_RANK_CHANNEL_NUMBER;
    c.SamplingTime = is_probe(channel) ? ADC_SAMPLINGTIME_COMMON_1 : ADC_SAMPLINGTIME_COMMON_2;
    if (HAL_ADC_ConfigChannel(&hadc, &c) != HAL_OK) return false;
  }

  // The HAL also enables interrupts of the ADC and the DMA. They stay disabled in the NVIC.
  auto* const to = const_cast<std::uint16_t*>(&ring[0][0]);
  started = HAL_ADC_Start_DMA(&hadc, reinterpret_cast<std::uint32_t*>(to), sizeof ring / sizeof ring[0][0]) == HAL_OK;
  return started;
}

bool read_uv(std::uint8_t channel, std::int32_t& uv) { return read(channel, 0, kScans, uv); }

// The ring starts with zeros, and VREFINT never reads 0.
bool filled() { return ring[kScans - 1][kReference] != 0; }

bool read_supply_mv(std::int32_t& mv) {
  if (!running() || !filled()) return false;
  mv = adc_supply_mv(sum(kReference, 0, kScans), kScans * 4, reference_uv);
  return true;
}

bool read_now_uv(std::uint8_t channel, std::int32_t& uv) {
  return running() && read(channel, first_of_newest(), kNewest, uv);
}

bool read_peak_uv(std::uint8_t channel, std::int32_t& uv) {
  std::size_t slot;
  if (!running() || !slot_of(channel, slot)) return false;
  const std::size_t first = first_of_newest();
  const std::uint32_t reference_sum = sum(kReference, first, kNewest);
  if (reference_sum == 0) return false;
  std::uint32_t peak = 0;
  each(slot, first, kNewest, [&peak](std::uint16_t v) { peak = std::max<std::uint32_t>(peak, v); });
  uv = adc_uv(peak * kNewest, reference_sum, reference_uv);
  return true;
}

bool read_raw(std::uint8_t channel, std::uint16_t& mean, std::uint16_t& lowest, std::uint16_t& highest) {
  std::size_t slot;
  if (!running() || !slot_of(channel, slot)) return false;
  std::uint32_t total = 0;
  lowest = 0xFFFF;
  highest = 0;
  each(slot, 0, kScans, [&](std::uint16_t v) {
    total += v;
    lowest = std::min(lowest, v);
    highest = std::max(highest, v);
  });
  mean = static_cast<std::uint16_t>((total + kScans / 2) / kScans);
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
