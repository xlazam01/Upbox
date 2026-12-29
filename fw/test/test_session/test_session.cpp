// SPDX-License-Identifier: GPL-3.0-or-later
#include <unity.h>

#include <algorithm>
#include <random>
#include <string>

#include "../support/fake_ambient.h"
#include "../support/fake_board.h"
#include "../support/fake_dew.h"
#include "../support/fake_eeprom.h"
#include "../support/fake_fan.h"
#include "../support/fake_input.h"
#include "../support/fake_input_switch.h"
#include "../support/fake_inside_air.h"
#include "../support/fake_light.h"
#include "../support/fake_mcu.h"
#include "../support/fake_motion.h"
#include "../support/fake_motors.h"
#include "../support/fake_outputs.h"
#include "../support/fake_probes.h"
#include "../support/fake_servo.h"
#include "upbox/session.h"

using namespace upbox;

void setUp() {}
void tearDown() {}

struct Rig {
  FakeEeprom& eeprom;
  Settings settings;
  SettingsStore store{eeprom};
  FakeBoard board;
  FakeOutputs switches;
  PowerOutputs outputs{switches, settings};
  FakeDew dew_switches;
  DewChannels dew{dew_switches, settings};
  FakeInput sensors;
  InputMeter input{sensors, settings};
  FakeInputSwitch input_switch;
  InputGuard guard{input_switch, sensors, input, settings, eeprom};
  FakeMotion motion;
  FakeAmbient sensor;
  AmbientReader ambient{sensor};
  FakeProbes probes;
  FakeInsideAir air_sensor;
  InsideAirReader inside_air{air_sensor};
  FakeMcu mcu;
  FakeLight sink;
  LightOutput light{sink, settings, sensors, mcu};
  FakePanelSupply panel_supply;
  FakeServo servo;
  FlatPanel panel{panel_supply, servo, light, settings, sensors};
  FakeMotors drivers;
  FakeStops stops;
  MotorDrivers motors{drivers, drivers, settings, sensors, stops};
  FakeFan fan_port;
  FanOutput fan{fan_port, settings, mcu};
  Session session{settings, store, outputs, dew, light, panel, motors, fan, input, guard, ambient, probes, inside_air, mcu, motion, board};
  std::uint32_t now = 0;

  explicit Rig(FakeEeprom& e, bool identify = true) : eeprom(e) {
    store.load(settings);
    outputs.start();
    if (identify) ask(":32#");
  }
  std::string ask(const std::string& s) {
    board.sent.clear();
    for (char c : s) {
      for (int i = 0; !session.ready() && i < 100000; ++i) session.poll(now++);
      session.feed(static_cast<std::uint8_t>(c));
    }
    for (int i = 0; !session.ready() && i < 100000; ++i) session.poll(now++);
    return board.sent;
  }
};

#define ASK(rig, command, expected) \
  TEST_ASSERT_EQUAL_STRING_MESSAGE(expected, (rig).ask(command).c_str(), std::string(command).c_str())

void test_identify() {
  FakeEeprom e;
  Rig r(e, false);
  ASK(r, ":32#", "UPBOX,BASE1,FW0.1.0,1,206B35645830,1A#");
}

void test_locked_until_identified() {
  FakeEeprom e;
  Rig r(e, false);
  ASK(r, ":25#", "OK#");
  for (int n = 0; n < 100; ++n) {
    if (n == 25 || n == 32) continue;
    const std::string c = std::string(":") + char('0' + n / 10) + char('0' + n % 10) + "#";
    ASK(r, c, "ERR,16#");
  }
  ASK(r, ":zz#", "ERR,16#");
  TEST_ASSERT_EQUAL_INT(0, r.board.restarts);
  ASK(r, ":32#:33#", "UPBOX,BASE1,FW0.1.0,1,206B35645830,1A#S,1,0,1,0#");
  r.session.port_opened();
  ASK(r, ":33#", "ERR,16#");
}

void test_opening_the_port_drops_a_half_command() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":2");
  r.session.port_opened();
  ASK(r, "2#:25#", "OK#");
  TEST_ASSERT_EQUAL_INT(0, r.board.restarts);
}

void test_box_name_set_saved_and_kept() {
  FakeEeprom e;
  {
    Rig r(e);
    ASK(r, ":51,box.name#", "#");
    ASK(r, ":52,box.name,Shed 1#", "OK#");
    ASK(r, ":51,box.name#", "Shed 1#");
    ASK(r, ":33#", "S,1,0,41,0#");  // 12 V present, not saved
    ASK(r, ":23#", "OK#");
    ASK(r, ":33#", "S,1,0,1,0#");
  }
  Rig r(e);
  ASK(r, ":51,box.name#", "Shed 1#");
}

void test_get_set_errors() {
  FakeEeprom e;
  Rig r(e);
  ASK(r, ":51,nope#", "ERR,7#");
  ASK(r, ":52,nope,1#", "ERR,7#");
  ASK(r, ":58#", "#");
  ASK(r, ":52,led.on#", "ERR,7#");
  ASK(r, ":52,led.on,2#", "ERR,7#");
  ASK(r, ":58#", "led.on#");
  ASK(r, ":52,led.on,#", "ERR,7#");
  ASK(r, ":52,box.name,a,b#", "ERR,7#");
  ASK(r, ":52,mot.1.run_ma,100#", "ERR,22#");
  ASK(r, ":58#", "mot.1.hold_ma#");
  ASK(r, ":51,mot.1.run_ma#", "300#");
  ASK(r, ":52,cal.in.temp,-50#", "OK#");
  ASK(r, ":58#", "#");
  ASK(r, ":51,cal.in.temp#", "-50#");
}

void test_describe_lists_every_setting() {
  FakeEeprom e;
  Rig r(e);
  ASK(r, ":50#", "N,136,1#");
  ASK(r, ":53,0#", "box.name,B,t,0,15,#");
  ASK(r, ":53,136#", "ERR,7#");
  ASK(r, ":53,-1#", "ERR,7#");
  ASK(r, ":53#", "ERR,7#");
  for (int i = 0; i < 136; ++i) {
    const std::string line = r.ask(":53," + std::to_string(i) + "#");
    TEST_ASSERT_EQUAL_INT(5, std::count(line.begin(), line.end(), ','));
  }
}

void test_reset_to_defaults_keeps_box_settings() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":52,box.name,Shed#:52,po.2.name,Camera#");
  ASK(r, ":24#", "OK#");
  ASK(r, ":51,box.name#:51,po.2.name#", "Shed##");
}

void test_failed_save_is_an_error_and_sticks() {
  FakeEeprom e;
  Rig r(e);
  e.silent = true;
  ASK(r, ":23#", "ERR,4#");
  ASK(r, ":34#", "E,4#");
  ASK(r, ":33#", "S,1,4,11,0#");
  ASK(r, ":34,1#", "ERR,7#");
  ASK(r, ":34,0#", "OK#");
  ASK(r, ":34#", "E,0#");
  e.silent = false;
  ASK(r, ":23#", "OK#");
  ASK(r, ":33#", "S,1,0,1,0#");
}

void test_host_leaves_during_a_save() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":52,box.name,Shed#");
  r.board.sent.clear();
  for (char c : std::string(":23#")) r.session.feed(static_cast<std::uint8_t>(c));
  TEST_ASSERT_FALSE(r.session.ready());
  r.session.port_opened();
  ASK(r, ":32#", "UPBOX,BASE1,FW0.1.0,1,206B35645830,1A#");  // no stray OK#
  TEST_ASSERT_EQUAL_STRING("Shed", Rig(e).settings.text(Key::box_name));
}

void test_restart_answers_first() {
  FakeEeprom e;
  Rig r(e);
  ASK(r, ":31,1#", "ERR,7#");
  TEST_ASSERT_EQUAL_INT(0, r.board.restarts);
  ASK(r, ":31#", "OK#");
  TEST_ASSERT_TRUE(r.board.into == Board::Restart::kBootloader);
  ASK(r, ":22#", "OK#");
  TEST_ASSERT_TRUE(r.board.into == Board::Restart::kFirmware);
  TEST_ASSERT_EQUAL_INT(2, r.board.restarts);
}

void test_status_flags_and_reset_information() {
  FakeEeprom e;
  Rig r(e);
  r.board.power = false;
  r.board.crystal = false;
  r.board.safe = true;
  ASK(r, ":33#", "S,1,0,230,0#");
  ASK(r, ":46#", "R,1C,3,1#");
  ASK(r, ":23#", "ERR,19#");  // would overwrite settings that were never read
  TEST_ASSERT_EQUAL_INT(0, e.writes);
}

void test_input() {
  FakeEeprom e;
  Rig r(e);
  ASK(r, ":63#", "I,1,12000,1000,#");
  ASK(r, ":63,1#", "ERR,7#");
  ASK(r, ":52,cal.in.gain,10200#:63#", "OK#I,1,12000,1020,#");
  r.sensors.air = 750;  // 50 K above the calibration
  ASK(r, ":63#", "I,1,12000,1026,#");
}

void test_input_on_usb_power() {
  FakeEeprom e;
  Rig r(e);
  r.board.power = false;
  r.sensors.sample = {-3, 40};
  ASK(r, ":63#", "I,0,50,0,#");
  ASK(r, ":33#", "S,1,0,0,0#");
  r.sensors.sample = {5, 12800};  // the input stage is off above its window, and the voltage is still read
  ASK(r, ":63#", "I,0,16000,5,#");
}

void test_input_that_is_not_measured() {
  FakeEeprom e;
  Rig r(e);
  r.sensors.measured = false;
  r.board.power = false;
  ASK(r, ":63#", "I,0,,,#");
  r.board.safe = true;
  ASK(r, ":63#", "I,,,,#");
}

void test_ambient() {
  FakeEeprom e;
  Rig r(e);
  const auto run = [&r](std::uint32_t ms) {
    for (; ms > 0; --ms) r.ambient.poll(r.now++, true);
  };
  ASK(r, ":90#", "ERR,14#");  // not read yet
  r.sensor.set(48, 870);
  run(100);
  ASK(r, ":90#", "W,2,48,870,28#");  // the example of sw/protocol
  ASK(r, ":90,1#", "ERR,7#");
  r.sensor.set(-200, 500);
  run(5100);
  ASK(r, ":90#", "W,2,-200,500,-278#");
  r.sensor.plugged = false;
  run(60000);
  ASK(r, ":90#:33#", "ERR,14#S,1,0,1,0#");  // a rejection, so not in the status
  r.sensor.plugged = true;
  run(5100);
  ASK(r, ":90#", "W,2,-200,500,-278#");
}

void test_dew_probes() {
  FakeEeprom e;
  Rig r(e);
  ASK(r, ":65#", "D,2,0,0,0,0,,0,0,0,0,,0,0#");
  r.probes.set(1, 8192);
  ASK(r, ":65#", "D,2,0,0,0,0,250,0,0,0,0,,0,0#");
  r.probes.set(2, 4 * 3741);
  r.board.power = false;  // the probes need no 12 V
  ASK(r, ":65#", "D,2,4,0,0,,250,4,0,0,,-200,0,0#");
  r.board.power = true;
  r.probes.set(1, 40);  // shorted
  ASK(r, ":65#", "D,2,0,0,0,0,,0,0,0,0,-200,0,0#");
  r.probes.measured = false;
  ASK(r, ":65#", "D,2,0,0,0,0,,0,0,0,0,,0,0#");
  ASK(r, ":65,1#", "ERR,7#");
  ASK(r, ":33#", "S,1,0,1,0#");  // a missing probe is no fault
}

void test_dew_channels() {
  FakeEeprom e;
  Rig r(e);
  const auto run = [&r](std::uint32_t ms) {
    for (; ms > 0; --ms) r.dew.tick(r.now++, outputs_powered(r.board));
  };
  r.dew.start(false);
  run(1001);  // 12 V is steady
  r.dew_switches.load(1, 1000), r.dew_switches.load(2, 1500);
  ASK(r, ":66,1,1,10#", "OK#");
  ASK(r, ":66 2,1,100#", "OK#");
  ASK(r, ":65#", "D,2,1,1,10,,,1,1,100,,,10,100#");  // not measured yet
  run(200);
  ASK(r, ":65#", "D,2,1,1,10,1000,,1,1,100,1500,,10,100#");
  ASK(r, ":66,2,0#", "OK#");
  ASK(r, ":65#", "D,2,1,1,10,1000,,0,0,0,0,,10,100#");
  ASK(r, ":66,2,1#", "OK#");  // with the last duty
  r.dew_switches.uv[1] = 2500000;
  run(10);
  ASK(r, ":65#:33#", "D,2,1,1,10,1000,,3,0,0,0,,10,100#S,1,0,1,20#");
  ASK(r, ":66,2,1,5#", "ERR,21#");
  ASK(r, ":66,2,0#", "OK#");
  ASK(r, ":67,2#", "OK#");
  ASK(r, ":65#:33#", "D,2,1,1,10,1000,,0,0,0,0,,10,100#S,1,0,1,0#");
  r.dew_switches.load(1, 3000);
  run(200);
  ASK(r, ":65#:33#", "D,2,2,0,0,0,,0,0,0,0,,10,100#S,1,0,1,10#");
  ASK(r, ":67,1#", "OK#");
  for (const char* bad : {":66#", ":66,1#", ":66,1,#", ":66,1,3#", ":66,1,1,#", ":66,1,1,101#", ":66,1,1,-1#", ":66,1,1,5,5#",
                          ":66,1,10#", ":66,0,1#", ":66,5,1#", ":66,1,1,5x#", ":67#", ":67,0#", ":67,5#", ":67,1,1#"}) {
    ASK(r, bad, "ERR,7#");
  }
  ASK(r, ":66,3,2#:66,3,1,5#:67,4#", "ERR,19#ERR,19#ERR,19#");
  r.board.power = false;
  ASK(r, ":66,1,1,5#:66,1,2#:66,1,0#", "ERR,19#ERR,19#OK#");
  r.board.safe = true;  // the channels work without the I2C devices (FW-05)
  ASK(r, ":66,1,1,5#:65#", "OK#D,2,1,1,0,0,,0,0,0,0,,5,100#");  // the clear takes 100 ms
  run(200);
  ASK(r, ":65#", "D,2,1,1,5,3000,,0,0,0,0,,5,100#");
}

void test_housekeeping() {
  FakeEeprom e;
  Rig r(e);
  const auto run = [&r](std::uint32_t ms) {
    for (; ms > 0; --ms) r.inside_air.poll(r.now++, true);
  };
  ASK(r, ":40#", "H,412,3301,,,,0,,,,,#");  // the inside air is not read yet
  r.air_sensor.set(-15, 455);
  run(50);
  ASK(r, ":40#", "H,412,3301,,,,0,-15,455,,,#");
  ASK(r, ":40,1#", "ERR,7#");
  r.mcu.tenths = -3;
  ASK(r, ":40#", "H,-3,3301,,,,0,-15,455,,,#");
  r.mcu.temperature_known = false;
  ASK(r, ":40#", "H,,3301,,,,0,-15,455,,,#");
  r.mcu.supply_known = false;
  ASK(r, ":40#", "H,,,,,,0,-15,455,,,#");
  r.board.crystal = false;
  ASK(r, ":40#:33#", "H,,,,,,8,-15,455,,,#S,1,0,201,0#");
  r.air_sensor.fitted = false;
  run(5050);
  ASK(r, ":40#", "H,,,,,,8,,,,,#");
}

// Nothing but the mover of #348 will switch coils on, so the test does it itself.
struct Holding : Rig {
  explicit Holding(FakeEeprom& e) : Rig(e) {
    ask(":52,mot.1.fitted,1#");
    work(1000);
    motors.drive(1, MotorDrivers::Coils::kRest);
    work(1000);
    TEST_ASSERT_TRUE(drivers.coil_ma(1) > 200);
  }
  void work(int ms) {
    for (; ms > 0; --ms) {
      sensors.sample.at_ms = now;
      drivers.step(true);
      motors.tick(true);
      motors.poll(now, true);
      motors.regulate(now++, true);
    }
  }
};

void test_what_switches_the_coils_off() {
  for (const char* c : {":22#", ":31#", ":52,mot.1.fitted,0#:52,mot.1.fitted,1#", ":24#"}) {
    FakeEeprom e;
    Holding r(e);
    r.ask(c);
    TEST_ASSERT_FALSE_MESSAGE(r.drivers.enabled, c);  // at once
    r.work(3000);
    TEST_ASSERT_FALSE_MESSAGE(r.drivers.enabled, c);
  }
  FakeEeprom e;
  Holding r(e);
  r.ask(":52,mot.2.fitted,1#:52,mot.1.name,Focuser#:76,1#:25#");
  r.work(1000);
  TEST_ASSERT_TRUE(r.drivers.coil_ma(1) > 200);
}

void test_a_profile_load_and_the_coils() {
  for (const bool fitted : {false, true}) {
    FakeEeprom e, other;
    Holding r(e);
    Rig s(other);  // for the CRC
    const std::string settings = std::string(":52,mot.1.fitted,") + (fitted ? "1#" : "0#") + ":52,mot.1.hold_ma,100#";
    s.ask(settings);
    const std::string crc = s.ask(":57#").substr(4, 8);
    r.ask(":54,Rig,1#" + settings);
    r.work(100);
    TEST_ASSERT_TRUE(r.drivers.coil_ma(1) > 200);
    ASK(r, ":55," + crc + "#", "OK#");
    TEST_ASSERT_EQUAL(fitted, r.drivers.enabled);
    r.work(1000);
    TEST_ASSERT_EQUAL(fitted, r.drivers.coil_ma(1) > 0);
    TEST_ASSERT_TRUE(r.drivers.coil_ma(1) <= 100);
  }
}

void test_the_temperature_warning_follows_its_setting() {
  FakeEeprom e;
  Rig r(e);
  const auto air = [&r](int temperature) {
    r.air_sensor.set(temperature, 200);
    for (int ms = 0; ms < 5050; ++ms) r.inside_air.poll(r.now++, true);
  };
  air(500);  // the default limit, not above it
  ASK(r, ":40#:33#", "H,412,3301,,,,0,500,200,,,#S,1,0,1,0#");
  air(501);
  ASK(r, ":40#:33#", "H,412,3301,,,,10,501,200,,,#S,1,0,101,0#");
  ASK(r, ":52,box.warn_temp,501#:23#:33#", "OK#OK#S,1,0,1,0#");  // at once
  ASK(r, ":52,box.warn_temp,300#:23#:33#", "OK#OK#S,1,0,101,0#");
  r.board.crystal = false;
  ASK(r, ":40#:33#", "H,412,3301,,,,18,501,200,,,#S,1,0,301,0#");
  r.board.crystal = true;
  r.mcu.tenths = 1250;  // has no limit
  air(300);
  ASK(r, ":40#:33#", "H,1250,3301,,,,0,300,200,,,#S,1,0,1,0#");
  air(700);
  ASK(r, ":33#", "S,1,0,101,0#");
  r.air_sensor.fitted = false;  // what is not measured is not warned about
  air(700);
  ASK(r, ":40#:33#", "H,1250,3301,,,,0,,,,,#S,1,0,1,0#");
}

void test_unknown_and_malformed_commands() {
  FakeEeprom e;
  Rig r(e);
  ASK(r, ":00#", "ERR,10#");
  ASK(r, ":99#", "ERR,10#");
  ASK(r, ":5#", "ERR,11#");
  ASK(r, ":51" + std::string(70, 'x') + "#", "ERR,11#");
}

// FW-62: noise changes no setting, with the lock open and `:52` reachable.
void test_random_bytes_change_nothing() {
  FakeEeprom e;
  Rig r(e);
  const Settings before = r.settings;
  std::mt19937 rng(22);
  const std::string alphabet = ":::###,. 0123456789abmotled\r\n";
  for (int i = 0; i < 300000; ++i) {
    const bool raw = rng() % 4 == 0;
    char c = raw ? static_cast<char>(rng() & 0xFF) : alphabet[rng() % alphabet.size()];
    r.session.feed(static_cast<std::uint8_t>(c));
    if (r.board.sent.size() > 4096) r.board.sent.clear();
    if (!r.session.ready()) r.ask("");
  }
  for (std::size_t i = 0; i < kSettingCount; ++i) {
    const Key k = static_cast<Key>(i);
    TEST_ASSERT_EQUAL_STRING(before.text(k), r.settings.text(k));
    if (setting_def(k).type != Type::kText) TEST_ASSERT_EQUAL_INT32(before.value(k), r.settings.value(k));
  }
}

// FW-62: every cut of a command, followed by a new one, runs only the new one.
void test_cut_commands_do_nothing() {
  const std::string c = ":52,box.name,Shed#";
  for (std::size_t n = 1; n < c.size(); ++n) {
    FakeEeprom e;
    Rig r(e);
    ASK(r, c.substr(0, n) + ":25#", "OK#");
    TEST_ASSERT_EQUAL_STRING("", r.settings.text(Key::box_name));
  }
}

void test_while_a_motor_moves() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#");
  r.motion.channel = 2;
  ASK(r, ":33#", "S,2,0,1,0#");
  ASK(r, ":22#:31#:24#", "ERR,8#ERR,8#ERR,8#");
  TEST_ASSERT_EQUAL(0, r.board.restarts);
  // All settings of the motor that moves, right or wrong, also that by which it would stop.
  ASK(r, ":52,mot.2.speed,500#:52,mot.2.fitted,0#:52,mot.2.name,Focuser#:52,mot.2.speed,0#", "ERR,8#ERR,8#ERR,8#ERR,8#");
  ASK(r, ":58#", "mot.2.speed#");
  ASK(r, ":52,mot.1.speed,500#:52,mot.3.speed,500#:52,po.2.name,Camera#", "OK#OK#OK#");
  ASK(r, ":51,mot.2.speed#", "1000#");
  r.motion.channel = 0;
  ASK(r, ":52,mot.2.speed,500#:33#:24#", "OK#S,1,0,41,0#OK#");
}

void test_a_move_that_could_not_start_is_told_once() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#");
  r.motion.timeout = true;
  r.session.poll(0);
  ASK(r, ":33#:34,0#", "S,1,2,1,0#OK#");
  r.session.poll(1);
  ASK(r, ":33#", "S,1,0,1,0#");
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_identify);
  RUN_TEST(test_locked_until_identified);
  RUN_TEST(test_opening_the_port_drops_a_half_command);
  RUN_TEST(test_box_name_set_saved_and_kept);
  RUN_TEST(test_get_set_errors);
  RUN_TEST(test_describe_lists_every_setting);
  RUN_TEST(test_reset_to_defaults_keeps_box_settings);
  RUN_TEST(test_failed_save_is_an_error_and_sticks);
  RUN_TEST(test_host_leaves_during_a_save);
  RUN_TEST(test_restart_answers_first);
  RUN_TEST(test_status_flags_and_reset_information);
  RUN_TEST(test_input);
  RUN_TEST(test_input_on_usb_power);
  RUN_TEST(test_input_that_is_not_measured);
  RUN_TEST(test_ambient);
  RUN_TEST(test_dew_probes);
  RUN_TEST(test_dew_channels);
  RUN_TEST(test_housekeeping);
  RUN_TEST(test_what_switches_the_coils_off);
  RUN_TEST(test_a_profile_load_and_the_coils);
  RUN_TEST(test_the_temperature_warning_follows_its_setting);
  RUN_TEST(test_unknown_and_malformed_commands);
  RUN_TEST(test_random_bytes_change_nothing);
  RUN_TEST(test_cut_commands_do_nothing);
  RUN_TEST(test_while_a_motor_moves);
  RUN_TEST(test_a_move_that_could_not_start_is_told_once);
  return UNITY_END();
}
