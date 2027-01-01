// SPDX-License-Identifier: GPL-3.0-or-later
// The part of the main loop that the box and the simulator share.
#include <unity.h>

#include <cstdio>
#include <memory>
#include <string>

#include "../support/fake_ambient.h"
#include "../support/fake_board.h"
#include "../support/fake_dew.h"
#include "../support/fake_eeprom.h"
#include "../support/fake_fan.h"
#include "../support/fake_input.h"
#include "../support/fake_input_switch.h"
#include "../support/fake_inside_air.h"
#include "../support/fake_leds.h"
#include "../support/fake_light.h"
#include "../support/fake_mcu.h"
#include "../support/fake_motors.h"
#include "../support/fake_outputs.h"
#include "../support/fake_probes.h"
#include "../support/fake_servo.h"
#include "../../sim/home_switches.h"
#include "../../sim/step_timer.h"
#include "upbox/adc.h"
#include "upbox/control.h"
#include "upbox/profile.h"

using namespace upbox;

void setUp() {}
void tearDown() {}

struct FakeHost : HostPort {
  std::string bytes;
  bool begun = false;
  bool present = true;
  std::size_t space = 1024;
  bool session_begun() override {
    const bool b = begun;
    begun = false;
    return b;
  }
  bool connected() const override { return present; }
  std::size_t room() override { return space; }
  int read() override {
    if (bytes.empty()) return -1;
    const int b = static_cast<unsigned char>(bytes[0]);
    bytes.erase(0, 1);
    return b;
  }
};

struct Rig {
  FakeEeprom& eeprom;
  FakeOutputs own_switches;
  FakeOutputs& switches;
  FakeBoard board;
  FakeHost host;
  FakeDew own_dew;
  FakeDew& dew;
  FakeLight light;
  FakePanelSupply panel_supply;
  FakeServo servo;
  FakeMotors motors;
  sim::StepTimer steps{motors};
  sim::HomeSwitches home_switches;
  FakeFan fan;
  FakeLeds leds;
  FakeInputSwitch input_switch;
  FakeInput input;
  FakeAmbient sensor;
  AmbientReader ambient{sensor};
  FakeProbes probes;
  FakeInsideAir air_sensor;
  InsideAirReader inside_air{air_sensor};
  FakeMcu mcu;
  Control control{eeprom, switches, dew, light, panel_supply, servo, motors, motors, steps, home_switches, fan, leds, input_switch, input, ambient, probes, inside_air, mcu, host, board};
  std::uint32_t now = 0;

  explicit Rig(FakeEeprom& e, bool safe = false) : Rig(e, own_switches, safe) {}
  Rig(FakeEeprom& e, FakeOutputs& s, bool safe = false) : Rig(e, s, own_dew, safe) {}
  Rig(FakeEeprom& e, FakeOutputs& s, FakeDew& d, bool safe = false) : eeprom(e), switches(s), dew(d) {
    input.clock = &now;
    board.safe = safe;
    control.start();
  }
  std::string ask(const std::string& s) {
    board.sent.clear();
    host.bytes += s;
    do {
      control.poll(now, true);
      control.tick(now);
      control.poll_light(now, control.bus_idle());
      control.poll_motors(now, control.bus_idle());
      control.poll_fan(now, control.bus_idle());
      control.poll_leds(now, control.bus_idle());
      ++now;
    } while (!control.bus_idle() || !host.bytes.empty());
    return board.sent;
  }
  void run(std::uint32_t ms) {
    for (; ms > 0; --ms) {
      fan.step(board.power);
      motors.step(board.power);
      control.tick(now);
      control.poll_light(now, true);
      control.poll_motors(now, true);
      control.poll_fan(now, true);
      control.poll_leds(now, true);
      ++now;
    }
  }
  // Milliseconds until the switch of `output` is off, or on, or `limit`.
  std::uint32_t off_after(int output, std::uint32_t limit) { return changes_after(output, 0, limit); }
  std::uint32_t on_after(int output, std::uint32_t limit) { return changes_after(output, 1, limit); }
  std::uint32_t changes_after(int output, int to, std::uint32_t limit) {
    std::uint32_t ms = 0;
    for (; ms < limit && (switches.on >> (output - 1) & 1) != to; ++ms) run(1);
    return ms;
  }
  void load(int output, std::int32_t ma) { switches.uv[output - 1] = static_cast<std::int32_t>(std::int64_t{ma} * 15000 / 148) + 1; }
};

void test_settings_survive_a_restart() {
  FakeEeprom e;
  {
    Rig r(e);
    TEST_ASSERT_EQUAL_STRING("OK#OK#", (r.ask(":32#"), r.ask(":52,box.name,Shed#:23#")).c_str());
  }
  Rig r(e);
  r.ask(":32#");
  TEST_ASSERT_EQUAL_STRING("Shed#", r.ask(":51,box.name#").c_str());
}

void test_safe_mode_does_not_read_the_eeprom() {
  FakeEeprom e;
  {
    Rig r(e);
    r.ask(":32#:52,box.name,Shed#:23#");
  }
  Rig r(e, true);
  r.ask(":32#");
  TEST_ASSERT_EQUAL_STRING("#", r.ask(":51,box.name#").c_str());
}

void test_commands_wait_for_the_bus_and_for_room() {
  FakeEeprom e;
  Rig r(e);
  r.host.bytes = ":25#";
  r.control.poll(0, false);
  r.host.space = sizeof(Reply) - 1;
  r.control.poll(1, true);
  TEST_ASSERT_EQUAL_STRING("", r.board.sent.c_str());
  r.host.space = sizeof(Reply);
  r.control.poll(2, true);
  TEST_ASSERT_EQUAL_STRING("OK#", r.board.sent.c_str());
}

void test_a_new_host_is_seen_while_the_bus_is_taken() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#");
  r.host.begun = true;
  r.control.poll(100, false);
  TEST_ASSERT_FALSE(r.host.begun);
  TEST_ASSERT_EQUAL_STRING("ERR,16#", r.ask(":33#").c_str());
}

// With 12 V the box runs on without its cable, and no Host opens the port to tell.
void test_a_pulled_cable_ends_a_profile_load() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#");
  r.board.sent.clear();
  r.host.bytes = ":54,Rig,1#:52,po.2.name,Camera#:55,00000000#:57#";
  while (!r.host.bytes.empty()) r.control.poll(r.now++, true);
  const std::string crc_before = r.board.sent.substr(r.board.sent.find("F,,,") + 4, 8);
  // the CRC of this load, from a second box
  FakeEeprom other;
  Rig s(other);
  s.ask(":32#:52,po.2.name,Camera#");
  const std::string crc = s.ask(":57#").substr(4, 8);
  TEST_ASSERT_TRUE(crc != crc_before);

  r.host.bytes = ":55," + crc + "#";
  while (r.control.bus_idle()) r.control.poll(r.now++, true);
  for (int i = 0; i < 20; ++i) r.control.poll(r.now++, true);
  TEST_ASSERT_FALSE(r.control.bus_idle());
  r.host.present = false;
  while (!r.control.bus_idle()) r.control.poll(r.now++, true);
  r.host.present = true;
  TEST_ASSERT_EQUAL_STRING(("F,,," + crc_before + ",0,1#").c_str(), r.ask(":57#").c_str());
  Rig next(e);
  next.ask(":32#");
  TEST_ASSERT_EQUAL_STRING(("F,,," + crc_before + ",0,1#").c_str(), next.ask(":57#").c_str());
}

#define ASK(rig, command, expected) \
  TEST_ASSERT_EQUAL_STRING_MESSAGE(expected, (rig).ask(command).c_str(), std::string(command).c_str())

void test_outputs_switch() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#");
  ASK(r, ":60#", "P,3,1,,0,0,0,0#");
  ASK(r, ":61,2,1#", "OK#");
  ASK(r, ":61 3,1#", "OK#");
  TEST_ASSERT_EQUAL_HEX8(7, r.switches.on);
  ASK(r, ":60#", "P,3,1,,1,,1,#");
  ASK(r, ":612,0#", "OK#");
  ASK(r, ":61,2,0#", "OK#");  // already off
  TEST_ASSERT_EQUAL_HEX8(5, r.switches.on);
  ASK(r, ":60#", "P,3,1,,0,0,1,#");
}

void test_adc_sums_to_voltage() {
  // The whole ring at VDDA = 3.3 V. The reference has 1.2 V: 1638 at 3.0 V, 1489 at 3.3 V.
  constexpr std::uint32_t n = upbox::kAdcScans * upbox::kAdcSamples;
  constexpr std::uint32_t reference = upbox::adc_reference_uv(1638);
  TEST_ASSERT_EQUAL_UINT32(1200000, reference);
  TEST_ASSERT_EQUAL_UINT32(3000000, upbox::adc_reference_uv(4095));  // the largest reading
  TEST_ASSERT_EQUAL_INT32(0, upbox::adc_uv(0, 1489 * n, reference));
  TEST_ASSERT_INT32_WITHIN(1000, 500000, upbox::adc_uv(620 * n, 1489 * n, reference));
  TEST_ASSERT_INT32_WITHIN(2000, 3300000, upbox::adc_uv(4095 * n, 1489 * n, reference));
  // The same voltage at another VDDA, 3.0 V
  TEST_ASSERT_INT32_WITHIN(1000, 500000, upbox::adc_uv(682 * n, 1638 * n, reference));
}

void test_sense_voltage_to_current() {
  // 1.5 kOhm and 14800:1, so 9.8667 mA per mV
  TEST_ASSERT_EQUAL_INT32(0, upbox::load_ma(0, 1000));
  TEST_ASSERT_EQUAL_INT32(0, upbox::load_ma(50, 1000));
  TEST_ASSERT_EQUAL_INT32(1, upbox::load_ma(51, 1000));
  TEST_ASSERT_EQUAL_INT32(1000, upbox::load_ma(101351, 1000));
  TEST_ASSERT_EQUAL_INT32(5000, upbox::load_ma(506757, 1000));
  TEST_ASSERT_EQUAL_INT32(4000, upbox::load_ma(506757, 800));
  TEST_ASSERT_EQUAL_INT32(6000, upbox::load_ma(506757, 1200));
  TEST_ASSERT_EQUAL_INT32(39072, upbox::load_ma(3300000, 1200));  // the whole ADC range does not overflow
}

void test_output_currents() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#:61,2,1#");
  ASK(r, ":60#", "P,3,1,,1,,0,0#");  // not measured, but an output that is off has no current
  r.switches.uv[0] = 506757;
  r.switches.uv[1] = 0;
  r.switches.uv[2] = 3100000;  // a fault signal on an output that is off
  ASK(r, ":60#", "P,3,1,5000,1,0,0,0#");
  ASK(r, ":61,3,1#:60#", "OK#P,3,1,5000,1,0,1,#");  // on: the switch signals a fault, so the current is not known
  r.run(3);
  ASK(r, ":60#", "P,3,1,5000,1,0,3,0#");            // a moment later it is latched off
  r.switches.uv[2] = 1999999;
  r.ask(":62,3#");
  r.run(100);
  ASK(r, ":61,3,1#:60#", "OK#P,3,1,5000,1,0,1,19733#");
  r.board.power = false;
  ASK(r, ":60#", "P,3,4,,4,,4,#");
}

void test_each_output_has_its_own_gain() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#:61,2,1#:61,3,1#");
  for (std::int32_t& uv : r.switches.uv) uv = 101351;
  ASK(r, ":60#", "P,3,1,1000,1,1000,1,1000#");
  ASK(r, ":52,cal.po.1,950#:52,cal.po.2,1040#:52,cal.po.3,1200#", "OK#OK#OK#");
  ASK(r, ":60#", "P,3,1,950,1,1040,1,1200#");
}

void test_bad_switch_commands_change_nothing() {
  FakeEeprom e;
  Rig r(e);
  ASK(r, ":61,2,1#:60#", "ERR,16#ERR,16#");
  r.ask(":32#");
  for (const char* c : {":61#", ":61,2#", ":61,2,#", ":61,2,2#", ":61,2,10#", ":61,2,1,#", ":61,2,1,f#", ":61,2,1,F,#",
                        ":61,2,1,FF#", ":61,2,-1#", ":61,02,1#", ":61,0,1#", ":61,5,1#", ":61,1,0,G#", ":60,1#"}) {
    ASK(r, c, "ERR,7#");
  }
  ASK(r, ":61,4,1#", "ERR,19#");  // no Extension Module
  TEST_ASSERT_EQUAL_HEX8(1, r.switches.on);
}

void test_protected_output_needs_force() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#");
  ASK(r, ":61,1,0#", "ERR,18#");
  ASK(r, ":61,1,1#", "OK#");
  TEST_ASSERT_FALSE(r.switches.host_dropped);
  ASK(r, ":61,1,0,F#", "OK#");
  ASK(r, ":60#", "P,3,0,0,0,0,0,0#");
  ASK(r, ":61,1,1#", "OK#");
  ASK(r, ":52,po.1.protect,0#:61,1,0#", "OK#OK#");
  ASK(r, ":52,po.3.protect,1#:61,3,1#:61,3,0#", "OK#OK#ERR,18#");
  TEST_ASSERT_EQUAL_HEX8(4, r.switches.on);
}

void test_without_12_v() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#:61,2,1#");
  r.board.power = false;
  ASK(r, ":60#", "P,3,4,,4,,4,#");
  for (const char* c : {":61,2,1#", ":61,3,1#", ":61,1,1#", ":61,4,1#", ":61,4,0#", ":61,4,0,F#"}) ASK(r, c, "ERR,19#");
  ASK(r, ":61,1,0#", "ERR,18#");  // protected
  ASK(r, ":61,2,2#", "ERR,7#");
  TEST_ASSERT_EQUAL_HEX8(3, r.switches.on);
  r.board.power = true;
  ASK(r, ":60#", "P,3,1,,1,,0,0#");
}

void test_boot_state_after_a_power_on() {
  FakeEeprom e;
  FakeOutputs s;
  {
    Rig r(e, s);
    ASK(r, ":32#:52,po.2.boot,1#:23#", "UPBOX,BASE1,FW0.1.0,1,206B35645830,1A#OK#OK#");
    TEST_ASSERT_EQUAL_HEX8(1, s.on);  // a setting switches nothing
    ASK(r, ":61,3,1#:61,1,0,F#", "OK#OK#");
  }
  s.power_on();
  Rig r(e, s);
  TEST_ASSERT_EQUAL_HEX8(3, s.on);
}

void test_last_state_after_a_reset() {
  FakeEeprom e;
  FakeOutputs s;
  {
    Rig r(e, s);
    r.ask(":32#:52,po.2.boot,1#:23#:61,3,1#");
    TEST_ASSERT_EQUAL_HEX8(5, s.on);
  }
  for (bool safe : {false, true}) {  // `:22#`, then the watchdog
    Rig r(e, s, safe);
    TEST_ASSERT_EQUAL_HEX8(5, s.on);
  }
  TEST_ASSERT_FALSE(s.host_dropped);
  {
    Rig r(e, s);
    r.ask(":32#:61,1,0,F#");
  }
  Rig r(e, s);
  TEST_ASSERT_EQUAL_HEX8(4, s.on);  // forced off: it stays off
}

void test_safe_mode_keeps_the_outputs_working() {
  FakeEeprom e;
  Rig r(e, true);
  r.board.power = false;  // not known: the supply is not read
  r.ask(":32#");
  ASK(r, ":60#", "P,3,1,,0,0,0,0#");
  ASK(r, ":61,2,1#", "OK#");
  ASK(r, ":61,1,0#", "ERR,18#");
  TEST_ASSERT_EQUAL_HEX8(3, r.switches.on);
}

// --- overcurrent trip, switch fault and clearing (FW-10 to FW-12)

constexpr std::uint32_t kWait = 30000;  // between a trip and the retry

// 12 V, no load, everything on and past its inrush time.
struct Loaded : Rig {
  explicit Loaded(FakeEeprom& e) : Rig(e) { begin(); }
  Loaded(FakeEeprom& e, FakeOutputs& s) : Rig(e, s) { begin(); }
  void begin() {
    for (int n = 1; n <= 3; ++n) load(n, 0);
    ask(":32#:61,2,1#:61,3,1#");
    run(200);
  }
};

void test_overload_is_judged_without_rounding_or_overflow() {
  TEST_ASSERT_FALSE(overload(0, 1200, 200, 11));
  // 3 A: 1.1 times is 334459.4 uV, 1.5 times is 456081.1 uV
  TEST_ASSERT_FALSE(overload(334459, 1000, 3000, 11));
  TEST_ASSERT_TRUE(overload(334460, 1000, 3000, 11));
  TEST_ASSERT_FALSE(overload(456081, 1000, 3000, 15));
  TEST_ASSERT_TRUE(overload(456082, 1000, 3000, 15));
  TEST_ASSERT_TRUE(overload(380068, 1200, 3000, 15));  // a gain moves the limit
  TEST_ASSERT_FALSE(overload(380067, 1200, 3000, 15));
  // the largest values: 3.3 V * 148 * 1200 * 10 = 5.9e12, and 6 A * 15 * 15e6 = 1.35e12
  TEST_ASSERT_TRUE(overload(3300000, 1200, 6000, 15));
  TEST_ASSERT_FALSE(overload(912162, 1000, 6000, 15));
  TEST_ASSERT_TRUE(overload(912163, 1000, 6000, 15));
}

void test_both_stages_trip_in_time() {
  const std::int32_t rating[] = {5000, 3000, 3000};
  for (int n = 1; n <= 3; ++n) {
    FakeEeprom e;
    Loaded r(e);
    r.load(n, rating[n - 1] * 110 / 100 - 5);  // below both
    TEST_ASSERT_EQUAL_UINT32(20000, r.off_after(n, 20000));
    r.load(n, rating[n - 1] * 110 / 100 + 5);
    TEST_ASSERT_UINT32_WITHIN(1, 2000, r.off_after(n, 20000));
    TEST_ASSERT_EQUAL_HEX8(7 & ~(1 << (n - 1)), r.switches.on);  // only this one

    FakeEeprom other;
    Loaded s(other);
    s.load(n, rating[n - 1] * 150 / 100 - 5);
    TEST_ASSERT_EQUAL_UINT32(1000, s.off_after(n, 1000));
    s.load(n, rating[n - 1] * 150 / 100 + 5);
    TEST_ASSERT_UINT32_WITHIN(1, 10, s.off_after(n, 1000));
    TEST_ASSERT_EQUAL_HEX8(7 & ~(1 << (n - 1)), s.switches.on);
  }
}

// `on` ms at `ma`, then `off` ms at `low`, until output 2 is off. Returns the time, or `limit`.
std::uint32_t pulses_until_off(Rig& r, std::int32_t ma, int on, int off, std::uint32_t limit, std::int32_t low = 0) {
  for (std::uint32_t ms = 0; ms < limit; ++ms) {
    if ((r.switches.on & 2) == 0) return ms;
    r.load(2, static_cast<int>(ms % (on + off)) < on ? ma : low);
    r.run(1);
  }
  return limit;
}

// #455: the slow stage keeps a balance, so gaps in an overload do not hide it.
void test_a_pulsed_overload_trips_in_the_time_of_the_slow_stage() {
  const struct { std::int32_t ma; int on, off; std::int32_t low; } cases[] = {
      {8000, 9, 1, 0}, {8000, 5, 5, 0}, {3600, 1, 1, 3200}, {3500, 99, 1, 3000}, {12000, 1, 2, 0}};
  for (const auto& c : cases) {
    FakeEeprom e;
    Loaded r(e);
    TEST_ASSERT_UINT32_WITHIN(50, 2000, pulses_until_off(r, c.ma, c.on, c.off, 20000, c.low));
    ASK(r, ":60#", "P,3,1,0,2,0,1,0#");
  }
}

// #457: 44 ms are no whole number of these periods, so their mean over 44 ms dips below the level.
void test_an_overload_trips_at_every_pulse_period() {
  const struct { std::int32_t ma; int on, off; std::int32_t low; } cases[] = {
      {6000, 6, 4, 0}, {15000, 9, 25, 0}, {19000, 9, 40, 0}, {4400, 80, 20, 0}, {6000, 1, 40, 3250}};
  for (const auto& c : cases) {
    FakeEeprom e;
    Loaded r(e);
    TEST_ASSERT_UINT32_WITHIN(50, 2000, pulses_until_off(r, c.ma, c.on, c.off, 20000, c.low));
    ASK(r, ":60#", "P,3,1,0,2,0,1,0#");
  }
}

void test_pulses_with_a_mean_below_the_slow_stage_do_not_trip() {
  const struct { std::int32_t ma; int on, off; } cases[] = {
      {8000, 4, 6}, {8000, 9, 14}, {15000, 2, 8}, {6400, 5, 5}, {4400, 50, 50}, {15000, 9, 200}};
  for (const auto& c : cases) {
    FakeEeprom e;
    Loaded r(e);
    TEST_ASSERT_EQUAL_UINT32(60000, pulses_until_off(r, c.ma, c.on, c.off, 60000));
  }
}

void test_the_fast_stage_does_not_add_pulses_up() {
  FakeEeprom e;
  Loaded r(e);
  TEST_ASSERT_EQUAL_UINT32(1900, pulses_until_off(r, 15000, 9, 1, 1900));  // the slow stage comes only after this
  FakeEeprom f;
  Loaded s(f);
  TEST_ASSERT_UINT32_WITHIN(1, 10, pulses_until_off(s, 4600, 11, 1, 1900));
}

// The balance of a new switch-on, a retry and the end of the inrush time.
void test_the_balance_starts_new_and_the_inrush_does_not_count() {
  FakeEeprom e;
  Loaded r(e);
  // A load of 4 A for 1.9 s, and a switch-on at once after it: nothing is left of the first one.
  r.load(2, 4000);
  r.run(1900);
  r.ask(":61,2,0#:61,2,1#");
  TEST_ASSERT_UINT32_WITHIN(5, 2100, r.off_after(2, 9000));  // inrush_ms and 2 s
  // Inrush of 15 A up to its end, then 3.2 A, for good.
  r.ask(":62,2#");
  r.run(200);
  r.load(2, 15000);
  r.ask(":61,2,1#");
  r.run(98);
  r.load(2, 3290);  // would need 14 s to use up a balance from the inrush
  TEST_ASSERT_EQUAL_UINT32(20000, r.off_after(2, 20000));
  // Without inrush time the 3 ms that are not judged count for the time of an overload from the start.
  r.ask(":61,2,0#:52,po.2.inrush_ms,0#:52,po.2.retry,1#");
  r.load(2, 4000);
  r.ask(":61,2,1#");
  TEST_ASSERT_UINT32_WITHIN(3, 2000, r.off_after(2, 9000));
  TEST_ASSERT_UINT32_WITHIN(1, kWait, r.on_after(2, 2 * kWait));
  TEST_ASSERT_UINT32_WITHIN(1, 2000, r.off_after(2, 9000));  // the retry
  // Nor does a full balance outlast the off time.
  r.ask(":62,2#:61,2,1#");
  r.run(1000);
  r.ask(":61,2,0#");
  r.load(2, 3290);
  r.ask(":61,2,1#");
  TEST_ASSERT_EQUAL_UINT32(20000, r.off_after(2, 20000));
}

// From no load to just above the stage.
void test_a_steady_overload_trips_after_2_s() {
  for (std::int32_t ma : {3302, 3400, 4000, 4490}) {
    FakeEeprom e;
    Loaded r(e);
    r.load(2, ma);
    const std::uint32_t ms = r.off_after(2, 9000);
    TEST_ASSERT_UINT32_WITHIN(1, 2000, ms);
  }
}

// A box that cannot read its supply (`:60#` shows 4) still protects.
void test_a_pulsed_overload_trips_without_12_v() {
  FakeEeprom e;
  Loaded r(e);
  r.board.power = false;
  TEST_ASSERT_LESS_THAN_UINT32(2400, pulses_until_off(r, 8000, 5, 5, 20000));
}

// The same from a switch-on, whatever part of a pulse the end of the inrush time meets.
void test_a_pulsed_overload_after_the_inrush_time_without_12_v() {
  for (int inrush = 90; inrush < 100; ++inrush) {
    FakeEeprom e;
    Loaded r(e);
    r.ask((":52,po.2.inrush_ms," + std::to_string(inrush) + "#:61,2,0#").c_str());
    r.board.power = false;
    r.run(200);
    r.board.power = true;
    r.run(1);
    r.ask(":61,2,1#");
    r.board.power = false;
    TEST_ASSERT_LESS_THAN_UINT32(2400, pulses_until_off(r, 8000, 5, 5, 20000));
  }
}

// `trip_ma` and the gain act at once, on the balance too: it is cut to 44 ms of the new level, and the 2 s go on.
void test_the_balance_follows_a_new_level() {
  FakeEeprom e;
  Loaded r(e);
  r.load(2, 4400);
  r.run(1000);  // full: 44 ms of 3.3 A
  r.ask(":52,po.2.trip_ma,1000#");
  r.load(2, 0);
  r.run(40);
  r.load(2, 1200);
  TEST_ASSERT_UINT32_WITHIN(5, 960, r.off_after(2, 9000));  // 4 ms of 1.1 A were left
  // A higher level uses the balance up.
  FakeEeprom f;
  Loaded s(f);
  s.ask(":52,po.2.trip_ma,1000#");
  s.load(2, 1200);
  s.run(1900);  // full: 48 mAs
  s.ask(":52,po.2.trip_ma,3000#");
  s.run(100);  // gone after 23 ms
  s.ask(":52,po.2.trip_ma,1000#");
  TEST_ASSERT_UINT32_WITHIN(5, 2000, s.off_after(2, 9000));
  // The gain: 3.2 A is 3.52 A with 1100. A higher one gives the overload no new 2 s.
  FakeEeprom g;
  Loaded t(g);
  t.load(2, 3200);
  TEST_ASSERT_EQUAL_UINT32(5000, t.off_after(2, 5000));
  t.ask(":52,cal.po.2,1100#");
  TEST_ASSERT_UINT32_WITHIN(5, 2000, t.off_after(2, 9000));
}

// The user raises the limit above the load to keep the output on (review of #512).
void test_a_level_raised_above_the_load_starts_the_slow_stage_again() {
  for (std::int32_t ma : {2800, 3000, 3290}) {
    FakeEeprom e;
    Loaded r(e);
    r.ask(":52,po.2.trip_ma,2500#");  // 2.75 A
    r.load(2, ma);
    r.run(1900);
    r.ask(":52,po.2.trip_ma,3000#");
    TEST_ASSERT_EQUAL_UINT32(20000, r.off_after(2, 20000));
  }
  {  // a lower gain does the same: 3.2 A was 3.52 A with 1100
    FakeEeprom e;
    Loaded r(e);
    r.ask(":52,cal.po.2,1100#");
    r.load(2, 3200);
    r.run(1990);
    r.ask(":52,cal.po.2,1000#");
    TEST_ASSERT_EQUAL_UINT32(20000, r.off_after(2, 20000));
  }
  {  // in the middle of a pulse, with a mean below the new level: the 2 s start again
    FakeEeprom e;
    Loaded r(e);
    r.ask(":52,po.2.trip_ma,2000#");
    TEST_ASSERT_EQUAL_UINT32(1903, pulses_until_off(r, 5000, 5, 5, 1903));
    r.ask(":52,po.2.trip_ma,3000#");
    TEST_ASSERT_EQUAL_UINT32(20000, pulses_until_off(r, 5000, 5, 5, 20000));
  }
  {  // still an overload: no new 2 s, however often it is raised
    FakeEeprom e;
    Loaded r(e);
    r.load(2, 3400);
    std::uint32_t ms = 0;
    while (ms < 9000 && (r.switches.on & 2) != 0) {
      const std::uint32_t before = r.now;
      r.ask((":52,po.2.trip_ma," + std::to_string(ms / 100 % 2 == 0 ? 2999 : 3000) + "#").c_str());
      r.run(100 - (r.now - before));
      ms += 100;
    }
    TEST_ASSERT_EQUAL_UINT32(2000, ms);
  }
}

// A reading that is missing adds nothing and takes nothing, and its millisecond is not part of the 2 s.
void test_missing_readings_stop_the_time_of_the_slow_stage() {
  FakeEeprom e;
  Loaded r(e);
  r.load(2, 4000);
  r.run(1000);
  const std::int32_t uv = r.switches.uv[1];
  r.switches.uv[1] = -1;
  r.run(5000);
  TEST_ASSERT_EQUAL_HEX8(7, r.switches.on);
  r.switches.uv[1] = uv;
  TEST_ASSERT_UINT32_WITHIN(2, 1000, r.off_after(2, 9000));
  // With nothing in the balance they do not start anything.
  r.ask(":62,2#");
  r.run(200);
  r.switches.uv[1] = -1;
  r.ask(":61,2,1#");
  TEST_ASSERT_EQUAL_UINT32(9000, r.off_after(2, 9000));
  r.switches.uv[1] = uv;
  TEST_ASSERT_UINT32_WITHIN(2, 2000, r.off_after(2, 9000));
}

// 12 V away for 5 ms to 2 s under a load near the level, with 15 A for 5 ms at each return.
void test_a_dropout_leaves_the_slow_stage_alone() {
  for (int away : {5, 20, 43, 44, 100, 420, 2000}) {
    FakeEeprom e;
    Loaded r(e);
    r.load(2, 3200);
    r.run(1000);
    for (int i = 0; i < 4; ++i) {
      r.board.power = false;
      r.load(2, 0);
      r.run(away);
      r.board.power = true;
      r.load(2, 15000);
      r.run(5);
      r.load(2, 3200);
      r.run(3000);
      TEST_ASSERT_EQUAL_HEX8(7, r.switches.on);
    }
  }
}

struct Phase {
  int ms;
  std::int32_t ma;  // -1: 12 V is away
};

// The output stays on through these phases, with `then` for 3 s after them.
void stays_on(int output, std::initializer_list<Phase> phases, std::int32_t then) {
  FakeEeprom e;
  Loaded r(e);
  r.run(1000);
  std::string text = "output " + std::to_string(output);
  for (const Phase& p : phases) {
    text += ", " + std::to_string(p.ma) + " mA " + std::to_string(p.ms) + " ms";
    r.board.power = p.ma >= 0;
    r.load(output, p.ma < 0 ? 0 : p.ma);
    r.run(static_cast<std::uint32_t>(p.ms));
  }
  r.load(output, then);
  r.run(3000);
  TEST_ASSERT_EQUAL_HEX8_MESSAGE(7, r.switches.on, text.c_str());
}

// FW-10: a load that is on gets its inrush time again after every loss of 12 V, whatever is left in the balance. The
// rows of the review of #512, with every length of the loss and of the charging current.
void test_every_return_of_12_v_brings_a_new_inrush_time() {
  const auto rows = [](int away, int pulse) {
    stays_on(2, {{100, 2000}, {away, -1}, {pulse, 6000}, {30, 2000}, {away, -1}, {pulse, 6000}}, 2000);
    stays_on(1, {{100, 4000}, {away, -1}, {pulse, 10000}, {30, 4000}, {away, -1}, {pulse, 10000}}, 4000);
    stays_on(2, {{1000, 3500}, {away, -1}, {pulse, 8000}}, 2000);
    stays_on(1, {{500, 6000}, {away, -1}, {pulse, 10000}}, 4000);
    stays_on(2, {{8, 8000}, {20, 3000}, {away, -1}, {pulse, 8000}}, 2000);
  };
  for (int away : {5, 10, 20, 30, 43, 44, 45, 60, 100, 420, 2000}) {
    for (int pulse = 9; pulse < 100; pulse += away > 100 ? 30 : 10) rows(away, pulse);
  }
  // Shorter losses do it for a load within its rating. After an overload the mean over 44 ms can still be above the
  // level, and then they bring no new inrush time: losses again and again must not hide the overload.
  for (int away = 1; away < 5; ++away) {
    for (int pulse : {9, 15, 30, 40, 99}) {
      stays_on(2, {{100, 2000}, {away, -1}, {pulse, 6000}}, 2000);
      stays_on(1, {{100, 4000}, {away, -1}, {pulse, 10000}}, 4000);
    }
  }
}

void test_short_losses_of_12_v_do_not_hide_an_overload() {
  for (int away : {1, 5}) {
    FakeEeprom e;
    Loaded r(e);
    r.load(2, 4400);
    std::uint32_t ms = 0;
    for (; ms < 9000 && (r.switches.on & 2) != 0; ++ms) {
      r.board.power = ms % 1000 < 500 || ms % 1000 >= 500U + static_cast<std::uint32_t>(away);
      r.load(2, r.board.power ? 4400 : 0);
      r.run(1);
    }
    TEST_ASSERT_UINT32_WITHIN(20, 2005, ms);
  }
}

// What an overload shorter than 2 s leaves behind (#457): nothing at the rating within 0.5 s, more just below the level.
void test_what_follows_a_short_overload() {
  const struct { int ms; std::int32_t then; bool trips; } cases[] = {
      {1800, 2000, false}, {1500, 3000, false}, {1600, 3000, true}, {500, 3200, false}, {50, 3290, true}};
  for (const auto& c : cases) {
    FakeEeprom e;
    Loaded r(e);
    r.load(2, 4400);
    r.run(c.ms);
    TEST_ASSERT_EQUAL_HEX8(7, r.switches.on);
    r.load(2, c.then);
    TEST_ASSERT_EQUAL(c.trips, r.off_after(2, 9000) < 9000);
  }
}

// The largest readings that are judged, at the highest gain and at the lowest level.
void test_the_balance_at_the_largest_readings() {
  FakeEeprom e;
  Loaded r(e);
  r.ask(":52,cal.po.2,1200#:52,po.2.inrush_ms,500#:61,2,0#");
  r.switches.uv[1] = 1999999;
  r.ask(":61,2,1#");
  TEST_ASSERT_UINT32_WITHIN(3, 510, r.off_after(2, 9000));
  ASK(r, ":60#", "P,3,1,0,2,0,1,0#");
}

void test_the_trip_follows_its_settings() {
  FakeEeprom e;
  Loaded r(e);
  r.load(2, 1200);
  r.run(3000);
  ASK(r, ":52,po.2.trip_ma,1000#", "OK#");
  TEST_ASSERT_UINT32_WITHIN(5, 2000, r.off_after(2, 9000));
}

void test_inrush_is_ignored_after_switch_on() {
  FakeEeprom e;
  Loaded r(e);
  r.ask(":61,2,0#");
  r.load(2, 15000);
  r.ask(":61,2,1#");
  TEST_ASSERT_UINT32_WITHIN(3, 110, r.off_after(2, 9000));
  r.ask(":62,2#:52,po.2.inrush_ms,0#");
  r.run(200);
  r.ask(":61,2,1#");
  TEST_ASSERT_UINT32_WITHIN(3, 10, r.off_after(2, 9000));
  // Switching on an output that is on gives no new inrush time.
  r.ask(":52,po.3.inrush_ms,500#");
  r.load(3, 15000);
  for (int i = 0; i < 10; ++i) {
    r.ask(":61,3,1#");
    r.run(2);
  }
  TEST_ASSERT_EQUAL_HEX8(1, r.switches.on);
}

// The Host Output is on before 12 V comes, so its load starts with the supply.
void test_inrush_is_ignored_when_12_v_comes() {
  FakeEeprom e;
  Rig r(e);
  r.board.power = false;
  r.load(1, 0);
  r.run(5000);
  r.load(1, 15000);  // 12 V is here, but the box has not read it yet
  r.run(60);
  r.board.power = true;
  r.run(35);
  TEST_ASSERT_EQUAL_HEX8(1, r.switches.on);
  TEST_ASSERT_UINT32_WITHIN(3, 15, r.off_after(1, 9000));
}

// An overload that pulls 12 V down is still an overload.
void test_trips_while_12_v_is_down() {
  FakeEeprom e;
  Loaded r(e);
  r.load(2, 9000);
  r.run(3);
  r.board.power = false;
  TEST_ASSERT_UINT32_WITHIN(1, 7, r.off_after(2, 9000));
}

void test_a_switch_fault_latches_at_once_and_only_its_output() {
  FakeEeprom e;
  Loaded r(e);
  r.switches.uv[1] = 3100000;
  r.run(1);
  TEST_ASSERT_EQUAL_HEX8(5, r.switches.on);
  ASK(r, ":60#", "P,3,1,0,3,0,1,0#");
  ASK(r, ":33#", "S,1,0,1,2#");
}

// Right after a switch-on the newest samples are partly from before it, when the sense pin may signal anything.
void test_samples_from_before_the_switch_on_are_no_fault() {
  FakeEeprom e;
  Loaded r(e);
  r.ask(":52,po.2.inrush_ms,0#:61,2,0#");
  r.switches.uv[1] = 3100000;
  r.run(50);
  r.ask(":61,2,1#");  // one tick
  r.run(1);
  r.load(2, 500);
  r.run(3000);
  TEST_ASSERT_EQUAL_HEX8(7, r.switches.on);
  // A real one latches as soon as every sample is new, also in the inrush time.
  r.ask(":52,po.2.inrush_ms,500#:61,2,0#");
  r.switches.uv[1] = 3100000;
  r.ask(":61,2,1#");
  TEST_ASSERT_UINT32_WITHIN(1, 2, r.off_after(2, 1000));
  ASK(r, ":60#", "P,3,1,0,3,0,1,0#");
}

// The same after a clear and for a retry, which switch on from the tick.
void test_samples_from_before_a_retry_are_no_fault() {
  FakeEeprom e;
  Loaded r(e);
  r.ask(":52,po.2.retry,1#");
  r.load(2, 9000);
  r.run(20);
  r.switches.uv[1] = 3100000;
  TEST_ASSERT_LESS_THAN_UINT32(2 * kWait, r.on_after(2, 2 * kWait));
  r.run(2);
  r.load(2, 500);
  r.run(1000);
  TEST_ASSERT_EQUAL_HEX8(7, r.switches.on);
}

// Without 12 V the inrush time starts again and again, the first samples do not.
void test_a_switch_fault_latches_at_once_without_12_v() {
  FakeEeprom e;
  Loaded r(e);
  r.board.power = false;
  r.run(100);
  r.switches.uv[1] = 3100000;
  r.run(1);
  TEST_ASSERT_EQUAL_HEX8(5, r.switches.on);
}

// --- a short that takes 12 V down (FW-10, #326 bench 5.6)

void sample(Rig& r, int output, std::int32_t ma) {
  r.switches.peak_uv[output - 1] = static_cast<std::int32_t>(std::int64_t{ma} * 15000 / 148) + 1;
}

// `count` losses of 12 V, one every `period` ms, each with one sample of `ma` on every output in `outputs`.
void flicker(Rig& r, int outputs, std::int32_t ma, int count, int period) {
  for (int i = 0; i < count; ++i) {
    for (int ms = 0; ms < period; ++ms) {
      r.board.power = ms >= 2;
      for (int n = 1; n <= 3; ++n) sample(r, n, ms == 0 && (outputs >> (n - 1) & 1) != 0 && (r.switches.on >> (n - 1) & 1) != 0 ? ma : 0);
      r.run(1);
    }
  }
}

void test_a_short_that_takes_12_v_down_latches_its_output() {
  const struct { int output, mask; std::int32_t trip_ma; } cases[] = {{1, 6, 5000}, {2, 5, 3000}, {3, 3, 3000}};
  for (const auto& c : cases) {
    FakeEeprom e;
    Loaded r(e);
    r.run(1000);
    flicker(r, 1 << (c.output - 1), 2 * c.trip_ma - 10, 100, 5);  // not above twice trip_ma
    TEST_ASSERT_EQUAL_HEX8(7, r.switches.on);
    flicker(r, 1 << (c.output - 1), 2 * c.trip_ma + 10, 4, 5);
    TEST_ASSERT_EQUAL_HEX8(7, r.switches.on);
    flicker(r, 1 << (c.output - 1), 2 * c.trip_ma + 10, 1, 5);
    TEST_ASSERT_EQUAL_HEX8(c.mask, r.switches.on);
    const std::string state = r.ask(":60#");
    TEST_ASSERT_EQUAL_STRING(c.output == 1 ? "P,3,2,0,1,0,1,0#" : c.output == 2 ? "P,3,1,0,2,0,1,0#" : "P,3,1,0,1,0,2,0#", state.c_str());
  }
}

// The third short on the prototype, 2026-12-23: per ms the highest sample of Power Outputs 2 and 3 in 0.1 A, and 12 V.
// From 2 ms before the first loss, at which no sample caught the pulse of output 2.
void test_the_short_recorded_on_the_prototype() {
  constexpr std::uint8_t kRecord[][3] = {
    {0, 10, 1}, {0, 10, 1}, {0, 10, 0}, {0, 10, 0}, {0, 0, 1}, {0, 0, 1}, {0, 0, 1}, {0, 0, 1},
    {198, 9, 0}, {0, 0, 1}, {0, 0, 1}, {0, 0, 1}, {0, 0, 1}, {0, 9, 0}, {0, 0, 1}, {0, 0, 1}, {0, 0, 1},
    {0, 0, 1}, {192, 9, 0}, {0, 0, 1}, {0, 0, 1}, {0, 0, 1}, {0, 0, 0}, {0, 9, 0}, {0, 0, 1}, {0, 0, 1},
    {0, 0, 1}, {0, 0, 0}, {184, 9, 0}, {0, 0, 1}, {0, 0, 1}, {0, 0, 1}, {0, 0, 0}, {0, 9, 1}, {0, 0, 1},
    {0, 0, 1}, {0, 0, 1}, {0, 9, 0}, {98, 3, 1}, {0, 0, 1}, {0, 0, 1}, {0, 0, 1}, {0, 9, 0}, {47, 1, 0},
    {0, 0, 1}, {0, 0, 1}, {0, 0, 1}, {0, 9, 0}, {6, 0, 0}, {0, 0, 1}, {0, 0, 1}, {0, 0, 0}, {151, 8, 0},
    {0, 0, 0}, {0, 0, 1}, {0, 0, 1}, {0, 0, 0}, {0, 9, 0}, {0, 0, 0}, {0, 0, 1}, {0, 0, 1}, {0, 0, 0},
    {190, 6, 0}, {0, 0, 1}, {0, 0, 1}, {0, 0, 1}, {0, 0, 1}, {0, 9, 0}, {0, 0, 1}, {0, 0, 1}, {0, 0, 1},
    {0, 0, 1}, {90, 9, 0}, {0, 0, 1}, {0, 0, 1}, {0, 0, 1}, {0, 0, 1}, {64, 9, 0}, {0, 0, 1}, {0, 0, 1},
    {0, 0, 1}, {0, 0, 1}};
  FakeEeprom e;
  Loaded r(e);
  r.run(1000);
  int ms = 0;
  for (const auto& now : kRecord) {
    if (r.switches.on != 7) break;
    r.load(2, now[0] * 100 / static_cast<int>(upbox::kAdcNewest));  // the mean: one of the newest scans has the pulse
    sample(r, 2, now[0] * 100);
    sample(r, 3, now[1] * 100);
    r.board.power = now[2] != 0;
    r.run(1);
    ++ms;
  }
  TEST_ASSERT_EQUAL_HEX8(5, r.switches.on);
  TEST_ASSERT_LESS_THAN(80, ms);
}

void test_five_losses_have_to_come_within_100_ms() {
  FakeEeprom e;
  Loaded r(e);
  r.run(1000);
  flicker(r, 2, 20000, 40, 26);  // the fifth 104 ms after the first
  TEST_ASSERT_EQUAL_HEX8(7, r.switches.on);
  FakeEeprom f;
  Loaded s(f);
  s.run(1000);
  flicker(s, 2, 20000, 5, 25);
  TEST_ASSERT_EQUAL_HEX8(5, s.switches.on);
}

void test_a_loss_counts_only_with_a_high_sample_beside_it() {
  for (int gap = -4; gap <= 4; ++gap) {  // the sample comes `gap` ms after the loss
    FakeEeprom e;
    Loaded r(e);
    r.run(1000);
    for (int ms = 0; ms < 200; ++ms) {
      r.board.power = ms % 12 < 4 || ms % 12 >= 6;
      sample(r, 2, ms % 12 == 4 + gap ? 20000 : 0);
      r.run(1);
    }
    TEST_ASSERT_EQUAL_HEX8_MESSAGE(gap >= -1 && gap <= 1 ? 5 : 7, r.switches.on, std::to_string(gap).c_str());
  }
}

void test_losses_of_12_v_alone_latch_nothing() {
  FakeEeprom e;
  Loaded r(e);
  r.load(1, 4900);  // healthy loads near their rating
  r.load(2, 2900);
  r.load(3, 2900);
  r.run(1000);
  for (int i = 0; i < 1000; ++i) {
    r.board.power = i % 5 >= 2;
    r.run(1);
  }
  r.board.power = false;  // gone for good
  r.run(5000);
  TEST_ASSERT_EQUAL_HEX8(7, r.switches.on);
}

// A weak supply restarts again and again at plug-in, into the capacitors of the Host. No output may latch.
void test_the_rule_waits_for_one_second_of_12_v() {
  for (int steady : {990, 1005}) {
    FakeEeprom e;
    Rig r(e);
    r.board.power = false;
    r.load(1, 0);
    r.run(100);
    flicker(r, 1, 20000, 100, 5);
    TEST_ASSERT_EQUAL_HEX8(1, r.switches.on);
    r.board.power = false;
    r.run(1);
    r.board.power = true;
    r.run(steady);
    flicker(r, 1, 20000, 5, 5);
    TEST_ASSERT_EQUAL_HEX8(steady > 1000 ? 0 : 1, r.switches.on);
  }
}

// A device whose capacitors charge draws a high current for milliseconds. A short is over in 0.1 ms.
void test_a_long_high_current_is_no_short() {
  for (int high_ms : {1, 2, 3}) {
    FakeEeprom e;
    Loaded r(e);
    r.run(1000);
    for (int ms = 0; ms < 500; ++ms) {
      r.board.power = ms % 9 >= 3;
      r.load(1, ms % 9 < high_ms ? 13000 : 1000);
      r.run(1);
    }
    TEST_ASSERT_EQUAL_HEX8_MESSAGE(high_ms == 1 ? 6 : 7, r.switches.on, std::to_string(high_ms).c_str());
  }
}

// The current pulse of a healthy device that restarts together with the short looks the same.
void test_one_output_at_a_time_and_the_host_output_last() {
  FakeEeprom e;
  Loaded r(e);
  r.run(1000);
  flicker(r, 7, 20000, 5, 5);
  TEST_ASSERT_EQUAL_INT(1, (r.switches.on & 1) != 0);
  TEST_ASSERT_TRUE(r.switches.on == 3 || r.switches.on == 5);
  const std::uint8_t first = r.switches.on;
  flicker(r, 7, 20000, 4, 5);  // the count starts again
  TEST_ASSERT_EQUAL_HEX8(first, r.switches.on);
  flicker(r, 7, 20000, 1, 5);
  TEST_ASSERT_EQUAL_HEX8(1, r.switches.on);
  flicker(r, 7, 20000, 4, 5);
  TEST_ASSERT_EQUAL_HEX8(1, r.switches.on);
  flicker(r, 7, 20000, 1, 5);
  TEST_ASSERT_EQUAL_HEX8(0, r.switches.on);
}

// FW-08: the output stays off when 12 V returns, also after a reset by command.
void test_switching_off_without_12_v() {
  for (bool reset : {false, true}) {
    FakeEeprom e;
    FakeOutputs s;
    std::unique_ptr<Rig> r = std::make_unique<Loaded>(e, s);
    r->board.power = false;
    r->run(10);
    ASK(*r, ":61,2,0#:61,1,0#:61,1,0,F#", "OK#ERR,18#OK#");
    TEST_ASSERT_EQUAL_HEX8(4, s.on);
    ASK(*r, ":60#", "P,3,4,,4,,4,#");
    ASK(*r, ":61,2,1#", "ERR,19#");
    if (reset) {
      r.reset();
      r = std::make_unique<Rig>(e, s);
      r->ask(":32#");
    }
    r->run(10);
    r->board.power = true;
    r->run(2 * kWait);
    TEST_ASSERT_EQUAL_HEX8(4, s.on);
    ASK(*r, ":60#", "P,3,0,0,0,0,1,0#");
    ASK(*r, ":61,2,1#", "OK#");
    TEST_ASSERT_EQUAL_HEX8(6, s.on);
  }
}

// A latched output stays latched. Only its retries end.
void test_switching_a_latched_output_off_without_12_v() {
  FakeEeprom e;
  Loaded r(e);
  r.ask(":52,po.2.retry,1#");
  r.load(2, 9000);
  r.off_after(2, 9000);
  r.load(2, 500);
  r.board.power = false;
  r.run(10);
  ASK(r, ":61,2,0#", "OK#");
  ASK(r, ":61,2,1#", "ERR,19#");
  r.board.power = true;
  r.run(3 * kWait);
  TEST_ASSERT_EQUAL_HEX8(5, r.switches.on);
  ASK(r, ":60#", "P,3,1,0,2,0,1,0#");
  ASK(r, ":61,2,1#", "ERR,21#");
}

// In the middle of a flicker: the losses so far do not count when the output is on again.
void test_switching_off_without_12_v_forgets_the_losses() {
  FakeEeprom e;
  Loaded r(e);
  r.run(1000);
  flicker(r, 2, 20000, 4, 5);
  r.board.power = false;
  r.run(1);
  ASK(r, ":61,2,0#", "OK#");
  r.board.power = true;
  r.run(1);
  ASK(r, ":61,2,1#", "OK#");
  r.run(4);
  flicker(r, 2, 20000, 4, 5);
  TEST_ASSERT_EQUAL_HEX8(7, r.switches.on);
  flicker(r, 2, 20000, 1, 5);
  r.run(2);
  TEST_ASSERT_EQUAL_HEX8(5, r.switches.on);
}

// The Host Output has five losses. An output with a loss in the last 100 ms is latched instead, the one with the most
// (FW-10): a healthy Host that charges its capacitors at every restart is seen more often than the short.
void test_an_output_with_a_recent_loss_goes_before_the_host_output() {
  const struct { int two, three, pause; std::uint8_t on; } cases[] = {
      {1, 0, 0, 5}, {0, 1, 0, 3}, {2, 1, 0, 5}, {1, 2, 0, 3}, {4, 3, 0, 5}, {0, 0, 0, 6},
      {1, 0, 70, 5}, {1, 0, 80, 6}, {4, 1, 80, 6}};  // the loss is 25 ms and `pause` old, at 5 ms per loss
  for (const auto& c : cases) {
    const std::string what = std::to_string(c.two) + " " + std::to_string(c.three) + " " + std::to_string(c.pause);
    FakeEeprom e;
    Loaded r(e);
    r.run(1000);
    for (int i = 4; i > 0; --i) flicker(r, (i <= c.two ? 2 : 0) | (i <= c.three ? 4 : 0), 20000, 1, 5);
    r.run(c.pause);
    flicker(r, 1, 20000, 5, 5);
    TEST_ASSERT_EQUAL_HEX8_MESSAGE(c.on, r.switches.on, what.c_str());
    // The short is on the Host Output after all: it is next.
    flicker(r, 1, 20000, 5, 5);
    TEST_ASSERT_EQUAL_HEX8_MESSAGE(c.on & 6, r.switches.on, what.c_str());
  }
}

// Output 2 takes 12 V down, then something happens to it, and later output 1 has a short. Only output 1 may latch, and
// output 2 stays as it is, also with a retry set (#455, spec review of 00dac8a).
void test_old_losses_do_not_touch_an_output() {
  enum Way { kStaysOn, kOff, kOffAndOn, kSwitchFault, kOvercurrent, kCleared, kReset, kWays };
  for (int way = 0; way < kWays; ++way) {
    for (int losses : {1, 4}) {
      for (std::uint32_t wait : {0U, 150U, 3600000U}) {
        const std::string what = "way " + std::to_string(way) + ", losses " + std::to_string(losses) + ", wait " + std::to_string(wait);
        FakeEeprom e;
        FakeOutputs s;
        std::unique_ptr<Rig> r = std::make_unique<Loaded>(e, s);
        r->ask(":52,po.2.inrush_ms,0#:52,po.2.retry,1#:23#");
        r->run(1000);
        flicker(*r, 2, 20000, losses, 5);
        if (way == kOff || way == kOffAndOn) r->ask(":61,2,0#");
        if (way == kOffAndOn) r->ask(":61,2,1#");
        if (way == kSwitchFault || way == kCleared) {
          s.uv[1] = 3100000;
          r->run(1);
          s.uv[1] = 0;
        }
        if (way == kOvercurrent) {
          r->ask(":52,po.2.retry,0#");  // it stays latched for the whole test
          r->load(2, 9000);
          r->run(12);
          r->load(2, 0);
          r->ask(":52,po.2.retry,1#");
        }
        if (way == kCleared) r->ask(":62,2#");
        if (way == kStaysOn && wait == 0) continue;  // a recent loss: output 2 goes first
        if (way == kReset) {
          r.reset();
          r = std::make_unique<Rig>(e, s);
          r->ask(":32#");
          r->run(1100);
        }
        r->run(wait);
        constexpr unsigned kOutput2 = 0b010'010'010;  // on, overcurrent and switch fault, in what a reset keeps
        const unsigned before = s.memory & kOutput2;
        const int on = s.on & 2;
        flicker(*r, 1, 20000, 5, 5);
        TEST_ASSERT_EQUAL_HEX8_MESSAGE(4 | on, s.on, what.c_str());
        TEST_ASSERT_EQUAL_HEX16_MESSAGE(before, s.memory & kOutput2, what.c_str());
        r->run(2 * kWait);
        TEST_ASSERT_EQUAL_HEX8_MESSAGE(4 | on, s.on, what.c_str());
      }
    }
  }
}

// A shorted dew strap takes 12 V down at every on-time, and a healthy device on the Host Output charges its capacitors at
// each return, with a current that alone would latch the Host Output after five losses.
void test_a_shorted_strap_does_not_cost_the_host_output() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#");
  r.load(1, 1000);
  r.dew.load(1, 1000), r.dew.load(2, 1000);
  r.ask(":66,1,1,50#:66,2,1,30#");
  r.run(2000);
  int losses = 0;
  for (int ms = 0; ms < 3000; ++ms) {
    const bool lost = r.board.power && (r.dew.on & 1) != 0;
    losses += lost;
    r.board.power = !lost;
    r.switches.peak_uv[0] = 2000000;  // 20 A in one sample
    r.run(1);
  }
  r.board.power = true;
  TEST_ASSERT_EQUAL(3, losses);
  TEST_ASSERT_EQUAL_STRING("S,1,0,1,10#", r.ask(":33#").c_str());
  TEST_ASSERT_EQUAL(1, r.switches.on);
  TEST_ASSERT_EQUAL_STRING("D,2,2,0,0,0,,1,1,30,1000,,50,30#", r.ask(":65#").c_str());
}

// A short on Power Output 2 while both heaters are on: 12 V goes away every 5 ms until that output is off. As in #469,
// some of the first losses last 0.42 s.
void test_a_short_on_an_output_latches_that_and_no_heater() {
  for (int long_ones = 0; long_ones <= 6; ++long_ones) {
    for (const int duty : {10, 100}) {
      FakeEeprom e;
      Rig r(e);
      r.ask(":32#:61,2,1#");
      r.ask(":66,1,1," + std::to_string(duty) + "#:66,2,1,50#");
      r.load(1, 1000), r.load(2, 800);
      r.dew.load(1, 1000), r.dew.load(2, 1000);
      r.run(2000);
      int losses = 0, away = 0, next = 0;
      for (int ms = 0; ms < 5000; ++ms) {
        if (away > 0) {
          if (--away == 0) next = 4;
        } else if ((r.switches.on & 2) != 0 && next-- == 0) {
          away = losses++ < long_ones ? 420 : 1;
        }
        r.board.power = away == 0;
        r.switches.peak_uv[0] = r.switches.peak_uv[1] = away != 0 ? 2000000 : -1;  // the Host recharges
        r.run(1);
      }
      TEST_ASSERT_EQUAL(long_ones + 5, losses);
      TEST_ASSERT_EQUAL_STRING("S,1,0,1,2#", r.ask(":33#").c_str());
      TEST_ASSERT_EQUAL(1, r.switches.on);
      int heated = 0;
      for (int ms = 0; ms < 1000; ++ms) r.run(1), heated += (r.dew.on & 1) != 0;
      TEST_ASSERT_EQUAL(10 * duty, heated);
    }
  }
}

// After a watchdog reset `dew.n.max` is not known, so no channel gets more than it was allowed before.
void test_safe_mode_heats_no_more_than_max_allowed() {
  const auto on_ms = [](Rig& r, int channel) {
    int n = 0;
    for (int ms = 0; ms < 1000; ++ms) r.run(1), n += r.dew.on >> (channel - 1) & 1;
    return n;
  };
  for (const bool late : {false, true}) {  // max is lowered while the channel is on
    FakeEeprom e;
    FakeOutputs s;
    FakeDew d;
    d.load(1, 1000), d.load(2, 1000);
    {
      Rig r(e, s, d);
      r.ask(":32#");
      if (late) r.ask(":66,1,1,100#:66,2,1,100#:66,2,0#"), r.run(100);
      TEST_ASSERT_EQUAL_STRING("OK#OK#", r.ask(":52,dew.1.max,40#:52,dew.2.max,30#").c_str());
      r.ask(":23#");
      if (!late) r.ask(":66,1,1,100#:66,2,1,100#:66,2,0#");
      r.run(1500);
      TEST_ASSERT_EQUAL(400, on_ms(r, 1));
    }
    for (int resets = 0; resets < 3; ++resets) {
      Rig r(e, s, d, true);
      r.ask(":32#");
      r.run(1500);
      TEST_ASSERT_EQUAL(400, on_ms(r, 1));
      TEST_ASSERT_EQUAL(0, on_ms(r, 2));
      TEST_ASSERT_EQUAL_STRING("OK#OK#", r.ask(":66,1,1,100#:66,2,1,90#").c_str());
      r.ask(":52,dew.1.max,100#");  // the limit that was stored is still not known
      r.run(200);
      TEST_ASSERT_EQUAL(400, on_ms(r, 1));
      TEST_ASSERT_EQUAL(300, on_ms(r, 2));
      TEST_ASSERT_EQUAL_STRING("D,2,1,1,40,1000,,1,1,30,1000,,100,90#", r.ask(":65#").c_str());
      r.ask(":66,2,0#");
    }
    Rig r(e, s, d);  // `:22#`
    r.run(1500);
    TEST_ASSERT_EQUAL(400, on_ms(r, 1));
  }
}

void test_safe_mode_allows_less_and_lost_memory_nothing() {
  FakeEeprom e;
  FakeOutputs s;
  FakeDew d;
  d.load(1, 1000);
  Rig(e, s, d).ask(":32#:66,1,1,60#");
  {
    Rig r(e, s, d, true);
    r.ask(":32#:66,1,1,20#"), r.run(200);
    TEST_ASSERT_EQUAL_STRING("D,2,1,1,20,1000,,0,0,0,0,,20,0#", r.ask(":65#").c_str());
    r.ask(":66,1,1,50#"), r.run(200);
    TEST_ASSERT_EQUAL_STRING("D,2,1,1,50,1000,,0,0,0,0,,50,0#", r.ask(":65#").c_str());
  }
  d.memory = 0;
  Rig r(e, s, d, true);
  r.ask(":32#:66,1,1,50#"), r.run(200);
  TEST_ASSERT_EQUAL(0, d.on);
  TEST_ASSERT_EQUAL_STRING("D,2,1,1,0,0,,0,0,0,0,,50,0#", r.ask(":65#").c_str());
}

// FW-53: a load changes limits at once, but switches nothing.
void test_a_profile_load_switches_no_dew_channel() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#:66,1,1,50#:66,2,1,20#:66,2,0#");
  r.run(200);
  Settings loaded;
  loaded.set_value(Key::dew_1_max, 40);
  loaded.set_value(Key::dew_2_boot, 1), loaded.set_value(Key::dew_2_manual, 70);
  char crc[12];
  std::snprintf(crc, sizeof crc, "%08X", static_cast<unsigned>(profile_crc(loaded)));
  TEST_ASSERT_EQUAL_STRING("OK#OK#OK#OK#OK#",
                           r.ask(std::string(":54,Rig,1#:52,dew.1.max,40#:52,dew.2.boot,1#:52,dew.2.manual,70#:55,") + crc + "#").c_str());
  for (int ms = 0; ms < 1000; ++ms) {
    r.run(1);
    TEST_ASSERT_EQUAL(0, r.dew.on & 2);
  }
  TEST_ASSERT_EQUAL_STRING("D,2,1,1,40,,,0,0,0,0,,50,20#", r.ask(":65#").c_str());
}

// Whatever happens in whatever order: an output comes on only by command, or by a retry it has after an overcurrent.
void test_an_output_never_comes_on_by_itself() {
  std::uint32_t seed = 1;
  const auto random = [&seed](std::uint32_t below) {  // the same everywhere
    seed = seed * 1664525 + 1013904223;
    return (seed >> 8) % below;
  };
  int retries_seen = 0, latches_seen = 0;
  for (int round = 0; round < 60; ++round) {
    FakeEeprom e;
    FakeOutputs s;
    std::unique_ptr<Rig> r = std::make_unique<Loaded>(e, s);
    bool wanted[3] = {true, true, true};  // on by command, and not latched since
    bool retry[3] = {false, false, false};     // the setting
    bool may_retry[3] = {false, false, false};  // it was on at the trip and ever since, and no safe mode
    std::uint32_t since[3] = {0, 0, 0};  // the latch
    std::uint8_t pins = s.on;
    unsigned memory = s.memory;
    const auto check = [&](const char* what) {
      for (int i = 0; i < 3; ++i) {
        const bool overcurrent = (s.memory >> (3 + i) & 1) != 0, fault = (s.memory >> (6 + i) & 1) != 0;
        const bool was_overcurrent = (memory >> (3 + i) & 1) != 0;
        TEST_ASSERT_FALSE_MESSAGE(overcurrent && fault, what);
        TEST_ASSERT_FALSE_MESSAGE((overcurrent || fault) && (s.on >> i & 1) != 0, what);
        if ((overcurrent || fault) && ((memory >> (3 + i) | memory >> (6 + i)) & 1) == 0) {
          TEST_ASSERT_TRUE_MESSAGE((pins >> i & 1) != 0, "an output that was off has latched");
          wanted[i] = false;
          since[i] = r->now;
          may_retry[i] = overcurrent && retry[i];
          ++latches_seen;
        }
        if ((s.on >> i & 1) != 0 && (pins >> i & 1) == 0 && !wanted[i]) {
          TEST_ASSERT_TRUE_MESSAGE(was_overcurrent && may_retry[i] && r->now - since[i] >= kWait - 2, what);
          wanted[i] = true;
          ++retries_seen;
        }
      }
      pins = s.on;
      memory = s.memory;
    };
    for (int step = 0; step < 300; ++step) {
      const int n = static_cast<int>(random(3)) + 1;
      const std::string name = std::to_string(n);
      switch (random(12)) {
        case 0: case 1:
          if (r->ask(":61," + name + ",1#") == "OK#") wanted[n - 1] = true;
          break;
        case 2:
          if (r->ask(":61," + name + ",0,F#") == "OK#") wanted[n - 1] = false;
          break;
        case 3: case 4:
          r->ask(":62," + name + "#");
          break;
        case 5:
          r->ask(":52,po." + name + ".retry," + (random(2) != 0 ? "1#" : "0#"));
          retry[n - 1] = r->ask(":51,po." + name + ".retry#") == "1#";
          if (!retry[n - 1]) {
            r->run(1);  // seen at the next tick
            check("setting");
            may_retry[n - 1] = false;
          }
          break;
        case 6:
          s.uv[n - 1] = 3100000;
          break;
        case 7:
          r->load(n, 9000);
          break;
        case 8: case 9: {
          const int outputs = static_cast<int>(random(8));
          const int count = static_cast<int>(random(7));
          for (int i = 0; i < count; ++i) {
            for (int ms = 0; ms < 5; ++ms) {
              r->board.power = ms >= 2;
              for (int k = 1; k <= 3; ++k) sample(*r, k, ms == 0 && (outputs >> (k - 1) & 1) != 0 ? 20000 : 0);
              r->run(1);
              check("flicker");
            }
          }
          break;
        }
        case 10:
          for (int ms = static_cast<int>(random(4)) * 11000; ms > 0; --ms) {
            r->run(1);
            check("wait");
          }
          break;
        default:
          if (random(4) == 0) {
            r->ask(":23#");
            check("save");
            const std::uint32_t now = r->now;
            const bool safe = random(3) == 0;
            r.reset();
            r = std::make_unique<Rig>(e, s, safe);
            r->now = now;
            r->ask(":32#");
            for (int k = 0; k < 3; ++k) {
              retry[k] = r->ask(":51,po." + std::to_string(k + 1) + ".retry#") == "1#";
              if (safe || !retry[k]) may_retry[k] = false;
              since[k] = now;  // the 30 s start again
            }
          }
      }
      check("command");
      for (int ms = static_cast<int>(random(150)); ms > 0; --ms) {
        r->run(1);
        check("run");
      }
      for (int k = 1; k <= 3; ++k) {
        r->load(k, 0);
        s.peak_uv[k - 1] = -1;
      }
      r->run(1);
      check("run");
    }
  }
  TEST_ASSERT_GREATER_THAN(100, latches_seen);
  TEST_ASSERT_GREATER_THAN(10, retries_seen);
}

void test_an_output_switched_on_into_a_short() {
  FakeEeprom e;
  Loaded r(e);
  r.ask(":52,po.2.inrush_ms,500#:61,2,0#");
  r.run(1000);
  r.ask(":61,2,1#");
  flicker(r, 2, 20000, 7, 5);  // the first 3 ms are not judged, the inrush time is
  TEST_ASSERT_EQUAL_HEX8(5, r.switches.on);
  // After a clear the losses from before it do not count.
  r.ask(":62,2#");
  r.run(1200);
  r.ask(":61,2,1#");
  r.run(10);
  flicker(r, 2, 20000, 4, 5);
  TEST_ASSERT_EQUAL_HEX8(7, r.switches.on);
  r.ask(":61,2,0#:61,2,1#");
  r.run(10);
  flicker(r, 2, 20000, 4, 5);
  TEST_ASSERT_EQUAL_HEX8(7, r.switches.on);
}

void test_such_a_short_can_be_retried() {
  FakeEeprom e;
  Loaded r(e);
  r.ask(":52,po.2.retry,1#");
  r.run(1000);
  flicker(r, 2, 20000, 5, 5);
  TEST_ASSERT_EQUAL_HEX8(5, r.switches.on);
  TEST_ASSERT_UINT32_WITHIN(30, kWait, r.on_after(2, 2 * kWait));
}

void test_safe_mode_does_not_judge_losses_of_12_v() {
  FakeEeprom e;
  Rig r(e, true);
  for (int n = 1; n <= 3; ++n) r.load(n, 0);
  r.ask(":32#:61,2,1#:61,3,1#");
  r.run(1200);
  flicker(r, 7, 20000, 100, 5);
  TEST_ASSERT_EQUAL_HEX8(7, r.switches.on);
}

// A reset in the 100 ms of a clear: the switch must not come on at once (FW-12).
void test_a_reset_during_a_clear_leaves_the_output_off() {
  FakeEeprom e;
  FakeOutputs s;
  {
    Loaded r(e, s);
    s.uv[1] = 3100000;
    r.run(5);
    s.uv[1] = 0;
    r.ask(":62,2#:61,2,1#");
    r.run(20);
  }
  TEST_ASSERT_EQUAL_HEX8(5, s.memory & 7);
  {
    Rig r(e, s);
    TEST_ASSERT_EQUAL_HEX8(5, s.on);
    r.ask(":32#:61,2,1#");
    r.run(5);
    TEST_ASSERT_EQUAL_HEX8(7, s.on);
    // Once the clear is over, the output is remembered as on.
    s.uv[1] = 3100000;
    r.run(5);
    s.uv[1] = 0;
    r.ask(":62,2#:61,2,1#");
    r.run(150);
  }
  Rig r(e, s);
  TEST_ASSERT_EQUAL_HEX8(7, s.on);
}

void test_hex_digits() {
  const struct { std::uint32_t v; int digits; const char* text; } cases[] = {
      {0, 1, "0"}, {0, 4, "0000"}, {0x178, 4, "0178"}, {0x5, 2, "05"}, {0x1780, 4, "1780"}, {0x12345, 4, "12345"},
      {0x10, 1, "10"}, {0xAB, 8, "000000AB"}, {0xFFFFFFFF, 8, "FFFFFFFF"}, {0xFFFFFFFF, 1, "FFFFFFFF"}, {1, 9, "00000001"}};
  for (const auto& c : cases) {
    Reply r;
    r.hex(c.v, c.digits);
    TEST_ASSERT_EQUAL_STRING(c.text, std::string(r.data(), r.size()).c_str());
  }
}

void test_a_latched_output_waits_for_a_clear() {
  FakeEeprom e;
  Loaded r(e);
  r.load(2, 9000);
  r.run(20);
  r.load(2, 500);
  ASK(r, ":60#", "P,3,1,0,2,0,1,0#");
  ASK(r, ":33#", "S,1,0,1,2#");
  ASK(r, ":61,2,1#", "ERR,21#");
  ASK(r, ":61,2,0#", "OK#");
  ASK(r, ":60#", "P,3,1,0,2,0,1,0#");  // off is no clear
  r.run(200000);
  TEST_ASSERT_EQUAL_HEX8(5, r.switches.on);
  ASK(r, ":62,2#", "OK#");
  r.run(1000);
  ASK(r, ":60#", "P,3,1,0,0,0,1,0#");
  ASK(r, ":33#", "S,1,0,1,0#");
  ASK(r, ":61,2,1#", "OK#");
  r.run(200);
  ASK(r, ":60#", "P,3,1,0,1,500,1,0#");
  r.load(2, 9000);  // the overload is back
  r.run(20);
  ASK(r, ":60#", "P,3,1,0,2,0,1,0#");
}

void test_clear_holds_the_switch_off_for_100_ms() {
  FakeEeprom e;
  Loaded r(e);
  r.switches.uv[1] = 3100000;
  r.run(5);
  ASK(r, ":62,2#:61,2,1#", "OK#OK#");  // a Host that does not wait
  r.switches.uv[1] = 0;
  std::uint32_t ms = 0;
  for (; ms < 1000 && (r.switches.on & 2) == 0; ++ms) r.run(1);
  TEST_ASSERT_UINT32_WITHIN(3, 101, ms);
  TEST_ASSERT_GREATER_OR_EQUAL_UINT32(99, ms);  // ask() has used one
  ASK(r, ":60#", "P,3,1,0,1,0,1,0#");
}

void test_bad_clear_commands() {
  FakeEeprom e;
  Loaded r(e);
  for (const char* c : {":62#", ":62,0#", ":62,5#", ":62,x#", ":62,2,1#", ":62,-1#", ":62,22#"}) ASK(r, c, "ERR,7#");
  ASK(r, ":62,4#", "ERR,19#");
  ASK(r, ":62,2#", "OK#");  // nothing to clear: the output stays on
  r.run(200);
  TEST_ASSERT_EQUAL_HEX8(7, r.switches.on);
}

void test_a_latched_host_output() {
  FakeEeprom e;
  Loaded r(e);
  r.switches.uv[0] = 3100000;
  r.run(1);
  ASK(r, ":60#", "P,3,3,0,1,0,1,0#");
  ASK(r, ":33#", "S,1,0,1,1#");
  ASK(r, ":61,1,1#:61,1,0#:62,1#", "ERR,21#ERR,18#OK#");
  TEST_ASSERT_EQUAL_HEX8(6, r.switches.on);
}

void test_latched_faults_survive_a_reset_but_not_a_power_on() {
  FakeEeprom e;
  FakeOutputs s;
  {
    Loaded r(e, s);
    r.load(2, 9000);
    s.uv[2] = 3100000;
    r.run(20);
  }
  for (bool safe : {false, true}) {  // `:22#`, then the watchdog
    Rig r(e, s, safe);
    r.run(100000);
    r.ask(":32#");
    TEST_ASSERT_EQUAL_HEX8(1, s.on);
    ASK(r, ":60#", "P,3,1,0,2,0,3,0#");
    ASK(r, ":61,2,1#:61,3,1#", "ERR,21#ERR,21#");
  }
  s.power_on();
  Rig r(e, s);
  r.ask(":32#");
  ASK(r, ":60#", "P,3,1,0,0,0,0,0#");
}

void test_retry_three_times_then_stay_off() {
  FakeEeprom e;
  Loaded r(e);
  r.ask(":52,po.2.retry,1#");
  r.load(2, 9000);
  r.load(3, 9000);  // its retry is off
  r.run(20);
  TEST_ASSERT_EQUAL_HEX8(1, r.switches.on);
  for (int i = 0; i < 3; ++i) {
    ASK(r, ":60#", "P,3,1,0,2,0,2,0#");  // waiting is latched
    ASK(r, ":61,2,1#", "ERR,21#");
    TEST_ASSERT_UINT32_WITHIN(20, kWait, r.on_after(2, 2 * kWait));
    TEST_ASSERT_EQUAL_HEX8(3, r.switches.on);
    TEST_ASSERT_UINT32_WITHIN(1, 110, r.off_after(2, 9000));  // with a new inrush time
  }
  r.run(10 * kWait);
  TEST_ASSERT_EQUAL_HEX8(1, r.switches.on);
  // A clear gives three new ones.
  r.ask(":62,2#");
  r.run(10 * kWait);
  TEST_ASSERT_EQUAL_HEX8(1, r.switches.on);
  r.ask(":61,2,1#");
  for (int i = 0; i < 3; ++i) {
    TEST_ASSERT_LESS_THAN_UINT32(9000, r.off_after(2, 9000));
    TEST_ASSERT_LESS_THAN_UINT32(2 * kWait, r.on_after(2, 2 * kWait));
  }
  r.off_after(2, 9000);
  TEST_ASSERT_EQUAL_UINT32(2 * kWait, r.on_after(2, 2 * kWait));
}

void test_a_retry_that_holds_leaves_the_output_on() {
  FakeEeprom e;
  Loaded r(e);
  r.ask(":52,po.2.retry,1#");
  r.load(2, 9000);
  r.run(20);
  r.load(2, 500);
  r.run(2 * kWait);
  ASK(r, ":60#", "P,3,1,0,1,500,1,0#");
  ASK(r, ":33#", "S,1,0,41,0#");
  // Hours later the count goes on: two are left.
  for (int left = 2; left >= 0; --left) {
    r.run(3600000);
    TEST_ASSERT_EQUAL_HEX8(7, r.switches.on);
    r.load(2, 9000);
    r.run(20);
    TEST_ASSERT_EQUAL_HEX8(5, r.switches.on);
    r.load(2, 500);
    r.run(2 * kWait);
    TEST_ASSERT_EQUAL_HEX8(left > 0 ? 7 : 5, r.switches.on);
  }
}

void test_a_switch_fault_is_never_retried() {
  FakeEeprom e;
  Loaded r(e);
  r.ask(":52,po.2.retry,1#");
  r.switches.uv[1] = 3100000;
  r.run(10 * kWait);
  TEST_ASSERT_EQUAL_HEX8(5, r.switches.on);
  ASK(r, ":60#", "P,3,1,0,3,0,1,0#");
  // also when it comes with a retry
  r.ask(":62,2#");
  r.load(2, 9000);
  r.run(200);
  r.ask(":61,2,1#");
  r.run(200);
  ASK(r, ":60#", "P,3,1,0,2,0,1,0#");
  r.switches.uv[1] = 3100000;
  r.run(kWait);
  ASK(r, ":60#", "P,3,1,0,3,0,1,0#");
  r.load(2, 0);
  r.run(10 * kWait);
  TEST_ASSERT_EQUAL_HEX8(5, r.switches.on);
}

void test_what_stops_a_retry() {
  FakeEeprom e;
  Loaded r(e);
  r.ask(":52,po.2.retry,1#:52,po.3.retry,1#");
  r.load(2, 9000);
  r.load(3, 9000);
  r.run(20);
  ASK(r, ":61,2,0#", "OK#");               // the user wants it off
  ASK(r, ":52,po.3.retry,0#", "OK#");      // or no longer wants retries
  r.run(2 * kWait);
  TEST_ASSERT_EQUAL_HEX8(1, r.switches.on);
  ASK(r, ":60#", "P,3,1,0,2,0,2,0#");
  // Setting it again brings nothing back, only a clear does.
  r.load(2, 500);
  r.load(3, 500);
  ASK(r, ":52,po.3.retry,1#", "OK#");
  r.run(5 * kWait);
  TEST_ASSERT_EQUAL_HEX8(1, r.switches.on);
  r.load(3, 9000);
  r.ask(":62,3#");
  r.run(200);
  r.ask(":61,3,1#");
  r.off_after(3, 9000);
  TEST_ASSERT_UINT32_WITHIN(1, kWait, r.on_after(3, 5 * kWait));
  // without 12 V it waits for it
  FakeEeprom f;
  Loaded s(f);
  s.ask(":52,po.2.retry,1#");
  s.load(2, 9000);
  s.run(20);
  s.board.power = false;
  s.run(2 * kWait);
  TEST_ASSERT_EQUAL_HEX8(5, s.switches.on);
  s.board.power = true;
  s.run(1);
  TEST_ASSERT_EQUAL_HEX8(7, s.switches.on);
}

// FW-53: whether an output retries is settled at its trip.
void test_the_setting_does_not_switch_a_latched_output_on() {
  FakeEeprom other;  // the CRC of the profile, from a second box
  Rig second(other);
  second.ask(":32#:52,po.2.retry,1#:52,po.3.retry,1#");
  const std::string crc = second.ask(":57#").substr(4, 8);
  for (bool profile : {false, true}) {
    FakeEeprom e;
    FakeOutputs s;
    {
      Loaded r(e, s);
      r.load(2, 9000);
      r.load(3, 9000);
      r.run(2 * kWait);
      r.load(2, 500);  // healthy, so an output that comes on stays on and is seen
      r.load(3, 500);
      if (profile) {
        ASK(r, ":54,Rig,1#:52,po.2.retry,1#:52,po.3.retry,1#:55," + crc + "#", "OK#OK#OK#OK#");
      } else {
        ASK(r, ":52,po.2.retry,1#:52,po.3.retry,1#:23#", "OK#OK#OK#");
      }
      ASK(r, ":51,po.2.retry#", "1#");
      r.run(5 * kWait);
      TEST_ASSERT_EQUAL_HEX8(1, s.on);
      ASK(r, ":60#", "P,3,1,0,2,0,2,0#");
    }
    Rig r(e, s);  // nor after a reset
    TEST_ASSERT_EQUAL_HEX8(1, s.on);
    r.run(5 * kWait);
    TEST_ASSERT_EQUAL_HEX8(1, s.on);
    // The next trip after a clear has its retries.
    r.ask(":32#:62,2#");
    r.run(200);
    r.load(2, 9000);
    r.ask(":61,2,1#");
    r.off_after(2, 9000);
    TEST_ASSERT_UINT32_WITHIN(1, kWait, r.on_after(2, 5 * kWait));
  }
}

void test_a_reset_keeps_the_retries_that_are_left() {
  FakeEeprom e;
  FakeOutputs s;
  {
    Loaded r(e, s);
    r.ask(":52,po.2.retry,1#:23#");
    r.load(2, 9000);
    r.run(kWait + 500);  // one is used
    TEST_ASSERT_EQUAL_HEX8(5, s.on);
  }
  for (int i = 0; i < 2; ++i) {
    Rig r(e, s);
    TEST_ASSERT_UINT32_WITHIN(2, kWait, r.on_after(2, 2 * kWait));  // the wait starts again
    r.run(500);
    TEST_ASSERT_EQUAL_HEX8(5, s.on);
  }
  Rig r(e, s);
  TEST_ASSERT_EQUAL_UINT32(10 * kWait, r.on_after(2, 10 * kWait));
}

void test_outputs_without_a_measurement_do_not_trip() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#:61,2,1#");
  r.run(10000);
  TEST_ASSERT_EQUAL_HEX8(3, r.switches.on);
}

// --- Light Output (FW-42); its rules are in test_light

struct Lit : Rig {
  explicit Lit(FakeEeprom& e, bool safe = false) : Rig(e, safe) { ask(":32#:52,fp.fitted,1#"); }
};

void test_the_light_over_the_protocol() {
  FakeEeprom e;
  Rig r(e);
  ASK(r, ":80#:83,10#", "ERR,16#ERR,16#");
  r.ask(":32#");
  ASK(r, ":80#", "C,0,,0,0,0,,#");
  ASK(r, ":83,10#:83,0#", "ERR,19#OK#");  // `fp.fitted` is 0
  ASK(r, ":52,fp.fitted,1#:83,100#", "OK#OK#");
  ASK(r, ":80#", "C,0,,100,0,0,,#");
  r.run(300);
  ASK(r, ":80#", "C,0,,100,100,1,,#");
  TEST_ASSERT_FLOAT_WITHIN(0.03, 10, r.light.ma());
  for (const char* c : {":83#", ":83,#", ":83,-1#", ":83,x#", ":83,1.5#", ":83,10,1#", ":83,201#", ":83,99999999999#",
                        ":80,1#", ":86,1#"}) {
    ASK(r, c, "ERR,7#");
  }
  ASK(r, ":80#", "C,0,,100,100,1,,#");
  r.host.present = false;  // it stays on without a Host
  r.run(60000);
  r.host.present = true;
  ASK(r, ":80#", "C,0,,100,100,1,,#");
  ASK(r, ":52,fp.light_max,1500#:83,1500#", "OK#OK#");
  r.run(5000);
  const std::string limited = r.ask(":80#");  // by the power cap, at some 65.7 mA
  TEST_ASSERT_EQUAL_STRING("C,0,,1500,65", limited.substr(0, 12).c_str());
  TEST_ASSERT_EQUAL_STRING(",2,,#", limited.substr(13).c_str());
  ASK(r, ":83,0#:80#", "OK#C,0,,0,0,0,,#");
  TEST_ASSERT_EQUAL_UINT16(0, r.light.code);
}

void test_a_short_of_the_light_is_a_fault() {
  FakeEeprom e;
  Lit r(e);
  r.ask(":83,100#");
  r.run(300);
  r.light.wire = FakeLight::Wire::kShorted;
  r.run(10);
  TEST_ASSERT_EQUAL_UINT16(0, r.light.code);
  r.run(300);
  ASK(r, ":80#:33#", "C,0,,0,0,3,,#S,1,0,41,800#");
  ASK(r, ":83,100#:83,0#", "ERR,21#OK#");
  ASK(r, ":86#:80#:33#", "OK#C,0,,0,0,0,,#S,1,0,41,0#");
  r.light.wire = FakeLight::Wire::kPanel;
  r.run(1000);
  TEST_ASSERT_FALSE(r.light.on);
}

// The main loop with 12 V, a servo and nothing else to do.
void run_servo(Rig& r, std::uint32_t ms) {
  for (; ms > 0; --ms) {
    r.control.regulate(r.now);
    r.run(1);
  }
}

void test_the_servo_over_the_protocol() {
  FakeEeprom e;
  Rig r(e);
  ASK(r, ":87#:87,1#", "ERR,16#ERR,16#");
  r.ask(":32#");
  ASK(r, ":87#:87,1#", "V,0,0,0,#ERR,19#");
  r.ask(":52,fp.fitted,1#");
  for (const char* c : {":87,0#", ":87,-1#", ":87,1001#", ":87,x#", ":87,1,1#"}) ASK(r, c, "ERR,7#");
  ASK(r, ":87,20#:87#:87,1#", "OK#V,1,0,0,#ERR,8#");
  run_servo(r, 1500);
  ASK(r, ":87#:33#", "V,2,20,20,0#S,1,0,41,0#");
  TEST_ASSERT_EQUAL_HEX8(1, r.servo.sent.back()[2]);
  ASK(r, ":80#", "C,0,,0,0,0,,#");  // the cover is not driven yet

  r.ask(":52,fp.servo_id,7#:87,1#");
  run_servo(r, 2000);
  TEST_ASSERT_EQUAL_HEX8(7, r.servo.sent.back()[2]);
  ASK(r, ":87#:33#", "V,3,3,0,0#S,1,0,41,20000#");
  r.board.power = false;
  run_servo(r, 2000);
  r.board.power = true;
  run_servo(r, 2000);
  ASK(r, ":87,1#:86#:33#", "ERR,21#OK#S,1,0,41,0#");  // the loss of 12 V has not ended it
  r.servo.id = 7;
  r.servo.status = 0x21;
  ASK(r, ":87,1#", "OK#");
  run_servo(r, 2000);
  ASK(r, ":87#:33#", "V,2,1,1,21#S,1,0,41,20000#");
  r.ask(":86#:87,1000#");
  run_servo(r, 1500);
  ASK(r, ":52,fp.fitted,0#:52,fp.fitted,1#", "OK#OK#");  // in one packet
  TEST_ASSERT_EQUAL_STRING("V,4,", r.ask(":87#").substr(0, 4).c_str());
  r.servo.status = 0;
  ASK(r, ":86#:87,1000#", "OK#OK#");
  run_servo(r, 1500);
  const std::size_t sent = r.servo.sent.size();
  for (int ms = 0; ms < 100 && r.servo.sent.size() == sent; ++ms) run_servo(r, 1);  // a ping has just gone out
  ASK(r, ":52,fp.fitted,0#:52,fp.fitted,1#:87,1#", "OK#OK#OK#");
  run_servo(r, 1);
  ASK(r, ":87#", "V,1,0,0,0#");
  run_servo(r, 2000);
  ASK(r, ":87#", "V,2,1,1,0#");
  r.board.power = false;
  ASK(r, ":87,1#", "ERR,19#");
}

void test_a_fault_of_the_panel_supply() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#:52,fp.fitted,1#:83,100#");
  run_servo(r, 400);
  ASK(r, ":80#", "C,0,,100,100,1,,#");
  r.panel_supply.tripping = true;
  run_servo(r, 400);
  r.panel_supply.tripping = false;
  TEST_ASSERT_FALSE(r.light.on);
  ASK(r, ":80#:33#", "C,0,,0,0,0,,#S,1,0,41,400#");
  ASK(r, ":83,100#:87,1#:83,0#", "ERR,21#ERR,21#OK#");
  ASK(r, ":86#:33#:83,100#", "OK#S,1,0,41,0#OK#");
  run_servo(r, 400);
  ASK(r, ":80#", "C,0,,100,100,1,,#");
}

// A loss of 12 V that is over before the main loop looks: the servo starts again and is silent for a moment.
void test_a_short_loss_of_12_v_is_no_fault_of_the_servo() {
  for (std::uint32_t at = 1400; at < 1500; at += 7) {
    FakeEeprom e;
    Rig r(e);
    r.ask(":32#:52,fp.fitted,1#:87,1000#");
    run_servo(r, at);
    r.board.power = false;
    r.control.tick(r.now);
    r.board.power = true;
    r.servo.there = false;
    run_servo(r, 600);
    ASK(r, ":33#", "S,1,0,41,0#");
    TEST_ASSERT_EQUAL_STRING("V,4,", r.ask(":87#").substr(0, 4).c_str());
    r.servo.there = true;
    r.ask(":87,3#");
    run_servo(r, 1500);
    ASK(r, ":87#:33#", "V,2,3,3,0#S,1,0,41,0#");
  }
}

void test_the_servo_in_safe_mode() {
  FakeEeprom e;
  Rig r(e, true);
  r.ask(":32#:52,fp.fitted,1#");
  ASK(r, ":87,1#:87#", "ERR,19#V,0,0,0,#");
  run_servo(r, 2000);
  TEST_ASSERT_EQUAL(0, r.panel_supply.switches + r.panel_supply.reads);
}

void test_the_motor_drivers_over_the_protocol() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#:52,mot.1.fitted,1#:52,mot.2.fitted,1#");
  ASK(r, ":78,1#:79,1#:79,1,1#", "ERR,10#ERR,10#ERR,10#");  // only the bench image g0b1_coil has them
  ASK(r, ":40#", "H,412,3301,,,,0,,,,,#");
  run_servo(r, 1400);
  ASK(r, ":40#:33#", "H,412,3301,,,0,0,,,0,0,#S,1,0,41,0#");
  r.motors.driver[1].hot = 120;
  run_servo(r, 400);
  ASK(r, ":40#:33#", "H,412,3301,,,120,2,,,0,120,#S,1,0,141,0#");
  r.motors.driver[0].reset();
  r.motors.driver[1].hot = 0;
  run_servo(r, 400);
  ASK(r, ":40#:33#:76,1#:40#", "H,412,3301,,,0,4,,,0,0,#S,1,0,41,0#OK#H,412,3301,,,0,0,,,0,0,#");
  r.motors.driver[0].trouble = sim::Tmc2209::Trouble::kAbsent;
  run_servo(r, 1000);
  r.ask(":25#");  // the main loop polls the session all the time, run_servo() does not
  ASK(r, ":40#:33#", "H,412,3301,,,0,0,,,,0,#S,1,5,41,4000#");
  ASK(r, ":34,0#:33#", "OK#S,1,0,41,4000#");  // it was told once
  r.motors.driver[1].hot = 150;
  run_servo(r, 1000);
  r.ask(":25#");
  ASK(r, ":33#", "S,1,5,141,C000#");
  r.motors.driver[0].trouble = sim::Tmc2209::Trouble::kNone;
  r.motors.driver[1].hot = 0;
  r.motors.shorted = true;
  run_servo(r, 600);
  ASK(r, ":40#:33#", "H,412,3301,,,,0,,,,,#S,1,5,41,C100#");
  r.motors.shorted = false;
  ASK(r, ":76,2#:76#:76,0#:76,11#:76,1,1#", "ERR,19#ERR,7#ERR,7#ERR,7#ERR,7#");
  ASK(r, ":76,1#:34,0#:33#", "OK#OK#S,1,0,41,0#");
  run_servo(r, 1500);
  ASK(r, ":40#:33#", "H,412,3301,,,0,0,,,0,0,#S,1,0,41,0#");
  r.board.power = false;
  run_servo(r, 1000);
  ASK(r, ":40#:33#", "H,412,3301,,,,0,,,,,#S,1,0,40,0#");
  r.board.power = true;
  run_servo(r, 1000);
  ASK(r, ":40#:76,1#:52,mot.1.fitted,0#", "H,412,3301,,,0,4,,,0,0,#OK#OK#");
  run_servo(r, 5);
  ASK(r, ":40#", "H,412,3301,,,0,0,,,,0,#");
  TEST_ASSERT_FALSE(r.motors.enabled);
}

// Before #348 only the bench image has a command for it (`:78`).
// `:78` and `:79` are for the bench image.
void test_the_bench_commands_are_not_in_the_normal_image() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#:52,mot.1.fitted,1#:52,mot.2.fitted,1#");
  run_servo(r, 1700);
  for (int command : {77, 78, 79}) {
    for (const char* parameters : {"", ",1", ",1,100", ",2,-100", ",1,1", ",1,2"}) {
      TEST_ASSERT_EQUAL_STRING("ERR,10#", r.ask(":" + std::to_string(command) + parameters + "#").c_str());
    }
  }
  run_servo(r, 1000);
  TEST_ASSERT_FALSE(r.motors.enabled);
  TEST_ASSERT_EQUAL_UINT32(0, r.steps.edges[0] + r.steps.edges[1]);
}

void test_the_motor_drivers_in_safe_mode() {
  FakeEeprom e;
  Rig r(e, true);
  r.ask(":32#:52,mot.1.fitted,1#");
  run_servo(r, 2000);
  ASK(r, ":76,1#:76,2#:76,3#", "ERR,19#ERR,19#ERR,7#");
  TEST_ASSERT_FALSE(r.motors.on || r.motors.enabled);
}

void test_the_light_is_off_after_every_start() {
  for (bool safe : {false, true}) {
    FakeEeprom e;
    {
      Lit r(e);
      r.ask(":83,100#:23#");
    }
    Lit r(e, safe);
    r.run(5000);
    ASK(r, ":80#", "C,0,,0,0,0,,#");
    TEST_ASSERT_EQUAL_INT(0, r.light.switches);
    ASK(r, ":83,10#", safe ? "ERR,19#" : "OK#");
    ASK(r, ":83,0#", safe ? "ERR,19#" : "OK#");
  }
}

void test_a_restart_switches_the_light_off_first() {
  for (const char* c : {":22#", ":31#"}) {
    FakeEeprom e;
    Lit r(e);
    r.ask(":83,100#");
    r.run(300);
    TEST_ASSERT_TRUE(r.light.code > 0);
    r.ask(c);
    TEST_ASSERT_EQUAL_UINT16(0, r.light.code);
  }
}

void test_a_profile_without_a_panel_switches_the_light_off() {
  FakeEeprom e, other;
  Lit r(e);
  r.ask(":83,100#");
  r.run(300);
  Rig s(other);  // for the CRC
  s.ask(":32#:52,po.2.name,Camera#");
  const std::string crc = s.ask(":57#").substr(4, 8);
  ASK(r, ":54,Rig,1#:52,po.2.name,Camera#", "OK#OK#");
  ASK(r, ":80#", "C,0,,100,100,1,,#");
  ASK(r, ":55," + crc + "#", "OK#");
  r.run(5);
  ASK(r, ":80#", "C,0,,0,0,0,,#");
  TEST_ASSERT_FALSE(r.light.on);
}

// How long each LED is lit in 4 s, as "green red".
std::string lit(Rig& r) {
  int green = 0, red = 0;
  for (int i = 0; i < 4000; ++i) {
    r.run(1);
    green += r.leds.green, red += r.leds.red;
  }
  return std::to_string(green) + " " + std::to_string(red);
}
void expect_lit(const char* expected, Rig& r) {
  r.run(2);  // a change shows with the next poll
  TEST_ASSERT_EQUAL_STRING(expected, lit(r).c_str());
}

void test_the_leds_follow_the_host() {
  FakeEeprom e;
  Rig r(e);
  expect_lit("200 0", r);
  r.ask(":25#");  // no identify
  expect_lit("200 0", r);
  r.ask(":32#");
  expect_lit("4000 0", r);
  r.host.present = false;  // the cable
  expect_lit("200 0", r);
  r.host.present = true;
  expect_lit("4000 0", r);
  r.host.begun = true;  // the port was closed, or opened again
  r.control.poll(r.now, true);
  expect_lit("200 0", r);
}

void test_the_leds_without_12_v() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#");
  r.board.power = false;
  expect_lit("0 200", r);
  r.board.power = true;
  expect_lit("4000 0", r);
}

// Every fault that `:33#` can report now, until it is cleared.
void test_every_fault_lights_the_red_led() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#:52,fp.fitted,1#:52,fan.fitted,1#:52,led.on,0#");
  expect_lit("0 0", r);

  r.ask(":61,2,1#");
  r.run(1000);
  r.load(2, 8000);
  r.run(3000);
  expect_lit("0 4000", r);
  r.load(2, 0);
  r.ask(":62,2#");
  expect_lit("0 0", r);

  r.dew.load(1, 100);
  r.dew.load(2, 100);
  r.ask(":66,1,1,100#");
  r.run(1000);
  r.dew.load(1, 20000);
  r.run(3000);
  expect_lit("0 4000", r);
  r.ask(":67,1#");
  expect_lit("0 0", r);

  r.ask(":83,100#");
  r.run(300);
  r.light.wire = FakeLight::Wire::kShorted;
  r.run(300);
  expect_lit("0 4000", r);
  r.ask(":86#");
  expect_lit("0 0", r);

  for (const bool supply : {true, false}) {
    r.ask(":52,mot.2.fitted,1#");
    r.motors.shorted = supply;
    if (!supply) r.motors.driver[1].trouble = sim::Tmc2209::Trouble::kAbsent;
    run_servo(r, 1500);
    expect_lit("0 4000", r);
    r.motors.shorted = false;
    r.motors.driver[1].trouble = sim::Tmc2209::Trouble::kNone;
    r.ask(":76,1#");
    expect_lit("0 0", r);
    r.ask(":52,mot.2.fitted,0#");
  }

  r.mcu.tenths = 440;
  r.run(15000);
  r.fan.blocked = true;
  r.run(3200);
  expect_lit("0 4000", r);  // it waits for a restart
  r.ask(":89#:52,fan.fitted,0#");
  expect_lit("0 0", r);
}

void test_the_leds_in_safe_mode() {
  FakeEeprom e;
  Rig r(e, true);
  r.ask(":32#");
  expect_lit("0 2000", r);
}

void test_damaged_settings_blink_until_a_save() {
  FakeEeprom e;
  {
    Rig r(e);
    r.ask(":32#:52,led.on,0#:23#");
  }
  for (auto& byte : e.memory) byte = 0x55;
  Rig r(e);
  r.ask(":32#");
  expect_lit("0 2000", r);
  r.ask(":23#");
  expect_lit("4000 0", r);
}

void test_every_lock_is_released() {
  FakeEeprom e;
  Loaded r(e);
  r.ask(":60#:33#:61,2,1#:61,1,0#:61,9,0#:62,2#:62,9#:61,4,1#");
  TEST_ASSERT_EQUAL_INT(0, r.switches.locks);
}

// --- Fan Output (FW-44); its rules are in test_fan

void test_the_fan_over_the_protocol() {
  FakeEeprom e;
  Rig r(e);
  r.mcu.tenths = 440;
  ASK(r, ":88#", "ERR,16#");
  r.ask(":32#");
  r.run(20000);
  ASK(r, ":88#", "A,0,0,0#");
  TEST_ASSERT_EQUAL_INT(0, r.fan.starts);
  ASK(r, ":52,fan.fitted,1#", "OK#");
  r.run(500);
  ASK(r, ":88#", "A,2,100,#");
  r.run(10000);
  ASK(r, ":88#", "A,2,60,1800#");
  r.board.power = false;
  r.run(10);
  ASK(r, ":88#", "A,1,0,0#");
  r.board.power = true;
  r.run(10000);
  r.fan.blocked = true;
  r.run(3200);
  ASK(r, ":88#:33#", "A,3,0,0#S,1,0,41,1000#");
  r.run(65000);
  ASK(r, ":88#:33#", "A,4,60,0#S,1,0,41,1000#");
  ASK(r, ":88,1#:89,1#", "ERR,7#ERR,7#");
  ASK(r, ":89#:88#:33#", "OK#A,2,60,0#S,1,0,41,0#");
  r.run(3200);
  ASK(r, ":52,fan.fitted,0#:88#:33#", "OK#A,0,0,0#S,1,0,41,0#");
  r.run(10);
  TEST_ASSERT_FALSE(r.fan.on);
}

// The commands of one USB packet run at once, and no loop comes in between.
void test_not_fitted_and_fitted_again_at_once() {
  FakeEeprom e;
  Rig r(e);
  r.mcu.tenths = 440;
  r.fan.blocked = true;
  r.ask(":32#:52,fan.fitted,1#");
  r.run(11000);
  ASK(r, ":88#:33#", "A,3,0,0#S,1,0,41,1000#");
  r.host.bytes = ":52,fan.fitted,0#:52,fan.fitted,1#:88#:33#";
  r.board.sent.clear();
  r.control.poll(r.now, true);
  TEST_ASSERT_EQUAL_STRING("OK#OK#A,1,0,0#S,1,0,41,0#", r.board.sent.c_str());
  r.run(80000);
  TEST_ASSERT_EQUAL_INT(1 + 4, r.fan.starts);  // three new restarts

  r.ask(":52,fp.fitted,1#:83,100#");
  r.run(600);
  TEST_ASSERT_TRUE(r.light.code > 0);
  for (const char* off : {":52,fp.fitted,0#", ":24#"}) {
    r.host.bytes = std::string(off) + ":52,fp.fitted,1#";
    r.control.poll(r.now, true);
    TEST_ASSERT_EQUAL_UINT16_MESSAGE(0, r.light.code, off);
    r.run(600);
    ASK(r, ":80#", "C,0,,0,0,0,,#");
    r.ask(":83,100#");
    r.run(600);
    TEST_ASSERT_TRUE(r.light.code > 0);
  }
}

void test_the_fan_in_safe_mode() {
  FakeEeprom e;
  Rig r(e, true);
  r.mcu.tenths = 1000;
  r.ask(":32#");
  ASK(r, ":52,fan.fitted,1#:89#", "OK#OK#");
  r.run(20000);
  ASK(r, ":88#", "A,0,0,0#");
  TEST_ASSERT_EQUAL_INT(0, r.fan.starts);
}

// ---- The input latch (FW-13, FW-16)

// The box as a whole: an input latch takes 12 V from everything behind it.
struct Whole : Rig {
  using Rig::Rig;
  std::int32_t idle_ma = 1000;
  void go(std::uint32_t ms) {
    for (; ms > 0; --ms) {
      board.power = !input_switch.off && input.sample.bus >= 7200;
      input.sample.shunt = static_cast<std::int16_t>(board.power ? idle_ma * 121 / 125 : 0);
      control.poll(now, !control.poll_trip(now, control.bus_idle()));  // as the main loop does
      run(1);
    }
  }
  std::string say(const std::string& s) {
    board.sent.clear();
    host.bytes += s;
    go(20);
    return board.sent;
  }
  void trip() {
    idle_ma = 12000;
    go(2300);
    TEST_ASSERT_TRUE(input_switch.off);
  }
};

void test_the_input_latch_over_the_protocol() {
  FakeEeprom e;
  Whole r(e);
  r.say(":32#:61,2,1#");
  TEST_ASSERT_EQUAL_STRING("I,1,12000,1000,#", r.say(":63#").c_str());
  r.idle_ma = 11200;
  r.go(300);
  TEST_ASSERT_EQUAL_STRING("S,1,0,3,0#", r.say(":33#").c_str());  // the warning
  r.trip();
  r.go(100);
  TEST_ASSERT_EQUAL_STRING("S,1,0,0,2000#I,2,12000,0,12000#", r.say(":33#:63#").c_str());
  TEST_ASSERT_EQUAL_STRING("P,3,4,,4,,4,#ERR,19#", r.say(":60#:61,3,1#").c_str());
  TEST_ASSERT_TRUE(r.leds.red);
  TEST_ASSERT_FALSE(r.leds.green);
  TEST_ASSERT_EQUAL_STRING("ERR,7#ERR,7#", r.say(":64,1#:64 1#").c_str());
  TEST_ASSERT_TRUE(r.input_switch.off);
  r.idle_ma = 1000;
  TEST_ASSERT_EQUAL_STRING("OK#", r.say(":64#").c_str());
  TEST_ASSERT_FALSE(r.input_switch.off);
  TEST_ASSERT_EQUAL_STRING("S,1,0,1,0#I,1,12000,1000,12000#", r.say(":33#:63#").c_str());
  TEST_ASSERT_EQUAL(3, r.switches.on);  // as before the latch
}

void test_the_input_held_off_over_the_protocol() {
  FakeEeprom e;
  Whole r(e);
  r.say(":32#");
  r.input.sample.bus = 7920;  // 9.9 V
  r.go(1900);
  TEST_ASSERT_EQUAL_STRING("I,1,9900,1000,#", r.say(":63#").c_str());
  r.go(200);
  TEST_ASSERT_EQUAL_STRING("S,1,0,0,0#I,3,9900,0,#ERR,7#", r.say(":33#:63#:64#").c_str());
  TEST_ASSERT_FALSE(r.leds.red);  // as without 12 V
  r.input.sample.bus = 9600;
  r.go(5100);
  TEST_ASSERT_EQUAL_STRING("S,1,0,1,0#I,1,12000,1000,#", r.say(":33#:63#").c_str());
}

void test_the_last_trip_survives_a_power_cut() {
  FakeEeprom e;
  {
    Whole r(e);
    r.trip();
    r.go(20);
  }
  Whole r(e);  // a power-on: the switch is a new one
  TEST_ASSERT_FALSE(r.input_switch.off);
  r.say(":32#");
  TEST_ASSERT_EQUAL_STRING("S,1,0,1,0#I,1,12000,1000,12000#", r.say(":33#:63#").c_str());
}

void test_a_trip_that_cannot_be_stored() {
  FakeEeprom e;
  Whole r(e);
  r.say(":32#");
  e.protect = true;
  r.trip();
  r.go(100);
  TEST_ASSERT_EQUAL_STRING("S,1,4,0,2000#I,2,12000,0,12000#", r.say(":33#:63#").c_str());
  TEST_ASSERT_EQUAL_STRING("OK#S,1,0,0,2000#", r.say(":34,0#:33#").c_str());
}

// The value goes first, and a save that a Host asks for in the same moment waits.
void test_a_save_right_after_the_latch() {
  for (std::uint32_t phase = 0; phase < 30; ++phase) {
    FakeEeprom e;
    {
      Whole r(e);
      r.say(":32#:52,box.name,Shed#");
      r.idle_ma = 12000;
      while (!r.input_switch.off) r.go(1);
      r.go(phase);
      r.host.bytes = ":23#";
      r.board.sent.clear();
      for (int i = 0; i < 2000 && r.board.sent.empty(); ++i) r.go(1);
      TEST_ASSERT_EQUAL_STRING("OK#", r.board.sent.c_str());
    }
    Whole r(e);
    r.say(":32#");
    TEST_ASSERT_EQUAL_STRING("Shed#I,1,12000,1000,12000#", r.say(":51,box.name#:63#").c_str());
  }
}

void test_a_latched_input_in_safe_mode() {
  FakeEeprom e;
  Whole r(e, true);
  r.say(":32#");
  TEST_ASSERT_EQUAL_STRING("I,,12000,1000,#ERR,19#", r.say(":63#:64#").c_str());
  r.input_switch.memory = true;
  r.control.start();
  TEST_ASSERT_EQUAL_STRING("2000#", r.say(":33#").substr(r.board.sent.rfind(',') + 1).c_str());
  TEST_ASSERT_EQUAL_STRING("I,2,", r.say(":63#").substr(0, 4).c_str());
}

// 12 V goes with a pulse of the heating three times: that is no fault of the strap (FW-10).
void test_an_input_latch_is_no_fault_of_an_output() {
  FakeEeprom e;
  Whole r(e);
  r.say(":32#:61,2,1#:66,1,1,100#");
  r.load(1, 4000);
  r.load(2, 2500);
  r.go(1500);
  for (int i = 0; i < 6; ++i) {
    r.trip();
    r.go(50);
    r.idle_ma = 1000;
    TEST_ASSERT_EQUAL_STRING("OK#", r.say(":64#").c_str());
    r.go(i % 2 == 0 ? 100 : 1500);
    TEST_ASSERT_EQUAL_STRING("S,1,0,5,0#", r.say(":33#").c_str());
  }
  TEST_ASSERT_EQUAL(3, r.switches.on);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_settings_survive_a_restart);
  RUN_TEST(test_safe_mode_does_not_read_the_eeprom);
  RUN_TEST(test_commands_wait_for_the_bus_and_for_room);
  RUN_TEST(test_a_new_host_is_seen_while_the_bus_is_taken);
  RUN_TEST(test_a_pulled_cable_ends_a_profile_load);
  RUN_TEST(test_outputs_switch);
  RUN_TEST(test_adc_sums_to_voltage);
  RUN_TEST(test_sense_voltage_to_current);
  RUN_TEST(test_output_currents);
  RUN_TEST(test_each_output_has_its_own_gain);
  RUN_TEST(test_bad_switch_commands_change_nothing);
  RUN_TEST(test_protected_output_needs_force);
  RUN_TEST(test_without_12_v);
  RUN_TEST(test_boot_state_after_a_power_on);
  RUN_TEST(test_last_state_after_a_reset);
  RUN_TEST(test_safe_mode_keeps_the_outputs_working);
  RUN_TEST(test_overload_is_judged_without_rounding_or_overflow);
  RUN_TEST(test_both_stages_trip_in_time);
  RUN_TEST(test_a_pulsed_overload_trips_in_the_time_of_the_slow_stage);
  RUN_TEST(test_an_overload_trips_at_every_pulse_period);
  RUN_TEST(test_pulses_with_a_mean_below_the_slow_stage_do_not_trip);
  RUN_TEST(test_the_fast_stage_does_not_add_pulses_up);
  RUN_TEST(test_the_balance_starts_new_and_the_inrush_does_not_count);
  RUN_TEST(test_a_steady_overload_trips_after_2_s);
  RUN_TEST(test_a_pulsed_overload_trips_without_12_v);
  RUN_TEST(test_a_pulsed_overload_after_the_inrush_time_without_12_v);
  RUN_TEST(test_the_balance_follows_a_new_level);
  RUN_TEST(test_a_level_raised_above_the_load_starts_the_slow_stage_again);
  RUN_TEST(test_missing_readings_stop_the_time_of_the_slow_stage);
  RUN_TEST(test_a_dropout_leaves_the_slow_stage_alone);
  RUN_TEST(test_every_return_of_12_v_brings_a_new_inrush_time);
  RUN_TEST(test_short_losses_of_12_v_do_not_hide_an_overload);
  RUN_TEST(test_what_follows_a_short_overload);
  RUN_TEST(test_the_balance_at_the_largest_readings);
  RUN_TEST(test_the_trip_follows_its_settings);
  RUN_TEST(test_inrush_is_ignored_after_switch_on);
  RUN_TEST(test_inrush_is_ignored_when_12_v_comes);
  RUN_TEST(test_trips_while_12_v_is_down);
  RUN_TEST(test_a_switch_fault_latches_at_once_and_only_its_output);
  RUN_TEST(test_samples_from_before_the_switch_on_are_no_fault);
  RUN_TEST(test_samples_from_before_a_retry_are_no_fault);
  RUN_TEST(test_a_switch_fault_latches_at_once_without_12_v);
  RUN_TEST(test_the_setting_does_not_switch_a_latched_output_on);
  RUN_TEST(test_a_short_that_takes_12_v_down_latches_its_output);
  RUN_TEST(test_the_short_recorded_on_the_prototype);
  RUN_TEST(test_five_losses_have_to_come_within_100_ms);
  RUN_TEST(test_a_loss_counts_only_with_a_high_sample_beside_it);
  RUN_TEST(test_losses_of_12_v_alone_latch_nothing);
  RUN_TEST(test_the_rule_waits_for_one_second_of_12_v);
  RUN_TEST(test_a_long_high_current_is_no_short);
  RUN_TEST(test_one_output_at_a_time_and_the_host_output_last);
  RUN_TEST(test_an_output_with_a_recent_loss_goes_before_the_host_output);
  RUN_TEST(test_switching_off_without_12_v);
  RUN_TEST(test_switching_a_latched_output_off_without_12_v);
  RUN_TEST(test_switching_off_without_12_v_forgets_the_losses);
  RUN_TEST(test_old_losses_do_not_touch_an_output);
  RUN_TEST(test_a_shorted_strap_does_not_cost_the_host_output);
  RUN_TEST(test_a_short_on_an_output_latches_that_and_no_heater);
  RUN_TEST(test_safe_mode_heats_no_more_than_max_allowed);
  RUN_TEST(test_safe_mode_allows_less_and_lost_memory_nothing);
  RUN_TEST(test_a_profile_load_switches_no_dew_channel);
  RUN_TEST(test_an_output_never_comes_on_by_itself);
  RUN_TEST(test_an_output_switched_on_into_a_short);
  RUN_TEST(test_such_a_short_can_be_retried);
  RUN_TEST(test_safe_mode_does_not_judge_losses_of_12_v);
  RUN_TEST(test_a_reset_during_a_clear_leaves_the_output_off);
  RUN_TEST(test_hex_digits);
  RUN_TEST(test_a_latched_output_waits_for_a_clear);
  RUN_TEST(test_clear_holds_the_switch_off_for_100_ms);
  RUN_TEST(test_bad_clear_commands);
  RUN_TEST(test_a_latched_host_output);
  RUN_TEST(test_latched_faults_survive_a_reset_but_not_a_power_on);
  RUN_TEST(test_retry_three_times_then_stay_off);
  RUN_TEST(test_a_retry_that_holds_leaves_the_output_on);
  RUN_TEST(test_a_switch_fault_is_never_retried);
  RUN_TEST(test_what_stops_a_retry);
  RUN_TEST(test_a_reset_keeps_the_retries_that_are_left);
  RUN_TEST(test_outputs_without_a_measurement_do_not_trip);
  RUN_TEST(test_the_light_over_the_protocol);
  RUN_TEST(test_a_short_of_the_light_is_a_fault);
  RUN_TEST(test_the_servo_over_the_protocol);
  RUN_TEST(test_a_fault_of_the_panel_supply);
  RUN_TEST(test_a_short_loss_of_12_v_is_no_fault_of_the_servo);
  RUN_TEST(test_the_servo_in_safe_mode);
  RUN_TEST(test_the_motor_drivers_over_the_protocol);
  RUN_TEST(test_the_bench_commands_are_not_in_the_normal_image);
  RUN_TEST(test_the_motor_drivers_in_safe_mode);
  RUN_TEST(test_the_light_is_off_after_every_start);
  RUN_TEST(test_a_restart_switches_the_light_off_first);
  RUN_TEST(test_a_profile_without_a_panel_switches_the_light_off);
  RUN_TEST(test_the_fan_over_the_protocol);
  RUN_TEST(test_not_fitted_and_fitted_again_at_once);
  RUN_TEST(test_the_fan_in_safe_mode);
  RUN_TEST(test_the_leds_follow_the_host);
  RUN_TEST(test_the_leds_without_12_v);
  RUN_TEST(test_every_fault_lights_the_red_led);
  RUN_TEST(test_the_leds_in_safe_mode);
  RUN_TEST(test_damaged_settings_blink_until_a_save);
  RUN_TEST(test_every_lock_is_released);
  RUN_TEST(test_the_input_latch_over_the_protocol);
  RUN_TEST(test_the_input_held_off_over_the_protocol);
  RUN_TEST(test_the_last_trip_survives_a_power_cut);
  RUN_TEST(test_a_trip_that_cannot_be_stored);
  RUN_TEST(test_a_save_right_after_the_latch);
  RUN_TEST(test_a_latched_input_in_safe_mode);
  RUN_TEST(test_an_input_latch_is_no_fault_of_an_output);
  return UNITY_END();
}
