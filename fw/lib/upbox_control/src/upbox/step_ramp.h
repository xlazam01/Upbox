// SPDX-License-Identifier: GPL-3.0-or-later
// The trapezoid ramp of a move: how long to wait after each step (FW-30).
#pragma once

#include <cstdint>

namespace upbox {

constexpr std::uint32_t kStepTicksHz = 8000000;  // the clock of the step timers

// Each wait follows from the one before by c -= 2c / (4n + 1), and back by c += 2c / (4n - 1) (D. Austin, "Generate
// stepper-motor speed profiles in real time", 2005). `n` counts the levels, one for each step that sped up, so slowing down
// takes as many steps and every move ends exactly. Whole ticks are enough for the waits, as divide()
// keeps what is left.
class StepRamp {
 public:
  // From 1 step, 1 to 20000 steps/s and 1 to 100000 steps/s2. Not for an interrupt: it takes a root of 64 bits.
  void start(std::uint32_t steps, std::int32_t speed, std::int32_t accel) {
    left_ = steps;
    level_ = 0;
    rest_ = 0;
    down_ = false;
    fastest_ = (kStepTicksHz + static_cast<std::uint32_t>(speed) - 1) / static_cast<std::uint32_t>(speed);
    // sqrt(2 / accel) seconds, times 0.676 because the recurrence is not exact for the first wait. At most 7.65e6.
    constexpr std::uint64_t kFirst = std::uint64_t{kStepTicksHz} * 676 / 1000;  // its square, twice: 5.8e13
    wait_ = static_cast<std::uint32_t>(root(2 * kFirst * kFirst / static_cast<std::uint32_t>(accel)));
  }

  // After each step: the ticks until the next one, or 0 after the last one. Never shorter than `speed` allows.
  std::uint32_t next() {
    if (--left_ == 0) return 0;
    if (level_ == 0) {
      level_ = 1;
    } else if (left_ < level_) {
      if (!down_) rest_ = 0;
      down_ = true;
      --level_;
      wait_ += divide(4 * level_ - 1);
    } else if (left_ > level_ && wait_ > fastest_) {
      wait_ -= divide(4 * level_ + 1);
      ++level_;
    }
    return wait_ > fastest_ ? wait_ : fastest_;
  }

  // As slow as at the start, so it can stop without the step that waits.
  bool slowest() const { return level_ <= 1; }
  // Slows down from the step on that waits. Again changes nothing.
  void halt() {
    if (left_ > level_) left_ = level_;
  }

  // How long a move takes. Up to 2 ms too short, and near 20000 steps/s up to 0.25 % more (0.4 s of 3 minutes), as
  // the step time is rounded up to 1/8 us. All products fit 64 bits: at most 4.3e9 * 1e6.
  static std::uint64_t milliseconds(std::uint32_t steps, std::int32_t speed, std::int32_t accel) {
    const std::uint64_t n = steps, v = static_cast<std::uint32_t>(speed), a = static_cast<std::uint32_t>(accel);
    return n * a >= v * v ? n * 1000 / v + v * 1000 / a : 2 * std::uint64_t{root(n * 1000000 / a)};
  }
  // Rounded up.
  static std::uint32_t seconds(std::uint32_t steps, std::int32_t speed, std::int32_t accel) {
    if (steps == 0) return 0;
    const std::uint64_t s = milliseconds(steps, speed, accel) / 1000 + 1;
    return s > 0xFFFFFFFF ? 0xFFFFFFFF : static_cast<std::uint32_t>(s);
  }

  // Rounded down.
  static std::uint32_t root(std::uint64_t value) {
    std::uint64_t result = 0;
    for (std::uint64_t bit = std::uint64_t{1} << 62; bit != 0; bit >>= 2) {
      if (value >= result + bit) {
        value -= result + bit;
        result = (result >> 1) + bit;
      } else {
        result >>= 1;
      }
    }
    return static_cast<std::uint32_t>(result);
  }

 private:
  // 2 * wait_ / divisor, and what is left counts next time. At most 1.5e7 + the rest, which is
  // below the divisor: 4 * 2e8, from 1 step/s2 to 20000 steps/s.
  std::uint32_t divide(std::uint32_t divisor) {
    const std::uint32_t value = 2 * wait_ + rest_, quotient = value / divisor;
    rest_ = value - quotient * divisor;
    return quotient;
  }

  std::uint32_t left_ = 0, level_ = 0, wait_ = 0, rest_ = 0, fastest_ = 0;
  bool down_ = false;
};

}  // namespace upbox
