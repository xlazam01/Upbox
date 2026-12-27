// SPDX-License-Identifier: GPL-3.0-or-later
// Input voltage and current from the INA226, with calibration and temperature correction (FW-15).
#include <unity.h>

#include <initializer_list>

#include "../support/fake_input.h"
#include "upbox/supply_reader.h"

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

// The INA226 on the bus. Every transfer takes 1 ms.
struct FakeIna226 : Ina226Port {
  std::uint16_t bus = 9600, shunt = 968;
  bool bus_fails = false, shunt_fails = false;
  int reads = 0;
  bool busy = false, failed = false;
  void start_read(std::uint8_t reg, std::uint8_t data[2]) override {
    ++reads;
    busy = true;
    failed = reg == 1 ? shunt_fails : bus_fails;
    const std::uint16_t value = reg == 1 ? shunt : bus;
    if (failed) return;
    data[0] = static_cast<std::uint8_t>(value >> 8);
    data[1] = static_cast<std::uint8_t>(value);
  }
  std::uint16_t config = 0;
  int writes = 0;
  void start_write(std::uint8_t reg, const std::uint8_t data[2]) override {
    ++writes;
    busy = true;
    failed = bus_fails;
    if (!failed && reg == 0) config = static_cast<std::uint16_t>(data[0] << 8 | data[1]);
  }
  State state() override {
    if (busy) {
      busy = false;
      return State::kBusy;
    }
    return failed ? State::kFailed : State::kDone;
  }
};

struct Reading {
  FakeIna226 chip;
  SupplyReader reader{chip};
  std::uint32_t now = 0;
  InputSample s{};
  void run(int ms, bool may_start = true) {
    for (; ms > 0; --ms) reader.poll(now++, may_start);
  }
};

void test_supply_is_read_every_100_ms() {
  Reading r;
  TEST_ASSERT_FALSE(r.reader.input_seen());
  TEST_ASSERT_FALSE(r.reader.sample(r.s));
  r.run(10);
  TEST_ASSERT_TRUE(r.reader.input_seen());
  TEST_ASSERT_TRUE(r.reader.sample(r.s));
  TEST_ASSERT_EQUAL_INT(9600, r.s.bus);
  TEST_ASSERT_EQUAL_INT(968, r.s.shunt);
  TEST_ASSERT_UINT32_WITHIN(2, 3, r.s.at_ms);  // after its settings
  r.chip.shunt = 0xFFF9;  // -7
  r.run(110);
  r.reader.sample(r.s);
  TEST_ASSERT_UINT32_WITHIN(4, 106, r.s.at_ms);  // when the reading began
  TEST_ASSERT_EQUAL_INT(-7, r.s.shunt);
  r.chip.bus = 7199;  // 8.999 V
  r.run(110);
  TEST_ASSERT_FALSE(r.reader.input_seen());
  r.chip.bus = 7200;
  r.run(110);
  TEST_ASSERT_TRUE(r.reader.input_seen());
}

// A conversion of 0.33 ms, and 0.14 ms for the voltage, so that a reading shows one millisecond.
void test_the_ina226_gets_its_settings() {
  Reading r;
  r.run(1000);
  TEST_ASSERT_EQUAL_HEX16(0x4017, r.chip.config);
  TEST_ASSERT_EQUAL_INT(1, r.chip.writes);
  r.chip.bus_fails = true;
  r.run(1000);
  r.chip.bus_fails = false;
  r.chip.config = 0x4127;  // it lost its supply
  r.run(3000);
  TEST_ASSERT_EQUAL_HEX16(0x4017, r.chip.config);
  TEST_ASSERT_TRUE(r.reader.input_seen());
  Reading silent;
  silent.chip.bus_fails = true;
  silent.run(10000);
  TEST_ASSERT_EQUAL_INT(0, silent.chip.reads);
  TEST_ASSERT_EQUAL_INT(4, silent.chip.writes);  // every 3 s
  TEST_ASSERT_FALSE(silent.reader.input_seen());
}

// Between the measurements. This bus needs a millisecond for each transfer, so it is every third one here.
void test_the_current_is_read_all_the_time() {
  Reading r;
  ShuntReading c{};
  TEST_ASSERT_FALSE(r.reader.shunt(c));
  int readings = 0;
  std::uint32_t last = 0;
  for (int i = 0; i < 5000; ++i) {
    r.chip.shunt = static_cast<std::uint16_t>(r.now);
    r.run(1);
    if (!r.reader.shunt(c) || c.at_ms == last) continue;
    if (last != 0) TEST_ASSERT_LESS_OR_EQUAL_UINT32(5, c.at_ms - last);
    TEST_ASSERT_UINT32_WITHIN(2, c.at_ms, static_cast<std::uint32_t>(c.value));  // its own value, not an older one
    last = c.at_ms;
    ++readings;
  }
  TEST_ASSERT_GREATER_THAN_INT(1600, readings);
}

void test_the_current_alone_changes_no_measurement() {
  Reading r;
  r.run(10);
  r.reader.sample(r.s);
  const std::uint32_t at = r.s.at_ms;
  r.chip.shunt = 5000;
  r.run(60);
  r.reader.sample(r.s);
  TEST_ASSERT_EQUAL_INT(968, r.s.shunt);
  TEST_ASSERT_EQUAL_UINT32(at, r.s.at_ms);
  ShuntReading c{};
  TEST_ASSERT_TRUE(r.reader.shunt(c));
  TEST_ASSERT_EQUAL_INT(5000, c.value);
  r.chip.shunt_fails = true;
  r.chip.shunt = 6000;
  r.run(20);
  TEST_ASSERT_TRUE(r.reader.shunt(c));  // the last good one, as old as it is
  TEST_ASSERT_EQUAL_INT(5000, c.value);
  TEST_ASSERT_TRUE(r.reader.sample(r.s));
  TEST_ASSERT_TRUE(r.reader.input_seen());
}

void test_without_12_v_the_current_is_not_read_alone() {
  Reading r;
  r.chip.bus = 0;
  r.run(1000);
  TEST_ASSERT_LESS_OR_EQUAL_INT(20, r.chip.reads);  // ten measurements
}

void test_supply_waits_for_the_bus() {
  Reading r;
  r.run(500, false);
  TEST_ASSERT_EQUAL_INT(0, r.chip.reads);
  TEST_ASSERT_EQUAL_INT(0, r.chip.writes);
  while (r.chip.reads == 0 && r.now < 520) r.run(1);
  TEST_ASSERT_TRUE(r.reader.on_bus());
  r.run(5, false);  // what it began, it finishes
  TEST_ASSERT_TRUE(r.reader.sample(r.s));
  TEST_ASSERT_EQUAL_INT(2, r.chip.reads);
}

// 12 V goes away right after a shunt read failed.
void test_a_failed_shunt_read_does_not_keep_12_v() {
  Reading r;
  r.run(10);
  r.chip.shunt_fails = true;
  r.run(110);
  TEST_ASSERT_FALSE(r.reader.sample(r.s));
  TEST_ASSERT_TRUE(r.reader.input_seen());  // the voltage was read
  r.chip.bus = 0;
  r.run(110);
  TEST_ASSERT_FALSE(r.reader.input_seen());
}

// A gap in the flag would count as a loss of 12 V (FW-10).
void test_failed_shunt_reads_are_no_loss_of_12_v() {
  Reading r;
  r.run(10);
  r.chip.shunt_fails = true;
  for (int i = 0; i < 1000; ++i) {
    r.run(1);
    TEST_ASSERT_TRUE(r.reader.input_seen());
  }
  r.chip.shunt_fails = false;
  r.run(110);
  TEST_ASSERT_TRUE(r.reader.sample(r.s));
}

void test_a_failed_voltage_read_clears_all_and_is_retried_after_3_s() {
  Reading r;
  r.run(10);
  r.chip.bus_fails = true;
  r.run(110);
  TEST_ASSERT_FALSE(r.reader.input_seen());
  TEST_ASSERT_FALSE(r.reader.sample(r.s));
  r.chip.bus_fails = false;
  r.run(2800);
  TEST_ASSERT_FALSE(r.reader.input_seen());
  r.run(300);
  TEST_ASSERT_TRUE(r.reader.input_seen());
  TEST_ASSERT_TRUE(r.reader.sample(r.s));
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
  RUN_TEST(test_meter_uses_the_settings);
  RUN_TEST(test_meter_without_the_inside_air);
  RUN_TEST(test_meter_without_a_measurement);
  RUN_TEST(test_supply_is_read_every_100_ms);
  RUN_TEST(test_the_ina226_gets_its_settings);
  RUN_TEST(test_the_current_is_read_all_the_time);
  RUN_TEST(test_the_current_alone_changes_no_measurement);
  RUN_TEST(test_without_12_v_the_current_is_not_read_alone);
  RUN_TEST(test_supply_waits_for_the_bus);
  RUN_TEST(test_a_failed_shunt_read_does_not_keep_12_v);
  RUN_TEST(test_failed_shunt_reads_are_no_loss_of_12_v);
  RUN_TEST(test_a_failed_voltage_read_clears_all_and_is_retried_after_3_s);
  return UNITY_END();
}
