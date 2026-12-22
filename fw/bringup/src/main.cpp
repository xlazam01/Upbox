// SPDX-License-Identifier: GPL-3.0-or-later
//
// UpBox bring-up console (docs/prototype/test-plan.md). One command per line over USB CDC;
// `help` lists them. Magic packets as on OpenWheel/AstroUniBoard, for dfu_flash.py:
//   :25#  -> OK#                                   (ping)
//   :32#  -> UPBOX,BRINGUP,<fw>,1,<usb serial>#    (identify)
//   :31#  -> OK#, then reset into the ROM USB DFU bootloader
// Every output starts in its safe state: power outputs off, stepper drivers disabled,
// HSWAP latch released. The I/O expander is left at its reset state until `exp out`.

#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <initializer_list>

#include "cdc_io.h"
#include "stm32g0xx_hal.h"
#include "stm32g0xx_ll_adc.h"
#include "system.h"
#include "upbox_pins.h"
#include "usbd_desc.h"

namespace pins = upbox::pins;

static constexpr const char *kFwVersion = "0.1.0";

extern "C" void SysTick_Handler(void) { HAL_IncTick(); }

// ---- output -----------------------------------------------------------------

static void out(const char *fmt, ...) {
  char buf[256];
  va_list ap;
  va_start(ap, fmt);
  int n = vsnprintf(buf, sizeof(buf), fmt, ap);
  va_end(ap);
  if (n > 0) cdc_write(reinterpret_cast<const uint8_t *>(buf), n < (int)sizeof(buf) ? n : sizeof(buf) - 1);
}

// Signed fixed-point: value / 10^decimals, e.g. fx(12345, 3) -> "12.345".
static const char *fx(long v, int decimals, char *buf, size_t len) {
  long div = 1;
  for (int i = 0; i < decimals; i++) div *= 10;
  const char *sign = v < 0 ? "-" : "";
  unsigned long a = v < 0 ? -v : v;
  if (decimals == 0)
    snprintf(buf, len, "%s%lu", sign, a);
  else
    snprintf(buf, len, "%s%lu.%0*lu", sign, a / div, decimals, a % div);
  return buf;
}

// ---- GPIO -------------------------------------------------------------------

static GPIO_TypeDef *gpio(pins::Port p) {
  switch (p) {
    case pins::Port::A: return GPIOA;
    case pins::Port::B: return GPIOB;
    case pins::Port::C: return GPIOC;
    case pins::Port::D: return GPIOD;
    default: return GPIOF;
  }
}
static uint16_t bit(const pins::Pin &p) { return static_cast<uint16_t>(1U << p.number); }
static void write_pin(const pins::Pin &p, bool high) {
  HAL_GPIO_WritePin(gpio(p.port), bit(p), high ? GPIO_PIN_SET : GPIO_PIN_RESET);
}
static bool read_pin(const pins::Pin &p) { return HAL_GPIO_ReadPin(gpio(p.port), bit(p)) == GPIO_PIN_SET; }
static bool out_level(const pins::Pin &p) { return (gpio(p.port)->ODR & bit(p)) != 0; }

static void cfg_out(const pins::Pin &p, bool level) {
  write_pin(p, level);  // level first, so the pin never glitches the other way
  GPIO_InitTypeDef g = {};
  g.Pin = bit(p);
  g.Mode = GPIO_MODE_OUTPUT_PP;
  g.Pull = GPIO_NOPULL;
  g.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(gpio(p.port), &g);
}
static void cfg_in(const pins::Pin &p) {
  GPIO_InitTypeDef g = {};
  g.Pin = bit(p);
  g.Mode = GPIO_MODE_INPUT;
  g.Pull = GPIO_NOPULL;
  HAL_GPIO_Init(gpio(p.port), &g);
}
static void cfg_analog(const pins::Pin &p) {
  GPIO_InitTypeDef g = {};
  g.Pin = bit(p);
  g.Mode = GPIO_MODE_ANALOG;
  g.Pull = GPIO_NOPULL;
  HAL_GPIO_Init(gpio(p.port), &g);
}

struct Output {
  const char *name;
  pins::Pin in;
  pins::Pin is;
  uint8_t is_channel;
};
// BTS7008-1EPP channels on the Base Unit.
static const Output kOutputs[] = {
    {"po31", pins::kInPo31, pins::kIsPo31, pins::kIsPo31AdcChannel},
    {"po32", pins::kInPo32, pins::kIsPo32, pins::kIsPo32AdcChannel},
    {"po6", pins::kInPo6Base, pins::kIsPo6Base, pins::kIsPo6BaseAdcChannel},
    {"dew1", pins::kInDew1, pins::kIsDew1, pins::kIsDew1AdcChannel},
    {"dew2", pins::kInDew2, pins::kIsDew2, pins::kIsDew2AdcChannel},
};

static void gpio_init_safe() {
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();
  __HAL_RCC_GPIOC_CLK_ENABLE();
  __HAL_RCC_GPIOD_CLK_ENABLE();
  __HAL_RCC_GPIOF_CLK_ENABLE();

  for (const auto &o : kOutputs) cfg_out(o.in, false);
  cfg_out(pins::kInDew3, false);
  cfg_out(pins::kInDew4, false);
  cfg_out(pins::kInPo6Ext, false);
  cfg_out(pins::kDenBase, false);
  cfg_out(pins::kDenExt, false);
  cfg_out(pins::kHswapUvloLatch, false);  // released: +12V_IN stays on
  cfg_out(pins::kEnnBase, true);          // TMC2209 disabled
  cfg_out(pins::kEnnExt, true);
  cfg_out(pins::kStepEfuseEnExt, false);
  for (const auto &p : {pins::kDir1, pins::kDir2, pins::kDir3, pins::kStep1, pins::kStep2, pins::kStep3})
    cfg_out(p, false);
  cfg_out(pins::kServoDe, false);
  cfg_out(pins::kFanPwm, false);

  for (const auto &p : {pins::kDiag1, pins::kDiag2, pins::kDiag3, pins::kHome1, pins::kHome2, pins::kHome3,
                        pins::kExpInt, pins::kFanTach, pins::kHswapPgd, pins::kInaAlert, pins::kVbusSense})
    cfg_in(p);
  for (const auto &o : kOutputs) cfg_analog(o.is);
  for (const auto &p : {pins::kDewProbe1, pins::kDewProbe2, pins::kLightVsense, pins::kLightSet}) cfg_analog(p);

  // UCPD dead-battery pull-downs on PA8/PB15 (UCPD1) and PD0/PD2 (UCPD2) stay on until strobed
  // (MC-16). The pins are outputs at their safe level by now.
  __HAL_RCC_SYSCFG_CLK_ENABLE();
  SYSCFG->CFGR1 |= SYSCFG_CFGR1_UCPD1_STROBE | SYSCFG_CFGR1_UCPD2_STROBE;
}

static void all_outputs_off() {
  for (const auto &o : kOutputs) write_pin(o.in, false);
  write_pin(pins::kDenBase, false);
}

// ---- ADC --------------------------------------------------------------------

static ADC_HandleTypeDef hadc;
static bool adc_ready;

static uint32_t adc_channel(uint8_t n) {
  static const uint32_t ch[] = {ADC_CHANNEL_0,  ADC_CHANNEL_1,  ADC_CHANNEL_2,  ADC_CHANNEL_3,  ADC_CHANNEL_4,
                                ADC_CHANNEL_5,  ADC_CHANNEL_6,  ADC_CHANNEL_7,  ADC_CHANNEL_8,  ADC_CHANNEL_9,
                                ADC_CHANNEL_10, ADC_CHANNEL_11, ADC_CHANNEL_12, ADC_CHANNEL_13, ADC_CHANNEL_14,
                                ADC_CHANNEL_15, ADC_CHANNEL_16, ADC_CHANNEL_17, ADC_CHANNEL_18};
  return n < sizeof(ch) / sizeof(ch[0]) ? ch[n] : ADC_CHANNEL_0;
}

static void adc_init() {
  __HAL_RCC_ADC_CLK_ENABLE();
  hadc.Instance = ADC1;
  hadc.Init.ClockPrescaler = ADC_CLOCK_ASYNC_DIV4;  // 64 MHz / 4 = 16 MHz
  hadc.Init.Resolution = ADC_RESOLUTION_12B;
  hadc.Init.DataAlign = ADC_DATAALIGN_RIGHT;
  // Fixed sequencer: CHSELR is a channel bitmask, so channels 15-18 (PC4 = 17, PC5 = 18) work. The
  // configurable sequencer (ADC_SCAN_DISABLE/ENABLE) has 4-bit ranks for channels 0-14 only.
  hadc.Init.ScanConvMode = ADC_SCAN_SEQ_FIXED;
  hadc.Init.EOCSelection = ADC_EOC_SINGLE_CONV;
  hadc.Init.LowPowerAutoWait = DISABLE;
  hadc.Init.LowPowerAutoPowerOff = DISABLE;
  hadc.Init.ContinuousConvMode = DISABLE;
  hadc.Init.NbrOfConversion = 1;
  hadc.Init.DiscontinuousConvMode = DISABLE;
  hadc.Init.ExternalTrigConv = ADC_SOFTWARE_START;
  hadc.Init.ExternalTrigConvEdge = ADC_EXTERNALTRIGCONVEDGE_NONE;
  hadc.Init.DMAContinuousRequests = DISABLE;
  hadc.Init.Overrun = ADC_OVR_DATA_OVERWRITTEN;
  hadc.Init.SamplingTimeCommon1 = ADC_SAMPLETIME_160CYCLES_5;
  hadc.Init.SamplingTimeCommon2 = ADC_SAMPLETIME_160CYCLES_5;
  hadc.Init.OversamplingMode = DISABLE;
  hadc.Init.TriggerFrequencyMode = ADC_TRIGGER_FREQ_HIGH;
  if (HAL_ADC_Init(&hadc) != HAL_OK) return;
  if (HAL_ADCEx_Calibration_Start(&hadc) != HAL_OK) return;
  adc_ready = true;
}

// One conversion, averaged over 16 samples. Returns -1 on error.
static int adc_read(uint32_t channel) {
  if (!adc_ready) return -1;
  ADC_ChannelConfTypeDef c = {};
  c.Channel = channel;
  c.Rank = ADC_REGULAR_RANK_1;
  c.SamplingTime = ADC_SAMPLINGTIME_COMMON_1;
  if (HAL_ADC_ConfigChannel(&hadc, &c) != HAL_OK) return -1;
  // ConfigChannel only adds the channel to the mask: select exactly this one, then wait for CCRDY.
  LL_ADC_ClearFlag_CCRDY(ADC1);
  LL_ADC_REG_SetSequencerChannels(ADC1, channel);
  for (uint32_t t0 = HAL_GetTick(); !LL_ADC_IsActiveFlag_CCRDY(ADC1);)
    if (HAL_GetTick() - t0 > 5) return -1;
  LL_ADC_ClearFlag_CCRDY(ADC1);
  uint32_t sum = 0;
  for (int i = 0; i < 16; i++) {
    if (HAL_ADC_Start(&hadc) != HAL_OK) return -1;
    if (HAL_ADC_PollForConversion(&hadc, 10) != HAL_OK) return -1;
    sum += HAL_ADC_GetValue(&hadc);
  }
  HAL_ADC_Stop(&hadc);
  return static_cast<int>((sum + 8) / 16);
}

static uint32_t vdda_mv() {
  int raw = adc_read(ADC_CHANNEL_VREFINT);
  if (raw <= 0) return 3300;
  return __HAL_ADC_CALC_VREFANALOG_VOLTAGE(static_cast<uint32_t>(raw), ADC_RESOLUTION_12B);
}

static uint32_t raw_to_mv(int raw, uint32_t vdda) { return raw < 0 ? 0 : (static_cast<uint32_t>(raw) * vdda + 2047) / 4095; }

// ---- I2C --------------------------------------------------------------------

static I2C_HandleTypeDef hi2c2, hi2c3;
static constexpr uint32_t kI2c100k = 0xF0420F13;  // 64 MHz: PRESC 15, SCLL 19, SCLH 15, SDADEL 2, SCLDEL 4
static constexpr uint32_t kI2c400k = 0x7032040A;  // 64 MHz: PRESC 7, SCLL 10, SCLH 4, SDADEL 2, SCLDEL 3
static uint32_t i2c_khz[2] = {100, 100};

static void i2c_pins(const pins::Pin &scl, uint8_t scl_af, const pins::Pin &sda, uint8_t sda_af) {
  GPIO_InitTypeDef g = {};
  g.Mode = GPIO_MODE_AF_OD;
  g.Pull = GPIO_NOPULL;  // R803/R804 and the ambient pull-ups are on the board
  g.Speed = GPIO_SPEED_FREQ_LOW;
  g.Pin = bit(scl);
  g.Alternate = scl_af;
  HAL_GPIO_Init(gpio(scl.port), &g);
  g.Pin = bit(sda);
  g.Alternate = sda_af;
  HAL_GPIO_Init(gpio(sda.port), &g);
}

static HAL_StatusTypeDef i2c_setup(I2C_HandleTypeDef &h, I2C_TypeDef *inst, uint32_t timing) {
  HAL_I2C_DeInit(&h);
  h.Instance = inst;
  h.Init.Timing = timing;
  h.Init.OwnAddress1 = 0;
  h.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  h.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
  h.Init.OwnAddress2 = 0;
  h.Init.OwnAddress2Masks = I2C_OA2_NOMASK;
  h.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
  h.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
  HAL_StatusTypeDef s = HAL_I2C_Init(&h);
  if (s == HAL_OK) HAL_I2CEx_ConfigAnalogFilter(&h, I2C_ANALOGFILTER_ENABLE);
  return s;
}

static void i2c_init() {
  __HAL_RCC_I2C2_CLK_ENABLE();
  __HAL_RCC_I2C3_CLK_ENABLE();
  i2c_pins(pins::kI2cIntScl, pins::kI2cIntSclAf, pins::kI2cIntSda, pins::kI2cIntSdaAf);
  i2c_pins(pins::kI2cAmbScl, pins::kI2cAmbSclAf, pins::kI2cAmbSda, pins::kI2cAmbSdaAf);
  i2c_setup(hi2c2, I2C2, kI2c100k);
  i2c_setup(hi2c3, I2C3, kI2c100k);
}

// bus 2 = I2C2 internal (expander, INA226, SHT40, EEPROM), bus 3 = I2C3 ambient.
static I2C_HandleTypeDef *i2c_bus(long bus) {
  if (bus == 2) return &hi2c2;
  if (bus == 3) return &hi2c3;
  return nullptr;
}

static bool i2c_rd(I2C_HandleTypeDef *h, uint8_t addr, uint8_t reg, uint8_t *buf, uint16_t n) {
  return HAL_I2C_Mem_Read(h, addr << 1, reg, I2C_MEMADD_SIZE_8BIT, buf, n, 50) == HAL_OK;
}
static bool i2c_wr(I2C_HandleTypeDef *h, uint8_t addr, uint8_t reg, const uint8_t *buf, uint16_t n) {
  return HAL_I2C_Mem_Write(h, addr << 1, reg, I2C_MEMADD_SIZE_8BIT, const_cast<uint8_t *>(buf), n, 50) == HAL_OK;
}

static void i2c_err(I2C_HandleTypeDef *h, uint8_t addr) {
  out("ERR i2c 0x%02X: HAL error 0x%lX%s\r\n", addr, static_cast<unsigned long>(HAL_I2C_GetError(h)),
      (HAL_I2C_GetError(h) & HAL_I2C_ERROR_AF) ? " (NACK)" : "");
}

// ---- TCA6416A ---------------------------------------------------------------

namespace exp_ns = pins::expander_base;
static constexpr uint8_t kExpAddr = exp_ns::kAddress;
// Direction (1 = input): port 0 outputs P00, P02; port 1 outputs P10..P14.
static constexpr uint8_t kExpCfg[2] = {static_cast<uint8_t>(~0x05U), static_cast<uint8_t>(~0x1FU)};
static uint8_t exp_out_shadow[2];
static bool exp_configured;

static bool exp_write_outputs() {
  if (!i2c_wr(&hi2c2, kExpAddr, 0x02, exp_out_shadow, 2)) return false;
  if (!exp_configured) {
    if (!i2c_wr(&hi2c2, kExpAddr, 0x06, kExpCfg, 2)) return false;
    exp_configured = true;
  }
  return true;
}
static bool exp_read_inputs(uint8_t in[2]) { return i2c_rd(&hi2c2, kExpAddr, 0x00, in, 2); }

// ---- INA226 -----------------------------------------------------------------

static constexpr uint8_t kInaAddr = 0x40;
static long ina_shunt_uohm = 2420;  // R201 sensed, 48.4 % share: 2.42 mOhm effective (REQ-IP open point 15)

static bool ina_reg(uint8_t reg, uint16_t &v) {
  uint8_t b[2];
  if (!i2c_rd(&hi2c2, kInaAddr, reg, b, 2)) return false;
  v = static_cast<uint16_t>((b[0] << 8) | b[1]);
  return true;
}

// ---- eFuse latch (TPS259470A auto-retries; the prototype latches in firmware) ----

struct Efuse {
  const char *name;
  uint8_t en;   // expander bit 0..15
  uint8_t flt;  // expander bit, active low
};
static const Efuse kEfuses[] = {
    {"step", exp_ns::kStepEfuseEn, exp_ns::kStepEfuseFlt},
    {"servo", exp_ns::kServoEfuseEn, exp_ns::kServoEfuseFlt},
    {"fan", exp_ns::kFanEfuseEn, exp_ns::kFanEfuseFlt},
};
static bool efuse_latch_on;
static uint32_t efuse_last_poll;

static bool exp_bit(const uint8_t v[2], uint8_t b) { return (v[b >> 3] >> (b & 7)) & 1U; }

static void efuse_poll() {
  if (!efuse_latch_on || HAL_GetTick() - efuse_last_poll < 2) return;
  efuse_last_poll = HAL_GetTick();
  uint8_t in[2];
  if (!exp_read_inputs(in)) return;
  bool changed = false;
  for (const auto &e : kEfuses) {
    if (exp_bit(exp_out_shadow, e.en) && !exp_bit(in, e.flt)) {
      // Read again at once: a FLT that is high on the second read was a one-read glitch (I2C or a short pulse),
      // reported but not latched; both reads are printed so a trip can be told from a bad read.
      uint8_t in2[2] = {0xFF, 0xFF};
      const bool ok2 = exp_read_inputs(in2);
      if (ok2 && exp_bit(in2, e.flt)) {
        out("\r\nEFUSE %s FLT low on one read only (IN %02X %02X, then %02X %02X) at %lu ms: not latched\r\n", e.name,
            in[0], in[1], in2[0], in2[1], static_cast<unsigned long>(HAL_GetTick()));
        continue;
      }
      exp_out_shadow[e.en >> 3] &= static_cast<uint8_t>(~(1U << (e.en & 7)));
      changed = true;
      out("\r\nEFUSE %s FLT low: EN latched off at %lu ms (IN %02X %02X, then %02X %02X%s)\r\n", e.name,
          static_cast<unsigned long>(HAL_GetTick()), in[0], in[1], in2[0], in2[1], ok2 ? "" : ", 2nd read failed");
    }
  }
  if (changed) exp_write_outputs();
}

// ---- command parsing ----------------------------------------------------------

static constexpr int kMaxArgs = 40;
static char *argv_[kMaxArgs];
static int argc_;

static bool num(const char *s, long &v) {
  if (s == nullptr || *s == '\0') return false;
  char *end;
  v = strtol(s, &end, 0);
  return *end == '\0';
}
static bool arg_num(int i, long &v) { return i < argc_ && num(argv_[i], v); }
static bool is(int i, const char *s) { return i < argc_ && strcmp(argv_[i], s) == 0; }

static void cmd_help() {
  // Written raw, not through out(): longer than its 256-byte buffer, and it contains a "%".
  out("UpBox bring-up console %s (INA226 shunt %ld uOhm)\r\n", kFwVersion, ina_shunt_uohm);
  static const char kHelp[] =
      "  ver | clk | mco <1|2|4..1024|off>     clock state, HSE/div on PA8 (only while U1201 is not fitted)\r\n"
      "  i2c scan [2|3] | i2c speed <2|3> <100|400>\r\n"
      "  i2c rd <bus> <addr> <reg> <n> | i2c wr <bus> <addr> <reg> <b0> [b1..]\r\n"
      "  exp | exp in | exp out <0|1> <hex>     TCA6416A 0x20\r\n"
      "  ina | ina r <uohm> | ina cal <val>      INA226 0x40\r\n"
      "  latch <0|1> | pins                     PD0 HSWAP_UVLO_LATCH | input pin levels\r\n"
      "  po <po31|po32|po6|dew1|dew2|all> <on|off> | den <0|1> | is\r\n"
      "  adc                                    all ADC channels, VDDA\r\n"
      "  sht [2|3] [3x] | eeprom test | eeprom rd <addr> <n>   (eeprom test overwrites all 32 kB)\r\n"
      "  efuse latch <on|off> | efuse\r\n"
      "  tmc <1|2> status|rd <reg>|wr <reg> <val>|init <irun> <ihold> | tmc en <0|1>\r\n"
      "  step <1|2> <+-steps> <rate Hz> | step stop\r\n"
      "  fan <0-100 %> | tach                  TIM15 25 kHz on PA3, tach PC11\r\n"
      "  servo ping <id> | servo pos <id> <0-4095> | servo read <id> | servo de <0|1>\r\n"
      "  light <0-150 mA> | light off | light cal <permille> | vsense\r\n"
      "  echo <nbytes>                          echo the next n raw bytes (USB test 3.10)\r\n"
      "  dfu                                    reset into the ROM USB DFU bootloader\r\n";
  cdc_write(reinterpret_cast<const uint8_t *>(kHelp), sizeof(kHelp) - 1);
}

static void cmd_clk() {
  const ClockState *c = sys_clock_state();
  out("SYSCLK %lu Hz from %s; USB from %s; HSE %s (%lu us incl. PLL lock)\r\n",
      static_cast<unsigned long>(c->sysclk_hz), c->hse_ok ? "HSE 8 MHz -> PLL" : "HSI16 -> PLL (HSE FAILED)",
      c->hse_ok ? "PLLQ 48 MHz" : "HSI48 + CRS", c->hse_ok ? "ready" : "did not start",
      static_cast<unsigned long>(c->hse_start_us));
}

static void cmd_mco() {
  if (is(1, "off")) {
    HAL_RCC_MCOConfig(RCC_MCO1, RCC_MCO1SOURCE_NOCLOCK, RCC_MCODIV_1);
    cfg_out(pins::kInPo31, false);
    out("MCO off, PA8 back to IN_PO3_1 output low\r\n");
    return;
  }
  long d;
  static const struct {
    long d;
    uint32_t v;
  } divs[] = {{1, RCC_MCODIV_1},     {2, RCC_MCODIV_2},     {4, RCC_MCODIV_4},     {8, RCC_MCODIV_8},
              {16, RCC_MCODIV_16},   {32, RCC_MCODIV_32},   {64, RCC_MCODIV_64},   {128, RCC_MCODIV_128},
              {256, RCC_MCODIV_256}, {512, RCC_MCODIV_512}, {1024, RCC_MCODIV_1024}};
  if (!arg_num(1, d)) {
    out("usage: mco <1|2|4..1024|off>\r\n");
    return;
  }
  for (const auto &e : divs) {
    if (e.d == d) {
      if (!sys_clock_state()->hse_ok) out("WARN HSE is not running\r\n");
      HAL_RCC_MCOConfig(RCC_MCO1, RCC_MCO1SOURCE_HSE, e.v);
      out("MCO on PA8 = HSE / %ld (expect %ld Hz). PA8 drives the IN_PO3_1 net.\r\n", d, 8000000L / d);
      return;
    }
  }
  out("ERR divider must be a power of two 1..1024\r\n");
}

static void cmd_i2c() {
  if (is(1, "scan")) {
    long only = 0;
    arg_num(2, only);
    for (long b : {2L, 3L}) {
      if (only && only != b) continue;
      I2C_HandleTypeDef *h = i2c_bus(b);
      out("I2C%ld (%lu kHz):", b, static_cast<unsigned long>(i2c_khz[b - 2]));
      int found = 0;
      for (uint8_t a = 0x08; a < 0x78; a++) {
        if (HAL_I2C_IsDeviceReady(h, a << 1, 1, 5) == HAL_OK) {
          out(" 0x%02X", a);
          found++;
        }
      }
      out(found ? "\r\n" : " none\r\n");
    }
    return;
  }
  long bus, a, reg, n;
  if (is(1, "speed") && arg_num(2, bus) && arg_num(3, n) && i2c_bus(bus) && (n == 100 || n == 400)) {
    i2c_setup(*i2c_bus(bus), bus == 2 ? I2C2 : I2C3, n == 400 ? kI2c400k : kI2c100k);
    i2c_khz[bus - 2] = n;
    out("I2C%ld at %ld kHz\r\n", bus, n);
    return;
  }
  if (is(1, "rd") && arg_num(2, bus) && arg_num(3, a) && arg_num(4, reg) && arg_num(5, n) && i2c_bus(bus) &&
      n >= 1 && n <= 64) {
    uint8_t b[64];
    if (!i2c_rd(i2c_bus(bus), a, reg, b, n)) return i2c_err(i2c_bus(bus), a);
    out("0x%02lX[0x%02lX]:", a, reg);
    for (long i = 0; i < n; i++) out(" %02X", b[i]);
    out("\r\n");
    return;
  }
  if (is(1, "wr") && arg_num(2, bus) && arg_num(3, a) && arg_num(4, reg) && argc_ > 5 && i2c_bus(bus)) {
    uint8_t b[32];
    int cnt = 0;
    for (int i = 5; i < argc_ && cnt < 32; i++) {
      long v;
      if (!arg_num(i, v) || v < 0 || v > 255) {
        out("ERR byte %s\r\n", argv_[i]);
        return;
      }
      b[cnt++] = static_cast<uint8_t>(v);
    }
    if (!i2c_wr(i2c_bus(bus), a, reg, b, cnt)) return i2c_err(i2c_bus(bus), a);
    out("OK %d byte(s)\r\n", cnt);
    return;
  }
  out("usage: i2c scan [2|3] | i2c speed <2|3> <100|400> | i2c rd <bus> <addr> <reg> <n> | i2c wr <bus> <addr> <reg> <b..>\r\n");
}

static void print_exp_inputs(const uint8_t in[2]) {
  out("IN  P0=0x%02X P1=0x%02X  STEP_FLT=%d SERVO_FLT=%d FAN_FLT=%d (0 = fault)  INT(PC2)=%d\r\n", in[0], in[1],
      exp_bit(in, exp_ns::kStepEfuseFlt), exp_bit(in, exp_ns::kServoEfuseFlt), exp_bit(in, exp_ns::kFanEfuseFlt),
      read_pin(pins::kExpInt));
}

static void cmd_exp() {
  long port, v;
  if (is(1, "out") && arg_num(2, port) && arg_num(3, v) && (port == 0 || port == 1) && v >= 0 && v <= 255) {
    exp_out_shadow[port] = static_cast<uint8_t>(v);
    if (!exp_write_outputs()) return i2c_err(&hi2c2, kExpAddr);
    out("OUT P0=0x%02X P1=0x%02X  STEP_EN=%d SERVO_EN=%d LIGHT_EN=%d AMB_PWR_EN_N=%d GRN=%d RED=%d FAN_EN=%d\r\n",
        exp_out_shadow[0], exp_out_shadow[1], exp_bit(exp_out_shadow, exp_ns::kStepEfuseEn),
        exp_bit(exp_out_shadow, exp_ns::kServoEfuseEn), exp_bit(exp_out_shadow, exp_ns::kLightEn),
        exp_bit(exp_out_shadow, exp_ns::kAmbPwrEnN), exp_bit(exp_out_shadow, exp_ns::kLedStatusGrn),
        exp_bit(exp_out_shadow, exp_ns::kLedStatusRed), exp_bit(exp_out_shadow, exp_ns::kFanEfuseEn));
    return;
  }
  if (argc_ == 1 || is(1, "in")) {
    // The TCA6416A auto-increments only within a register pair: read the four pairs one by one.
    uint8_t r[8];
    for (uint8_t p = 0; p < 8; p += 2)
      if (!i2c_rd(&hi2c2, kExpAddr, p, r + p, 2)) return i2c_err(&hi2c2, kExpAddr);
    print_exp_inputs(r);
    if (argc_ == 1)
      out("OUT P0=0x%02X P1=0x%02X  POL 0x%02X 0x%02X  CFG 0x%02X 0x%02X (1 = input)\r\n", r[2], r[3], r[4], r[5],
          r[6], r[7]);
    return;
  }
  out("usage: exp | exp in | exp out <0|1> <hex>\r\n");
}

static void cmd_ina() {
  long v;
  if (is(1, "r") && arg_num(2, v) && v > 0) {
    ina_shunt_uohm = v;
    out("shunt = %ld uOhm\r\n", v);
    return;
  }
  if (is(1, "cal") && arg_num(2, v) && v >= 0 && v <= 0xFFFF) {
    uint8_t b[2] = {static_cast<uint8_t>(v >> 8), static_cast<uint8_t>(v)};
    if (!i2c_wr(&hi2c2, kInaAddr, 0x05, b, 2)) return i2c_err(&hi2c2, kInaAddr);
    out("CAL = 0x%04lX\r\n", v);
    return;
  }
  uint16_t cfg, sh, bus, pw, cur, cal, mid, die;
  if (!ina_reg(0x00, cfg) || !ina_reg(0x01, sh) || !ina_reg(0x02, bus) || !ina_reg(0x03, pw) ||
      !ina_reg(0x04, cur) || !ina_reg(0x05, cal) || !ina_reg(0xFE, mid) || !ina_reg(0xFF, die))
    return i2c_err(&hi2c2, kInaAddr);
  long sh_nv = static_cast<int16_t>(sh) * 2500L;  // 2.5 uV/LSB
  long bus_uv = bus * 1250L;                      // 1.25 mV/LSB
  long ma = (sh_nv / 10) * 10 / ina_shunt_uohm;   // nV / uOhm = mA
  char a[16], b[16], c[16];
  out("INA226 MFG 0x%04X DIE 0x%04X CFG 0x%04X CAL 0x%04X\r\n", mid, die, cfg, cal);
  out("  shunt 0x%04X = %s mV   bus 0x%04X = %s V   current %s A (shunt %ld uOhm)\r\n", sh, fx(sh_nv / 1000, 3, a, 16),
      bus, fx(bus_uv / 1000, 3, b, 16), fx(ma, 3, c, 16), ina_shunt_uohm);
  out("  CURRENT reg 0x%04X (%d)  POWER reg 0x%04X  ALERT(PD3)=%d\r\n", cur, static_cast<int16_t>(cur), pw,
      read_pin(pins::kInaAlert));
}

static void cmd_latch() {
  long v;
  if (!arg_num(1, v) || (v != 0 && v != 1)) {
    out("usage: latch <0|1>   (now %d)\r\n", out_level(pins::kHswapUvloLatch));
    return;
  }
  write_pin(pins::kHswapUvloLatch, v);
  HAL_Delay(5);
  out("HSWAP_UVLO_LATCH = %ld, HSWAP_PGD = %d\r\n", v, read_pin(pins::kHswapPgd));
}

static void cmd_pins() {
  out("HSWAP_PGD(PD4)=%d VBUS_SENSE(PC15)=%d EXP_INT(PC2)=%d INA_ALERT(PD3)=%d FAN_TACH(PC11)=%d\r\n",
      read_pin(pins::kHswapPgd), read_pin(pins::kVbusSense), read_pin(pins::kExpInt), read_pin(pins::kInaAlert),
      read_pin(pins::kFanTach));
  out("DIAG1..3=%d%d%d HOME1..3=%d%d%d  LATCH(PD0)=%d DEN_BASE(PC6)=%d ENN_BASE(PC12)=%d\r\n",
      read_pin(pins::kDiag1), read_pin(pins::kDiag2), read_pin(pins::kDiag3), read_pin(pins::kHome1),
      read_pin(pins::kHome2), read_pin(pins::kHome3), out_level(pins::kHswapUvloLatch), out_level(pins::kDenBase),
      out_level(pins::kEnnBase));
  out("IN: ");
  for (const auto &o : kOutputs) out("%s=%d ", o.name, out_level(o.in));
  out("\r\n");
}

static void cmd_po() {
  bool on = is(2, "on");
  if (argc_ < 3 || (!on && !is(2, "off"))) {
    out("usage: po <po31|po32|po6|dew1|dew2|all> <on|off>\r\n");
    return;
  }
  bool any = false;
  for (const auto &o : kOutputs) {
    if (is(1, "all") || is(1, o.name)) {
      write_pin(o.in, on);
      out("%s %s\r\n", o.name, on ? "ON" : "off");
      any = true;
    }
  }
  if (!any) out("ERR unknown channel %s\r\n", argv_[1]);
}

static void cmd_den() {
  long v;
  if (!arg_num(1, v) || (v != 0 && v != 1)) {
    out("usage: den <0|1>   (now %d)\r\n", out_level(pins::kDenBase));
    return;
  }
  write_pin(pins::kDenBase, v);
  out("DEN_BASE = %ld\r\n", v);
}

static void cmd_is() {
  uint32_t vdda = vdda_mv();
  if (!out_level(pins::kDenBase)) out("note: DEN_BASE = 0, IS is disabled (den 1)\r\n");
  for (const auto &o : kOutputs) {
    int raw = adc_read(adc_channel(o.is_channel));
    uint32_t mv = raw_to_mv(raw, vdda);
    long ma = static_cast<long>(mv) * 1000L / 101L;  // 0.101 V/A (1.5 kOhm / kILIS 14800)
    char a[16];
    out("%-5s IN=%d IS raw %4d  %4lu mV  %s A\r\n", o.name, out_level(o.in), raw, static_cast<unsigned long>(mv),
        fx(ma, 3, a, 16));
  }
}

static void cmd_adc() {
  uint32_t vdda = vdda_mv();
  out("VDDA %lu mV (VREFINT)\r\n", static_cast<unsigned long>(vdda));
  static const struct {
    const char *name;
    uint8_t ch;
  } chans[] = {
      {"DEW_PROBE1 PA1", pins::kDewProbe1AdcChannel}, {"DEW_PROBE2 PA0", pins::kDewProbe2AdcChannel},
      {"LIGHT_VSENSE PA2", pins::kLightVsenseAdcChannel}, {"IS_PO3_1 PB1", pins::kIsPo31AdcChannel},
      {"IS_PO3_2 PC5", pins::kIsPo32AdcChannel},      {"IS_PO6_BASE PB2", pins::kIsPo6BaseAdcChannel},
      {"IS_DEW1 PB0", pins::kIsDew1AdcChannel},        {"IS_DEW2 PC4", pins::kIsDew2AdcChannel},
  };
  for (const auto &c : chans) {
    int raw = adc_read(adc_channel(c.ch));
    out("  %-17s ch%-2u raw %4d  %4lu mV\r\n", c.name, c.ch, raw, static_cast<unsigned long>(raw_to_mv(raw, vdda)));
  }
  int t = adc_read(ADC_CHANNEL_TEMPSENSOR);
  if (t > 0)
    out("  MCU temp %ld C\r\n", static_cast<long>(__HAL_ADC_CALC_TEMPERATURE(vdda, static_cast<uint32_t>(t),
                                                                              ADC_RESOLUTION_12B)));
}

static uint8_t crc8(const uint8_t *d, int n) {
  uint8_t c = 0xFF;
  for (int i = 0; i < n; i++) {
    c ^= d[i];
    for (int b = 0; b < 8; b++) c = (c & 0x80) ? static_cast<uint8_t>((c << 1) ^ 0x31) : static_cast<uint8_t>(c << 1);
  }
  return c;
}

static void cmd_sht() {
  long bus = 2;
  arg_num(1, bus);
  I2C_HandleTypeDef *h = i2c_bus(bus);
  if (!h) {
    out("usage: sht [2|3] [3x]\r\n");
    return;
  }
  // `sht <bus> 3x`: an SHT3x (SHT30/31/35) at the same address, two-byte single-shot command, high repeatability,
  // no clock stretching (SHT3x datasheet Table 9), up to 15.5 ms conversion. Same CRC; RH = 100 x raw / 65535.
  const bool sht3x = is(2, "3x");
  uint8_t cmd[2] = {static_cast<uint8_t>(sht3x ? 0x24 : 0xFD), 0x00}, r[6];
  if (HAL_I2C_Master_Transmit(h, 0x44 << 1, cmd, sht3x ? 2 : 1, 20) != HAL_OK) return i2c_err(h, 0x44);
  HAL_Delay(sht3x ? 16 : 10);
  if (HAL_I2C_Master_Receive(h, 0x44 << 1, r, 6, 20) != HAL_OK) return i2c_err(h, 0x44);
  if (crc8(r, 2) != r[2] || crc8(r + 3, 2) != r[5]) {
    out("ERR SHT40 CRC: %02X %02X [%02X] %02X %02X [%02X]\r\n", r[0], r[1], r[2], r[3], r[4], r[5]);
    return;
  }
  long t = -4500L + 17500L * ((r[0] << 8) | r[1]) / 65535L;
  long rh = sht3x ? 10000L * ((r[3] << 8) | r[4]) / 65535L : -600L + 12500L * ((r[3] << 8) | r[4]) / 65535L;
  char a[16], b[16];
  out("%s on I2C%ld: %s C  %s %%RH\r\n", sht3x ? "SHT3x" : "SHT40", bus, fx(t, 2, a, 16), fx(rh, 2, b, 16));
}

static constexpr uint8_t kEepromAddr = 0x50;
static constexpr uint32_t kEepromSize = 32768, kEepromPage = 64;

static bool eeprom_wait() {
  uint32_t t0 = HAL_GetTick();
  while (HAL_I2C_IsDeviceReady(&hi2c2, kEepromAddr << 1, 1, 2) != HAL_OK)
    if (HAL_GetTick() - t0 > 20) return false;
  return true;
}
static uint8_t pattern(uint32_t a, uint8_t seed) { return static_cast<uint8_t>((a * 7U + seed) ^ (a >> 8)); }

static void cmd_eeprom() {
  long a, n;
  if (is(1, "rd") && arg_num(2, a) && arg_num(3, n) && a >= 0 && n >= 1 && n <= 64 && a + n <= (long)kEepromSize) {
    uint8_t b[64];
    if (HAL_I2C_Mem_Read(&hi2c2, kEepromAddr << 1, a, I2C_MEMADD_SIZE_16BIT, b, n, 100) != HAL_OK)
      return i2c_err(&hi2c2, kEepromAddr);
    out("0x%04lX:", a);
    for (long i = 0; i < n; i++) out(" %02X", b[i]);
    out("\r\n");
    return;
  }
  if (is(1, "test")) {
    uint8_t seed = static_cast<uint8_t>(HAL_GetTick());
    uint8_t b[kEepromPage];
    uint32_t t0 = HAL_GetTick();
    for (uint32_t p = 0; p < kEepromSize; p += kEepromPage) {
      for (uint32_t i = 0; i < kEepromPage; i++) b[i] = pattern(p + i, seed);
      if (HAL_I2C_Mem_Write(&hi2c2, kEepromAddr << 1, p, I2C_MEMADD_SIZE_16BIT, b, kEepromPage, 100) != HAL_OK ||
          !eeprom_wait()) {
        out("ERR write at 0x%04lX\r\n", static_cast<unsigned long>(p));
        return i2c_err(&hi2c2, kEepromAddr);
      }
      cdc_poll();
    }
    uint32_t t1 = HAL_GetTick();
    uint32_t errors = 0, first = 0xFFFFFFFF;
    for (uint32_t p = 0; p < kEepromSize; p += kEepromPage) {
      if (HAL_I2C_Mem_Read(&hi2c2, kEepromAddr << 1, p, I2C_MEMADD_SIZE_16BIT, b, kEepromPage, 100) != HAL_OK) {
        out("ERR read at 0x%04lX\r\n", static_cast<unsigned long>(p));
        return i2c_err(&hi2c2, kEepromAddr);
      }
      for (uint32_t i = 0; i < kEepromPage; i++)
        if (b[i] != pattern(p + i, seed)) {
          if (first == 0xFFFFFFFF) first = p + i;
          errors++;
        }
      cdc_poll();
    }
    if (errors)
      out("EEPROM FAIL: %lu byte errors, first at 0x%04lX\r\n", static_cast<unsigned long>(errors),
          static_cast<unsigned long>(first));
    else
      out("EEPROM PASS: 32768 bytes written (%lu ms) and read back (%lu ms), 0 errors\r\n",
          static_cast<unsigned long>(t1 - t0), static_cast<unsigned long>(HAL_GetTick() - t1));
    return;
  }
  out("usage: eeprom test | eeprom rd <addr> <n<=64>\r\n");
}

static void cmd_efuse() {
  if (is(1, "latch") && (is(2, "on") || is(2, "off"))) {
    efuse_latch_on = is(2, "on");
    out("eFuse latch %s\r\n", efuse_latch_on ? "ON: a FLT low turns its EN off and holds it" : "off (auto-retry)");
    return;
  }
  uint8_t in[2];
  if (!exp_read_inputs(in)) return i2c_err(&hi2c2, kExpAddr);
  out("latch %s\r\n", efuse_latch_on ? "on" : "off");
  for (const auto &e : kEfuses)
    out("  %-5s EN=%d FLT=%d\r\n", e.name, exp_bit(exp_out_shadow, e.en), exp_bit(in, e.flt));
}

// ---- TMC2209 single-wire UART (USART2 TX on PD5, HDSEL) ------------------------

static UART_HandleTypeDef huart2;
static bool tmc_ready;

static void tmc_uart_init() {
  __HAL_RCC_USART2_CLK_ENABLE();
  GPIO_InitTypeDef g = {};
  g.Pin = bit(pins::kTmcUart);
  g.Mode = GPIO_MODE_AF_PP;
  g.Pull = GPIO_PULLUP;
  g.Speed = GPIO_SPEED_FREQ_LOW;
  g.Alternate = pins::kTmcUartAf;
  HAL_GPIO_Init(gpio(pins::kTmcUart.port), &g);
  huart2.Instance = USART2;
  huart2.Init.BaudRate = 115200;
  huart2.Init.WordLength = UART_WORDLENGTH_8B;
  huart2.Init.StopBits = UART_STOPBITS_1;
  huart2.Init.Parity = UART_PARITY_NONE;
  huart2.Init.Mode = UART_MODE_TX_RX;
  huart2.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  huart2.Init.OverSampling = UART_OVERSAMPLING_16;
  tmc_ready = HAL_HalfDuplex_Init(&huart2) == HAL_OK;
}

static uint8_t tmc_crc(const uint8_t *d, int n) {
  uint8_t crc = 0;
  for (int i = 0; i < n; i++) {
    uint8_t b = d[i];
    for (int j = 0; j < 8; j++) {
      crc = ((crc >> 7) ^ (b & 1U)) ? static_cast<uint8_t>((crc << 1) ^ 0x07) : static_cast<uint8_t>(crc << 1);
      b >>= 1;
    }
  }
  return crc;
}

static void tmc_rx_clear() {
  __HAL_UART_CLEAR_FLAG(&huart2, UART_CLEAR_OREF | UART_CLEAR_NEF | UART_CLEAR_FEF | UART_CLEAR_PEF);
  while (__HAL_UART_GET_FLAG(&huart2, UART_FLAG_RXNE)) (void)huart2.Instance->RDR;
}

// 0 ok, 1 no reply, 2 bad reply
static int tmc_read(uint8_t addr, uint8_t reg, uint32_t &val) {
  uint8_t req[4] = {0x05, addr, reg, 0};
  req[3] = tmc_crc(req, 3);
  HAL_HalfDuplex_EnableTransmitter(&huart2);
  if (HAL_UART_Transmit(&huart2, req, 4, 10) != HAL_OK) return 1;
  tmc_rx_clear();
  HAL_HalfDuplex_EnableReceiver(&huart2);
  uint8_t r[8];
  if (HAL_UART_Receive(&huart2, r, 8, 20) != HAL_OK) return 1;
  if (r[0] != 0x05 || r[1] != 0xFF || r[2] != reg || tmc_crc(r, 7) != r[7]) return 2;
  val = (static_cast<uint32_t>(r[3]) << 24) | (r[4] << 16) | (r[5] << 8) | r[6];
  return 0;
}

static bool tmc_write(uint8_t addr, uint8_t reg, uint32_t val) {
  uint8_t w[8] = {0x05, addr, static_cast<uint8_t>(reg | 0x80), static_cast<uint8_t>(val >> 24),
                  static_cast<uint8_t>(val >> 16), static_cast<uint8_t>(val >> 8), static_cast<uint8_t>(val), 0};
  w[7] = tmc_crc(w, 7);
  HAL_HalfDuplex_EnableTransmitter(&huart2);
  bool ok = HAL_UART_Transmit(&huart2, w, 8, 10) == HAL_OK;
  HAL_Delay(1);
  return ok;
}

static void tmc_report_read(uint8_t addr, uint8_t reg, const char *name) {
  uint32_t v = 0;
  int r = tmc_read(addr, reg, v);
  if (r == 0)
    out("  %-10s 0x%02X = 0x%08lX\r\n", name, reg, static_cast<unsigned long>(v));
  else
    out("  %-10s 0x%02X : %s\r\n", name, reg, r == 1 ? "no reply" : "bad reply (CRC/framing)");
}

static void cmd_tmc() {
  long n, reg, v;
  if (is(1, "en") && arg_num(2, v) && (v == 0 || v == 1)) {
    write_pin(pins::kEnnBase, v == 0);  // ENN is active low
    out("ENN_BASE = %d (drivers %s)\r\n", out_level(pins::kEnnBase), v ? "ENABLED" : "disabled");
    return;
  }
  // Channel 1 -> UART address 0, channel 2 -> address 1 (MS1 straps, hw/base_unit/build.py).
  if (!arg_num(1, n) || (n != 1 && n != 2) || argc_ < 3) {
    out("usage: tmc <1|2> status | rd <reg> | wr <reg> <val> | init <irun 0-31> <ihold 0-31>; tmc en <0|1>\r\n");
    return;
  }
  if (!tmc_ready) {
    out("ERR USART2 init failed\r\n");
    return;
  }
  uint8_t addr = static_cast<uint8_t>(n - 1);
  if (is(2, "rd") && arg_num(3, reg) && reg >= 0 && reg < 0x80) {
    tmc_report_read(addr, static_cast<uint8_t>(reg), "reg");
  } else if (is(2, "wr") && arg_num(3, reg) && arg_num(4, v) && reg >= 0 && reg < 0x80) {
    uint32_t c0 = 0, c1 = 0;
    int r0 = tmc_read(addr, 0x02, c0);
    tmc_write(addr, static_cast<uint8_t>(reg), static_cast<uint32_t>(v));
    int r1 = tmc_read(addr, 0x02, c1);
    out("wrote 0x%08lX to 0x%02lX; IFCNT %s\r\n", static_cast<unsigned long>(v), reg,
        (r0 == 0 && r1 == 0 && ((c1 - c0) & 0xFF) == 1) ? "+1 (accepted)" : "did not count (write lost?)");
  } else if (is(2, "init") && arg_num(3, v) && arg_num(4, reg) && v >= 0 && v <= 31 && reg >= 0 && reg <= 31) {
    // GCONF: i_scale_analog = 0 (VREF is grounded), pdn_disable = 1 (UART), mstep_reg_select = 1, multistep_filt = 1.
    uint32_t c0 = 0, c1 = 0;
    tmc_read(addr, 0x02, c0);
    tmc_write(addr, 0x00, 0x000001C0);
    tmc_write(addr, 0x10, (8UL << 16) | (static_cast<uint32_t>(v) << 8) | static_cast<uint32_t>(reg));
    int r1 = tmc_read(addr, 0x02, c1);
    out("GCONF 0x1C0, IHOLD_IRUN IRUN=%ld IHOLD=%ld IHOLDDELAY=8; IFCNT +%lu (expect 2)%s\r\n", v, reg,
        static_cast<unsigned long>((c1 - c0) & 0xFF), r1 ? " (IFCNT read failed)" : "");
  } else if (is(2, "status")) {
    out("TMC2209 channel %ld (UART address %u)\r\n", n, addr);
    tmc_report_read(addr, 0x00, "GCONF");
    tmc_report_read(addr, 0x01, "GSTAT");
    tmc_report_read(addr, 0x02, "IFCNT");
    tmc_report_read(addr, 0x06, "IOIN");  // bits 31..24 = VERSION 0x21
    tmc_report_read(addr, 0x6C, "CHOPCONF");
    tmc_report_read(addr, 0x6F, "DRV_STATUS");
    tmc_report_read(addr, 0x41, "SG_RESULT");
    out("  DIAG%ld = %d, ENN_BASE = %d\r\n", n, read_pin(n == 1 ? pins::kDiag1 : pins::kDiag2),
        out_level(pins::kEnnBase));
  } else {
    out("usage: tmc <1|2> status | rd <reg> | wr <reg> <val> | init <irun> <ihold>\r\n");
  }
}

// ---- step pulses (TIM7 interrupt toggles the STEP pin as GPIO) --------------------

static volatile uint32_t step_toggles_left;
static GPIO_TypeDef *step_port;
static uint16_t step_bit;

extern "C" void TIM7_LPTIM2_IRQHandler(void) {
  if (TIM7->SR & TIM_SR_UIF) {
    TIM7->SR = ~TIM_SR_UIF;
    if (step_toggles_left > 0) {
      step_port->ODR ^= step_bit;
      if (--step_toggles_left == 0) TIM7->CR1 &= ~TIM_CR1_CEN;
    }
  }
}

static void cmd_step() {
  if (is(1, "stop")) {
    TIM7->CR1 &= ~TIM_CR1_CEN;
    step_toggles_left = 0;
    out("stopped\r\n");
    return;
  }
  long n, steps, rate;
  if (!arg_num(1, n) || (n != 1 && n != 2) || !arg_num(2, steps) || !arg_num(3, rate) || rate < 1 || rate > 20000 ||
      steps == 0) {
    out("usage: step <1|2> <+-steps> <rate 1-20000 Hz> | step stop   (left %lu)\r\n",
        static_cast<unsigned long>(step_toggles_left / 2));
    return;
  }
  const pins::Pin &sp = n == 1 ? pins::kStep1 : pins::kStep2;
  write_pin(n == 1 ? pins::kDir1 : pins::kDir2, steps < 0);
  __HAL_RCC_TIM7_CLK_ENABLE();
  TIM7->CR1 = 0;
  step_port = gpio(sp.port);
  step_bit = bit(sp);
  write_pin(sp, false);
  TIM7->PSC = 63;  // 1 MHz
  TIM7->ARR = static_cast<uint32_t>(1000000L / (2 * rate) - 1);
  TIM7->EGR = TIM_EGR_UG;
  TIM7->SR = 0;
  TIM7->DIER = TIM_DIER_UIE;
  step_toggles_left = static_cast<uint32_t>((steps < 0 ? -steps : steps) * 2);
  HAL_NVIC_SetPriority(TIM7_LPTIM2_IRQn, 2, 0);
  HAL_NVIC_EnableIRQ(TIM7_LPTIM2_IRQn);
  TIM7->CR1 = TIM_CR1_CEN;
  out("channel %ld: %ld steps at %ld Hz, DIR=%d%s\r\n", n, steps, rate, steps < 0,
      out_level(pins::kEnnBase) ? "  (ENN_BASE high: drivers disabled, tmc en 1)" : "");
}

// ---- fan: TIM15_CH2 25 kHz on PA3, tach on PC11 (EXTI11) ------------------------

static volatile uint32_t tach_count;
static bool fan_ready;

extern "C" void EXTI4_15_IRQHandler(void) {
  const uint32_t m = 1UL << pins::kFanTach.number;
  if (EXTI->FPR1 & m) {
    EXTI->FPR1 = m;
    tach_count++;
  }
}

static void fan_init() {
  __HAL_RCC_TIM15_CLK_ENABLE();
  TIM15->CR1 = 0;
  TIM15->PSC = 0;
  TIM15->ARR = 2559;  // 64 MHz / 2560 = 25 kHz
  TIM15->CCR2 = 0;    // MCU low = sink off = fan PWM pin high (pulled up by the fan) = full speed
  TIM15->CCMR1 = (6U << TIM_CCMR1_OC2M_Pos) | TIM_CCMR1_OC2PE;
  TIM15->CCER = TIM_CCER_CC2E;
  TIM15->BDTR = TIM_BDTR_MOE;
  TIM15->EGR = TIM_EGR_UG;
  TIM15->CR1 = TIM_CR1_ARPE | TIM_CR1_CEN;
  fan_ready = true;
}

static void cmd_fan() {
  long pct;
  if (!arg_num(1, pct) || pct < 0 || pct > 100) {
    out("usage: fan <0-100>   fan duty in %% at the fan's PWM pin (the sink inverts)\r\n");
    return;
  }
  if (!fan_ready) fan_init();
  GPIO_InitTypeDef g = {};
  g.Pin = bit(pins::kFanPwm);
  g.Mode = GPIO_MODE_AF_PP;
  g.Pull = GPIO_NOPULL;
  g.Speed = GPIO_SPEED_FREQ_LOW;
  g.Alternate = pins::kFanPwmAf;
  HAL_GPIO_Init(gpio(pins::kFanPwm.port), &g);
  // FAN_PWM high = 2N7002 on = fan PWM pin low, so the MCU duty is 100 % - fan duty.
  TIM15->CCR2 = static_cast<uint32_t>((100 - pct) * 2560 / 100);
  out("fan %ld %% (PA3 high %ld %% of 40 us)%s\r\n", pct, 100 - pct,
      exp_bit(exp_out_shadow, exp_ns::kFanEfuseEn) ? "" : "  (FAN_EFUSE_EN off: exp out 1 ...)");
}

static void cmd_tach() {
  GPIO_InitTypeDef g = {};
  g.Pin = bit(pins::kFanTach);
  g.Mode = GPIO_MODE_IT_FALLING;
  g.Pull = GPIO_NOPULL;
  HAL_GPIO_Init(gpio(pins::kFanTach.port), &g);
  HAL_NVIC_SetPriority(EXTI4_15_IRQn, 2, 0);
  HAL_NVIC_EnableIRQ(EXTI4_15_IRQn);
  tach_count = 0;
  uint32_t t0 = HAL_GetTick();
  while (HAL_GetTick() - t0 < 1000) cdc_poll();
  uint32_t c = tach_count;
  out("tach %lu falling edges in 1 s = %lu rpm (2 pulses/rev)\r\n", static_cast<unsigned long>(c),
      static_cast<unsigned long>(c * 30));
}

// ---- servo: USART3 TX on PB8, HDSEL, SERVO_DE on PC1, 1 Mbit/s (FP-14) ------------

static UART_HandleTypeDef huart3;
static bool servo_ready;

static void servo_init() {
  __HAL_RCC_USART3_CLK_ENABLE();
  GPIO_InitTypeDef g = {};
  g.Pin = bit(pins::kServoOut);
  g.Mode = GPIO_MODE_AF_OD;  // open-drain while idle and receiving
  g.Pull = GPIO_NOPULL;
  g.Speed = GPIO_SPEED_FREQ_HIGH;
  g.Alternate = pins::kServoOutAf;
  HAL_GPIO_Init(gpio(pins::kServoOut.port), &g);
  huart3.Instance = USART3;
  huart3.Init.BaudRate = 1000000;
  huart3.Init.WordLength = UART_WORDLENGTH_8B;
  huart3.Init.StopBits = UART_STOPBITS_1;
  huart3.Init.Parity = UART_PARITY_NONE;
  huart3.Init.Mode = UART_MODE_TX_RX;
  huart3.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  huart3.Init.OverSampling = UART_OVERSAMPLING_16;
  servo_ready = HAL_HalfDuplex_Init(&huart3) == HAL_OK;
  if (servo_ready) HAL_UARTEx_EnableFifoMode(&huart3);  // 8-byte RX FIFO rides out the USB interrupt
}

// Send a packet, then turn the bus round and collect up to max bytes. Returns the count received.
static int servo_xfer(const uint8_t *tx, int n, uint8_t *rx, int max, uint32_t timeout_us) {
  USART_TypeDef *u = USART3;
  GPIO_TypeDef *po = gpio(pins::kServoOut.port);
  GPIO_TypeDef *de = gpio(pins::kServoDe.port);
  const uint32_t ob = bit(pins::kServoOut), db = bit(pins::kServoDe);
  __disable_irq();  // the turn-round must happen within 2 us of the last stop bit
  u->CR1 = (u->CR1 & ~USART_CR1_RE) | USART_CR1_TE;
  po->OTYPER &= ~ob;  // push-pull while sending
  de->BSRR = db;
  for (int i = 0; i < n; i++) {
    while (!(u->ISR & USART_ISR_TXE_TXFNF)) {
    }
    u->TDR = tx[i];
  }
  while (!(u->ISR & USART_ISR_TC)) {
  }
  de->BRR = db;
  po->OTYPER |= ob;  // open-drain: the reply comes back through RRX
  u->ICR = USART_ICR_ORECF | USART_ICR_FECF | USART_ICR_NECF | USART_ICR_PECF;
  while (u->ISR & USART_ISR_RXNE_RXFNE) (void)u->RDR;
  u->CR1 = (u->CR1 & ~USART_CR1_TE) | USART_CR1_RE;
  __enable_irq();
  int got = 0;
  uint32_t t0 = HAL_GetTick();
  uint32_t limit_ms = timeout_us / 1000 + 2;
  while (got < max && HAL_GetTick() - t0 < limit_ms) {
    if (u->ISR & USART_ISR_RXNE_RXFNE) rx[got++] = static_cast<uint8_t>(u->RDR);
  }
  return got;
}

static uint8_t sts_chk(const uint8_t *p, int n) {  // over ID..last param
  uint32_t s = 0;
  for (int i = 0; i < n; i++) s += p[i];
  return static_cast<uint8_t>(~s);
}

static void servo_print_reply(const uint8_t *r, int got) {
  out("  reply %d byte(s):", got);
  for (int i = 0; i < got; i++) out(" %02X", r[i]);
  if (got >= 6 && r[0] == 0xFF && r[1] == 0xFF) {
    int len = r[3];
    bool ok = got >= len + 4 && sts_chk(r + 2, len + 1) == r[len + 3];
    out("  -> id %u err 0x%02X %s", r[2], r[4], ok ? "checksum ok" : "CHECKSUM BAD");
  }
  out("\r\n");
}

static void cmd_servo() {
  long id, v;
  if (!servo_ready) servo_init();
  uint8_t p[16], r[32];
  if (is(1, "ping") && arg_num(2, id) && id >= 0 && id <= 253) {
    p[0] = 0xFF, p[1] = 0xFF, p[2] = static_cast<uint8_t>(id), p[3] = 2, p[4] = 0x01;
    p[5] = sts_chk(p + 2, 3);
    int got = servo_xfer(p, 6, r, 6, 3000);
    out("ping id %ld\r\n", id);
    servo_print_reply(r, got);
  } else if (is(1, "pos") && arg_num(2, id) && arg_num(3, v) && id >= 0 && id <= 253 && v >= 0 && v <= 4095) {
    // WRITE goal position (address 0x2A, little-endian)
    p[0] = 0xFF, p[1] = 0xFF, p[2] = static_cast<uint8_t>(id), p[3] = 5, p[4] = 0x03, p[5] = 0x2A;
    p[6] = static_cast<uint8_t>(v), p[7] = static_cast<uint8_t>(v >> 8);
    p[8] = sts_chk(p + 2, 6);
    int got = servo_xfer(p, 9, r, 6, 3000);
    out("goal position %ld -> id %ld\r\n", v, id);
    servo_print_reply(r, got);
  } else if (is(1, "read") && arg_num(2, id) && id >= 0 && id <= 253) {
    // READ 8 bytes from 0x38: position, speed, load, voltage, temperature
    p[0] = 0xFF, p[1] = 0xFF, p[2] = static_cast<uint8_t>(id), p[3] = 4, p[4] = 0x02, p[5] = 0x38, p[6] = 8;
    p[7] = sts_chk(p + 2, 5);
    int got = servo_xfer(p, 8, r, 14, 3000);
    servo_print_reply(r, got);
    if (got >= 14)
      out("  position %u  speed %u  load %u  voltage %u.%u V  temp %u C\r\n", r[5] | (r[6] << 8), r[7] | (r[8] << 8),
          r[9] | (r[10] << 8), r[11] / 10, r[11] % 10, r[12]);
  } else if (is(1, "de") && arg_num(2, v) && (v == 0 || v == 1)) {
    // Hold the bus driver for a DC reading (test 8.4): DE 1 = TX idle-high push-pull, as while sending.
    USART_TypeDef *u = USART3;
    GPIO_TypeDef *po = gpio(pins::kServoOut.port);
    const uint32_t ob = bit(pins::kServoOut);
    if (v) {
      u->CR1 = (u->CR1 & ~USART_CR1_RE) | USART_CR1_TE;
      po->OTYPER &= ~ob;
      write_pin(pins::kServoDe, true);
    } else {
      write_pin(pins::kServoDe, false);
      po->OTYPER |= ob;
      u->CR1 = (u->CR1 & ~USART_CR1_TE) | USART_CR1_RE;
    }
    out("SERVO_DE = %ld (%s)\r\n", v, v ? "driver on, TX idle high, push-pull" : "driver off, open-drain receive");
  } else {
    out("usage: servo ping <id> | servo pos <id> <0-4095> | servo read <id> | servo de <0|1>   (SERVO_EFUSE_EN: exp out 0 ...)\r\n");
  }
}

// ---- light: DAC1_OUT1 on PA4, buffer off; PA2 pin-3 readback ----------------------

static DAC_HandleTypeDef hdac;
static long light_gain_permille = 1000;  // per-board calibration (FP-14)
static long light_ma_set;

// Sink current per DAC volt: RSET2 / (RO + RSET1 + RSET2) / RS = 5.6k / (11.7k + 100k + 5.6k) / 1 Ohm.
static constexpr long kLightUaPerV = 47741;  // uA per V at the DAC pin (typ RO), hw/calc/flat_panel.py i_led

static void light_off() {
  if (hdac.Instance) {
    HAL_DAC_Stop(&hdac, DAC_CHANNEL_1);
    HAL_DAC_DeInit(&hdac);
  }
  cfg_analog(pins::kLightSet);  // DAC off: PA4 high-Z, RSET2 pulls the setpoint to 0
  light_ma_set = 0;
}

static long light_pin3_mv() {
  uint32_t mv = raw_to_mv(adc_read(adc_channel(pins::kLightVsenseAdcChannel)), vdda_mv());
  return static_cast<long>(mv) * 115 / 15;  // RVS1 100k / RVS2 15k
}

static void cmd_light() {
  long v;
  if (is(1, "cal") && arg_num(2, v) && v >= 500 && v <= 1500) {
    light_gain_permille = v;
    out("light gain %ld permille\r\n", v);
    return;
  }
  if (is(1, "off") || (arg_num(1, v) && v == 0)) {
    light_off();
    out("light off (DAC disabled, PA4 high-Z)\r\n");
    return;
  }
  if (!arg_num(1, v) || v < 0) {
    out("usage: light <mA 0-150> | light off | light cal <permille>   (set %ld mA, gain %ld)\r\n", light_ma_set,
        light_gain_permille);
    return;
  }
  if (v > 150) {
    out("clamped to 150 mA (FP-14)\r\n");
    v = 150;
  }
  uint32_t vdda = vdda_mv();
  // DAC volts = mA / (uA/V) ; code = V / VDDA * 4095, with the per-board gain.
  long dac_mv = v * 1000000L / kLightUaPerV * 1000L / light_gain_permille;
  long code = dac_mv * 4095L / static_cast<long>(vdda);
  if (code > 4095) code = 4095;
  if (!hdac.Instance) {
    __HAL_RCC_DAC1_CLK_ENABLE();
    hdac.Instance = DAC1;
    if (HAL_DAC_Init(&hdac) != HAL_OK) {
      out("ERR DAC init\r\n");
      return;
    }
    DAC_ChannelConfTypeDef c = {};
    c.DAC_SampleAndHold = DAC_SAMPLEANDHOLD_DISABLE;
    c.DAC_Trigger = DAC_TRIGGER_NONE;
    c.DAC_OutputBuffer = DAC_OUTPUTBUFFER_DISABLE;  // the buffer stops 0.2 V short of each rail
    c.DAC_ConnectOnChipPeripheral = DAC_CHIPCONNECT_DISABLE;
    c.DAC_UserTrimming = DAC_TRIMMING_FACTORY;
    HAL_DAC_ConfigChannel(&hdac, &c, DAC_CHANNEL_1);
  }
  HAL_DAC_SetValue(&hdac, DAC_CHANNEL_1, DAC_ALIGN_12B_R, static_cast<uint32_t>(code));
  HAL_DAC_Start(&hdac, DAC_CHANNEL_1);
  light_ma_set = v;
  HAL_Delay(20);
  long pin3 = light_pin3_mv();
  long mw = v * pin3 / 1000;
  char a[16];
  out("light %ld mA: DAC code %ld (%ld mV)  pin 3 = %s V  sink %ld mW%s%s\r\n", v, code, dac_mv, fx(pin3, 3, a, 16), mw,
      mw > 600 ? "  ** over the 0.6 W cap (FP-14), turn it down **" : "",
      exp_bit(exp_out_shadow, exp_ns::kLightEn) ? "" : "  (LIGHT_EN off: exp out 1 ...)");
}

static void cmd_vsense() {
  long pin3 = light_pin3_mv();
  char a[16];
  out("pin 3 = %s V (PA2 x 115/15), set %ld mA, sink %ld mW\r\n", fx(pin3, 3, a, 16), light_ma_set,
      light_ma_set * pin3 / 1000);
}

static long echo_remaining;

static void cmd_echo() {
  long n;
  if (!arg_num(1, n) || n < 1) {
    out("usage: echo <nbytes>\r\n");
    return;
  }
  out("ECHO %ld\r\n", n);
  echo_remaining = n;
}

static void go_dfu() {
  all_outputs_off();
  cdc_flush(100);
  HAL_Delay(20);
  cdc_stop();
  HAL_Delay(50);
  sys_enter_dfu();
}

static void cmd_dfu() {
  out("entering ROM DFU bootloader\r\n");
  go_dfu();
}

static void run_line(char *line) {
  argc_ = 0;
  for (char *t = strtok(line, " \t"); t && argc_ < kMaxArgs; t = strtok(nullptr, " \t")) argv_[argc_++] = t;
  if (argc_ == 0) return;
  const char *c = argv_[0];
  if (!strcmp(c, "help") || !strcmp(c, "?")) cmd_help();
  else if (!strcmp(c, "ver")) {
    char s[13];
    upbox_usb_serial(s);
    out("UpBox bring-up %s, USB serial %s, built %s %s\r\n", kFwVersion, s, __DATE__, __TIME__);
  } else if (!strcmp(c, "clk")) cmd_clk();
  else if (!strcmp(c, "mco")) cmd_mco();
  else if (!strcmp(c, "i2c")) cmd_i2c();
  else if (!strcmp(c, "exp")) cmd_exp();
  else if (!strcmp(c, "ina")) cmd_ina();
  else if (!strcmp(c, "latch")) cmd_latch();
  else if (!strcmp(c, "pins")) cmd_pins();
  else if (!strcmp(c, "po")) cmd_po();
  else if (!strcmp(c, "den")) cmd_den();
  else if (!strcmp(c, "is")) cmd_is();
  else if (!strcmp(c, "adc")) cmd_adc();
  else if (!strcmp(c, "sht")) cmd_sht();
  else if (!strcmp(c, "eeprom")) cmd_eeprom();
  else if (!strcmp(c, "efuse")) cmd_efuse();
  else if (!strcmp(c, "echo")) cmd_echo();
  else if (!strcmp(c, "dfu")) cmd_dfu();
  else if (!strcmp(c, "tmc")) cmd_tmc();
  else if (!strcmp(c, "step")) cmd_step();
  else if (!strcmp(c, "fan")) cmd_fan();
  else if (!strcmp(c, "tach")) cmd_tach();
  else if (!strcmp(c, "servo")) cmd_servo();
  else if (!strcmp(c, "light")) cmd_light();
  else if (!strcmp(c, "vsense")) cmd_vsense();
  else out("ERR unknown command '%s' (help)\r\n", c);
}

// Magic packets :NN# (OpenWheel protocol subset). No echo, no prompt: dfu_flash.py reads to '#'.
static void run_frame(const char *f) {
  if (!strcmp(f, "25")) {
    out("OK#");
  } else if (!strcmp(f, "32")) {
    char s[13];
    upbox_usb_serial(s);
    out("UPBOX,BRINGUP,%s,1,%s#", kFwVersion, s);
  } else if (!strcmp(f, "31")) {
    out("OK#");
    go_dfu();
  } else {
    out("ERR,1#");
  }
}

int main() {
  sys_check_dfu_request();
  HAL_Init();
  gpio_init_safe();
  sys_clock_init();
  adc_init();
  i2c_init();
  tmc_uart_init();
  cdc_init();

  static char line[200];
  size_t len = 0;
  bool frame = false;
  while (true) {
    cdc_poll();
    efuse_poll();
    if (cdc_port_opened()) {
      len = 0;
      frame = false;
    }
    int ch = cdc_read();
    if (ch < 0) continue;
    if (echo_remaining > 0) {
      uint8_t b = static_cast<uint8_t>(ch);
      cdc_write(&b, 1);
      if (--echo_remaining == 0) out("\r\nECHO done\r\n> ");
      continue;
    }
    if (frame) {
      if (ch == '#') {
        line[len] = '\0';
        run_frame(line);
        len = 0;
        frame = false;
      } else if (len < sizeof(line) - 1) {
        line[len++] = static_cast<char>(ch);
      }
      continue;
    }
    if (ch == ':' && len == 0) {
      frame = true;
      continue;
    }
    if (ch == '\r' || ch == '\n') {
      if (len == 0 && ch == '\n') continue;  // CR LF
      out("\r\n");
      line[len] = '\0';
      run_line(line);
      len = 0;
      if (echo_remaining == 0) out("> ");  // echo mode prints its prompt when done
    } else if (ch == 0x08 || ch == 0x7F) {
      if (len > 0) {
        len--;
        out("\b \b");
      }
    } else if (ch >= 0x20 && len < sizeof(line) - 1) {
      line[len++] = static_cast<char>(ch);
      uint8_t b = static_cast<uint8_t>(ch);
      cdc_write(&b, 1);
    }
  }
}
