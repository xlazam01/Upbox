// SPDX-License-Identifier: GPL-3.0-or-later
#include "drivers/adc_scan.h"

#include <algorithm>
#include <cstddef>
#include <iterator>

#include "platform/gpio.h"
#include "stm32g0xx_ll_adc.h"
#include "upbox/adc.h"
#include "upbox/adc_pause.h"

namespace upbox::adc_scan {

namespace {

constexpr std::uint8_t kTemperature = 12, kVrefint = 13;

// The fixed sequencer converts in ascending channel order, whatever the order of configuration. The configurable
// one cannot reach channels 15 to 18. Only what the trip needs is in the scan: each channel makes it longer.
constexpr std::uint8_t kChannels[] = {pins::kIsPo31AdcChannel, pins::kIsPo6BaseAdcChannel, kVrefint,
                                      pins::kIsPo32AdcChannel};
// Read in the pauses, one channel in each.
constexpr std::uint8_t kSlow[] = {pins::kDewProbe1AdcChannel, pins::kDewProbe2AdcChannel, kTemperature};
constexpr std::size_t kTemperatureAt = 2;
constexpr std::uint8_t kDew[kDewChannels] = {pins::kIsDew1AdcChannel, pins::kIsDew2AdcChannel};
constexpr std::uint8_t kLight = pins::kLightVsenseAdcChannel;
constexpr pins::Pin kPins[] = {pins::kDewProbe2, pins::kDewProbe1, pins::kIsPo31, pins::kIsPo6Base,
                               pins::kIsPo32,    pins::kIsDew1,    pins::kIsDew2, pins::kLightVsense};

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
// The Dew Channels are read once per millisecond, so their 220 pF are settled when it begins: the shorter time leaves at
// most 7 mA there. Pin 3 of the Flat Panel Port has 100 nF behind its divider.
constexpr std::size_t kProbeSampling = 79, kSampling = 159, kTemperatureSampling = 321;
constexpr std::size_t ns(std::size_t half_cycles) { return half_cycles * 500 / 16; }
static_assert(ns(kProbeSampling) >= 1129);        // for a source of 15 kOhm (REQ-MCU MC-07)
static_assert(ns(kSampling) >= 4000);             // for VREFINT, DS13560
static_assert(ns(kTemperatureSampling) >= 5000);  // DS13560
// One result is the sum of 4 samples, each with 12.5 more cycles for the conversion.
constexpr std::size_t result_ns(std::size_t sampling) { return kAdcSamples * ns(sampling + 25); }
constexpr std::size_t kScanNs = result_ns(kSampling) * std::size(kChannels);  // 92 us: 10870 scans per second
// The current pulses of a short that takes 12 V down last only 60 us, and FW-10 has to see them: no scan may be longer
// than the one its rule was tested with (#326).
static_assert(kScanNs <= 173000);

// The current scan pauses this often, for one slow channel: each has its turn about once a second.
constexpr std::uint32_t kPauseMs = 333;
// A plug shows in the readings of a probe. The temperature sensor takes longer and has one: no pause of the currents may
// be as long as a pulse of 60 us.
constexpr std::size_t kSlowNs = std::max(kSlowReadings * result_ns(kProbeSampling), result_ns(kTemperatureSampling));
static_assert(kSlowNs <= 45000);
// The Dew Channels and pin 3 of the Flat Panel Port, once per millisecond while they are on, all in one pause.
constexpr std::size_t kTickNs = (kDewChannels + 1) * result_ns(kProbeSampling);
static_assert(kTickNs <= 45000);
constexpr std::size_t kScans = kAdcScans;  // 44 ms, as PROTOCOL says
static_assert(kScans * kScanNs >= 43500000 && kScans * kScanNs < 44500000);
constexpr std::size_t kNewest = kAdcNewest;
static_assert(kNewest * kScanNs >= 1060000);  // a reader every millisecond misses none, also if it is 60 us late
// The oldest sample, with the scan in progress, a pause for a slow channel and two of a tick, and 50 us for the
// instructions of each.
static_assert((kNewest + 1) * kScanNs + kSlowNs + 2 * kTickNs + 3 * 50000 <= 1500000);
volatile std::uint16_t ring[kScans][std::size(kChannels)];

ADC_HandleTypeDef hadc;
DMA_HandleTypeDef hdma;
bool begun = false;              // start() worked
bool started = false;            // the ring can be used
std::uint32_t reference_uv = 0;  // VREFINT, set by start()

// What the interrupt reads of the newest scans, once per millisecond: it asks for three outputs, twice each.
struct Newest {
  bool taken = false;
  std::uint32_t at_ms = 0;
  bool complete = false;
  std::size_t first = 0;
  AdcRatio ratio;
  struct Values {
    bool taken = false;
    std::uint32_t sum = 0, peak = 0;
  } of[std::size(kChannels)];
} newest;

SlowChannel slow[std::size(kSlow)];
// poll() can empty the ring while the main loop sums it: a sum counts only if this is the same before and after.
volatile std::uint32_t restarts = 0;

// After an overrun every later value would be in the place of the channel before it.
bool running() {
  return started && (hdma.Instance->CCR & DMA_CCR_EN) != 0 && LL_ADC_REG_IsConversionOngoing(ADC1) != 0 &&
         (ADC1->ISR & ADC_ISR_OVR) == 0;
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

// All 478 scans sum to at most 478 * 4 * 4095 = 7.8e6.
std::uint32_t sum(std::size_t slot, std::size_t first, std::size_t count) {
  std::uint32_t s = 0;
  each(slot, first, count, [&s](std::uint16_t v) { s += v; });
  return s;
}

bool read(std::uint8_t channel, std::size_t first, std::size_t count, std::int32_t& uv) {
  std::size_t slot;
  const std::uint32_t before = restarts;
  if (!running() || !slot_of(channel, slot)) return false;
  const std::uint32_t reference_sum = sum(kReference, first, count), channel_sum = sum(slot, first, count);
  if (reference_sum == 0 || restarts != before) return false;
  uv = adc_uv(channel_sum, reference_sum, reference_uv);
  return true;
}

std::size_t first_of_newest() {
  // CNDTR counts the values still to write in this lap, so this is the scan that is being written.
  const std::size_t current = (sizeof ring / sizeof ring[0][0] - hdma.Instance->CNDTR) / std::size(kChannels);
  return current >= kNewest ? current - kNewest : current + kScans - kNewest;
}

// The ring starts with zeros, and VREFINT never reads 0.
bool newest_complete(std::size_t first) { return ring[first][kReference] != 0; }

// Counted in passes, because the pause runs in the interrupt of the tick. Many times what any conversion takes.
template <typename Done>
bool wait(Done done) {
  for (int i = 0; i < 2000; ++i) {
    if (done()) return true;
  }
  return false;
}

bool converting() { return LL_ADC_REG_IsConversionOngoing(ADC1) != 0; }

// All while no conversion runs. Writing CFGR1 with the ADC on sets the resolution to 12 bits (ES0548 2.6.2), which it is.
constexpr std::uint32_t kEndless = ADC_CFGR1_CONT | ADC_CFGR1_DMAEN, kOnceToRing = ADC_CFGR1_DMAEN, kOnce = 0;
bool convert(std::uint32_t channels, std::uint32_t mode) {
  ADC1->CFGR1 = (ADC1->CFGR1 & ~kEndless) | mode;
  if (ADC1->CHSELR != channels) {
    ADC1->ISR = ADC_ISR_CCRDY;
    ADC1->CHSELR = channels;
    if (!wait([] { return (ADC1->ISR & ADC_ISR_CCRDY) != 0; })) return false;
  }
  LL_ADC_REG_StartConversion(ADC1);
  return true;
}

constexpr std::uint32_t scan_channels() {
  std::uint32_t bits = 0;
  for (const std::uint8_t channel : kChannels) bits |= 1U << channel;
  return bits;
}

class Hardware final : public AdcPausePort {
 public:
  explicit Hardware(std::uint8_t slow_channel) : slow_channels_{slow_channel, slow_channel, slow_channel} {}
  explicit Hardware(const std::uint8_t (&in_turn)[kSlowReadings]) { std::copy(in_turn, in_turn + kSlowReadings, slow_channels_); }

  bool stop() override {
    if (converting()) LL_ADC_REG_StopConversion(ADC1);
    return wait([] { return !converting(); }) && taken();
  }
  bool convert_fast(std::size_t slot) override {
    return convert(1U << kChannels[slot], kOnceToRing) && wait([] { return !converting(); }) && taken();
  }
  bool convert_slow(std::uint16_t& code) override {  // at most kSlowReadings times
    const std::uint8_t channel = slow_channels_[next_++];
    LL_ADC_SetSamplingTimeCommonChannels(ADC1, LL_ADC_SAMPLINGTIME_COMMON_1,
                                         channel == kTemperature ? LL_ADC_SAMPLINGTIME_160CYCLES_5
                                                                       : LL_ADC_SAMPLINGTIME_39CYCLES_5);
    if (!convert(1U << channel, kOnce) || !wait([] { return !converting(); })) return false;
    code = static_cast<std::uint16_t>(ADC1->DR);
    return true;
  }
  bool resume() override {
    ADC1->ISR = ADC_ISR_EOC | ADC_ISR_EOS | ADC_ISR_OVR;
    return convert(scan_channels(), kEndless);
  }
  std::size_t position() const override {
    const std::size_t at = sizeof ring / sizeof ring[0][0] - hdma.Instance->CNDTR;
    return at == sizeof ring / sizeof ring[0][0] ? 0 : at;
  }
  bool lost() const override { return (ADC1->ISR & ADC_ISR_OVR) != 0; }

 private:
  // DMA has read the last result, which clears the flag.
  static bool taken() {
    return wait([] { return (ADC1->ISR & ADC_ISR_EOC) == 0; });
  }

  std::uint8_t slow_channels_[kSlowReadings];
  std::size_t next_ = 0;
};

// Starts over with an empty ring, and without the readings of the slow channels: they would never get old.
bool restart() {
  started = false;
  newest.taken = false;
  restarts = restarts + 1;
  for (SlowChannel& c : slow) c.clear();
  Hardware adc(kTemperature);
  if (converting()) LL_ADC_REG_StopConversion(ADC1);
  if (!wait([] { return !converting(); })) return false;
  hdma.Instance->CCR &= ~DMA_CCR_EN;
  static_cast<void>(ADC1->DR);  // no old result for DMA
  for (auto& scan : ring) {
    for (volatile std::uint16_t& v : scan) v = 0;
  }
  hdma.Instance->CNDTR = sizeof ring / sizeof ring[0][0];
  hdma.Instance->CCR |= DMA_CCR_EN;
  started = adc.resume();
  return started;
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

  const auto add = [](std::uint8_t channel, std::uint32_t sampling) {
    ADC_ChannelConfTypeDef c = {};
    c.Channel = channel == kVrefint       ? ADC_CHANNEL_VREFINT
                : channel == kTemperature ? ADC_CHANNEL_TEMPSENSOR
                                          : __LL_ADC_DECIMAL_NB_TO_CHANNEL(channel);
    c.Rank = ADC_RANK_CHANNEL_NUMBER;
    c.SamplingTime = sampling;
    return HAL_ADC_ConfigChannel(&hadc, &c) == HAL_OK;
  };
  for (const std::uint8_t channel : kSlow) {
    if (!add(channel, ADC_SAMPLINGTIME_COMMON_1)) return false;
  }
  for (const std::uint8_t channel : kDew) {
    if (!add(channel, ADC_SAMPLINGTIME_COMMON_1)) return false;
  }
  if (!add(kLight, ADC_SAMPLINGTIME_COMMON_1)) return false;
  for (const std::uint8_t channel : kChannels) {
    if (!add(channel, ADC_SAMPLINGTIME_COMMON_2)) return false;
  }
  // The slow ones stay configured, but are not in the scan. The HAL now enables the ADC, which takes far longer than the
  // few cycles until the selection is valid.
  ADC1->CHSELR = scan_channels();

  // The HAL also enables interrupts of the ADC and the DMA. They stay disabled in the NVIC.
  auto* const to = const_cast<std::uint16_t*>(&ring[0][0]);
  started = HAL_ADC_Start_DMA(&hadc, reinterpret_cast<std::uint32_t*>(to), sizeof ring / sizeof ring[0][0]) == HAL_OK;
  begun = started;
  return started;
}

void poll(std::uint32_t now_ms) {
  static std::uint32_t last_ms = 0;
  static std::size_t turn = 0;
  if (!begun) return;
  const bool due = now_ms - last_ms >= kPauseMs;
  if (due) last_ms = now_ms;
  if (!running()) {
    if (!started && !due) return;  // the last restart failed
  } else if (!due) {
    return;
  } else {
    turn = turn + 1 == std::size(kSlow) ? 0 : turn + 1;
    Hardware adc(kSlow[turn]);
    std::uint16_t codes[kSlowReadings];
    if (pause_adc(adc, std::size(kChannels), sizeof ring / sizeof ring[0][0],
                  turn == kTemperatureAt ? 1 : kSlowReadings, codes)) {
      slow[turn].add(codes);
      return;
    }
  }
  restart();
}

namespace {

// `count` channels in one pause of the scan, against the reference in its newest part.
bool convert_now(const std::uint8_t (&channels)[kSlowReadings], std::size_t count, std::int32_t (&uv)[kSlowReadings]) {
  if (!running()) return false;
  const std::size_t first = first_of_newest();
  if (!newest_complete(first)) return false;
  const std::uint32_t reference_sum = sum(kReference, first, kNewest);
  if (reference_sum < 4096 * kNewest) return false;  // adc_scale() counts on it
  const std::uint32_t scale = adc_scale(reference_sum, kNewest, reference_uv);

  Hardware adc(channels);
  std::uint16_t codes[kSlowReadings];
  if (!pause_adc(adc, std::size(kChannels), sizeof ring / sizeof ring[0][0], count, codes)) {
    restart();
    return false;
  }
  for (std::size_t i = 0; i < kSlowReadings; ++i) uv[i] = adc_scaled_uv(codes[i], scale);
  return true;
}

// convert_light() tells here that it wants a value every millisecond, and convert_dew(), which comes first in a tick,
// brings it one from the same pause. Two pauses in a millisecond would make the newest scans too old.
std::uint32_t light_wanted_ms = 0;
std::uint32_t light_taken_ms = 0;
bool light_taken = false;
std::int32_t light_uv = 0;

}  // namespace

bool convert_dew(std::uint8_t channels, std::int32_t (&uv)[kDewChannels]) {
  std::uint8_t in_turn[kSlowReadings] = {kLight, kLight, kLight};
  std::size_t count = 0;
  for (int i = 0; i < kDewChannels; ++i) {
    if ((channels >> i & 1) != 0) in_turn[count++] = kDew[i];
  }
  const std::size_t light_at = count;
  const std::uint32_t now_ms = HAL_GetTick();
  const bool with_light = now_ms - light_wanted_ms <= 1;
  std::int32_t values[kSlowReadings];
  if (!convert_now(in_turn, count + (with_light ? 1 : 0), values)) return false;
  std::size_t next = 0;
  for (int i = 0; i < kDewChannels; ++i) uv[i] = (channels >> i & 1) != 0 ? values[next++] : 0;
  if (with_light) {
    light_uv = values[light_at];
    light_taken_ms = now_ms;
    light_taken = true;
  }
  return true;
}

bool convert_light(std::int32_t& uv) {
  const std::uint32_t now_ms = HAL_GetTick();
  const bool expected = now_ms - light_wanted_ms <= 1;
  light_wanted_ms = now_ms;
  if (!expected) return false;  // convert_dew() did not know yet, and may have made its pause without it
  if (light_taken && light_taken_ms == now_ms) {
    uv = light_uv;
    return true;
  }
  std::int32_t values[kSlowReadings];
  if (!convert_now({kLight, kLight, kLight}, 1, values)) return false;
  uv = values[0];
  return true;
}

// poll() can empty the ring at any moment here, so the counter is taken before the ring is found full.
bool read_uv(std::uint8_t channel, std::int32_t& uv) {
  const std::uint32_t before = restarts;
  return filled() && read(channel, 0, kScans, uv) && restarts == before;
}

bool filled() { return ring[kScans - 1][kReference] != 0; }

bool read_supply_mv(std::int32_t& mv) {
  const std::uint32_t before = restarts;
  if (!running() || !filled()) return false;
  const std::uint32_t reference_sum = sum(kReference, 0, kScans);
  if (restarts != before) return false;
  mv = adc_supply_mv(reference_sum, kScans * kAdcSamples, reference_uv);
  return true;
}

namespace {

// Local copies of both, because this loop is most of what the interrupt does for an output.
void add(Newest::Values& of, const volatile std::uint16_t* p, std::size_t scans) {
  std::uint32_t sum = of.sum, peak = of.peak;
  for (const auto* const end = p + scans * std::size(kChannels); p != end; p += std::size(kChannels)) {
    const std::uint32_t v = *p;
    sum += v;
    if (v > peak) peak = v;
  }
  of.sum = sum;
  of.peak = peak;
}

// The place of the channel in `newest`, whose values are of this millisecond then. False if there are none.
bool take_newest(std::uint8_t channel, std::size_t& slot) {
  const std::uint32_t now_ms = HAL_GetTick();
  if (!newest.taken || newest.at_ms != now_ms) {
    newest.taken = true;
    newest.at_ms = now_ms;
    newest.first = first_of_newest();
    newest.complete = running() && newest_complete(newest.first);
    if (newest.complete) newest.ratio = AdcRatio(sum(kReference, newest.first, kNewest), reference_uv);
    for (auto& of : newest.of) of.taken = false;
  }
  if (!newest.complete || !slot_of(channel, slot)) return false;
  Newest::Values& of = newest.of[slot];
  if (of.taken) return true;
  of = {};
  const std::size_t to_end = std::min(kNewest, kScans - newest.first);
  add(of, &ring[newest.first][slot], to_end);
  add(of, &ring[0][slot], kNewest - to_end);
  of.taken = true;
  return true;
}

}  // namespace

bool read_now_uv(std::uint8_t channel, std::int32_t& uv) {
  std::size_t slot;
  if (!take_newest(channel, slot)) return false;
  uv = newest.ratio.uv(newest.of[slot].sum);
  return true;
}

bool read_peak_uv(std::uint8_t channel, std::int32_t& uv) {
  std::size_t slot;
  if (!take_newest(channel, slot)) return false;
  uv = newest.ratio.uv(newest.of[slot].peak * kNewest);
  return true;
}

bool read_probe(int probe, std::uint16_t& mean, std::uint16_t& lowest, std::uint16_t& highest) {
  const std::uint32_t masked = __get_PRIMASK();
  __disable_irq();  // poll() adds to it
  const bool known = slow[probe - 1].sample(mean, lowest, highest);
  __set_PRIMASK(masked);
  return known && running();
}

bool read_temperature_uv(std::int32_t& uv) {
  std::uint16_t mean, lowest, highest;
  const std::uint32_t before = restarts;
  if (!filled() || !read_probe(kTemperatureAt + 1, mean, lowest, highest)) return false;
  const std::uint32_t reference_sum = sum(kReference, 0, kScans);
  if (restarts != before) return false;
  uv = adc_uv(mean * kScans, reference_sum, reference_uv);
  return true;
}

#ifdef UPBOX_SCAN_RATE
std::uint32_t failures() { return restarts; }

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
