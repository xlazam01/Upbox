// SPDX-License-Identifier: GPL-3.0-or-later
// The rule that spaces the moves by their heat, alone (ST-14, FW-33; #351). Beside it runs the same rule in floating point.
#include <unity.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>

#include "upbox/move_heat.h"

using upbox::MoveHeat;

void setUp() {}
void tearDown() {}

constexpr double kTau = 680, kMost = 198, kAlone = 217.8;

double after(double sum, double ma, double s) {
  const double left = std::exp(-s / kTau);
  return sum * left + ma * ma * 1e-6 * kTau * (1 - left);
}

struct Box {
  MoveHeat heat;
  std::uint32_t now = 0xFFFF0000;  // the clock wraps in every test
  double exact = kMost;
  double tail[2] = {}, ma[2] = {};
  double highest = 0;  // while a current counts

  Box() { pass(0, 0, 0, 1); }
  // In parts of `each` ms.
  void pass(std::uint32_t ms, std::int32_t one, std::int32_t two, std::uint32_t each = 1) {
    if (ms == 0) return heat.count(now, {one, two});
    for (std::uint32_t done = 0; done < ms;) {
      const std::uint32_t part = std::min(each, ms - done);
      now += part, done += part;
      heat.count(now, {one, two});
      const double run[2] = {static_cast<double>(one), static_cast<double>(two)};
      double square = 0;
      for (int i = 0; i < 2; ++i) {
        if (run[i] > 0) {
          ma[i] = run[i], tail[i] = 600;
          square += run[i] * run[i];
        } else {
          const double counted = std::min<double>(part, tail[i]);
          tail[i] -= counted;
          square += ma[i] * ma[i] * counted / part;
        }
      }
      exact = after(exact, std::sqrt(square), part * 1e-3);
      if (square > 0) highest = std::max(highest, exact);
    }
  }
  void move(int channel, std::int32_t run, std::uint32_t ms, std::uint32_t each = 1) {
    pass(ms, channel == 1 ? run : 0, channel == 2 ? run : 0, each);
  }
  double sum() const { return static_cast<double>(heat.sum()) * 1e-9; }
  // Until the move is allowed. Returns the seconds.
  double wait(int channel, std::int32_t run, std::uint32_t ms, std::uint32_t most_s = 7200) {
    std::uint32_t waited = 0;
    for (; !heat.allows(channel, run, ms); waited += 10) {
      TEST_ASSERT_TRUE(waited < most_s * 1000);
      pass(10, 0, 0, 10);
    }
    return waited * 1e-3;
  }
};

void test_a_start_counts_as_warm() {
  Box b;
  TEST_ASSERT_TRUE(b.sum() == 198);
  TEST_ASSERT_FALSE(b.heat.allows(1, 1100, 1));
  TEST_ASSERT_FALSE(b.heat.allows(2, 540, 1000));
  b.pass(680000, 0, 0);
  TEST_ASSERT_FLOAT_WITHIN(0.001, 198 / std::exp(1.0), b.sum());
  b.pass(36000000, 0, 0);
  TEST_ASSERT_FLOAT_WITHIN(0.001, 0, b.sum());
}

// What the decision of MartinLaza rests on, with the times they were told (#351).
void test_the_waits_after_a_start() {
  struct Case {
    int ma, seconds;
    double wait, within;
  };
  for (const Case& c : {Case{800, 10, 14, 1}, Case{800, 60, 82, 1}, Case{1100, 10, 36, 1}, Case{1100, 180, 2230, 5}}) {
    Box b;
    const double waited = b.wait(1, c.ma, c.seconds * 1000);
    std::printf("after a start, %d mA for %d s: %.2f s\n", c.ma, c.seconds, waited);
    TEST_ASSERT_FLOAT_WITHIN(c.within, c.wait, waited);
  }
  // The longest: with all 0.4 s of run current before each first step. test_motor_heat has what the simulated box takes.
  Box b;
  double waited = 0;
  for (int i = 0; i < 10; ++i) {
    waited += b.wait(1, 800, 2000);
    b.move(1, 800, 2400);
  }
  std::printf("after a start, ten moves of 2 s at 800 mA: %.2f s\n", waited);
  TEST_ASSERT_FLOAT_WITHIN(2, 42, waited);
}

void test_the_same_long_move_again() {
  Box b;
  b.pass(20000000, 0, 0);
  TEST_ASSERT_TRUE(b.heat.allows(1, 1100, 180000));
  b.move(1, 1100, 180400);
  TEST_ASSERT_FALSE(b.heat.allows(1, 1100, 180000));
  TEST_ASSERT_TRUE(b.heat.allows(1, 539, 180000));
  b.pass(600, 0, 0);
  TEST_ASSERT_FLOAT_WITHIN(0.05, after(0, 1100, 181), b.sum());  // 192.3
  const double waited = b.wait(1, 1100, 180000);
  std::printf("3 min at 1.1 A again after %.1f min\n", waited / 60);
  TEST_ASSERT_FLOAT_WITHIN(0.5, 37, waited / 60);
}

void test_ten_short_moves_after_a_rest() {
  Box b;
  b.pass(20000000, 0, 0);
  for (int i = 0; i < 10; ++i) {
    TEST_ASSERT_TRUE(b.heat.allows(1 + i % 2, 1100, 10000));
    b.move(1 + i % 2, 1100, 10400);
  }
}

// 539 mA or less: never for the sum, however high it is, only for the single move.
void test_a_low_current_never_waits() {
  for (const int ma : {1, 50, 300, 400, 539}) {
    Box b;
    b.pass(3600000, 1100, 1100, 100);  // no moves could do this
    TEST_ASSERT_TRUE(b.sum() > 1000);
    const auto longest = static_cast<std::uint64_t>(217800000000.0 / (ma * ma));
    TEST_ASSERT_TRUE(b.heat.allows(1, ma, 0) && b.heat.allows(1, ma, longest) && b.heat.allows(2, ma, longest));
    TEST_ASSERT_FALSE(b.heat.allows(1, ma, longest + 1));
    TEST_ASSERT_FALSE(b.heat.allows(1, ma, 5000000000000));
  }
  Box b;
  b.pass(20000000, 0, 0);
  const double before = b.sum();
  b.move(1, 400, 60000);
  TEST_ASSERT_FLOAT_WITHIN(0.5, 0.16 * 60, b.sum() - before);  // but it counts
}

void test_the_single_move() {
  Box b;
  b.pass(40000000, 0, 0);
  TEST_ASSERT_TRUE(b.heat.allows(1, 1100, 180000));
  TEST_ASSERT_FALSE(b.heat.allows(1, 1100, 180001));
  TEST_ASSERT_TRUE(b.heat.allows(1, 1100, 0));
  TEST_ASSERT_FALSE(b.heat.allows(1, 1100, 5000000000000));
  TEST_ASSERT_TRUE(b.heat.allows(1, 540, 746913));
  TEST_ASSERT_FALSE(b.heat.allows(1, 540, 746915));
}

void test_the_time_after_the_last_step() {
  for (const std::uint32_t each : {1U, 7U, 96U, 250U}) {
    Box b;
    b.pass(40000000, 0, 0, 100);
    b.move(1, 1100, 1000, each);
    b.pass(5000, 0, 0, each);
    TEST_ASSERT_FLOAT_WITHIN(0.02, 1.21 * 1.6, b.sum());
  }
}

// The other motor moved just before: what it still gets counts already. The same motor again counts once.
void test_the_tail_of_the_other_motor_counts_ahead() {
  Box b;
  b.pass(3000000, 0, 0);
  b.move(1, 1100, 10000);
  const auto longest = [&b](int channel) {
    std::uint32_t ms = 0;
    for (std::uint32_t bit = 1U << 17; bit != 0; bit >>= 1) ms += b.heat.allows(channel, 1100, ms + bit) ? bit : 0;
    return ms;
  };
  const std::uint32_t same = longest(1), other = longest(2);
  TEST_ASSERT_TRUE(same < 180000 && other < same);
  Box c = b;
  c.move(2, 1100, other + 1000);
  TEST_ASSERT_TRUE(c.exact <= kMost + 0.001 && c.exact > kMost - 0.01);
  c = b;
  c.move(1, 1100, same + 1000);
  TEST_ASSERT_TRUE(c.exact <= kMost + 0.001 && c.exact > kMost - 0.01);
}

void test_no_time_is_lost() {
  for (const std::uint32_t each : {1U, 3U, 96U, 400U}) {  // the longest pause of the main loop is a save, 96 ms
    Box b;
    b.pass(1000, 0, 0, each);
    b.move(1, 1100, 120000, each);
    b.pass(700000, 0, 0, each);
    b.move(2, 777, 90000, each);
    b.pass(600, 0, 0, 1);
    TEST_ASSERT_FLOAT_WITHIN(0.02, b.exact, b.sum());
  }
  Box b;  // many calls in one millisecond
  for (int i = 0; i < 1000; ++i) b.heat.count(b.now, {1100, 0});
  TEST_ASSERT_TRUE(b.sum() == 198);
}

// Each move starts as soon as it is allowed, and the sum never ends above its limit.
void test_random_moves() {
  std::uint32_t seed = 351;
  const auto pick = [&seed](std::uint32_t below) {
    seed = seed * 1664525U + 1013904223U;
    return (seed >> 8) % below;
  };
  double highest = 0, apart = 0;
  int refused = 0, moves = 0;
  for (int round = 0; round < 20; ++round) {
    Box b;
    for (int i = 0; i < 400; ++i) {
      const int channel = 1 + static_cast<int>(pick(2));
      const std::int32_t ma = pick(2) == 0 ? 1100 : 540 + static_cast<std::int32_t>(pick(561));
      const double longest = kAlone * 1e9 / (static_cast<double>(ma) * ma);
      const auto ms = static_cast<std::uint32_t>(std::pow(longest, pick(1000) / 999.0));
      refused += !b.heat.allows(channel, ma, ms);
      b.wait(channel, ma, ms);
      b.pass(ms + 400, channel == 1 ? ma : 0, channel == 2 ? ma : 0, 20);
      b.pass(pick(700), 0, 0, 10);
      highest = std::max(highest, b.highest);
      apart = std::max(apart, std::fabs(b.sum() - b.exact));
      ++moves;
      if (pick(5) == 0) b.pass(pick(1500000), 0, 0, 100);
    }
  }
  std::printf("%d moves, %d had to wait; the sum ends at %.4f A2s at most, and is %.4f off at most\n", moves, refused, highest, apart);
  TEST_ASSERT_TRUE(refused > 1000);
  TEST_ASSERT_TRUE(highest > 197.99 && highest < 198.01);
  TEST_ASSERT_TRUE(apart < 0.02);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_a_start_counts_as_warm);
  RUN_TEST(test_the_waits_after_a_start);
  RUN_TEST(test_the_same_long_move_again);
  RUN_TEST(test_ten_short_moves_after_a_rest);
  RUN_TEST(test_a_low_current_never_waits);
  RUN_TEST(test_the_single_move);
  RUN_TEST(test_the_time_after_the_last_step);
  RUN_TEST(test_the_tail_of_the_other_motor_counts_ahead);
  RUN_TEST(test_no_time_is_lost);
  RUN_TEST(test_random_moves);
  return UNITY_END();
}
