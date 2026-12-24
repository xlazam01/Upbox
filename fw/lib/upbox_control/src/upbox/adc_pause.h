// SPDX-License-Identifier: GPL-3.0-or-later
// The ADC scans the output currents without end, and DMA writes them into a ring, so the place in the ring is all that
// tells which output a value belongs to. A pause of that scan reads one slow channel and keeps the places right.
#pragma once

#include <algorithm>
#include <cstddef>
#include <cstdint>

namespace upbox {

class AdcPausePort {
 public:
  // Each returns false if the hardware did not get there in time.
  virtual bool stop() = 0;                             // aborts the conversion that runs
  virtual bool convert_fast(std::size_t slot) = 0;     // one channel of the scan, once; DMA adds it to the ring
  virtual bool convert_slow(std::uint16_t& code) = 0;  // the slow channel, once, past the ring
  virtual bool resume() = 0;                           // the endless scan, from its first channel
  virtual std::size_t position() const = 0;            // of the next value in the ring
  virtual bool lost() const = 0;                       // DMA missed a value since the last resume()

 protected:
  ~AdcPausePort() = default;
};

constexpr std::size_t kSlowReadings = 3;  // in one pause, at most

// `channels` in a scan, `values` in the ring, `readings` of the slow channel: the last one fills the rest.
// The conversions are started one by one, so an interrupt in between only makes the pause longer. False if a value could be in the wrong place: the ring is not to be used then.
inline bool pause_adc(AdcPausePort& port, std::size_t channels, std::size_t values,
                      std::size_t readings, std::uint16_t (&codes)[kSlowReadings]) {
  if (!port.stop() || port.lost()) return false;
  std::size_t at = port.position();
  while (at % channels != 0) {  // the rest of the scan that was cut
    if (!port.convert_fast(at % channels)) return false;
    at = at + 1 == values ? 0 : at + 1;
    if (port.position() != at) return false;
  }
  for (std::size_t i = 0; i < kSlowReadings; ++i) {
    if (i >= readings) {
      codes[i] = codes[i - 1];
    } else if (!port.convert_slow(codes[i])) {
      return false;
    }
  }
  return port.position() == at && !port.lost() && port.resume();
}

// The readings of a slow channel in its last two pauses, about a second apart. With both, a value that moves shows.
class SlowChannel {
 public:
  void clear() { pauses_ = 0; }
  void add(const std::uint16_t (&codes)[kSlowReadings]) {
    std::copy(codes, codes + kSlowReadings, codes_[next_]);
    next_ ^= 1;
    if (pauses_ < 2) ++pauses_;
  }

  bool sample(std::uint16_t& mean, std::uint16_t& lowest, std::uint16_t& highest) const {  // false before two pauses
    if (pauses_ < 2) return false;
    const std::uint16_t* const end = codes_[0] + 2 * kSlowReadings;
    lowest = *std::min_element(codes_[0], end);
    highest = *std::max_element(codes_[0], end);
    std::uint32_t sum = kSlowReadings;  // half of the divisor
    for (const std::uint16_t* p = codes_[0]; p != end; ++p) sum += *p;
    mean = static_cast<std::uint16_t>(sum / (2 * kSlowReadings));
    return true;
  }

 private:
  std::uint16_t codes_[2][kSlowReadings] = {};
  int next_ = 0;
  int pauses_ = 0;
};

}  // namespace upbox
