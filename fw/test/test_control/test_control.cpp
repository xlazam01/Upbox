// SPDX-License-Identifier: GPL-3.0-or-later
// The part of the main loop that the box and the simulator share.
#include <unity.h>

#include <string>

#include "../support/fake_board.h"
#include "../support/fake_eeprom.h"
#include "../support/fake_outputs.h"
#include "upbox/adc.h"
#include "upbox/control.h"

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
  Control control{eeprom, switches, host, board};
  std::uint32_t now = 0;

  explicit Rig(FakeEeprom& e, bool safe = false) : Rig(e, own_switches, safe) {}
  Rig(FakeEeprom& e, FakeOutputs& s, bool safe = false) : eeprom(e), switches(s) {
    board.safe = safe;
    control.start();
  }
  std::string ask(const std::string& s) {
    board.sent.clear();
    host.bytes += s;
    do {
      control.poll(now++, true);
    } while (!control.bus_idle() || !host.bytes.empty());
    return board.sent;
  }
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
  // 256 scans of 4 samples at VDDA = 3.3 V. The reference has 1.2 V: 1638 at 3.0 V, 1489 at 3.3 V.
  constexpr std::uint32_t n = 1024;
  TEST_ASSERT_EQUAL_INT32(0, upbox::adc_uv(0, 1489 * n, 1638));
  TEST_ASSERT_INT32_WITHIN(1000, 500000, upbox::adc_uv(620 * n, 1489 * n, 1638));
  TEST_ASSERT_INT32_WITHIN(2000, 3300000, upbox::adc_uv(4095 * n, 1489 * n, 1638));
  // The same voltage at another VDDA, 3.0 V
  TEST_ASSERT_INT32_WITHIN(1000, 500000, upbox::adc_uv(682 * n, 1638 * n, 1638));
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
  r.switches.uv[2] = 1999999;
  ASK(r, ":60#", "P,3,1,5000,1,0,1,19733#");
  r.switches.uv[2] = 2000000;
  ASK(r, ":60#", "P,3,1,5000,1,0,1,#");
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
  for (const char* c : {":61,2,0#", ":61,3,1#", ":61,1,0#", ":61,1,0,F#"}) ASK(r, c, "ERR,19#");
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
    ASK(r, ":32#:52,po.2.boot,1#:23#", "UPBOX,BASE1,FW0.1.0,1,206B35645830,10#OK#OK#");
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
  return UNITY_END();
}
