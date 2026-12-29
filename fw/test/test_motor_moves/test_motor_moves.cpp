// SPDX-License-Identifier: GPL-3.0-or-later
// The move commands `:30` and `:70` to `:74` over the protocol, on the simulated drivers and step timers (FW-30, FW-32 to
// FW-35, FW-39, FW-54; #348).
#include <unity.h>

#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

#include "../../sim/step_timer.h"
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
#include "upbox/control.h"

using namespace upbox;
using Trouble = sim::Tmc2209::Trouble;

void setUp() {}
void tearDown() {}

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
  Control control{eeprom, switches, dew, light, panel_supply, servo, motors, motors, steps, fan, leds, input_switch, input, ambient, probes, inside_air, mcu, host, board};
  std::uint32_t now = 0;
  bool powered = true, seen = true, notch = false;

  explicit Rig(bool safe = false) : Rig(own_eeprom, safe) {}
  explicit Rig(FakeEeprom& e, bool safe = false) : eeprom(e) {
    motors.busy = 1;
    board.safe = safe;
    control.start();
    ask(":32#");
  }
  void power(bool on) {
    notch = on && !powered;
    powered = on;
  }
  void step() {
    steps.run(sim::StepTimer::kTicksPerMs, [this] { control.step(); });
    if (now % 100 == 0) {
      seen = powered;
      input.sample.bus = powered ? 9600 : 0;
      input.sample.at_ms = now;
    }
    motors.step(powered);
    board.power = seen && !notch;
    notch = false;
    control.tick(now);
    control.poll_motors(now, control.bus_idle());
    control.poll(now, true);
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
    run(1200);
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
  TEST_ASSERT_EQUAL_STRING_MESSAGE(expected, (rig).ask(command).c_str(), std::string(command).c_str())

// ---- the answers

void test_a_move_from_command_to_end() {
  Rig r;
  r.fitted();
  ASK(r, ":70,1#", "M,1,0,,1#");  // nobody knows where it stands
  ASK(r, ":74,1,1000#:70,1#", "OK#M,1,1000,,0#");
  ASK(r, ":71,1,1500#:70,1#:33#", "OK#M,2,1000,1500,0#S,2,0,41,0#");
  r.first_step();
  r.run(100);
  const std::vector<std::string> m = r.read(1);
  TEST_ASSERT_TRUE(std::stoi(m[2]) > 1000 && std::stoi(m[2]) < 1500);
  TEST_ASSERT_EQUAL_STRING("1500", m[3].c_str());
  TEST_ASSERT_EQUAL_STRING("4", m[4].c_str());
  r.finish();
  ASK(r, ":70,1#", "M,1,1500,,4#");  // it holds
  ASK(r, ":72,1,-700#", "OK#");
  r.finish();
  ASK(r, ":70,1#", "M,1,800,,4#");
  ASK(r, ":72,1,+50#", "OK#");
  r.finish();
  ASK(r, ":70,1#", "M,1,850,,4#");
  TEST_ASSERT_EQUAL_UINT32(500 + 700 + 50, r.steps.edges[0]);
  TEST_ASSERT_EQUAL_UINT32(0, r.steps.edges[1]);
  ASK(r, ":70,2#", "M,1,0,,1#");
}

void test_what_is_malformed() {
  Rig r;
  r.placed();
  for (const char* c : {":70#", ":70,0#", ":70,4#", ":70,11#", ":70,1,#", ":70,x#",
                        ":71#", ":71,1#", ":71,1,#", ":71,1,x#", ":71,1,5,5#", ":71,0,5#", ":71,4,5#", ":71,12,5#", ":71,1,5.5#",
                        ":71,1,99999999999#", ":71,3,x#",
                        ":72#", ":72,1#", ":72,1,#", ":72,1,x#", ":72,0,5#", ":72,4,5#", ":72,1,-99999999999#",
                        ":73#", ":73,0#", ":73,4#", ":73,1,1#", ":73,x#",
                        ":74#", ":74,1#", ":74,1,#", ":74,1,x#", ":74,0,5#", ":74,4,5#", ":74,1,5,5#", ":30,1#"}) {
    ASK(r, c, "ERR,7#");
  }
  ASK(r, ":71 1,5001#:73,1#", "OK#OK#");  // a space, as for every command
  ASK(r, ":75,1#", "ERR,10#");            // until #288
  TEST_ASSERT_EQUAL_UINT32(0, r.steps.edges[0]);
}

void test_the_third_channel_is_not_there() {
  Rig r;
  r.placed();
  ASK(r, ":70,3#:71,3,5#:72,3,5#:73,3#:74,3,5#", "ERR,19#ERR,19#ERR,19#ERR,19#ERR,19#");
}

void test_identify_shows_the_motors() {
  Rig r;
  ASK(r, ":32#", "UPBOX,BASE1,FW0.1.0,1,206B35645830,1A#");
}

void test_the_travel() {
  Rig r;
  r.placed();
  ASK(r, ":52,mot.1.max,6000#:74,1,5000#", "OK#OK#");
  ASK(r, ":71,1,-1#:71,1,6001#:72,1,-5001#:72,1,1001#:72,1,2147483647#:72,1,-2147483647#",
      "ERR,7#ERR,7#ERR,7#ERR,7#ERR,7#ERR,7#");
  ASK(r, ":74,1,-1#:74,1,6001#:70,1#", "ERR,7#ERR,7#M,1,5000,,0#");
  ASK(r, ":71,1,6000#", "OK#");
  r.finish();
  ASK(r, ":72,1,1#:72,1,-6000#", "ERR,7#OK#");
  r.finish();
  ASK(r, ":70,1#:72,1,-1#:74,1,6000#:74,1,0#", "M,1,0,,4#ERR,7#OK#OK#");
}

void test_where_it_stands_already() {
  Rig r;
  r.placed();
  ASK(r, ":71,1,5000#:72,1,0#:70,1#:33#", "OK#OK#M,1,5000,,0#S,1,0,41,0#");
  r.run(500);
  TEST_ASSERT_FALSE(r.motors.enabled);
  ASK(r, ":71,2,4000#:71,1,5000#:72,1,0#", "OK#ERR,8#ERR,8#");
}

// Without trust only steps, at most one travel each, but the number may go anywhere (decision 2 of #348).
void test_moves_without_trust() {
  Rig r;
  r.fitted();
  ASK(r, ":52,mot.1.max,500#:52,mot.1.speed,20000#:52,mot.1.accel,100000#", "OK#OK#OK#");
  ASK(r, ":71,1,0#:71,1,100#:71,1,501#", "ERR,17#ERR,17#ERR,17#");  // also to where it stands
  ASK(r, ":72,1,501#:72,1,-501#", "ERR,7#ERR,7#");
  for (int i = 1; i <= 100; ++i) {
    ASK(r, ":72,1,-500#", "OK#");
    r.finish();
    TEST_ASSERT_EQUAL_INT32(-500 * i, r.position());
  }
  ASK(r, ":72,1,500#", "OK#");
  r.finish();
  TEST_ASSERT_EQUAL_INT32(-49500, r.position());
  TEST_ASSERT_FALSE(r.trusted());
  ASK(r, ":74,1,200#:72,1,-201#:72,1,-200#", "OK#ERR,7#OK#");
}

// Two or more reasons at once: 7 format, 19, 21, 8, 17, 7 travel, 23.
void test_the_order_of_the_reasons() {
  Rig r;
  r.fitted();
  const auto all = [&r](const char* expected) {
    const std::string e(expected);
    ASK(r, ":71,1,999999#", expected);
    ASK(r, ":72,1,999999#", expected);
  };
  ASK(r, ":52,mot.1.max,10000000#:52,mot.1.speed,1#:71,1,9000000#", "OK#OK#ERR,17#");  // not 23
  ASK(r, ":72,1,10000001#:72,1,10000000#", "ERR,7#ERR,23#");
  ASK(r, ":74,1,0#:71,1,10000001#:71,1,10000000#", "OK#ERR,7#ERR,23#");
  ASK(r, ":52,mot.1.max,1000#", "OK#");  // no trust again
  ASK(r, ":71,2,5#:72,2,5000#", "ERR,17#OK#");
  all("ERR,8#");
  ASK(r, ":71,1,x#:71,2,1#", "ERR,7#ERR,8#");
  r.motors.driver[0].trouble = Trouble::kAbsent;
  r.run(1000);
  TEST_ASSERT_TRUE(r.busy());  // motor 2 goes on
  all("ERR,21#");
  ASK(r, ":71,1,x#", "ERR,7#");
  r.power(false);
  r.run(200);
  all("ERR,19#");
  ASK(r, ":71,1,x#:71,1#", "ERR,7#ERR,7#");
  r.power(true);
  r.run(1000);
  all("ERR,21#");
  r.motors.driver[0].trouble = Trouble::kNone;
  ASK(r, ":76,1#", "OK#");
  r.run(1000);
  ASK(r, ":71,1,5#:72,1,5#", "ERR,17#OK#");
  r.finish();
  ASK(r, ":52,mot.1.fitted,0#", "OK#");
  r.motors.shorted = true;
  r.run(1000);
  ASK(r, ":33#", "S,1,5,41,100#");
  all("ERR,19#");  // not connected, before the fault
  ASK(r, ":71,2,5#:72,2,5#", "ERR,21#ERR,21#");
}

void test_one_motor_at_a_time() {
  Rig r;
  r.placed();
  const auto refused = [&r] {
    ASK(r, ":71,1,1#:72,1,1#:71,2,1#:72,2,1#", "ERR,8#ERR,8#ERR,8#ERR,8#");
    ASK(r, ":22#:31#:24#:54,Rig,1#:52,mot.1.speed,5#", "ERR,8#ERR,8#ERR,8#ERR,8#ERR,8#");
    ASK(r, ":74,1,5#", "ERR,8#");
  };
  ASK(r, ":71,1,10000#", "OK#");
  refused();  // it waits for its current
  r.first_step();
  refused();
  ASK(r, ":73,2#", "OK#");  // the other one stands already
  TEST_ASSERT_EQUAL(2, r.state());
  ASK(r, ":74,2,77#:70,2#:52,mot.2.speed,900#", "OK#M,1,77,,0#OK#");
  r.run(1000);
  ASK(r, ":73,1#", "OK#");
  TEST_ASSERT_EQUAL(4, r.state());
  refused();
  TEST_ASSERT_EQUAL_STRING("10000", r.read(1)[3].c_str());
  r.finish();
  TEST_ASSERT_EQUAL(0, r.board.restarts);
  ASK(r, ":71,2,100#", "OK#");
  r.finish();
  ASK(r, ":22#", "OK#");
}

// ---- halt

void test_a_halt() {
  for (const char* halt : {":73,1#", ":30#"}) {
    for (const int ms : {0, 5, 150, 400, 1000, 2000, 5000}) {
      Rig r;
      r.placed();
      ASK(r, ":71,1,8000#", "OK#");
      r.run(ms);
      const bool waits = r.steps.edges[0] == 0;
      ASK(r, halt, "OK#");
      ASK(r, halt, "OK#");  // again changes nothing
      const std::uint32_t since = r.now;
      r.finish();
      TEST_ASSERT_TRUE(r.now - since <= (waits ? 10U : 600U));
      TEST_ASSERT_EQUAL(5000 + static_cast<int>(r.steps.edges[0]), r.position());
      r.run(1000);
      TEST_ASSERT_TRUE(r.trusted());
      TEST_ASSERT_EQUAL(ms == 5000 ? 8000 : 5000 + static_cast<int>(r.steps.edges[0]), r.position());
      ASK(r, ":71,1,5000#", "OK#");
      r.finish();
      TEST_ASSERT_EQUAL(5000, r.position());
    }
  }
}

void test_a_halt_is_always_accepted() {
  Rig r;
  ASK(r, ":30#:73,1#:73,2#", "OK#OK#OK#");  // not connected
  r.placed();
  ASK(r, ":30#:73,1#:73,2#", "OK#OK#OK#");
  r.power(false);
  r.run(200);
  ASK(r, ":30#:73,1#:73,2#", "OK#OK#OK#");
  r.power(true);
  r.run(1000);
  r.motors.shorted = true;
  r.run(1000);
  ASK(r, ":30#:73,1#:73,2#:33#", "OK#OK#OK#S,1,0,41,100#");
  Rig safe(true);
  ASK(safe, ":30#:73,1#:73,2#:73,3#", "OK#OK#OK#ERR,19#");
}

void test_the_motor_goes_on_without_a_host() {
  for (const bool cable : {true, false}) {
    Rig r;
    r.placed();
    ASK(r, ":71,1,8000#", "OK#");
    r.run(500);
    r.host.present = !cable;
    r.run(100);
    r.host.present = true;
    r.host.begun = true;
    r.run(400);
    ASK(r, ":30#:73,1#:70,1#", "ERR,16#ERR,16#ERR,16#");  // identify first
    r.run(5000);
    r.ask(":32#");
    ASK(r, ":70,1#", "M,1,8000,,4#");
  }
}

// ---- `:70` and `:74` when the box cannot move

void test_when_a_channel_is_not_available() {
  Rig r;
  ASK(r, ":70,1#:71,1,5#:72,1,5#:74,1,5#", "M,0,0,,1#ERR,19#ERR,19#ERR,19#");  // not connected
  r.placed();
  r.power(false);
  r.run(200);
  ASK(r, ":70,1#:71,1,5#:72,1,5#", "M,0,5000,,0#ERR,19#ERR,19#");
  ASK(r, ":74,1,300#:70,1#", "OK#M,0,300,,0#");
  r.power(true);
  r.run(1000);
  ASK(r, ":70,1#", "M,1,300,,0#");
  r.motors.shorted = true;
  r.run(1000);
  ASK(r, ":33#:70,1#:71,1,5#:72,1,5#:74,1,20#:70,1#", "S,1,0,41,100#M,1,300,,0#ERR,21#ERR,21#OK#M,1,20,,0#");

  Rig safe(true);
  safe.ask(":52,mot.1.fitted,1#");
  safe.run(1000);
  ASK(safe, ":70,1#:71,1,5#:72,1,5#:74,1,5#:70,1#", "M,0,0,,1#ERR,19#ERR,19#ERR,19#M,0,0,,1#");
}

void test_the_coils_of_each_motor() {
  Rig r;
  r.placed();
  TEST_ASSERT_EQUAL_HEX(0, r.flags(1) | r.flags(2));
  ASK(r, ":71,2,5100#", "OK#");
  r.finish();
  TEST_ASSERT_EQUAL_HEX(0, r.flags(1));
  TEST_ASSERT_EQUAL_HEX(4, r.flags(2));
  ASK(r, ":52,mot.1.hold_ma,0#:71,1,5100#", "OK#OK#");
  r.first_step();
  TEST_ASSERT_EQUAL_HEX(4, r.flags(1));
  r.finish();
  r.run(500);
  TEST_ASSERT_EQUAL_HEX(0, r.flags(1));
  TEST_ASSERT_EQUAL_HEX(4, r.flags(2));
  TEST_ASSERT_TRUE(r.motors.coil_ma(1) == 0 && r.motors.coil_ma(2) > 200);
  r.power(false);
  r.run(200);
  TEST_ASSERT_EQUAL_HEX(0, r.flags(2));
}

// ---- how long a move may take

void test_the_longest_single_move() {
  struct Case {
    int run_ma, speed, accel, most;  // the most steps in 217.8 A2s
  };
  // steps / speed + speed / accel seconds, up to 217.8 / A^2
  for (const Case& c : {Case{1100, 1000, 2000, 179500}, Case{1100, 1000, 100000, 179990}, Case{1100, 1, 1, 179},
                        Case{550, 1000, 2000, 719500}, Case{330, 1000, 2000, 1999500}, Case{1100, 20000, 20000, 3580000}}) {
    Rig r;
    r.fitted();
    const auto set = [&r](const char* name, int value) {
      ASK(r, std::string(":52,mot.1.") + name + "," + std::to_string(value) + "#", "OK#");
    };
    set("run_ma", c.run_ma);
    set("speed", c.speed);
    set("accel", c.accel);
    set("max", 10000000);
    const std::string most = std::to_string(c.most), more = std::to_string(c.most + c.speed / 100 + 1);  // 10 ms
    ASK(r, ":72,1," + more + "#:72,1,-" + more + "#", "ERR,23#ERR,23#");  // without trust too
    ASK(r, ":74,1,0#:71,1," + more + "#:72,1," + more + "#:70,1#", "OK#ERR,23#ERR,23#M,1,0,,0#");
    ASK(r, ":71,1," + most + "#:30#:72,1," + most + "#:30#", "OK#OK#OK#OK#");
  }
  Rig r;  // the longest that can be asked for: no overflow
  r.fitted();
  ASK(r, ":52,mot.1.max,10000000#:52,mot.1.speed,1#:52,mot.1.accel,1#:74,1,0#:71,1,10000000#", "OK#OK#OK#OK#ERR,23#");
  ASK(r, ":52,mot.1.hold_ma,0#:52,mot.1.run_ma,50#:71,1,87119#:30#:71,1,87121#:71,1,10000000#",
      "OK#OK#OK#OK#ERR,23#ERR,23#");
}

// ---- what ends the trust

const char* const kAxis[][2] = {{"usteps", "32"}, {"step_size", "5"}, {"reverse", "1"}, {"max", "20000"}, {"home", "1"},
                                {"home_dir", "1"}, {"home_pos", "7"}, {"fitted", "0"}, {"cdeg_per_rev", "7200"},
                                {"steps_per_rev", "6400"}, {"role", "1"}};
const char* const kOther[][2] = {{"name", "Focuser"}, {"speed", "900"}, {"accel", "900"}, {"run_ma", "400"}, {"hold_ma", "100"},
                                 {"mode", "1"}, {"backlash", "5"}, {"idle_off", "60"}, {"stall", "9"}};

std::string key(int channel, const char* name) { return "mot." + std::to_string(channel) + "." + name; }

void test_which_settings_end_the_trust() {
  for (const int channel : {1, 2}) {
    const auto trusted = [channel](Rig& r, bool expected, const std::string& what) {
      TEST_ASSERT_EQUAL_MESSAGE(expected, r.trusted(channel), what.c_str());
      TEST_ASSERT_TRUE_MESSAGE(r.trusted(3 - channel), what.c_str());
      TEST_ASSERT_EQUAL_INT32_MESSAGE(5000, r.position(channel), what.c_str());  // the number stays
    };
    for (const auto& s : kAxis) {
      const std::string k = key(channel, s[0]);
      Rig r;
      r.placed();
      const std::string before = r.ask(":51," + k + "#");
      if (before == "ERR,7#") continue;  // channel 1 has no role and no angle
      ASK(r, ":52," + k + "," + before, "OK#");
      trusted(r, true, k + " unchanged");
      ASK(r, ":52," + k + ",-5#", "ERR,7#");
      ASK(r, ":52," + k + ",x#", "ERR,7#");
      trusted(r, true, k + " refused");
      ASK(r, ":52," + k + "," + s[1] + "#:52," + k + "," + before, "OK#OK#");
      trusted(r, false, k + " changed and back");
      if (k.find("fitted") != std::string::npos) r.run(1000);
      ASK(r, ":71," + std::to_string(channel) + ",1#", "ERR,17#");
      ASK(r, ":74," + std::to_string(channel) + ",5000#", "OK#");
      trusted(r, true, k + " and set again");
    }
    for (const auto& s : kOther) {
      Rig r;
      r.placed();
      const std::string k = key(channel, s[0]);
      ASK(r, ":52," + k + "," + s[1] + "#", "OK#");
      trusted(r, true, k);
    }
  }
}

void test_a_conflict_changes_nothing() {
  Rig r;
  r.placed();
  ASK(r, ":52,mot.1.home_pos,10001#:52,mot.3.fitted,1#:52,mot.2.role,1#", "ERR,22#OK#ERR,22#");
  TEST_ASSERT_TRUE(r.trusted(1) && r.trusted(2));
  ASK(r, ":71,2,5100#", "OK#");
}

void test_the_role() {  // FW-39
  Rig r;
  r.placed();
  ASK(r, ":52,mot.2.role,1#:52,mot.3.fitted,1#:58#", "OK#ERR,22#mot.2.role#");
  ASK(r, ":71,2,1#:74,2,0#:71,2,10001#:71,2,1000#", "ERR,17#OK#ERR,7#OK#");  // a Rotator moves like a focuser, in steps
  ASK(r, ":52,mot.2.role,0#", "ERR,8#");
  r.finish();
  ASK(r, ":70,2#", "M,1,1000,,4#");
}

void test_the_defaults_end_the_trust() {
  Rig r;
  r.placed();
  ASK(r, ":24#:70,1#", "OK#M,0,5000,,1#");  // `fitted` is 0 by default
  r.fitted();
  ASK(r, ":70,1#:70,2#", "M,1,5000,,1#M,1,5000,,1#");
}

std::string load(Rig& r, const std::string& settings) {
  FakeEeprom other;
  Rig s(other);  // for the CRC
  s.ask(settings);
  const std::string crc = s.ask(":57#").substr(4, 8);
  r.ask(":54,Rig,1#" + settings);
  return r.ask(":55," + crc + "#");
}

void test_a_profile_load_ends_the_trust() {
  const std::string both = ":52,mot.1.fitted,1#:52,mot.2.fitted,1#";
  {
    Rig r;
    r.placed();
    TEST_ASSERT_EQUAL_STRING("OK#", load(r, both + ":52,mot.1.speed,500#").c_str());
    TEST_ASSERT_TRUE(r.trusted(1) && r.trusted(2));
  }
  for (const auto& s : kAxis) {
    if (std::string(s[0]) == "fitted") continue;
    Rig r;
    r.placed();
    r.ask(":54,Rig,1#:52," + key(2, s[0]) + "," + s[1] + "#:56#");
    TEST_ASSERT_TRUE_MESSAGE(r.trusted(2), s[0]);  // that was only the copy
    TEST_ASSERT_EQUAL_STRING("OK#", load(r, both + ":52," + key(2, s[0]) + "," + s[1] + "#").c_str());
    TEST_ASSERT_TRUE_MESSAGE(r.trusted(1), s[0]);
    TEST_ASSERT_FALSE_MESSAGE(r.trusted(2), s[0]);
  }
  Rig r;
  r.placed();
  TEST_ASSERT_EQUAL_STRING("OK#", load(r, ":52,mot.2.fitted,1#").c_str());
  ASK(r, ":52,mot.1.fitted,1#", "OK#");
  TEST_ASSERT_TRUE(!r.trusted(1) && r.trusted(2));
}

// ---- 12 V, faults, clears

// In every moment `:70` and `:33#` say the same about a move, and no command starts one that nobody asked for.
void test_a_loss_of_12_v_in_a_move() {
  for (const int ms : {1, 3, 30, 99, 100, 300, 2000}) {
    for (const int at : {0, 10, 100, 250, 400, 777, 1200}) {
      const std::string what = std::to_string(ms) + " ms away at " + std::to_string(at);
      Rig r;
      r.placed();
      ASK(r, ":72,1,3000#", "OK#");
      r.run(at);
      r.power(false);
      for (int i = 0; i < ms; ++i) {
        if (i == ms - 1) r.power(true);
        r.host.bytes = ":70,1#:33#";
        r.board.sent.clear();
        r.step();
        const std::string& s = r.board.sent;  // of one moment
        TEST_ASSERT_EQUAL_MESSAGE(s.substr(0, 4) == "M,2,", s.find("#S,2,") != std::string::npos, (what + ": " + s).c_str());
      }
      r.run(1500);
      TEST_ASSERT_EQUAL_MESSAGE(1, r.state(), what.c_str());
      const std::uint32_t edges = r.steps.edges[0];
      TEST_ASSERT_TRUE_MESSAGE(edges < 3000, what.c_str());
      TEST_ASSERT_EQUAL_MESSAGE(5000 + edges, r.position(), what.c_str());
      TEST_ASSERT_EQUAL_MESSAGE(edges == 0, r.trusted(), what.c_str());
      ASK(r, ":71,1,5000#", edges == 0 ? "OK#" : "ERR,17#");
      ASK(r, ":72,1,20#", edges == 0 ? "OK#" : "OK#");
      r.finish();
      TEST_ASSERT_EQUAL_MESSAGE(edges == 0, r.trusted(), what.c_str());
      TEST_ASSERT_EQUAL_UINT32(0, r.steps.without_current);
    }
  }
}

// Each command in each of the milliseconds around a loss of 12 V in a move.
void test_commands_around_a_short_loss() {
  for (const int away : {1, 2, 5, 20}) {
    for (int at = -3; at < 260; at += at < 30 ? 1 : 7) {
      for (const char* command : {":71,1,5000#", ":72,1,-20#", ":74,1,300#", ":73,1#", ":30#", ":76,1#", ":52,mot.1.max,9000#"}) {
        const std::string what = std::string(command) + " " + std::to_string(at) + " after " + std::to_string(away);
        Rig r;
        r.placed();
        ASK(r, ":72,1,3000#", "OK#");
        r.first_step();
        r.run(200);
        std::string answer;
        int left = away;
        for (int i = -3; i <= at || i < away; ++i) {
          if (i == 0) r.power(false);
          if (i >= 0 && left-- == 0) r.power(true);
          if (i == at) r.host.bytes = command, r.board.sent.clear();
          r.step();
          if (i == at) answer = r.board.sent;
        }
        r.power(true);
        const std::uint32_t edges = r.steps.edges[0];
        r.run(2500);
        TEST_ASSERT_EQUAL_MESSAGE(1, r.state(), what.c_str());
        TEST_ASSERT_EQUAL_UINT32(0, r.steps.without_current);
        const std::string name(command);
        if (name == ":74,1,300#" && answer == "OK#") {
          TEST_ASSERT_EQUAL_INT32_MESSAGE(300, r.position(), what.c_str());
          if (away < 5) TEST_ASSERT_TRUE_MESSAGE(r.trusted(), what.c_str());  // the driver kept its place
          continue;
        }
        if (name == ":71,1,5000#") TEST_ASSERT_TRUE_MESSAGE(answer != "OK#", (what + answer).c_str());
        if (name == ":72,1,-20#") TEST_ASSERT_TRUE_MESSAGE(answer == "OK#" || r.steps.edges[0] == edges || edges < 3000, what.c_str());
        TEST_ASSERT_FALSE_MESSAGE(r.trusted(), what.c_str());
      }
    }
  }
}

// A setting that ends the trust just after a move: a look at the drivers must not bring it back.
void test_the_trust_does_not_come_back() {
  for (int at = 0; at < 400; at += 7) {
    Rig r;
    r.placed();
    ASK(r, ":72,1,20#", "OK#");
    r.finish();
    r.run(at);
    ASK(r, ":52,mot.1.reverse,1#", "OK#");
    r.run(1000);
    TEST_ASSERT_FALSE(r.trusted());
    ASK(r, ":76,1#", "OK#");
    r.run(1000);
    TEST_ASSERT_FALSE(r.trusted());
  }
}

void test_a_fault_and_its_clear() {
  for (const int kind : {0, 1, 2}) {
    Rig r;
    r.placed();
    ASK(r, ":71,1,9000#", "OK#");
    r.first_step();
    r.run(700);
    const auto fault = [&r, kind](bool on) {
      if (kind == 0) r.motors.shorted = on;
      if (kind == 1) r.motors.driver[0].trouble = on ? Trouble::kAbsent : Trouble::kNone;
      if (kind == 2) r.motors.driver[0].hot = on ? 150 : 0;
    };
    fault(true);
    r.run(1500);
    const std::int32_t at = r.position();
    TEST_ASSERT_EQUAL(1, r.state());
    TEST_ASSERT_TRUE(at > 5000 && at < 9000);
    TEST_ASSERT_FALSE(r.trusted());
    ASK(r, ":71,1,5000#:72,1,5#:72,1,0#", "ERR,21#ERR,21#ERR,21#");
    fault(false);
    ASK(r, ":76,1#", "OK#");
    r.run(1500);
    TEST_ASSERT_EQUAL(1, r.state());
    TEST_ASSERT_EQUAL(at, r.position());
    TEST_ASSERT_EQUAL_HEX(1, r.flags());  // no current, no trust
    ASK(r, ":71,1,5000#:72,1,5#", "ERR,17#OK#");
    r.finish();
    TEST_ASSERT_EQUAL(at + 5, r.position());
  }
}

void test_a_save_does_not_end_a_move() {
  Rig r;
  r.placed();
  ASK(r, ":71,1,6000#:23#", "OK#OK#");
  for (int i = 0; i < 6; ++i) ASK(r, ":23#", "OK#");
  r.finish();
  ASK(r, ":70,1#", "M,1,6000,,4#");
}

void test_after_a_restart() {
  FakeEeprom e;
  {
    Rig r(e);
    r.placed();
    ASK(r, ":23#:71,1,5100#", "OK#OK#");
    r.finish();
  }
  Rig r(e);
  r.run(1200);
  ASK(r, ":70,1#:71,1,5#", "M,1,0,,1#ERR,17#");  // until #349
  TEST_ASSERT_FALSE(r.motors.enabled);
}

// Anything in any order. While it is trusted, the position is where the motor stands and inside the travel. The losses are
// too short for the drivers to forget their place, because that can move the motor (PROTOCOL, "Driver reset at rest").
void test_random_commands() {
  std::uint32_t seed = 348;
  const auto pick = [&seed](std::uint32_t below) {
    seed = seed * 1664525U + 1013904223U;
    return (seed >> 8) % below;
  };
  int moves = 0, checked = 0;
  for (int round = 0; round < 60; ++round) {
    Rig r;
    r.placed();
    ASK(r, ":52,mot.1.accel,20000#:52,mot.2.accel,50000#:52,mot.1.speed,4000#:52,mot.2.speed,9000#", "OK#OK#OK#OK#");
    std::int64_t zero[2] = {r.motors.driver[0].shaft - 5000 * 16, r.motors.driver[1].shaft - 5000 * 16};
    for (int i = 0; i < 60; ++i) {
      const int c = 1 + static_cast<int>(pick(2));
      const std::string n = std::to_string(c);
      switch (pick(9)) {
        case 0: case 1: case 2: moves += r.ask(":71," + n + "," + std::to_string(pick(10002)) + "#") == "OK#"; break;
        case 3: case 4: moves += r.ask(":72," + n + "," + std::to_string(static_cast<int>(pick(6000)) - 3000) + "#") == "OK#"; break;
        case 5: r.ask(pick(2) == 0 ? ":30#" : ":73," + n + "#"); break;
        case 6: r.ask(pick(2) == 0 ? ":23#" : ":76,1#"); break;
        case 7:
          r.power(false);
          r.run(1 + pick(3));
          r.power(true);
          break;
        case 8: {
          r.finish();
          r.run(1000);
          if (r.trusted(c)) break;
          if (r.motors.coil_ma(c) == 0) {  // after a reset the motor can jump when its coils come on (PROTOCOL)
            if (r.ask(":72," + n + ",20#") != "OK#") break;
            r.finish();
          }
          ASK(r, ":74," + n + ",5000#", "OK#");
          zero[c - 1] = r.motors.driver[c - 1].shaft - 5000 * 16;
          break;
        }
      }
      r.run(pick(700));
      if (pick(3) != 0) continue;
      r.finish();
      r.run(1000);
      for (const int k : {1, 2}) {
        if (!r.trusted(k)) continue;
        ++checked;
        const std::int32_t at = r.position(k);
        TEST_ASSERT_TRUE(at >= 0 && at <= 10000);
        TEST_ASSERT_EQUAL_INT64(zero[k - 1] + std::int64_t{at} * 16, r.motors.driver[k - 1].shaft);
      }
    }
    TEST_ASSERT_EQUAL_UINT32(0, r.steps.without_current);
  }
  std::printf("%d moves, %d trusted positions compared with the shaft\n", moves, checked);
  TEST_ASSERT_TRUE(moves > 500 && checked > 500);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_a_move_from_command_to_end);
  RUN_TEST(test_what_is_malformed);
  RUN_TEST(test_the_third_channel_is_not_there);
  RUN_TEST(test_identify_shows_the_motors);
  RUN_TEST(test_the_travel);
  RUN_TEST(test_where_it_stands_already);
  RUN_TEST(test_moves_without_trust);
  RUN_TEST(test_the_order_of_the_reasons);
  RUN_TEST(test_one_motor_at_a_time);
  RUN_TEST(test_a_halt);
  RUN_TEST(test_a_halt_is_always_accepted);
  RUN_TEST(test_the_motor_goes_on_without_a_host);
  RUN_TEST(test_when_a_channel_is_not_available);
  RUN_TEST(test_the_coils_of_each_motor);
  RUN_TEST(test_the_longest_single_move);
  RUN_TEST(test_which_settings_end_the_trust);
  RUN_TEST(test_a_conflict_changes_nothing);
  RUN_TEST(test_the_role);
  RUN_TEST(test_the_defaults_end_the_trust);
  RUN_TEST(test_a_profile_load_ends_the_trust);
  RUN_TEST(test_a_loss_of_12_v_in_a_move);
  RUN_TEST(test_commands_around_a_short_loss);
  RUN_TEST(test_the_trust_does_not_come_back);
  RUN_TEST(test_a_fault_and_its_clear);
  RUN_TEST(test_a_save_does_not_end_a_move);
  RUN_TEST(test_after_a_restart);
  RUN_TEST(test_random_commands);
  return UNITY_END();
}
