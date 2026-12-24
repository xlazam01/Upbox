// SPDX-License-Identifier: GPL-3.0-or-later
// The inside air, and the temperature and supply of the MCU (#342). `:40#` itself is tested in test_session.
#include <unity.h>

#include <initializer_list>

#include "../support/fake_inside_air.h"
#include "upbox/adc.h"
#include "upbox/mcu.h"

using namespace upbox;

void setUp() {}
void tearDown() {}

struct Rig {
  FakeInsideAir sensor;
  InsideAirReader reader{sensor};
  std::uint32_t now = 0;
  int bus_ms = 0;
  InsideAir air{};
  bool read() { return reader.read(air); }
  void run(std::uint32_t ms, bool may_start = true) {
    for (; ms > 0; --ms) bus_ms += reader.poll(now++, may_start) ? 1 : 0;
  }
};

void test_the_inside_air_is_read_every_5_s() {
  Rig r;
  r.sensor.set(-15, 455);
  TEST_ASSERT_FALSE(r.read());
  r.run(30);
  TEST_ASSERT_TRUE(r.read());
  TEST_ASSERT_EQUAL_INT32(-15, r.air.temperature);
  TEST_ASSERT_EQUAL_INT32(455, r.air.humidity);
  r.sensor.set(505, 100);
  r.run(5050);
  TEST_ASSERT_TRUE(r.read());
  TEST_ASSERT_EQUAL_INT32(505, r.air.temperature);
  TEST_ASSERT_EQUAL_INT32(100, r.air.humidity);
  r.run(55000);
  TEST_ASSERT_INT_WITHIN(1, 12, r.sensor.measured);
}

// Commands wait while the bus is taken, so it must be free while the sensor measures.
void test_the_bus_is_free_while_the_sensor_measures() {
  Rig r;
  TEST_ASSERT_TRUE(r.reader.poll(0, true));  // the command
  TEST_ASSERT_TRUE(r.reader.on_bus());
  TEST_ASSERT_TRUE(r.reader.poll(1, false));
  for (std::uint32_t ms = 2; ms < 12; ++ms) {
    TEST_ASSERT_FALSE(r.reader.poll(ms, true));
    TEST_ASSERT_FALSE(r.reader.on_bus());
    TEST_ASSERT_EQUAL_INT(0, r.sensor.received);  // not before the 10 ms are over
  }
  TEST_ASSERT_TRUE(r.reader.poll(12, true));
  TEST_ASSERT_EQUAL_INT(1, r.sensor.received);
}

void test_a_missing_sensor_costs_no_time_and_comes_back() {
  Rig r;
  r.sensor.fitted = false;
  r.run(60000);
  TEST_ASSERT_FALSE(r.read());
  TEST_ASSERT_INT_WITHIN(1, 12, r.sensor.measured);
  TEST_ASSERT_LESS_THAN_INT(30, r.bus_ms);
  r.sensor.fitted = true;
  r.run(5050);
  TEST_ASSERT_TRUE(r.read());
  TEST_ASSERT_EQUAL_INT32(250, r.air.temperature);
}

// Out at every point of a cycle: no old value stays.
void test_a_sensor_that_fails_has_no_value() {
  for (std::uint32_t at = 0; at < 5100; at += 3) {
    Rig r;
    r.run(100 + at);
    TEST_ASSERT_TRUE(r.read());
    r.sensor.fitted = false;
    r.run(5050);
    TEST_ASSERT_FALSE(r.read());
  }
}

void test_a_garbled_reading_is_not_shown() {
  Rig r;
  r.run(50);
  r.sensor.garbled = true;  // the humidity only
  r.sensor.set(600, 100);
  r.run(5050);
  TEST_ASSERT_FALSE(r.read());
}

void test_it_waits_for_the_bus() {
  Rig r;
  r.run(10000, false);
  TEST_ASSERT_EQUAL_INT(0, r.sensor.measured);
  r.run(30);
  TEST_ASSERT_TRUE(r.read());
}

void test_the_tick_wraps() {
  Rig r;
  r.now = 0xFFFFFFFFU - 7000;
  r.run(20000);
  TEST_ASSERT_TRUE(r.read());
  TEST_ASSERT_INT_WITHIN(1, 4, r.sensor.measured);
}

// 0.76 V at 30 °C and 2.5 mV/K, as 12-bit readings at 3.0 V
constexpr std::uint16_t kCal30 = 1037, kCal130 = 1378;

void test_mcu_temperature_at_the_factory_points() {
  std::int32_t t = 0;
  const auto uv = [](std::uint16_t code) { return static_cast<std::int32_t>(adc_reference_uv(code)); };
  TEST_ASSERT_TRUE(mcu_temperature(uv(kCal30), kCal30, kCal130, t));
  TEST_ASSERT_EQUAL_INT32(300, t);
  TEST_ASSERT_TRUE(mcu_temperature(uv(kCal130), kCal30, kCal130, t));
  TEST_ASSERT_EQUAL_INT32(1300, t);
  TEST_ASSERT_TRUE(mcu_temperature((uv(kCal30) + uv(kCal130)) / 2, kCal30, kCal130, t));
  TEST_ASSERT_EQUAL_INT32(800, t);
  TEST_ASSERT_TRUE(mcu_temperature(uv(kCal30) - (uv(kCal130) - uv(kCal30)) / 2, kCal30, kCal130, t));
  TEST_ASSERT_EQUAL_INT32(-200, t);
}

void test_mcu_temperature_over_the_adc_range() {
  std::int32_t t = 0, last = -100000;
  for (std::int32_t uv = 0; uv <= 3420000; uv += 100) {  // the highest +3V3 is 3.42 V
    TEST_ASSERT_TRUE(mcu_temperature(uv, kCal30, kCal130, t));
    TEST_ASSERT_TRUE(t >= last);
    last = t;
  }
  TEST_ASSERT_INT32_WITHIN(30, 10948, t);  // 300 + (3420000 - 759706) / 249.8: no overflow
}

// The second point is missing or wrong: the typical slope of the datasheet, 2.5 mV/K.
void test_mcu_temperature_with_one_factory_point() {
  const auto at30 = static_cast<std::int32_t>(adc_reference_uv(kCal30));
  for (const std::uint16_t second : {0, 1037, 1300, 1450, 0xFFFF}) {
    std::int32_t t = 0;
    TEST_ASSERT_TRUE(mcu_temperature(at30 + 25000, kCal30, second, t));
    TEST_ASSERT_EQUAL_INT32(400, t);
  }
}

void test_mcu_temperature_without_a_factory_point() {
  for (const std::uint16_t first : {0, 0xFFFF}) {
    std::int32_t t = 77;
    TEST_ASSERT_FALSE(mcu_temperature(800000, first, kCal130, t));
    TEST_ASSERT_EQUAL_INT32(77, t);
  }
}

void test_supply_from_the_reference() {
  constexpr std::uint32_t reference = adc_reference_uv(1638);  // 1.2 V
  constexpr std::uint32_t samples = 312 * 4;                   // the ring of the ADC scan
  TEST_ASSERT_EQUAL_INT32(3000, adc_supply_mv(1638 * samples, samples, reference));
  TEST_ASSERT_INT32_WITHIN(1, 3300, adc_supply_mv(1489 * samples, samples, reference));
  TEST_ASSERT_INT32_WITHIN(1, 1200, adc_supply_mv(4095 * samples, samples, reference));  // full range
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_the_inside_air_is_read_every_5_s);
  RUN_TEST(test_the_bus_is_free_while_the_sensor_measures);
  RUN_TEST(test_a_missing_sensor_costs_no_time_and_comes_back);
  RUN_TEST(test_a_sensor_that_fails_has_no_value);
  RUN_TEST(test_a_garbled_reading_is_not_shown);
  RUN_TEST(test_it_waits_for_the_bus);
  RUN_TEST(test_the_tick_wraps);
  RUN_TEST(test_mcu_temperature_at_the_factory_points);
  RUN_TEST(test_mcu_temperature_over_the_adc_range);
  RUN_TEST(test_mcu_temperature_with_one_factory_point);
  RUN_TEST(test_mcu_temperature_without_a_factory_point);
  RUN_TEST(test_supply_from_the_reference);
  return UNITY_END();
}
