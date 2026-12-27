// SPDX-License-Identifier: GPL-3.0-or-later
// The ADC converts the three output currents and its reference in an endless scan, and DMA writes every scan into a
// ring: a reader takes the mean of the ring, a fast check that of the newest scans. The slow channels, the Dew Probes
// and the temperature sensor of the MCU, are read in short pauses of the scan, and so are the Dew
// Channels and pin 3 of the Flat Panel Port while they are on.
#pragma once

#include <cstdint>

namespace upbox::adc_scan {

// After the clock. False if the ADC or the DMA refused; read_uv() then has no value.
bool start();

// Every millisecond, from the interrupt that judges overcurrent, after it has judged. Every 333 ms it pauses the scan
// for one slow channel. If a value was lost or the place in the ring is not right, it empties the ring and starts the
// scan again: the trip has no currents for about 1 ms then, and never those of another output.
void poll(std::uint32_t now_ms);

// Mean voltage on a channel over the last 44 ms, in µV, measured against the internal reference. False if the scan
// does not run or does not include the channel, and until filled().
bool read_uv(std::uint8_t channel, std::int32_t& uv);

// False in the first 44 ms after a start of the scan, while part of the ring is still empty.
bool filled();

// The supply of the MCU over the same time, in mV: VREF+, which hangs on VDDA through a ferrite. False until filled().
bool read_supply_mv(std::int32_t& mv);

// As read_uv(), over the newest complete scans only, about 1 ms. For the interrupt that judges overcurrent only: the first
// call in a millisecond takes the scans, and every other call in it uses the same ones.
bool read_now_uv(std::uint8_t channel, std::int32_t& uv);

// The highest single sample of those scans: the current pulse of a short can be shorter than one scan.
bool read_peak_uv(std::uint8_t channel, std::int32_t& uv);

// The current-sense voltages of the Dew Channels in the mask, bit 0 is channel 1, each converted once in a pause of the
// scan. From the interrupt of poll() only, after it has judged the currents of the scan. False if there is no value.
constexpr int kDewChannels = 2;
bool convert_dew(std::uint8_t channels, std::int32_t (&uv)[kDewChannels]);

// The voltage behind the divider on pin 3 of the Flat Panel Port, converted once. Also from that interrupt only, and after
// convert_dew(), so that both share one pause. The first call
// after a break has no value yet.
bool convert_light(std::int32_t& uv);

// Dew Probe 1 or 2, not as a voltage but as a part of the reference VREF+: the mean, lowest and highest reading of the
// last two pauses, a second apart. False before there were two.
constexpr std::int32_t kFullScale = 16384;
bool read_probe(int probe, std::uint16_t& mean, std::uint16_t& lowest, std::uint16_t& highest);

// The temperature sensor of the MCU, also from two pauses.
bool read_temperature_uv(std::int32_t& uv);

#ifdef UPBOX_SCAN_RATE  // env g0b1_scanrate
// Scans per second, counted over at least 5 s; 0 before that. Call it at least every 40 ms.
std::uint32_t rate(std::uint32_t now_ms);
std::uint32_t failures();  // how often poll() had to start the scan again
#endif

}  // namespace upbox::adc_scan
