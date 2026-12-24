// SPDX-License-Identifier: GPL-3.0-or-later
// The Dew Probes: NTC conversion, open and shorted probes (#341).
#include <unity.h>

#include <cmath>
#include <initializer_list>

#include "../support/fake_probes.h"

using namespace upbox;

void setUp() {}
void tearDown() {}

constexpr std::int32_t kNone = 9999;

std::int32_t read(const ProbeSample& s) {
  std::int32_t t = kNone;
  return probe_temperature(s, t) ? t : kNone;
}
std::int32_t steady(int code) {
  const auto c = static_cast<std::uint16_t>(code);
  return read({c, c, c});
}

// Four times the 12-bit codes that `python hw/calc/sensors.py` prints for -20 and 30 °C, and half scale for 25 °C.
void test_values_of_the_calculation() {
  TEST_ASSERT_EQUAL_INT32(250, steady(8192));
  TEST_ASSERT_INT32_WITHIN(1, 300, steady(4 * 1825));
  TEST_ASSERT_INT32_WITHIN(1, -200, steady(4 * 3741));
}

// Every temperature, against the formula of the NTC in double.
void test_the_whole_range() {
  for (int t = -400; t <= 1250; ++t) {
    const double r = std::exp(3950 * (1 / (t / 10.0 + 273.15) - 1 / 298.15));
    const long code = std::lround(16384 * r / (r + 1));
    TEST_ASSERT_INT32_WITHIN(1, t, steady(static_cast<int>(code)));
  }
}

void test_the_ends_of_the_range() {
  TEST_ASSERT_EQUAL_INT32(1250, steady(568));
  TEST_ASSERT_EQUAL_INT32(kNone, steady(567));
  TEST_ASSERT_EQUAL_INT32(-400, steady(15986));
  TEST_ASSERT_EQUAL_INT32(kNone, steady(15987));
}

void test_open_and_shorted() {
  for (const int code : {0, 1, 4 * 8, 4 * 19}) TEST_ASSERT_EQUAL_INT32(kNone, steady(code));  // 8 to 19: bench 9.5
  for (const int code : {4 * 4090, 16380, 16383, 16384}) TEST_ASSERT_EQUAL_INT32(kNone, steady(code));
}

// The mean alone would be a temperature here.
void test_a_probe_that_is_plugged_in_or_out_has_none() {
  TEST_ASSERT_EQUAL_INT32(kNone, read({12000, 8192, 16370}));
  TEST_ASSERT_EQUAL_INT32(kNone, read({4000, 40, 8192}));
  TEST_ASSERT_EQUAL_INT32(kNone, read({8192, 0, 16380}));
  TEST_ASSERT_EQUAL_INT32(250, read({8192, 8150, 8240}));  // noise
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_values_of_the_calculation);
  RUN_TEST(test_the_whole_range);
  RUN_TEST(test_the_ends_of_the_range);
  RUN_TEST(test_open_and_shorted);
  RUN_TEST(test_a_probe_that_is_plugged_in_or_out_has_none);
  return UNITY_END();
}
