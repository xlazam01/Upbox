// SPDX-License-Identifier: GPL-3.0-or-later
// The short forms that the 1 ms interrupt uses instead of divisions and products in 64 bits (#458): each gives the same
// result as the long form, to the last uV, and follows a changed setting in the same millisecond.
#include <unity.h>

#include <cstdio>
#include <initializer_list>

#include "../support/fake_dew.h"
#include "../support/fake_outputs.h"
#include "upbox/adc.h"
#include "upbox/dew_channels.h"
#include "upbox/power_outputs.h"

using namespace upbox;

void setUp() {}
void tearDown() {}

// Every trip level up to 6 A with every gain.
void test_the_limits_are_those_of_overload() {
  std::int32_t highest = 0;
  long wrong = 0;
  for (std::int32_t trip_ma = 200; trip_ma <= 6000; ++trip_ma) {
    for (std::int32_t gain = 800; gain <= 1200; ++gain) {
      for (const int tenths : {11, 15, 20}) {
        const std::int32_t limit = overload_uv(gain, trip_ma, tenths);
        if (overload(limit, gain, trip_ma, tenths) || !overload(limit + 1, gain, trip_ma, tenths)) ++wrong;
        if (limit > highest) highest = limit;
      }
    }
  }
  TEST_ASSERT_EQUAL_INT32(0, wrong);
  TEST_ASSERT_EQUAL_INT32(1520270, highest);          // 6 A, 2 times, gain 0.8
  TEST_ASSERT_TRUE(6000ULL * 15 * 46875 < 1ULL << 32);  // the largest product in it
}

void check_ratio(std::uint32_t reference_sum, std::uint32_t reference_uv, std::uint32_t sum) {
  const std::int32_t exact = adc_uv(sum, reference_sum, reference_uv);
  if (AdcRatio(reference_sum, reference_uv).uv(sum) == exact) return;
  char text[80];
  std::snprintf(text, sizeof text, "%u * %u / %u", static_cast<unsigned>(sum), static_cast<unsigned>(reference_uv),
                static_cast<unsigned>(reference_sum));
  TEST_FAIL_MESSAGE(text);
}

void test_a_voltage_without_64_bits() {
  constexpr std::uint32_t kLeast = 4096 * kAdcNewest, kMost = 16380 * kAdcNewest;
  const std::uint32_t references[] = {1, 1000, 1000000, 1182000, 1212000, 1240000, (1U << 21) - 1};  // uV
  // 0, one step, full range, and the places where the quotient goes up by one.
  for (const std::uint32_t uv : references) {
    for (std::uint32_t r = kLeast; r <= kMost; r += r < kLeast + 50 || r > kMost - 50 ? 1 : 97) {
      for (const std::uint32_t sum : std::initializer_list<std::uint32_t>{0, 1, 2, kAdcNewest, r - 1, r, r + 1, kMost - 1, kMost}) {
        if (sum <= kMost) check_ratio(r, uv, sum);
      }
    }
  }
  std::uint32_t x = 458;
  const auto next = [&x](std::uint32_t below) {
    x ^= x << 13, x ^= x >> 17, x ^= x << 5;
    return x % below;
  };
  for (int i = 0; i < 2000000; ++i) check_ratio(kLeast + next(kMost - kLeast + 1), 1180000 + next(65000), next(kMost + 1));
  // Outside the range of the short form: a reference that is too low or too high, and no reference voltage.
  for (const std::uint32_t r : {1U, 100U, kLeast - 1, kMost + 1}) check_ratio(r, 1212000, 60000);
  check_ratio(kLeast, 1U << 21, kMost);
  check_ratio(kLeast, 0, kMost);
}

constexpr std::int32_t uv_of(std::int32_t ma) { return static_cast<std::int32_t>(std::int64_t{ma} * 15000 / 148) + 1; }

struct Outputs {
  Settings settings;
  FakeOutputs port;
  PowerOutputs outputs{port, settings};
  std::uint32_t now = 0;
  Outputs() {
    settings.set_value(Key::po_2_boot, 1);
    for (std::int32_t& uv : port.uv) uv = 0;
    outputs.start();
    run(1000);
  }
  void run(int ms) {
    for (; ms > 0; --ms) outputs.tick(now++, true, true);
  }
  int off_after(int limit) {
    for (int ms = 1; ms <= limit; ++ms) {
      run(1);
      if ((port.on & 2) == 0) return ms;
    }
    return -1;
  }
};

// 4.4 A is above 1.5 times 2.9 A and below 1.5 times 3 A.
void test_a_power_output_follows_its_setting_in_every_millisecond() {
  Outputs b;
  b.port.uv[1] = uv_of(4400);
  for (int i = 0; i < 1000; ++i) {
    b.settings.set_value(Key::po_2_trip_ma, i % 10 == 9 ? 3000 : 2900);  // one millisecond in ten is not above
    b.run(1);
  }
  TEST_ASSERT_EQUAL_HEX8(3, b.port.on);
  b.settings.set_value(Key::po_2_trip_ma, 2900);  // the last of the loop had 3000
  TEST_ASSERT_EQUAL_INT(10, b.off_after(100));
}

void test_a_power_output_follows_its_gain_in_every_millisecond() {
  Outputs b;
  b.port.uv[1] = uv_of(4400);
  for (int i = 0; i < 1000; ++i) {
    b.settings.set_value(Key::cal_po_2, i % 10 == 9 ? 1000 : 1050);
    b.run(1);
  }
  TEST_ASSERT_EQUAL_HEX8(3, b.port.on);
  b.settings.set_value(Key::cal_po_2, 1050);
  TEST_ASSERT_EQUAL_INT(10, b.off_after(100));
}

void test_a_dew_channel_follows_its_setting_and_gain() {
  for (const Key key : {Key::dew_1_trip_ma, Key::cal_dew_1}) {
    const bool trip = key == Key::dew_1_trip_ma;
    const std::int32_t below = trip ? 1500 : 1000, above = trip ? 1400 : 1100;
    Settings settings;
    FakeDew port;
    DewChannels dew(port, settings);
    std::uint32_t now = 0;
    dew.start(false);
    const auto run = [&](int ms) {
      for (; ms > 0; --ms) dew.tick(now++, true);
    };
    run(1100);
    port.load(1, 2200);  // 1.5 times 1.5 A is 2.25 A
    TEST_ASSERT_TRUE(dew.set(1, DewChannels::Mode::kManual, 100, true) == protocol::Error::kNone);
    run(100);
    for (int i = 0; i < 1000; ++i) {
      settings.set_value(key, i % 10 == 9 ? below : above);
      run(1);
    }
    TEST_ASSERT_EQUAL_HEX8(0, dew.latched());
    settings.set_value(key, above);
    run(9);
    TEST_ASSERT_EQUAL_HEX8(0, dew.latched());
    run(1);
    TEST_ASSERT_EQUAL_HEX8(1, dew.latched());
  }
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_the_limits_are_those_of_overload);
  RUN_TEST(test_a_voltage_without_64_bits);
  RUN_TEST(test_a_power_output_follows_its_setting_in_every_millisecond);
  RUN_TEST(test_a_power_output_follows_its_gain_in_every_millisecond);
  RUN_TEST(test_a_dew_channel_follows_its_setting_and_gain);
  return UNITY_END();
}
