// SPDX-License-Identifier: GPL-3.0-or-later
// The whole box over the protocol, with the simulated motor drivers and step timers, for the tests of the move commands.
#pragma once

#include <unity.h>

#include <cstdint>
#include <string>
#include <vector>

#include "../../sim/home_switches.h"
#include "../../sim/step_timer.h"
#include "fake_ambient.h"
#include "fake_board.h"
#include "fake_dew.h"
#include "fake_eeprom.h"
#include "fake_fan.h"
#include "fake_input.h"
#include "fake_input_switch.h"
#include "fake_inside_air.h"
#include "fake_leds.h"
#include "fake_light.h"
#include "fake_mcu.h"
#include "fake_motors.h"
#include "fake_outputs.h"
#include "fake_probes.h"
#include "fake_servo.h"
#include "upbox/control.h"

using namespace upbox;

struct FakeHost : HostPort {
  std::string bytes;
  bool begun = false, present = true;
  bool session_begun() override {
    const bool b = begun;
    begun = false;
    return b;
  }
  bool connected() const override { return present; }
  std::size_t room() override { return 1024; }
  int read() override {
    if (bytes.empty()) return -1;
    const int b = static_cast<unsigned char>(bytes[0]);
    bytes.erase(0, 1);
    return b;
  }
};

// The whole box in steps of 1 ms. As on the box, 12 V is measured every 100 ms, so a loss shows up to that late, but at its
// return the pin of the hot-swap controller shows it at once.
struct Rig {
  FakeEeprom own_eeprom;
  FakeEeprom& eeprom;
  FakeOutputs switches;
  FakeBoard board;
  FakeHost host;
  FakeDew dew;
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
  bool powered = true, seen = true, notch = false;
  bool save_delays = false;  // as on the box, the measurement of 12 V waits for the end of a save

  explicit Rig(bool safe = false) : Rig(own_eeprom, safe) {}
  // `wait`: until the start has stored its positions. Without it the first step() is the first millisecond of the box.
  explicit Rig(FakeEeprom& e, bool safe = false, bool wait = true) : eeprom(e) {
    motors.busy = 1;
    board.safe = safe;
    control.start();
    if (wait) ask(":32#");
  }
  void power(bool on) {
    notch = on && !powered;
    powered = on;
  }
  void step() {
    steps.run(sim::StepTimer::kTicksPerMs, [this] { control.step(); });
    if (save_delays ? control.bus_idle() && now - input.sample.at_ms >= 100 : now % 100 == 0) {
      seen = powered;
      input.sample.bus = powered ? 9600 : 0;
      input.sample.at_ms = now;
    }
    motors.step(powered);
    home_switches.step(motors.driver[0].shaft, motors.driver[1].shaft);
    board.power = seen && !notch;
    notch = false;
    control.tick(now);
    if (!control.motors_on_bus()) control.poll_positions(now, control.bus_idle());
    if (!control.positions_on_bus()) control.poll_motors(now, control.bus_idle());
    control.poll(now, !control.positions_on_bus());
    ++now;
  }
  void run(std::uint32_t ms) {
    for (; ms > 0; --ms) step();
  }
  std::string ask(const std::string& commands) {
    board.sent.clear();
    host.bytes += commands;
    do step();
    while (!control.bus_idle() || !host.bytes.empty());
    return board.sent;
  }
  // Both motors connected, and their drivers set up.
  Rig& fitted() {
    TEST_ASSERT_EQUAL_STRING("OK#OK#", ask(":52,mot.1.fitted,1#:52,mot.2.fitted,1#").c_str());
    run(1900);
    return *this;
  }
  // As `fitted`, and both stand at 5000, trusted.
  Rig& placed() {
    fitted();
    TEST_ASSERT_EQUAL_STRING("OK#OK#", ask(":74,1,5000#:74,2,5000#").c_str());
    return *this;
  }
  std::vector<std::string> read(int channel) {
    std::string answer = ask(":70," + std::to_string(channel) + "#");
    std::vector<std::string> fields(1);
    for (char c : answer) {
      if (c == ',') {
        fields.emplace_back();
      } else if (c != '#') {
        fields.back() += c;
      }
    }
    TEST_ASSERT_EQUAL_STRING_MESSAGE("M", fields[0].c_str(), answer.c_str());
    TEST_ASSERT_EQUAL_MESSAGE(5, fields.size(), answer.c_str());
    return fields;
  }
  int state(int channel = 1) { return std::stoi(read(channel)[1]); }
  std::int32_t position(int channel = 1) { return std::stoi(read(channel)[2]); }
  int flags(int channel = 1) { return std::stoi(read(channel)[4], nullptr, 16); }
  bool trusted(int channel = 1) { return (flags(channel) & 1) == 0; }
  bool busy() { return ask(":33#").substr(0, 4) == "S,2,"; }
  void finish(std::uint32_t limit = 30000) {
    const std::uint32_t since = now;
    while (busy()) {
      run(5);
      TEST_ASSERT_TRUE(now - since < limit);
    }
  }
  void first_step(int channel = 1) {
    const std::uint32_t before = steps.edges[channel - 1];
    for (int ms = 0; steps.edges[channel - 1] == before; ++ms) {
      TEST_ASSERT_TRUE(ms < 3000);
      step();
    }
  }
};

#define ASK(rig, command, expected) \
  TEST_ASSERT_EQUAL_STRING_MESSAGE(std::string(expected).c_str(), (rig).ask(command).c_str(), std::string(command).c_str())
