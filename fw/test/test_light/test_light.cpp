// SPDX-License-Identifier: GPL-3.0-or-later
// The Light Output (FW-42, REQ-FP FP-07 and FP-14).
#include <unity.h>

#include "../support/fake_input.h"
#include "../support/fake_light.h"
#include "../support/fake_mcu.h"
#include "upbox/supply_reader.h"

using namespace upbox;
using State = LightOutput::State;
using Error = protocol::Error;
using Wire = FakeLight::Wire;

void setUp() {}
void tearDown() {}

// The INA226 shows the input as it was 4 ms ago.
struct FakeIna : Ina226Port {
  std::int32_t mv[5] = {12000, 12000, 12000, 12000, 12000};
  void step(std::int32_t now_mv) {
    for (int i = 0; i < 4; ++i) mv[i] = mv[i + 1];
    mv[4] = now_mv;
  }
  void start_read(std::uint8_t reg, std::uint8_t data[2]) override {
    const int value = reg == 2 ? mv[0] * 4 / 5 : 0;
    data[0] = static_cast<std::uint8_t>(value >> 8), data[1] = static_cast<std::uint8_t>(value);
  }
  void start_write(std::uint8_t, const std::uint8_t[2]) override {}
  State state() override { return State::kDone; }
};

// The input as the box sees it: measured every 100 ms by the real SupplyReader, but not while a save keeps the bus.
struct MeasuredInput : InputPort {
  FakeIna ina;
  SupplyReader reader{ina};
  bool measured = true;
  bool input(InputSample& s) const override { return measured && reader.sample(s); }
  bool shunt(ShuntReading& r) const override { return measured && reader.shunt(r); }
  bool inside_air(std::int32_t&) const override { return false; }
};

struct Rig {
  Settings settings;
  FakeLight port;
  MeasuredInput input;
  FakeMcu mcu;
  LightOutput light{port, settings, input, mcu};
  bool powered = true;  // HSWAP_PGD
  bool saving = false;
  std::int32_t behind = 0;  // so much lower is pin 2 than the input
  std::uint32_t now = 0xFFFFFF00;  // the clock wraps in every test

  explicit Rig(bool safe = false) {
    settings.set_value(Key::fp_fitted, 1);
    settings.set_value(Key::fp_light_max, 1500);
    light.start(safe);
    run(5);
  }
  bool seen() const { return powered && input.reader.input_seen(); }
  void step(bool may_start) {  // as src/main.cpp does it
    light.tick(seen());
    input.ina.step(port.rail + behind);
    for (int i = 0; i < 3; ++i) {
      if (input.reader.on_bus()) {
        input.reader.poll(now, false);
      } else if (!light.poll(now, may_start)) {
        input.reader.poll(now, may_start);
      }
    }
    ++now;
  }
  void run(int ms) {
    for (; ms > 0; --ms) {
      step(!saving);
      TEST_ASSERT_TRUE(port.mw() <= 605 || port.wire == Wire::kShorted);  // the setpoint and the reading are rounded
    }
  }
  Error set(int current) { return light.set(current, seen()); }
  void expect(State state, int set, int actual) {
    const LightOutput::Reading r = light.read();
    TEST_ASSERT_EQUAL_INT(static_cast<int>(state), static_cast<int>(r.state));
    TEST_ASSERT_EQUAL_INT(set, r.set);
    TEST_ASSERT_EQUAL_INT(actual, r.actual);
  }
  // Milliseconds until the sink is off, or `limit`.
  int dark_after(int limit) {  // the fault can come later
    int ms = 0;
    for (; ms < limit && port.code != 0; ++ms) run(1);
    return ms;
  }
};

#define SAME(a, b) TEST_ASSERT_EQUAL_INT(static_cast<int>(a), static_cast<int>(b))

void test_pin_voltage() {
  TEST_ASSERT_EQUAL_INT32(0, light_pin_mv(0));
  TEST_ASSERT_EQUAL_INT32(11999, light_pin_mv(1565217));
  TEST_ASSERT_EQUAL_INT32(27600, light_pin_mv(3600000));  // the whole range of the ADC
}

void test_power_cap() {
  TEST_ASSERT_EQUAL_INT32(1500, light_power_cap(0));
  TEST_ASSERT_EQUAL_INT32(1500, light_power_cap(4000));
  TEST_ASSERT_EQUAL_INT32(1499, light_power_cap(4001));
  TEST_ASSERT_EQUAL_INT32(659, light_power_cap(9100));  // 65.9 mA, as on the prototype
  for (std::int32_t mv = 4000; mv <= 27600; ++mv) TEST_ASSERT_TRUE(light_power_cap(mv) * mv <= 6000000);
}

void test_current_to_code() {
  const std::uint32_t scale = light_scale(4095, 47741, 1000, 3300);
  TEST_ASSERT_EQUAL_UINT16(0, light_code(0, scale, 4095));
  TEST_ASSERT_EQUAL_UINT16(3, light_code(1, scale, 4095));
  TEST_ASSERT_EQUAL_UINT16(26, light_code(10, scale, 4095));  // 1 mA: 20.95 mV
  TEST_ASSERT_EQUAL_UINT16(3899, light_code(1500, scale, 4095));
  // A sink that gives 10 % more gets less, and so does one on a higher supply.
  TEST_ASSERT_EQUAL_UINT16(3544, light_code(1500, light_scale(4095, 47741, 1100, 3300), 4095));
  TEST_ASSERT_EQUAL_UINT16(3574, light_code(1500, light_scale(4095, 47741, 1000, 3600), 4095));
  TEST_ASSERT_EQUAL_UINT16(4095, light_code(1500, light_scale(4095, 47741, 800, 2400), 4095));  // no overflow
}

void test_accuracy_at_every_current() {  // the rounding, over the gains and supplies of a board
  for (int gain : {930, 1000, 1090}) {
    for (int mv : {3200, 3301, 3400}) {
      const std::uint32_t scale = light_scale(4095, 47741, gain, mv);
      for (int current = 10; current <= 1400; ++current) {
        const double ma = light_code(current, scale, 4095) / 4095.0 * mv / 1000 * 47.741 * gain / 1000;
        TEST_ASSERT_FLOAT_WITHIN(0.022, current / 10.0, ma);  // 2 % of 1 mA
      }
    }
  }
}

// The PWM of the G0B0 has steps of 0.12 mA: half of one is 5.8 % of 1 mA, more than FP-07 allows.
void test_accuracy_with_the_pwm() {
  for (int mv = 3200; mv <= 3400; ++mv) {
    const std::uint32_t scale = light_scale(1500, 53030, 1000, mv);
    for (int current = 1; current <= 1400; ++current) {
      const double ma = light_code(current, scale, 1500) / 1500.0 * mv / 1000 * 53.030;
      TEST_ASSERT_FLOAT_WITHIN(0.063, current / 10.0, ma);
    }
  }
  Rig r;
  r.port.full = 1500, r.port.ua = 53030;
  r.port.led_mv = 9500, r.port.ohm = 0;
  r.set(1500);
  r.run(400);
  r.expect(State::kOn, 1500, 1500);
  TEST_ASSERT_FLOAT_WITHIN(0.1, 150, r.port.ma());
}

void test_off_until_commanded() {
  Rig r;
  r.run(5000);
  r.expect(State::kOff, 0, 0);
  TEST_ASSERT_EQUAL_INT(0, r.port.switches);
  TEST_ASSERT_EQUAL_UINT16(0, r.port.code);
}

void test_the_light_comes_on_when_its_supply_is_up() {
  Rig r;
  r.port.busy = 3;
  SAME(Error::kNone, r.set(100));
  r.run(200);
  r.expect(State::kOff, 100, 0);
  TEST_ASSERT_TRUE(r.port.on);
  r.run(100);
  r.expect(State::kOn, 100, 100);
  TEST_ASSERT_FLOAT_WITHIN(0.03, 10, r.port.ma());
  TEST_ASSERT_FALSE(r.port.sank_without_supply);
  SAME(Error::kNone, r.set(0));
  TEST_ASSERT_EQUAL_UINT16(0, r.port.code);  // at once
  r.expect(State::kOff, 0, 0);
  r.run(10);
  TEST_ASSERT_FALSE(r.port.on);
}

void test_a_new_current_counts_at_once() {
  Rig r;
  r.set(100);
  r.run(300);
  for (int current : {500, 20, 1, 300}) {
    r.set(current);
    r.run(1);
    r.expect(State::kOn, current, current);
  }
  TEST_ASSERT_EQUAL_INT(1, r.port.switches);
}

void test_off_and_on_while_the_supply_switches() {
  Rig r;
  r.port.busy = 5;
  r.set(100);
  r.run(2);
  r.set(0);
  r.run(3);
  r.set(200);
  r.run(400);
  r.expect(State::kOn, 200, 200);
  r.set(0);
  r.run(2);
  r.set(50);  // the supply goes off now, and comes again
  r.run(400);
  r.expect(State::kOn, 50, 50);
  TEST_ASSERT_FALSE(r.port.sank_without_supply);
}

void test_the_power_cap_limits_and_is_reported() {
  Rig r;
  r.set(1000);
  r.run(300);
  SAME(State::kLimited, r.light.read().state);
  const int first = r.light.read().actual;
  TEST_ASSERT_INT_WITHIN(5, 631, first);  // 9.5 V on pin 3 with the LEDs dark
  r.run(5000);
  const int settled = r.light.read().actual;
  TEST_ASSERT_INT_WITHIN(7, 657, settled);  // and 9.1 V with them on
  r.run(5000);
  r.expect(State::kLimited, 1000, settled);
}

void test_a_panel_with_a_high_voltage_is_not_limited() {
  Rig r;
  r.port.led_mv = 9500;
  r.port.ohm = 0;
  r.set(1500);
  r.run(300);
  r.expect(State::kOn, 1500, 1500);
  TEST_ASSERT_FLOAT_WITHIN(0.1, 150, r.port.ma());
}

void test_the_cap_follows_the_input_voltage() {
  Rig r;
  r.set(1000);
  r.run(5000);
  const int at_12 = r.light.read().actual;
  r.port.rail = 13000;
  r.light.tick(true);
  TEST_ASSERT_TRUE(r.light.read().actual < at_12);  // in the same millisecond
  TEST_ASSERT_TRUE(r.port.mw() <= 605);
  r.run(100);
  r.port.rail = 12000;
  r.run(500);
  TEST_ASSERT_TRUE(r.light.read().actual < at_12 - 20);
  r.run(3000);
  TEST_ASSERT_INT_WITHIN(7, at_12, r.light.read().actual);
}

void test_a_limited_light_does_not_flicker_with_the_12_v() {
  Rig r;
  r.set(1000);
  r.run(3000);
  int changes = 0;
  std::uint16_t before = r.port.code;
  for (int i = 0; i < 10000; ++i) {
    r.port.rail = i / 50 % 2 == 0 ? 11700 : 12000;  // a strap at 10 Hz
    r.run(1);
    if (i > 2000 && r.port.code != before) ++changes;
    before = r.port.code;
  }
  TEST_ASSERT_EQUAL_INT(0, changes);
}

void test_the_setting_limits() {
  Rig r;
  r.settings.set_value(Key::fp_light_max, 300);
  SAME(Error::kBadParameter, r.set(301));
  SAME(Error::kBadParameter, r.set(-1));
  SAME(Error::kNone, r.set(300));
  r.run(300);
  r.settings.set_value(Key::fp_light_max, 100);
  r.run(1);
  r.expect(State::kLimited, 300, 100);
  r.settings.set_value(Key::fp_light_max, 400);
  r.run(1100);
  r.expect(State::kOn, 300, 300);
}

void test_calibration() {
  Rig r;
  r.port.led_mv = 9000;
  r.port.gain = 1.04;
  r.set(1000);
  r.run(300);
  TEST_ASSERT_FLOAT_WITHIN(0.2, 104, r.port.ma());
  r.settings.set_value(Key::cal_light, 1040);
  r.run(2);
  TEST_ASSERT_FLOAT_WITHIN(0.1, 100, r.port.ma());
  r.expect(State::kOn, 1000, 1000);
}

void test_a_weak_sink_tells_what_it_reaches() {
  Rig r;
  r.port.led_mv = 9500;
  r.port.gain = 0.93;
  r.settings.set_value(Key::cal_light, 930);
  r.set(1500);
  r.run(300);
  TEST_ASSERT_INT_WITHIN(3, 4095, r.port.code);  // rounded down to 0.1 mA
  r.expect(State::kLimited, 1500, 1465);
  TEST_ASSERT_FLOAT_WITHIN(0.1, 146.5, r.port.ma());
}

void test_the_supply_of_the_mcu_is_followed_but_not_its_noise() {
  Rig r;
  r.set(100);
  r.run(300);
  const std::uint16_t code = r.port.code;
  for (int i = 0; i < 1000; ++i) {
    r.mcu.mv = 3301 + i % 15 - 7;
    r.run(1);
    TEST_ASSERT_EQUAL_UINT16(code, r.port.code);
  }
  r.mcu.mv = 3201;
  r.port.vdda = 3.201;
  r.run(101);
  TEST_ASSERT_FLOAT_WITHIN(0.03, 10, r.port.ma());
}

void test_a_short_is_cut_and_latched() {
  for (int current : {1, 100, 1500}) {
    Rig r;
    r.port.led_mv = 9000;
    r.set(current);
    r.run(1000);
    r.expect(State::kOn, current, current);
    r.port.wire = Wire::kShorted;
    TEST_ASSERT_EQUAL_INT(2, r.dark_after(100));
    r.expect(State::kOff, current, 0);
    for (int ms = 0; ms < 260; ++ms) {
      r.run(1);
      TEST_ASSERT_EQUAL_UINT16(0, r.port.code);
    }
    r.expect(State::kFault, 0, 0);
    TEST_ASSERT_TRUE(r.light.faulty());
    r.run(5);
    TEST_ASSERT_FALSE(r.port.on);
    r.port.wire = Wire::kPanel;
    r.run(60000);
    r.expect(State::kFault, 0, 0);
    TEST_ASSERT_EQUAL_UINT16(0, r.port.code);

    SAME(Error::kLatchedFault, r.set(100));
    SAME(Error::kNone, r.set(0));
    r.expect(State::kFault, 0, 0);
    r.light.clear();
    r.run(1000);
    r.expect(State::kOff, 0, 0);
    TEST_ASSERT_FALSE(r.port.on);
    r.set(100);
    r.run(300);
    r.expect(State::kOn, 100, 100);
  }
}

void test_switched_on_into_a_short() {
  Rig r;
  r.port.wire = Wire::kShorted;
  r.set(1500);
  for (int ms = 0; ms < 600; ++ms) {
    r.run(1);
    TEST_ASSERT_EQUAL_UINT16(0, r.port.code);
  }
  r.expect(State::kFault, 0, 0);
}

// The input is measured every 100 ms only.
void test_a_jump_of_the_12_v_is_no_short() {
  for (int phase = 0; phase < 102; ++phase) {
    Rig r;
    r.set(1000);
    r.run(3000 + phase);
    r.port.rail = 13800;
    r.run(400);
    TEST_ASSERT_FALSE(r.light.faulty());
    SAME(State::kLimited, r.light.read().state);
    r.port.wire = Wire::kShorted;  // the next one is judged like the first
    TEST_ASSERT_EQUAL_INT(2, r.dark_after(100));
    r.run(260);
    r.expect(State::kFault, 0, 0);
  }
}

void test_two_jumps_are_no_short() {
  for (int phase = 0; phase < 102; phase += 3) {
    for (int gap = 5; gap <= 400; gap += 5) {
      Rig r;
      r.port.rail = 11500;
      r.run(150 + phase);
      r.set(100);
      r.run(400);
      for (int mv : {13200, 15000}) {
        r.port.rail = mv;
        r.run(gap);
      }
      r.run(700);
      r.expect(State::kOn, 100, 100);
    }
  }
}

void test_a_jump_during_a_save_is_no_short() {
  for (int save : {60, 120, 180, 500}) {
    for (int phase = 0; phase < 102; ++phase) {
      Rig r;
      r.set(100);
      r.run(400 + phase);
      r.saving = true;
      r.port.rail = 13800;
      r.run(save);
      r.saving = false;
      r.run(400);
      r.expect(State::kOn, 100, 100);
    }
  }
}

void test_a_short_during_a_save_is_a_fault() {
  for (Wire wire : {Wire::kShorted, Wire::kGround}) {
    Rig r;
    r.set(100);
    r.run(400);
    r.saving = true;
    r.port.wire = wire;
    TEST_ASSERT_LESS_OR_EQUAL_INT(5, r.dark_after(100));
    r.run(500);
    r.expect(State::kOff, 100, 0);
    r.saving = false;
    r.run(130);
    r.expect(State::kFault, 0, 0);
    TEST_ASSERT_FALSE(r.port.on);
  }
}

// It does not go on for ever, and a short that is there is still found.
void test_a_12_v_that_jumps_all_the_time() {
  for (int half : {20, 50, 70, 130, 260}) {
    Rig r;
    r.set(100);
    r.run(400);
    for (int i = 0; i < 10000; ++i) {
      r.port.rail = i / half % 2 == 0 ? 14500 : 12000;
      r.run(1);
      TEST_ASSERT_FALSE(r.light.faulty());
    }
    r.expect(State::kOff, 0, 0);
    r.port.rail = 12000;
    r.run(1000);
    TEST_ASSERT_EQUAL_UINT16(0, r.port.code);
    SAME(Error::kNone, r.set(100));  // it was no fault
    r.run(400);
    r.expect(State::kOn, 100, 100);
  }
}

void test_a_short_while_a_strap_moves_the_12_v() {
  for (int phase = 0; phase < 102; ++phase) {
    Rig r;
    r.set(100);
    r.run(400 + phase);
    r.port.wire = Wire::kShorted;
    for (int i = 0; i < 1000; ++i) {
      r.port.rail = i / 50 % 2 == 0 ? 11300 : 12000;
      r.run(1);
      if (i > 5 && i < 250) TEST_ASSERT_EQUAL_UINT16(0, r.port.code);
    }
    r.expect(State::kFault, 0, 0);
  }
}

// Now and then a jump, for hours: each is forgotten after 10 s of light.
void test_single_jumps_do_not_add_up() {
  Rig r;
  r.set(100);
  r.run(400);
  for (int i = 0; i < 20; ++i) {
    r.port.rail = i % 2 == 0 ? 14500 : 12000;
    r.run(10500);
    r.expect(State::kOn, 100, 100);
  }
}

void test_a_doubt_ends_with_the_light() {
  Rig r;
  r.set(100);
  r.run(300);
  r.port.wire = Wire::kShorted;
  r.run(5);
  r.set(0);
  r.port.wire = Wire::kPanel;
  r.run(1000);
  r.expect(State::kOff, 0, 0);
  r.set(100);
  r.run(300);
  r.port.rail = 13800;
  r.run(5);
  r.expect(State::kOff, 100, 0);  // a new doubt, not a fault
  TEST_ASSERT_FALSE(r.light.faulty());
}

// Pin 3 goes from 2 to 12 V behind 13 kOhm and 110 nF. The reading is 3 % low and that of the input 1 % high.
void test_the_filter_on_pin_3_leaves_time_for_the_cut() {
  struct Slow : FakeLight {
    double mv = 2000;
    bool sense_uv(std::int32_t& uv) override {
      uv = static_cast<std::int32_t>(mv * 0.97 * 3000 / 23);
      return true;
    }
  } port;
  Rig r;
  r.port.rail = 12120;
  r.run(200);
  LightOutput light(port, r.settings, r.input, r.mcu);
  light.start(false);
  light.set(1500, true);
  for (int i = 0; i < 400; ++i) r.run(1), light.tick(true), light.poll(r.now, true);
  TEST_ASSERT_TRUE(port.code > 0);
  int ms = 0;
  while (port.code > 0 && ms < 100) {
    for (int i = 0; i < 100; ++i) port.mv += (12000 - port.mv) * 0.01 / 1.43;
    ++ms;
    light.tick(true);
  }
  TEST_ASSERT_LESS_OR_EQUAL_INT(7, ms);  // then 2.5 ms for the setpoint to fall
}

void test_no_panel_or_a_grounded_cathode() {
  for (Wire wire : {Wire::kOpen, Wire::kGround}) {
    Rig r;
    r.port.wire = wire;
    r.set(100);
    r.run(400);
    r.expect(State::kFault, 0, 0);
    TEST_ASSERT_FALSE(r.port.on);

    Rig s;
    s.set(100);
    s.run(1000);
    s.port.wire = wire;
    TEST_ASSERT_EQUAL_INT(5, s.dark_after(100));
    s.run(3);
    TEST_ASSERT_FALSE(s.port.on);  // the current that no sink limits
    s.expect(State::kOff, 100, 0);
    s.run(130);
    s.expect(State::kFault, 0, 0);
  }
}

// FP-08: 9.5 V panel, 11 V input. Pin 3 is at 1.5 V, or 1.3 V behind the eFuse and the cable.
void test_the_highest_panel_at_the_lowest_input_is_no_missing_panel() {
  for (int current : {1, 10, 100, 1500}) {
    Rig r;
    r.port.rail = 11000;
    r.port.led_mv = 9700;
    r.port.ohm = 0;
    r.set(current);
    r.run(5000);
    r.expect(State::kOn, current, current);
  }
}

void test_a_limited_panel_is_no_missing_panel() {
  for (int led_mv = 2500; led_mv <= 9700; led_mv += 400) {
    Rig r;
    r.port.rail = 11000;
    r.port.led_mv = led_mv;
    r.port.ohm = 0;
    r.set(1500);
    r.run(5000);
    TEST_ASSERT_FALSE(r.light.faulty());
    if (led_mv < 6000) SAME(State::kLimited, r.light.read().state);
  }
}

// Beyond FP-08: the LEDs leave the sink too little voltage to hold the current, which looks like no panel.
void test_a_panel_that_needs_too_much_voltage() {
  Rig r;
  r.port.rail = 11000;
  r.port.led_mv = 9500;
  r.port.ohm = 10;
  r.set(500);
  r.run(1000);
  r.expect(State::kOn, 500, 500);
  r.set(1500);
  r.run(150);
  r.expect(State::kFault, 0, 0);
  r.light.clear();
  r.set(500);
  r.run(1000);
  r.expect(State::kOn, 500, 500);
}

void test_the_rise_of_the_supply_is_no_missing_panel() {
  for (int current : {1, 1500}) {
    Rig r;
    r.port.rail = 11000;
    r.port.led_mv = 9500;
    r.port.ohm = 0;
    r.port.rail = 0;
    r.behind = 11000;
    r.set(current);
    while (!r.port.on) r.run(1);
    for (int ms = 0; ms < 200; ++ms) {  // the slowest start of the eFuse (FP-06)
      r.port.rail = 11000 * ms / 200;
      r.behind = 11000 - r.port.rail;
      r.run(1);
      TEST_ASSERT_FALSE(r.light.faulty());
      TEST_ASSERT_EQUAL_UINT16(0, r.port.code);
    }
    r.port.rail = 11000;
    r.behind = 0;
    r.run(1000);
    r.expect(State::kOn, current, current);
  }
}

void test_one_odd_reading_is_no_short() {
  Rig r;
  r.set(100);
  r.run(300);
  for (int i = 0; i < 1000; ++i) {
    r.port.wire = i % 2 == 0 ? Wire::kShorted : Wire::kPanel;
    r.run(1);
  }
  SAME(State::kOn, r.light.read().state);
}

void test_a_loss_of_12_v_switches_off_for_good() {
  Rig r;
  r.set(100);
  r.run(300);
  r.powered = false;
  r.run(1);
  TEST_ASSERT_EQUAL_UINT16(0, r.port.code);
  SAME(Error::kNotAvailable, r.set(100));
  SAME(Error::kNone, r.set(0));
  r.powered = true;
  r.run(5000);
  r.expect(State::kOff, 0, 0);
  TEST_ASSERT_FALSE(r.light.faulty());
  TEST_ASSERT_FALSE(r.port.on);
}

// The cable is pulled out, and the box stays on USB. It sees that 100 ms late, but pin 3 is near GND long before.
void test_a_loss_of_12_v_is_no_fault() {
  for (int led_mv : {2500, 9000}) {
    for (double mv_per_ms : {3.0, 30.0, 170.0, 1064.0, 6383.0, 12000.0}) {
      for (int phase = 0; phase < 102; ++phase) {
        Rig r;
        r.port.led_mv = led_mv;
        r.set(100);
        r.run(400 + phase);
        double mv = 12000;
        r.saving = phase % 5 == 0;
        for (int ms = 0; ms < 200 || mv > 0; ++ms) {
          mv = mv > mv_per_ms ? mv - mv_per_ms : 0;
          r.port.rail = static_cast<std::int32_t>(mv);
          if (ms == 180) r.saving = false;
          r.run(1);
          TEST_ASSERT_FALSE(r.light.faulty());
        }
        r.run(130);
        r.expect(State::kOff, 0, 0);
        r.port.rail = 12000;
        r.run(2000);
        r.expect(State::kOff, 0, 0);
        SAME(Error::kNone, r.set(100));
        r.run(400);
        r.expect(State::kOn, 100, 100);
      }
    }
  }
}

// Too brief for the INA226, but the hot-swap controller starts again and shows it on HSWAP_PGD.
void test_a_brief_loss_of_12_v_is_no_fault() {
  for (int phase = 0; phase < 102; ++phase) {
    Rig r;
    r.set(100);
    r.run(400 + phase);
    r.port.rail = 0;
    r.run(20);
    r.port.rail = 12000;
    r.powered = false;
    r.run(5);
    r.powered = true;
    r.run(2000);
    r.expect(State::kOff, 0, 0);
  }
}

// 10 V: maybe on its way down, but it stays.
void test_a_grounded_cathode_with_a_dead_expander() {
  Rig r;
  r.set(100);
  r.run(400);
  r.port.answers = false;
  r.port.wire = Wire::kGround;
  r.run(200);
  r.expect(State::kFault, 0, 0);
  r.port.answers = true;
  r.run(110);
  TEST_ASSERT_FALSE(r.port.on);
}

void test_no_panel_at_a_low_input() {
  Rig r;
  r.port.rail = 10000;
  r.run(150);
  r.port.wire = Wire::kOpen;
  r.set(100);
  r.run(1000);
  r.expect(State::kOff, 100, 0);
  TEST_ASSERT_FALSE(r.port.on);
  r.run(500);
  r.expect(State::kFault, 0, 0);
}

void test_a_doubt_without_measurements_ends() {
  Rig r;
  r.set(100);
  r.run(400);
  r.input.measured = false;
  r.port.wire = Wire::kShorted;
  r.run(2900);
  r.expect(State::kOff, 100, 0);
  r.run(200);
  r.expect(State::kOff, 0, 0);
  TEST_ASSERT_FALSE(r.port.on);
}

void test_without_a_panel_fitted() {
  Rig r;
  r.set(100);
  r.run(300);
  r.settings.set_value(Key::fp_fitted, 0);
  r.run(5);
  TEST_ASSERT_EQUAL_UINT16(0, r.port.code);
  TEST_ASSERT_FALSE(r.port.on);
  SAME(Error::kNotAvailable, r.set(100));
  SAME(Error::kNone, r.set(0));
  r.settings.set_value(Key::fp_fitted, 1);
  r.run(5000);
  r.expect(State::kOff, 0, 0);
}

void test_safe_mode() {
  Rig r(true);
  SAME(Error::kNotAvailable, r.set(100));
  SAME(Error::kNotAvailable, r.set(0));
  r.run(1000);
  TEST_ASSERT_EQUAL_INT(0, r.port.switches);
}

void test_an_expander_that_does_not_answer() {
  Rig r;
  r.port.answers = false;
  r.set(100);
  r.run(1000);
  r.expect(State::kOff, 100, 0);
  TEST_ASSERT_INT_WITHIN(2, 10, r.port.switches);
  r.port.answers = true;
  r.run(400);
  r.expect(State::kOn, 100, 100);
  // Not known whether it is off now, so it is tried until it answers.
  r.port.answers = false;
  r.set(0);
  r.run(500);
  TEST_ASSERT_TRUE(r.port.on);
  r.port.answers = true;
  r.run(105);
  TEST_ASSERT_FALSE(r.port.on);
}

void test_the_supply_waits_for_the_bus() {
  Rig r;
  r.set(100);
  r.saving = true;
  r.run(1000);
  TEST_ASSERT_EQUAL_INT(0, r.port.switches);
  r.saving = false;
  r.run(400);
  r.expect(State::kOn, 100, 100);
}

void test_without_measurements() {
  Rig r;
  r.mcu.supply_known = false;
  r.set(100);
  r.run(1000);
  r.expect(State::kOff, 100, 0);
  r.mcu.supply_known = true;
  r.input.measured = false;
  r.run(1000);
  r.expect(State::kOff, 100, 0);
  r.input.measured = true;
  r.run(200);
  r.expect(State::kOn, 100, 100);
  r.port.measured = false;
  r.run(9);
  r.expect(State::kOn, 100, 100);
  r.port.measured = true;
  r.run(1);
  r.port.measured = false;
  TEST_ASSERT_EQUAL_INT(10, r.dark_after(100));
  r.port.measured = true;
  r.run(1000);
  r.expect(State::kOff, 0, 0);
}

// Whatever happens in whatever order: it lights only after a command that nothing has ended since.
void test_the_light_never_comes_on_by_itself() {
  std::uint32_t seed = 7;
  const auto random = [&seed](std::uint32_t below) {
    seed = seed * 1664525 + 1013904223;
    return (seed >> 8) % below;
  };
  int lit = 0, faults = 0;
  for (int round = 0; round < 40; ++round) {
    Rig r;
    bool wanted = false;
    const auto step = [&] {
      const bool faulty = r.light.faulty();
      r.run(1);
      if (!r.powered || r.settings.value(Key::fp_fitted) == 0 || r.light.faulty()) wanted = false;
      if (r.light.faulty() && !faulty) ++faults;
      if (r.port.code > 0) {
        ++lit;
        TEST_ASSERT_TRUE(wanted);
        TEST_ASSERT_TRUE(r.port.on);
      }
    };
    for (int i = 0; i < 300; ++i) {
      switch (random(10)) {
        case 0: case 1: case 2: {
          const int current = static_cast<int>(random(1500)) + 1;
          if (r.set(current) == Error::kNone) wanted = true;
          break;
        }
        case 3: r.set(0), wanted = false; break;
        case 4: r.light.clear(); break;
        case 5: r.port.wire = static_cast<Wire>(random(4)); break;
        case 6: r.port.wire = Wire::kPanel; break;
        case 7: r.powered = random(3) != 0; break;
        case 8: r.settings.set_value(Key::fp_fitted, random(3) != 0); break;
        default: r.port.busy = static_cast<int>(random(5)); break;
      }
      for (int ms = static_cast<int>(random(400)); ms > 0; --ms) step();
    }
  }
  TEST_ASSERT_TRUE(lit > 10000 && faults > 20);
}

void test_every_lock_is_released() {
  Rig r;
  r.set(100), r.run(300), r.set(0), r.set(9999), r.light.clear(), r.light.stop();
  r.powered = false;
  r.set(100);
  r.light.read();
  TEST_ASSERT_EQUAL_INT(0, r.port.locks);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_pin_voltage);
  RUN_TEST(test_power_cap);
  RUN_TEST(test_current_to_code);
  RUN_TEST(test_accuracy_at_every_current);
  RUN_TEST(test_accuracy_with_the_pwm);
  RUN_TEST(test_off_until_commanded);
  RUN_TEST(test_the_light_comes_on_when_its_supply_is_up);
  RUN_TEST(test_a_new_current_counts_at_once);
  RUN_TEST(test_off_and_on_while_the_supply_switches);
  RUN_TEST(test_the_power_cap_limits_and_is_reported);
  RUN_TEST(test_a_panel_with_a_high_voltage_is_not_limited);
  RUN_TEST(test_the_cap_follows_the_input_voltage);
  RUN_TEST(test_a_limited_light_does_not_flicker_with_the_12_v);
  RUN_TEST(test_the_setting_limits);
  RUN_TEST(test_calibration);
  RUN_TEST(test_a_weak_sink_tells_what_it_reaches);
  RUN_TEST(test_the_supply_of_the_mcu_is_followed_but_not_its_noise);
  RUN_TEST(test_a_short_is_cut_and_latched);
  RUN_TEST(test_switched_on_into_a_short);
  RUN_TEST(test_a_jump_of_the_12_v_is_no_short);
  RUN_TEST(test_two_jumps_are_no_short);
  RUN_TEST(test_a_jump_during_a_save_is_no_short);
  RUN_TEST(test_a_short_during_a_save_is_a_fault);
  RUN_TEST(test_a_12_v_that_jumps_all_the_time);
  RUN_TEST(test_a_short_while_a_strap_moves_the_12_v);
  RUN_TEST(test_single_jumps_do_not_add_up);
  RUN_TEST(test_a_doubt_ends_with_the_light);
  RUN_TEST(test_the_filter_on_pin_3_leaves_time_for_the_cut);
  RUN_TEST(test_no_panel_or_a_grounded_cathode);
  RUN_TEST(test_the_highest_panel_at_the_lowest_input_is_no_missing_panel);
  RUN_TEST(test_a_limited_panel_is_no_missing_panel);
  RUN_TEST(test_a_panel_that_needs_too_much_voltage);
  RUN_TEST(test_the_rise_of_the_supply_is_no_missing_panel);
  RUN_TEST(test_one_odd_reading_is_no_short);
  RUN_TEST(test_a_loss_of_12_v_switches_off_for_good);
  RUN_TEST(test_a_loss_of_12_v_is_no_fault);
  RUN_TEST(test_a_brief_loss_of_12_v_is_no_fault);
  RUN_TEST(test_a_grounded_cathode_with_a_dead_expander);
  RUN_TEST(test_no_panel_at_a_low_input);
  RUN_TEST(test_a_doubt_without_measurements_ends);
  RUN_TEST(test_without_a_panel_fitted);
  RUN_TEST(test_safe_mode);
  RUN_TEST(test_an_expander_that_does_not_answer);
  RUN_TEST(test_the_supply_waits_for_the_bus);
  RUN_TEST(test_without_measurements);
  RUN_TEST(test_the_light_never_comes_on_by_itself);
  RUN_TEST(test_every_lock_is_released);
  return UNITY_END();
}
