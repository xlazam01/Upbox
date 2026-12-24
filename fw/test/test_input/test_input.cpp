// SPDX-License-Identifier: GPL-3.0-or-later
// Input voltage and current from the INA226, with calibration and temperature correction (FW-15).
#include <unity.h>

#include <initializer_list>

#include "../support/fake_input.h"

using namespace upbox;

void setUp() {}
void tearDown() {}

constexpr InputCalibration kDefault{10000, 0, 250};

void test_voltage() {
  TEST_ASSERT_EQUAL_INT32(0, input_mv(0));
  TEST_ASSERT_EQUAL_INT32(1, input_mv(1));
  TEST_ASSERT_EQUAL_INT32(12000, input_mv(9600));
  TEST_ASSERT_EQUAL_INT32(40958, input_mv(0x7FFF));  // the register has 15 bits
}

void test_current_without_correction() {
  TEST_ASSERT_EQUAL_INT32(0, input_ma(0, kDefault, 250));
  TEST_ASSERT_EQUAL_INT32(1, input_ma(1, kDefault, 250));
  TEST_ASSERT_EQUAL_INT32(1000, input_ma(968, kDefault, 250));  // 2.42 mV on 2.42 mOhm
  TEST_ASSERT_EQUAL_INT32(15000, input_ma(14520, kDefault, 250));
  TEST_ASSERT_EQUAL_INT32(33850, input_ma(32767, kDefault, 250));  // full scale, 81.92 mV
}

void test_an_offset_below_zero_is_no_current() {
  TEST_ASSERT_EQUAL_INT32(0, input_ma(-7, kDefault, 250));  // -17 uV, seen on the prototype
  TEST_ASSERT_EQUAL_INT32(0, input_ma(-32768, {11000, 10000, -400}, 1300));
}

void test_gain() {
  TEST_ASSERT_EQUAL_INT32(4500, input_ma(4840, {9000, 0, 250}, 250));
  TEST_ASSERT_EQUAL_INT32(5001, input_ma(4840, {10001, 0, 250}, 250));  // one step is 0.01 %
  TEST_ASSERT_EQUAL_INT32(5500, input_ma(4840, {11000, 0, 250}, 250));
}

// The shunt voltage falls by 0.43 % over 35 K (REQ-IP, open point 15), so the reading is raised.
void test_warm_copper_raises_the_reading() {
  TEST_ASSERT_EQUAL_INT32(10043, input_ma(9680, kDefault, 600));
  TEST_ASSERT_EQUAL_INT32(10000, input_ma(9680, kDefault, 250));
  TEST_ASSERT_EQUAL_INT32(9945, input_ma(9680, kDefault, -200));   // a cold night, 45 K colder
  TEST_ASSERT_EQUAL_INT32(10000, input_ma(9680, {10000, 0, 600}, 600));  // calibrated warm
  TEST_ASSERT_EQUAL_INT32(10079, input_ma(9680, {10000, 0, -400}, 250));
}

// A current that falls in the sensed shunt as the copper solve says comes out right.
void test_the_correction_cancels_the_drift() {
  for (std::int32_t air = -200; air <= 700; air += 50) {
    for (const int amps : {3, 5, 8, 11, 15}) {
      const double kelvin = air / 10.0 - 25.0;
      const double bits = amps * 2.42e-3 * (1 - 1.22e-4 * kelvin) / 2.5e-6;
      const std::int32_t ma = input_ma(static_cast<std::int16_t>(bits + 0.5), kDefault, air);
      TEST_ASSERT_INT32_WITHIN(2, amps * 1000, ma);
    }
  }
}

void test_self_heating_follows_the_square_of_the_current() {
  constexpr InputCalibration heated{10000, 200, 250};  // 0.2 K/A²
  TEST_ASSERT_EQUAL_INT32(5003, input_ma(4840, heated, 250));    // 5 K: 0.061 %
  TEST_ASSERT_EQUAL_INT32(10024, input_ma(9680, heated, 250));   // 20 K: 0.244 %
  TEST_ASSERT_EQUAL_INT32(15082, input_ma(14520, heated, 250));  // 45 K: 0.549 %
  TEST_ASSERT_EQUAL_INT32(10000, input_ma(9680, {10000, 200, 450}, 250));  // `cal.in.temp` includes it
}

void test_the_largest_values_do_not_overflow() {
  // 37234 mA after the gain; the copper is held at 150 °C, 190 K above the calibration: +2.318 %.
  TEST_ASSERT_EQUAL_INT32(38098, input_ma(32767, {11000, 10000, -400}, 1300));
  // 140 K colder: -1.708 %.
  TEST_ASSERT_EQUAL_INT32(36599, input_ma(32767, {11000, 0, 1000}, -400));
}

void test_inside_air() {
  std::int32_t t = 0;
  const std::uint8_t low[] = {0x00, 0x00, 0x81};
  TEST_ASSERT_TRUE(sht40_temperature(low, t));
  TEST_ASSERT_EQUAL_INT32(-450, t);
  const std::uint8_t datasheet[] = {0xBE, 0xEF, 0x92};  // the checksum example of the datasheet
  TEST_ASSERT_TRUE(sht40_temperature(datasheet, t));
  TEST_ASSERT_EQUAL_INT32(855, t);
  const std::uint8_t high[] = {0xFF, 0xFF, 0xAC};
  TEST_ASSERT_TRUE(sht40_temperature(high, t));
  TEST_ASSERT_EQUAL_INT32(1300, t);
  const std::uint8_t broken[] = {0xBE, 0xEE, 0x92};
  t = 77;
  TEST_ASSERT_FALSE(sht40_temperature(broken, t));
  TEST_ASSERT_EQUAL_INT32(77, t);
  const std::uint8_t no_answer[] = {0xFF, 0xFF, 0xFF};
  TEST_ASSERT_FALSE(sht40_temperature(no_answer, t));
}

struct Meter {
  Settings settings;
  FakeInput port;
  InputMeter meter{port, settings};
  std::int32_t mv = -1, ma = -1;
  bool read() { return meter.read(mv, ma); }
};

void test_meter_uses_the_settings() {
  Meter m;
  m.port.sample = {9680, 9600};
  TEST_ASSERT_TRUE(m.read());
  TEST_ASSERT_EQUAL_INT32(12000, m.mv);
  TEST_ASSERT_EQUAL_INT32(10000, m.ma);
  m.settings.set_value(Key::cal_in_gain, 10100);
  m.read();
  TEST_ASSERT_EQUAL_INT32(10100, m.ma);
  m.settings.set_value(Key::cal_in_gain, 10000);
  m.settings.set_value(Key::cal_in_heat, 200);
  m.read();
  TEST_ASSERT_EQUAL_INT32(10024, m.ma);
  m.settings.set_value(Key::cal_in_temp, 450);
  m.read();
  TEST_ASSERT_EQUAL_INT32(10000, m.ma);
}

void test_meter_without_the_inside_air() {
  Meter m;
  m.port.sample = {9680, 9600};
  m.port.air = 600;
  m.read();
  TEST_ASSERT_EQUAL_INT32(10043, m.ma);
  m.port.air_known = false;
  TEST_ASSERT_TRUE(m.read());
  TEST_ASSERT_EQUAL_INT32(10000, m.ma);  // no correction for the air
  m.settings.set_value(Key::cal_in_heat, 200);
  m.read();
  TEST_ASSERT_EQUAL_INT32(10024, m.ma);  // still one for the current
}

void test_meter_without_a_measurement() {
  Meter m;
  m.port.measured = false;
  TEST_ASSERT_FALSE(m.read());
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_voltage);
  RUN_TEST(test_current_without_correction);
  RUN_TEST(test_an_offset_below_zero_is_no_current);
  RUN_TEST(test_gain);
  RUN_TEST(test_warm_copper_raises_the_reading);
  RUN_TEST(test_the_correction_cancels_the_drift);
  RUN_TEST(test_self_heating_follows_the_square_of_the_current);
  RUN_TEST(test_the_largest_values_do_not_overflow);
  RUN_TEST(test_inside_air);
  RUN_TEST(test_meter_uses_the_settings);
  RUN_TEST(test_meter_without_the_inside_air);
  RUN_TEST(test_meter_without_a_measurement);
  return UNITY_END();
}
