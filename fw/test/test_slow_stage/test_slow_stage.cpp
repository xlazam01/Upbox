// SPDX-License-Identifier: GPL-3.0-or-later
// The slow overcurrent stage (FW-10) on pulses of every period and duty, against the rule in floating point (#457).
// UPBOX_GRID_PART=0..2 in the environment runs a third of the full grid instead of the sample: about 2 minutes each.
#include <unity.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <vector>

#include "../support/fake_eeprom.h"
#include "../support/fake_outputs.h"
#include "upbox/power_outputs.h"

using namespace upbox;

void setUp() {}
void tearDown() {}

constexpr double kLevel = 3300;  // mA, 1.1 times the rating of Power Output 2
constexpr std::uint32_t kMinute = 60000;

std::int32_t uv_of(double ma) { return static_cast<std::int32_t>(std::lround(ma * 15000 / 148)); }

// Power Output 2, on for so long that its inrush time is over.
struct Output {
  FakeOutputs port;
  Settings settings;
  PowerOutputs outputs{port, settings};
  std::uint32_t now = 1;
  Output() {
    port.uv[0] = port.uv[1] = port.uv[2] = 0;
    outputs.start();
    outputs.tick(now++, true, true);
    outputs.set(2, true, false, true);
    for (int i = 0; i < 1200; ++i) outputs.tick(now++, true, true);
  }
  bool trips(std::int32_t uv) {
    port.uv[1] = uv;
    outputs.tick(now++, true, true);
    return (port.on & 2) == 0;
  }
};

struct Pulses {
  int period, on;
  double high, low;  // mA
  double late;       // of a reading, in ms: how far a pulse starts beside it
  int start;         // in the period
  double mean() const { return (on * high + (period - on) * low) / period; }
  std::vector<double> readings() const {
    std::vector<double> r;
    for (int i = 0; i < period; ++i) {
      const int t = (i + start) % period;
      const double part = (t < on ? 1 - late : 0) + ((t + period - 1) % period < on ? late : 0);
      r.push_back(low + (high - low) * part);
    }
    return r;
  }
};

// Ten readings in a row above 1.5 times the rating: the 10 ms stage trips first.
bool fast_stage(const std::vector<double>& ma) {
  int run = 0;
  for (std::size_t t = 0; t < 2 * ma.size() + 10; ++t) {
    run = ma[t % ma.size()] > 4500 ? run + 1 : 0;
    if (run == 10) return true;
  }
  return false;
}

// The rule: the time of the trip, or `limit`.
std::uint32_t rule(const std::vector<double>& ma, std::uint32_t limit) {
  double balance = 0;
  std::uint32_t ms = 0;
  for (std::uint32_t t = 0; t < limit; ++t) {
    balance = std::min(44 * kLevel, balance + ma[t % ma.size()] - kLevel);
    if (balance <= 0) {
      balance = 0;
      ms = 0;
    } else if (++ms == 2000) {
      return t + 1;
    }
  }
  return limit;
}

std::uint32_t firmware(const std::vector<double>& ma, std::uint32_t limit) {
  Output o;
  std::vector<std::int32_t> uv;
  for (double v : ma) uv.push_back(uv_of(v));
  for (std::uint32_t t = 0; t < limit; ++t) {
    if (o.trips(uv[t % uv.size()])) return t + 1;
  }
  return limit;
}

void test_pulses_against_the_rule() {
  const char* const part = std::getenv("UPBOX_GRID_PART");
  const double highs[] = {3350, 3500, 3700, 4000, 4450, 5000, 6000, 8000, 10000, 15000, 19000};
  const double lows[] = {0, 1000, 2000, 3000, 3250};
  long run = 0, overloads = 0, missed = 0, at = 0;
  std::uint32_t latest[2] = {0, 0}, difference = 0;
  int index = 0;
  for (int period = 2; period <= 1900; period += period <= 100 ? 1 : period <= 300 ? 7 : 53) {
    if (part != nullptr && index++ % 3 != std::atoi(part)) continue;
    for (int on = 1; on < period; on += period <= 100 ? 1 : period <= 300 ? 3 : period / 40) {
      for (double high : highs) {
        for (double low : lows) {
          for (double late : {0.0, 0.37}) {
            for (int start : {0, on}) {
              const Pulses p{period, on, high, low, late, start};
              const double mean = p.mean();
              if (std::fabs(mean - kLevel) < 0.5) continue;
              if (part == nullptr && at++ % 997 != 0) continue;
              const std::vector<double> ma = p.readings();
              if (fast_stage(ma)) continue;
              // The sample runs for 60 s. In the full grid a pattern that the rule does not trip gets 10 s, five times
              // the 2 s: it repeats itself.
              const std::uint32_t limit = part == nullptr ? kMinute : 10000;
              const std::uint32_t expected = rule(ma, limit), got = firmware(ma, limit);
              char text[120];
              std::snprintf(text, sizeof text, "%.0f mA %d ms, %.0f mA %d ms, late %.2f, start %d", high, on, low, period - on, late, start);
              TEST_ASSERT_UINT32_WITHIN_MESSAGE(2, expected, got, text);
              difference = std::max(difference, got > expected ? got - expected : expected - got);
              ++run;
              if (mean < kLevel) {
                TEST_ASSERT_EQUAL_UINT32_MESSAGE(limit, got, text);
                continue;
              }
              ++overloads;
              if (got == limit) {
                TEST_ASSERT_GREATER_THAN_MESSAGE(100, period, text);
                ++missed;
              } else {
                latest[period > 100] = std::max(latest[period > 100], got);
              }
            }
          }
        }
      }
    }
  }
  std::printf("%ld patterns, %ld overloads, %ld of them missed; latest trip %u ms up to a period of 100 ms, %u ms above; "
              "at most %u ms from the rule\n", run, overloads, missed, latest[0], latest[1], difference);
  TEST_ASSERT_LESS_OR_EQUAL_UINT32(2100, latest[0]);
  TEST_ASSERT_LESS_OR_EQUAL_UINT32(3900, latest[1]);
}

// Pulses that stay above every level that is set: a pause right after a raise does not use the balance up. The table of the
// second review of #512; `main` before #457 trips all three.
void test_a_raised_level_does_not_hide_a_pulsed_overload() {
  const struct { int on, off, first, first_ms, second, second_ms; } rows[] = {
      {7, 36, 1684, 997, 2225, 882}, {9, 29, 2921, 37, 1512, 30}, {8, 36, 1791, 228, 2726, 325}};
  for (const auto& row : rows) {
    Output o;
    std::uint32_t ms = 0;
    for (bool off = false; !off && ms < 9000; ++ms) {
      const int t = static_cast<int>(ms) % (row.first_ms + row.second_ms);
      o.settings.set_value(Key::po_2_trip_ma, t < row.first_ms ? row.first : row.second);
      off = o.trips(static_cast<int>(ms) % (row.on + row.off) < row.on ? uv_of(18500) : 0);
    }
    TEST_ASSERT_UINT32_WITHIN(100, 2000, ms);
  }
}

// The level goes down in a millisecond without a reading and up in the next one, so the balance is still above the limit of
// the lower level. Third review of #512: a product passed 32 bits, and the overload tripped at 3.0 s.
void test_a_level_lowered_without_a_reading_and_raised() {
  for (int at = 1000; at < 1038; ++at) {
    for (const int up : {1900, 2500, 3000}) {
      Output o;
      int ms = 0;
      for (bool off = false; !off && ms < 4000; ++ms) {
        if (ms == at) o.settings.set_value(Key::po_2_trip_ma, 200);
        if (ms == at + 1) o.settings.set_value(Key::po_2_trip_ma, up);
        off = o.trips(ms == at ? -1 : ms % 38 < 9 ? uv_of(18500) : 0);
      }
      TEST_ASSERT_LESS_OR_EQUAL_INT(2100, ms);
    }
  }
}

// Readings of a steady load. On the prototype, at 1 A, the means over 1 ms scatter by 2.2 mA (standard deviation, #455).
struct Noise {
  std::uint32_t state;
  double next() {  // about normal, standard deviation 1
    double sum = -6;
    for (int i = 0; i < 12; ++i) {
      state = state * 1664525 + 1013904223;
      sum += (state >> 8) / 16777216.0;
    }
    return sum;
  }
};

// Milliseconds to the trip of a load of `ma` with noise, and a ripple of `ripple` mA at `hz`.
std::uint32_t noisy(double ma, double sigma, double ripple, double hz, std::uint32_t seed, std::uint32_t limit) {
  Output o;
  Noise noise{seed};
  for (std::uint32_t t = 0; t < limit; ++t) {
    const double now = ma + sigma * noise.next() + ripple * std::sin(6.283185307 * hz * t / 1000 + seed);
    if (o.trips(uv_of(std::max(0.0, now)))) return t + 1;
  }
  return limit;
}

void test_noise_around_the_level() {
  const struct { double sigma, ripple, hz, beside; } cases[] = {
      {2.2, 0, 0, 1}, {7.3, 0, 0, 2}, {7.3, 100, 100, 2}, {7.3, 100, 7, 2}, {22, 300, 100, 6}};
  for (const auto& c : cases) {
    for (std::uint32_t seed = 1; seed <= 20; ++seed) {
      TEST_ASSERT_EQUAL_UINT32(kMinute, noisy(kLevel - c.beside, c.sigma, c.ripple, c.hz, seed, kMinute));
      const std::uint32_t ms = noisy(kLevel + c.beside, c.sigma, c.ripple, c.hz, seed, 9000);
      TEST_ASSERT_UINT32_WITHIN(400, 2000, ms);
    }
  }
}

// One step of the reading below the level uses a balance up, however slowly, and one step above it adds up.
void test_a_few_steps_beside_the_level() {
  const std::int32_t level = 334459;  // the highest reading that is not above 1.1 * 3 A
  TEST_ASSERT_FALSE(overload(level, 1000, 3000, 11));
  TEST_ASSERT_TRUE(overload(level + 1, 1000, 3000, 11));
  Output below;
  for (std::uint32_t t = 0; t < kMinute; ++t) TEST_ASSERT_FALSE(below.trips(level + (t % 2 == 0 ? 3 : -4)));
  Output above;
  std::uint32_t ms = 1;
  while (!above.trips(level + 3)) ++ms;
  TEST_ASSERT_UINT32_WITHIN(1, 2000, ms);
}

void test_the_level_in_32_bits() {
  for (std::int32_t gain = 800; gain <= 1200; ++gain) {
    for (std::int32_t trip_ma = 200; trip_ma <= 6000; trip_ma += 58) {
      // The highest reading that is not above the level, to within 1 mA of load at any gain.
      const std::int64_t exact = std::int64_t{trip_ma} * 11 * 1500000 / (std::int64_t{148} * gain);
      const std::int32_t uv = static_cast<std::int32_t>(exact);
      TEST_ASSERT_GREATER_THAN_INT32(slow_level(trip_ma), slow_reading(uv + 100, gain));
      TEST_ASSERT_LESS_OR_EQUAL_INT32(slow_level(trip_ma), slow_reading(uv - 100, gain));
    }
  }
  TEST_ASSERT_EQUAL_INT32(9374995, slow_reading(1999999, 1200));
  TEST_ASSERT_EQUAL_INT32(2612976, slow_level(6000));
}

// Without a rest that is lost, and close to the same part of the limit.
void test_a_raised_balance_in_32_bits() {
  for (std::int32_t from = 200; from <= 6000; from += 29) {
    for (std::int32_t to = from + 1; to <= 6000; to += 97) {
      const std::int32_t a = slow_level(from), b = slow_level(to);
      TEST_ASSERT_EQUAL_INT32(44 * b, raised_balance(44 * a, a, b));
      TEST_ASSERT_GREATER_THAN_INT32(0, raised_balance(1, a, b));
      for (std::int32_t part = 1; part < 44; part += 7) {
        const std::int32_t balance = part * a + a / 3;
        const std::int64_t exact = std::int64_t{balance} * b / a;
        TEST_ASSERT_INT32_WITHIN(b / 32 + 1, static_cast<std::int32_t>(exact), raised_balance(balance, a, b));
      }
    }
  }
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_pulses_against_the_rule);
  RUN_TEST(test_a_raised_level_does_not_hide_a_pulsed_overload);
  RUN_TEST(test_a_level_lowered_without_a_reading_and_raised);
  RUN_TEST(test_noise_around_the_level);
  RUN_TEST(test_a_few_steps_beside_the_level);
  RUN_TEST(test_the_level_in_32_bits);
  RUN_TEST(test_a_raised_balance_in_32_bits);
  return UNITY_END();
}
