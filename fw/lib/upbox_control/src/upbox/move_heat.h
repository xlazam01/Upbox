// SPDX-License-Identifier: GPL-3.0-or-later
// How much the moves have heated the box, and whether one more may follow: the rule of ST-14, until #353 predicts the inside
// air (FW-33, #351). hw/calc/power_budget.py runs the same rule against the box and holds the same numbers.
#pragma once

#include <cstdint>

namespace upbox {

// What is left of a sum that falls by 1/680 per second, after 1, 2, 4 ... ms, in 1/2^32. The compiler works it out.
struct HeatFades {
  static constexpr int kPowers = 20;  // up to 1,048,575 ms
  std::uint32_t after[kPowers] = {};
  constexpr HeatFades() {
    for (int k = 0; k < kPowers; ++k) {
      const double x = -static_cast<double>(1U << k) / 680000;
      double term = 1, all = 1;
      for (int n = 1; n < 20; ++n) term *= x / n, all += term;
      after[k] = static_cast<std::uint32_t>(all * 4294967296.0);
    }
  }
};

// One sum for both motors: `run_ma` squared x time while a motor has its run current. It falls by 1/680 per second, also
// during a move.
class MoveHeat {
 public:
  static constexpr int kCount = 2;
  // So long after a motor lost its run current it still counts: the driver keeps it for 0.17 s, and then lowers it for up to
  // 0.68 s.
  static constexpr std::uint32_t kTailMs = 600;
  // What a move takes beside its steps: kTailMs, and 0.4 s in which the coils get their current before the first step.
  static constexpr std::uint32_t kMarginMs = 1000;

  // All the time, whether a motor moves or not. `ma`: `run_ma` of each motor that has its run current, else 0. It counts
  // from the call before. The watchdog keeps them closer together than 680 s, where the sum would fall below 0.
  void count(std::uint32_t now_ms, const std::int32_t (&ma)[kCount]) {
    const std::uint32_t ms = begun_ ? now_ms - at_ms_ : 0;
    begun_ = true;
    at_ms_ = now_ms;
    if (ms > 0) {  // the main loop comes many times in each
      const std::uint64_t falls = sum_ * ms + rest_;  // at most 1.65e12 for two motors for good: 1.65e15 after 1 s
      sum_ -= falls / kTauMs;
      rest_ = static_cast<std::uint32_t>(falls % kTauMs);
    }
    for (int i = 0; i < kCount; ++i) {
      Motor& m = motors_[i];
      if (ma[i] > 0) {
        m = {square(ma[i]), kTailMs};
        sum_ += std::uint64_t{m.square} * ms;  // at most 1.21e6 * ms
      } else {
        const std::uint32_t counted = ms < m.left_ms ? ms : m.left_ms;
        m.left_ms -= counted;
        sum_ += std::uint64_t{m.square} * counted;
      }
    }
  }

  // May `channel`, 1 or 2, have `ma` for a motion of `ms`, from its first step to its last? Up to 1.1 A and 5e12 ms.
  bool allows(int channel, std::int32_t ma, std::uint64_t ms) const {
    if (ms * square(ma) > kMostAlone) return false;  // at most 6.1e18
    const std::uint64_t full = std::uint64_t{square(ma)} * kTauS;  // where the sum ends if it lasts, mA2 s: at most 8.3e8
    if (full <= kMost) return true;  // 539 mA or less never waits (MartinLaza, 2027-01-01, #351)
    // The other motor still counts for a moment. This one counts once, also if it moved just before.
    const Motor& other = motors_[channel == 1 ? 1 : 0];
    const std::uint64_t ahead = std::uint64_t{other.square} * other.left_ms;  // at most 7.3e8
    const std::uint64_t sum = (sum_ + ahead + 999) / 1000;                    // mA2 s: at most 1.7e9
    const std::uint32_t left = fade(static_cast<std::uint32_t>(ms) + kMarginMs);  // `ms` is at most 746,914 from 540 mA on
    // Two shares that are 1 together, so at most 1.7e9 * 2^32 = 7.1e18 of the 1.8e19 of 64 bits.
    return full * (kOne - left) + sum * left <= kMost * kOne;
  }

  std::uint64_t sum() const { return sum_; }  // mA2 ms

 private:
  struct Motor {
    std::uint32_t square = 0;  // mA2
    std::uint32_t left_ms = 0;
  };

  static constexpr std::uint32_t kTauS = 680, kTauMs = kTauS * 1000;
  static constexpr std::uint64_t kMost = 198000000;                                   // mA2 s, so 198 A2s
  static constexpr std::uint64_t kMostAlone = std::uint64_t{1100} * 1100 * 180000;  // mA2 ms: 3 minutes at 1.1 A, 217.8 A2s
  static constexpr std::uint64_t kOne = std::uint64_t{1} << 32;

  static constexpr std::uint32_t square(std::int32_t ma) { return static_cast<std::uint32_t>(ma * ma); }

  // Too low by up to 20 / 2^32, so the end of a move comes out too high by up to 4 mA2 s.
  static std::uint32_t fade(std::uint32_t ms) {
    static constexpr HeatFades kFades{};
    std::uint64_t left = kOne - 1;
    for (int k = 0; k < HeatFades::kPowers; ++k) {
      if ((ms >> k & 1) != 0) left = left * kFades.after[k] >> 32;
    }
    return static_cast<std::uint32_t>(left);
  }

  std::uint64_t sum_ = kMost * 1000;  // after every start the box counts as warm (FW-33)
  std::uint32_t rest_ = 0;
  bool begun_ = false;
  std::uint32_t at_ms_ = 0;
  Motor motors_[kCount];
};

}  // namespace upbox
