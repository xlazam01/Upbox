// SPDX-License-Identifier: GPL-3.0-or-later
// The ramp of a move (FW-30, #347): how long the box waits after each step.
#include <unity.h>

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <vector>

#include "upbox/step_ramp.h"

using upbox::kStepTicksHz;
using upbox::StepRamp;

void setUp() {}
void tearDown() {}

constexpr std::uint32_t kNever = 0xFFFFFFFF;

// The waits of a whole move, one less than its steps. `halt_after`: so many steps, then a halt; `twice`: and another one.
std::vector<std::uint32_t> waits(std::uint32_t steps, std::int32_t speed, std::int32_t accel, std::uint32_t halt_after = kNever,
                                 bool twice = false) {
  StepRamp ramp;
  ramp.start(steps, speed, accel);
  std::vector<std::uint32_t> w;
  for (std::uint32_t sent = 1;; ++sent) {
    TEST_ASSERT_TRUE(sent <= steps);
    const std::uint32_t wait = ramp.next();
    if (wait == 0) return w;
    w.push_back(wait);
    if (sent < halt_after) continue;
    if (sent > halt_after && !twice) continue;
    if (sent == halt_after && ramp.slowest()) {  // the step that waits is not sent
      w.pop_back();
      return w;
    }
    ramp.halt();
  }
}
double seconds(const std::vector<std::uint32_t>& w) {
  double ticks = 0;
  for (const std::uint32_t t : w) ticks += t;
  return ticks / kStepTicksHz;
}

constexpr std::int32_t kSpeeds[] = {1, 2, 7, 100, 1000, 3333, 19999, 20000}, kAccels[] = {1, 50, 2000, 100000};

void test_every_move_has_its_steps() {
  for (const std::int32_t speed : kSpeeds) {
    for (const std::int32_t accel : kAccels) {
      const std::uint32_t fastest = (kStepTicksHz + static_cast<std::uint32_t>(speed) - 1) / static_cast<std::uint32_t>(speed);
      for (const std::uint32_t steps : {1U, 2U, 3U, 4U, 5U, 10U, 99U, 100U, 3200U, 50000U}) {
        const auto w = waits(steps, speed, accel);
        TEST_ASSERT_EQUAL_UINT32(steps - 1, w.size());
        for (const std::uint32_t t : w) TEST_ASSERT_TRUE(t >= fastest);
      }
    }
  }
}

// Faster until the middle or `speed`, then slower, and at the end as slow as at the start.
void test_the_shape() {
  for (const std::int32_t speed : kSpeeds) {
    for (const std::int32_t accel : kAccels) {
      for (const std::uint32_t steps : {3U, 4U, 5U, 101U, 3200U, 50000U}) {
        const auto w = waits(steps, speed, accel);
        const std::size_t half = w.size() / 2;
        for (std::size_t i = 1; i < w.size(); ++i) {
          TEST_ASSERT_TRUE(i < half ? w[i] <= w[i - 1] : i > half ? w[i] >= w[i - 1] : true);
        }
        for (std::size_t i = 0; i < half; ++i) {  // the same both ways, to 0.5 %
          TEST_ASSERT_TRUE(std::fabs(static_cast<double>(w[i]) - w[w.size() - 1 - i]) <= 1 + 0.005 * w[i]);
        }
      }
    }
  }
}

void test_the_time_of_a_move() {
  double worst = 0;
  for (const std::int32_t speed : {100, 1000, 20000}) {
    for (const std::int32_t accel : {50, 2000, 100000}) {
      for (const std::uint32_t steps : {3200U, 20000U, 400000U}) {
        const double v = speed, a = accel, n = steps;
        const double ideal = n * a >= v * v ? n / v + v / a : 2 * std::sqrt(n / a);
        worst = std::max(worst, std::fabs(seconds(waits(steps, speed, accel)) / ideal - 1));
      }
    }
  }
  std::printf("the time of a move is within %.2f %% of the ideal one\n", worst * 100);
  TEST_ASSERT_TRUE(worst < 0.01);
}

// The time that is known before the move: never too short by more than 1 %, and in whole seconds.
void test_the_time_in_advance() {
  for (const std::int32_t speed : kSpeeds) {
    for (const std::int32_t accel : kAccels) {
      for (const std::uint32_t steps : {1U, 2U, 10U, 1000U, 50000U}) {
        const double real = seconds(waits(steps, speed, accel));
        const double told = StepRamp::seconds(steps, speed, accel);
        TEST_ASSERT_TRUE(told >= real * 0.99);
        TEST_ASSERT_TRUE(told <= real * 1.01 + 3);
      }
    }
  }
  TEST_ASSERT_EQUAL_UINT32(0, StepRamp::seconds(0, 1000, 2000));
  TEST_ASSERT_EQUAL_UINT32(4294967295U, StepRamp::seconds(4294967295U, 1, 100000));  // no overflow
}

void test_a_halt_after_every_step() {
  for (const std::int32_t speed : {1, 100, 20000}) {
    for (const std::int32_t accel : {1, 2000, 100000}) {
      for (const std::uint32_t steps : {1U, 2U, 3U, 10U, 300U}) {
        const auto whole = waits(steps, speed, accel);
        for (std::uint32_t at = 1; at <= steps; ++at) {
          const auto w = waits(steps, speed, accel, at);
          TEST_ASSERT_TRUE(w.size() <= whole.size() && w.size() + 1 >= at);
          for (std::size_t i = 0; i + 1 < at; ++i) TEST_ASSERT_EQUAL_UINT32(whole[i], w[i]);
          TEST_ASSERT_TRUE(w.size() + 1 <= 2 * at);  // as many steps as it sped up with
          TEST_ASSERT_TRUE(waits(steps, speed, accel, at, true) == w);
        }
      }
    }
  }
}

// As `v` / `a` says: 0.5 s and 250 steps with the defaults, 10 s and 100000 steps at the worst named in the decision.
void test_how_long_a_halt_takes() {
  struct Case {
    std::int32_t speed, accel;
    std::uint32_t at;
    double seconds, steps;
  };
  for (const Case& c : {Case{1000, 2000, 2000, 0.5, 250}, Case{20000, 2000, 300000, 10, 100000}}) {
    const auto before = waits(c.at, c.speed, c.accel);
    const auto w = waits(10000000, c.speed, c.accel, c.at);
    double ticks = 0;
    for (std::size_t i = c.at - 1; i < w.size(); ++i) ticks += w[i];
    TEST_ASSERT_TRUE(std::fabs(ticks / kStepTicksHz / c.seconds - 1) < 0.02);
    TEST_ASSERT_TRUE(std::fabs(static_cast<double>(w.size() + 1 - c.at) / c.steps - 1) < 0.02);
  }
}

// The largest values: the product 2c in the recurrence, at the lowest acceleration, and a move over the whole travel.
void test_the_largest_values() {
  StepRamp ramp;
  ramp.start(10, 20000, 1);
  TEST_ASSERT_TRUE(ramp.next() < 8000000);
  std::printf("the first wait at 1 step/s2 is %u of 2^23 ticks\n", static_cast<unsigned>(waits(2, 20000, 1)[0]));
  TEST_ASSERT_TRUE(waits(2, 20000, 1)[0] < (1U << 23));  // 2c in 1/256 ticks fits 32 bits
  TEST_ASSERT_EQUAL_UINT32(9999999, waits(10000000, 20000, 100000).size());
  TEST_ASSERT_EQUAL_UINT32(9999999, waits(10000000, 20000, 1).size());
}

void test_random_moves() {
  std::uint32_t seed = 347;
  const auto pick = [&seed](std::uint32_t below) {
    seed = seed * 1664525U + 1013904223U;
    return (seed >> 8) % below;
  };
  for (int i = 0; i < 20000; ++i) {
    const std::uint32_t steps = 1 + pick(5000);
    const std::int32_t speed = 1 + static_cast<std::int32_t>(pick(20000)), accel = 1 + static_cast<std::int32_t>(pick(100000));
    const bool halted = i % 2 != 0;
    const auto w = waits(steps, speed, accel, halted ? 1 + pick(steps) : kNever);
    TEST_ASSERT_TRUE(halted ? w.size() < steps : w.size() == steps - 1);
  }
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_every_move_has_its_steps);
  RUN_TEST(test_the_shape);
  RUN_TEST(test_the_time_of_a_move);
  RUN_TEST(test_the_time_in_advance);
  RUN_TEST(test_a_halt_after_every_step);
  RUN_TEST(test_how_long_a_halt_takes);
  RUN_TEST(test_the_largest_values);
  RUN_TEST(test_random_moves);
  return UNITY_END();
}
