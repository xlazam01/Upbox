// SPDX-License-Identifier: GPL-3.0-or-later
// The ADC converts its channels in an endless scan, and DMA writes every scan into a ring. No interrupt and no work
// for the main loop: a reader takes the mean of the ring, a fast check that of the newest scans.
#pragma once

#include <cstdint>

namespace upbox::adc_scan {

// After the clock. False if the ADC or the DMA refused; read_uv() then has no value.
bool start();

constexpr std::uint8_t kMcuTemperature = 12;  // the channel of the MCU's temperature sensor

// Mean voltage on a channel over the last 44 ms, in µV, measured against the internal reference. False if the scan
// does not run or does not include the channel.
bool read_uv(std::uint8_t channel, std::int32_t& uv);

// False in the first 44 ms after start(), while part of the ring is still empty.
bool filled();

// The supply of the MCU over the same time, in mV: VREF+, which hangs on VDDA through a ferrite. False until filled().
bool read_supply_mv(std::int32_t& mv);

// As read_uv(), over the newest complete scans only, about 1 ms. For the interrupt that judges overcurrent.
bool read_now_uv(std::uint8_t channel, std::int32_t& uv);

// The highest single sample of those scans: the current pulse of a short can be shorter than one scan.
bool read_peak_uv(std::uint8_t channel, std::int32_t& uv);

// Not as a voltage but as a part of the reference VREF+: the mean, lowest and highest sample of the last 44 ms.
constexpr std::int32_t kFullScale = 16384;
bool read_raw(std::uint8_t channel, std::uint16_t& mean, std::uint16_t& lowest, std::uint16_t& highest);

#ifdef UPBOX_SCAN_RATE  // env g0b1_scanrate
// Scans per second, counted over at least 5 s; 0 before that. Call it at least every 40 ms.
std::uint32_t rate(std::uint32_t now_ms);
#endif

}  // namespace upbox::adc_scan
