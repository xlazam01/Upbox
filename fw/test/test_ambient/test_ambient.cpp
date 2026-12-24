// SPDX-License-Identifier: GPL-3.0-or-later
// The Ambient Sensor: conversion, dew point, and plugging in and out (#340).
#include <unity.h>

#include <cmath>
#include <initializer_list>

#include "../support/fake_ambient.h"

using namespace upbox;

void setUp() {}
void tearDown() {}

void test_temperature() {
  std::int32_t t = 0;
  const std::uint8_t low[] = {0x00, 0x00, 0x81};
  TEST_ASSERT_TRUE(sht40::temperature(low, t));
  TEST_ASSERT_EQUAL_INT32(-450, t);
  const std::uint8_t datasheet[] = {0xBE, 0xEF, 0x92};  // the checksum example of the datasheet
  TEST_ASSERT_TRUE(sht40::temperature(datasheet, t));
  TEST_ASSERT_EQUAL_INT32(855, t);
  const std::uint8_t high[] = {0xFF, 0xFF, 0xAC};
  TEST_ASSERT_TRUE(sht40::temperature(high, t));
  TEST_ASSERT_EQUAL_INT32(1300, t);
}

void test_humidity_is_cut_to_0_to_100() {
  std::int32_t rh = -1;
  const std::uint8_t low[] = {0x00, 0x00, 0x81};  // -6 %
  TEST_ASSERT_TRUE(sht40::humidity(low, rh));
  TEST_ASSERT_EQUAL_INT32(0, rh);
  const std::uint8_t datasheet[] = {0xBE, 0xEF, 0x92};
  TEST_ASSERT_TRUE(sht40::humidity(datasheet, rh));
  TEST_ASSERT_EQUAL_INT32(872, rh);
  const std::uint8_t high[] = {0xFF, 0xFF, 0xAC};  // 119 %
  TEST_ASSERT_TRUE(sht40::humidity(high, rh));
  TEST_ASSERT_EQUAL_INT32(1000, rh);
}

void test_a_wrong_checksum_changes_nothing() {
  for (const std::uint8_t last : {0x92, 0xFF}) {
    const std::uint8_t broken[] = {static_cast<std::uint8_t>(last == 0xFF ? 0xFF : 0xBE),
                                   static_cast<std::uint8_t>(last == 0xFF ? 0xFF : 0xEE), last};
    std::int32_t v = 77;
    TEST_ASSERT_FALSE(sht40::temperature(broken, v));
    TEST_ASSERT_FALSE(sht40::humidity(broken, v));
    TEST_ASSERT_EQUAL_INT32(77, v);
  }
}

// Values worked out by hand from the Magnus formula; 25 °C at 50 % is 13.9 °C in any table.
void test_dew_point() {
  TEST_ASSERT_EQUAL_INT32(139, dew_point(250, 500));
  TEST_ASSERT_EQUAL_INT32(28, dew_point(48, 870));
  TEST_ASSERT_EQUAL_INT32(-278, dew_point(-200, 500));
  TEST_ASSERT_EQUAL_INT32(0, dew_point(0, 1000));
}

void test_dew_point_of_saturated_air_is_its_temperature() {
  for (std::int32_t t = -450; t <= 1300; ++t) TEST_ASSERT_EQUAL_INT32(t, dew_point(t, 1000));
}

void test_dew_point_against_the_formula_in_double() {
  for (std::int32_t t = -450; t <= 1300; t += 7) {
    for (std::int32_t rh = 1; rh <= 1000; ++rh) {
      const double c = t / 10.0;
      const double g = std::log(rh / 1000.0) + 17.62 * c / (243.12 + c);
      TEST_ASSERT_INT32_WITHIN(1, std::lround(2431.2 * g / (17.62 - g)), dew_point(t, rh));
    }
  }
}

void test_dry_air() {
  TEST_ASSERT_EQUAL_INT32(dew_point(250, 1), dew_point(250, 0));
  TEST_ASSERT_LESS_THAN_INT32(-500, dew_point(250, 0));
  TEST_ASSERT_GREATER_THAN_INT32(-1100, dew_point(-450, 0));
}

struct Rig {
  FakeAmbient sensor;
  AmbientReader reader{sensor};
  std::uint32_t now = 0;
  int bus_ms = 0;  // on the internal bus
  AirReading air{};
  bool read() { return reader.read(air); }
  void run(std::uint32_t ms, bool may_start = true) {
    for (; ms > 0; --ms) bus_ms += reader.poll(now++, may_start) ? 1 : 0;
  }
};

void test_a_sensor_is_switched_on_and_read() {
  Rig r;
  TEST_ASSERT_FALSE(r.read());
  r.run(50);
  TEST_ASSERT_TRUE(r.read());
  TEST_ASSERT_INT32_WITHIN(1, 200, r.air.temperature);
  TEST_ASSERT_INT32_WITHIN(1, 500, r.air.humidity);
  TEST_ASSERT_EQUAL_INT32(dew_point(r.air.temperature, r.air.humidity), r.air.dew_point);
  r.sensor.set(-50, 900);
  r.run(5050);
  r.read();
  TEST_ASSERT_INT32_WITHIN(1, -50, r.air.temperature);
  TEST_ASSERT_EQUAL_INT(1, r.sensor.switched);  // the internal bus is left alone while it works
}

void test_an_unplugged_sensor_is_gone_within_60_s_and_comes_back() {
  // Out at every point of a cycle.
  for (std::uint32_t at = 0; at < 5100; at += 3) {
    Rig r;
    r.run(100 + at);
    TEST_ASSERT_TRUE(r.read());
    r.sensor.plugged = false;
    r.run(9000);
    TEST_ASSERT_TRUE(r.read());  // a bad reading or two do not show
    r.run(6100);
    TEST_ASSERT_FALSE(r.read());
    r.run(1000 + at);
    r.sensor.plugged = true;
    r.sensor.set(300, 400);
    r.run(5100);
    TEST_ASSERT_TRUE(r.read());
    TEST_ASSERT_INT32_WITHIN(1, 300, r.air.temperature);  // not the old one
  }
}

void test_a_missing_sensor_is_retried_every_5_s() {
  Rig r;
  r.sensor.plugged = false;
  r.run(60000);
  TEST_ASSERT_INT_WITHIN(1, 12, r.sensor.measured);
  TEST_ASSERT_EQUAL_INT(r.sensor.measured, r.sensor.switched);  // its supply too, in case the expander lost it
  TEST_ASSERT_LESS_THAN_INT(30, r.bus_ms);
}

void test_a_garbled_reading_is_not_shown() {
  Rig r;
  r.run(50);
  r.sensor.garbled = true;
  r.sensor.set(400, 100);
  r.run(5100);
  TEST_ASSERT_TRUE(r.read());
  TEST_ASSERT_INT32_WITHIN(1, 200, r.air.temperature);
  r.run(15000);
  TEST_ASSERT_FALSE(r.read());
}

// The driver ends a transfer that hangs. Even without that the reading must not stay for ever.
void test_an_old_reading_goes_while_the_bus_hangs() {
  Rig r;
  r.run(50);
  r.sensor.hangs = true;
  r.run(15000);
  TEST_ASSERT_FALSE(r.read());
  TEST_ASSERT_LESS_THAN_INT(5, r.bus_ms);  // that is its own bus: the internal one stays free
}

void test_it_waits_for_the_internal_bus_only_to_switch_on() {
  Rig r;
  r.run(20000, false);
  TEST_ASSERT_EQUAL_INT(0, r.sensor.switched);
  r.reader.poll(r.now++, true);
  r.run(50, false);
  TEST_ASSERT_TRUE(r.read());
  r.sensor.set(100, 500);
  r.run(5100, false);
  r.read();
  TEST_ASSERT_INT32_WITHIN(1, 100, r.air.temperature);
}

void test_without_the_expander_there_is_no_sensor() {
  Rig r;
  r.sensor.expander = false;
  r.run(20000);
  TEST_ASSERT_FALSE(r.read());
  TEST_ASSERT_EQUAL_INT(0, r.sensor.measured);
  r.sensor.expander = true;
  r.run(5100);
  TEST_ASSERT_TRUE(r.read());
}

void test_the_tick_wraps() {
  Rig r;
  r.now = 0xFFFFFFFFU - 7000;
  r.run(20000);
  TEST_ASSERT_TRUE(r.read());
  r.sensor.plugged = false;
  r.run(15100);
  TEST_ASSERT_FALSE(r.read());
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_temperature);
  RUN_TEST(test_humidity_is_cut_to_0_to_100);
  RUN_TEST(test_a_wrong_checksum_changes_nothing);
  RUN_TEST(test_dew_point);
  RUN_TEST(test_dew_point_of_saturated_air_is_its_temperature);
  RUN_TEST(test_dew_point_against_the_formula_in_double);
  RUN_TEST(test_dry_air);
  RUN_TEST(test_a_sensor_is_switched_on_and_read);
  RUN_TEST(test_an_unplugged_sensor_is_gone_within_60_s_and_comes_back);
  RUN_TEST(test_a_missing_sensor_is_retried_every_5_s);
  RUN_TEST(test_a_garbled_reading_is_not_shown);
  RUN_TEST(test_an_old_reading_goes_while_the_bus_hangs);
  RUN_TEST(test_it_waits_for_the_internal_bus_only_to_switch_on);
  RUN_TEST(test_without_the_expander_there_is_no_sensor);
  RUN_TEST(test_the_tick_wraps);
  return UNITY_END();
}
