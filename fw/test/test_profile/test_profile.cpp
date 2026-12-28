// SPDX-License-Identifier: GPL-3.0-or-later
// Loading a Rig Profile: completely or not at all (FW-51 to FW-56, #336).
#include <unity.h>

#include <cstdio>
#include <set>
#include <string>

#include "../support/example_profile.h"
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
#include "../support/fake_motors.h"
#include "../support/fake_outputs.h"
#include "../support/fake_probes.h"
#include "../support/fake_servo.h"
#include "upbox/profile.h"
#include "upbox/session.h"

using namespace upbox;

void setUp() {}
void tearDown() {}

struct FakeMotion : Motion {
  bool busy = false;
  std::set<int> distrusted;
  bool moving() const override { return busy; }
  void distrust_position(int channel) override { distrusted.insert(channel); }
};

struct Rig {
  FakeEeprom& eeprom;
  Settings settings;
  SettingsStore store{eeprom};
  FakeBoard board;
  FakeOutputs switches;
  PowerOutputs outputs{switches, settings};
  FakeDew dew_switches;
  DewChannels dew{dew_switches, settings};
  FakeMotion motion;
  FakeInput sensors;
  InputMeter input{sensors, settings};
  FakeInputSwitch input_switch;
  InputGuard guard{input_switch, sensors, input, settings, eeprom};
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
  MotorDrivers motors{drivers, drivers, settings, sensors};
  FakeFan fan_port;
  FanOutput fan{fan_port, settings, mcu};
  Session session{settings, store, outputs, dew, light, panel, motors, fan, input, guard, ambient, probes, inside_air, mcu, motion, board};
  std::uint32_t now = 0;

  explicit Rig(FakeEeprom& e) : eeprom(e) {
    store.load(settings);
    outputs.start();
    ask(":32#");
  }
  void feed(const std::string& s) {
    for (char c : s) session.feed(static_cast<std::uint8_t>(c));
  }
  void finish() {
    for (int i = 0; !session.ready(); ++i) {
      TEST_ASSERT_LESS_THAN_INT(100000, i);
      session.poll(now++);
    }
  }
  std::string ask(const std::string& s) {
    board.sent.clear();
    feed(s);
    finish();
    return board.sent;
  }
};

#define ASK(rig, command, expected) \
  TEST_ASSERT_EQUAL_STRING_MESSAGE(expected, (rig).ask(command).c_str(), std::string(command).c_str())

static std::string hex8(std::uint32_t v) {
  char s[9];
  std::snprintf(s, sizeof s, "%08X", static_cast<unsigned>(v));
  return s;
}

using Values = std::vector<std::pair<std::string, std::string>>;

// The CRC a Host would compute: the defaults with `values` in them.
static std::string crc_of(const Values& values) {
  Settings s;
  for (const auto& [name, value] : values) {
    Key key;
    TEST_ASSERT_TRUE(find_setting(name.c_str(), key));
    if (setting_def(key).type == Type::kText) {
      TEST_ASSERT_TRUE(s.set_text(key, value.c_str()));
    } else {
      TEST_ASSERT_TRUE(s.set_value(key, std::stoi(value)));
    }
  }
  return hex8(profile_crc(s));
}

static void send(Rig& r, const std::string& begin, const Values& values) {
  ASK(r, begin, "OK#");
  for (const auto& [name, value] : values) ASK(r, ":52," + name + "," + value + "#", "OK#");
}

static const Values kOld = {{"mot.1.max", "20000"}, {"po.2.name", "Old camera"}, {"po.3.boot", "1"}};
static const Values kNew = {{"mot.2.max", "30000"}, {"po.2.name", "New camera"}};
static std::string old_active() { return "F,Old rig,1," + crc_of(kOld) + ",0,1#"; }
static std::string new_active() { return "F,New rig,7," + crc_of(kNew) + ",0,1#"; }

// A box that runs the old profile, saved, and has a Box Name.
static FakeEeprom old_box() {
  FakeEeprom e;
  Rig r(e);
  ASK(r, ":52,box.name,Shed#:23#", "OK#OK#");
  send(r, ":54,Old rig,1#", kOld);
  ASK(r, ":55," + crc_of(kOld) + "#", "OK#");
  return e;
}

static void check_old(Rig& r) {
  ASK(r, ":57#", old_active().c_str());
  ASK(r, ":51,mot.1.max#:51,mot.2.max#:51,po.2.name#:51,po.3.boot#:51,box.name#", "20000#10000#Old camera#1#Shed#");
}

// Now, and after the next power-on.
static void check_old_everywhere(Rig& r) {
  check_old(r);
  FakeEeprom copy = r.eeprom;
  copy.cut_after_writes = -1;
  copy.silent = copy.protect = false;
  copy.fail_writes = 0;
  Rig next(copy);
  check_old(next);
}

void test_crc_matches_the_stored_vector() {
  const ExampleProfile p = example_profile();
  TEST_ASSERT_EQUAL_STRING(p.crc.c_str(), crc_of(p.settings).c_str());
  std::size_t keys = 0;
  for (std::size_t i = 0; i < kSettingCount; ++i) keys += setting_def(static_cast<Key>(i)).scope == Scope::kProfile;
  TEST_ASSERT_EQUAL_size_t(keys, p.settings.size());
}

// The values the .NET library tests against (#381): the defaults, and the example of PROFILES section 2.
void test_crc_matches_the_net_library() {
  TEST_ASSERT_EQUAL_STRING("8FA50A3C", crc_of({}).c_str());
  TEST_ASSERT_EQUAL_STRING("C6FD1106", crc_of({{"dew.1.name", "Main scope"}, {"dew.1.offset", "30"},
                                               {"mot.1.max", "60000"}, {"mot.1.name", "Esprit focuser"},
                                               {"mot.1.run_ma", "800"}, {"po.2.boot", "1"},
                                               {"po.2.name", "Camera"}, {"po.2.protect", "1"}}).c_str());
}

void test_the_example_loads_and_survives_a_restart() {
  const ExampleProfile p = example_profile();
  FakeEeprom e = old_box();
  const std::string active = "F,Example rig,3," + p.crc + ",0,1#";
  {
    Rig r(e);
    send(r, ":54,Example rig,3#", p.settings);
    check_old(r);  // nothing changes before `:55`
    ASK(r, ":33#", "S,1,0,1,0#");
    ASK(r, ":55," + p.crc + "#", "OK#");
    ASK(r, ":57#", active.c_str());
    ASK(r, ":58#", "#");
    ASK(r, ":33#", "S,1,0,1,0#");
  }
  Rig r(e);
  ASK(r, ":57#", active.c_str());
  for (const auto& [name, value] : p.settings) ASK(r, ":51," + name + "#", (value + "#").c_str());
  ASK(r, ":51,box.name#", "Shed#");
}

void test_a_missing_key_gets_the_default() {
  FakeEeprom e = old_box();
  Rig r(e);
  send(r, ":54,New rig,7#", kNew);
  ASK(r, ":55," + crc_of(kNew) + "#", "OK#");
  ASK(r, ":57#", new_active().c_str());
  ASK(r, ":51,mot.1.max#:51,po.3.boot#:51,box.name#", "10000#0#Shed#");
}

void test_the_same_profile_gives_the_same_crc_on_another_box() {  // FW-52
  FakeEeprom a = old_box(), b;
  Rig r(a), s(b);
  s.ask(":52,mot.3.speed,77#:52,dew.1.max,50#");
  for (Rig* box : {&r, &s}) {
    send(*box, ":54,New rig,7#", kNew);
    ASK(*box, ":55," + crc_of(kNew) + "#", "OK#");
    ASK(*box, ":57#", new_active().c_str());
  }
}

void test_no_profile() {
  FakeEeprom e;
  Rig r(e);
  ASK(r, ":57#", ("F,,," + crc_of({}) + ",0,1#").c_str());
  ASK(r, ":55," + crc_of({}) + "#", "ERR,20#");  // nothing was begun
  ASK(r, ":58#", "#");
  ASK(r, ":56#", "OK#");
}

void test_bad_begin() {
  FakeEeprom e = old_box();
  Rig r(e);
  for (const char* c : {":54#", ":54,Rig#", ":54,Rig,#", ":54,,1#", ":54,Rig,0#", ":54,Rig,-1#", ":54,Rig,x#",
                        ":54,Rig,1,2#", ":54,R|g,1#", ":54,Rig,2147483648#", ":54,twenty-five characters !!,1#"}) {
    ASK(r, c, "ERR,7#");
  }
  ASK(r, ":54,twenty-four characters !,2147483647#", "OK#");
  ASK(r, ":56#", "OK#");
  check_old_everywhere(r);
}

void test_refused_settings_are_named_and_the_load_goes_on() {  // FW-55
  FakeEeprom e = old_box();
  Rig r(e);
  send(r, ":54,New rig,7#", kNew);
  for (const char* key : {"box.name", "cal.in.gain", "fan.fitted", "warp.drive"}) {
    ASK(r, std::string(":52,") + key + ",1#", "ERR,7#");
    ASK(r, ":58#", (std::string(key) + "#").c_str());
  }
  ASK(r, ":52,mot.1.usteps,48#:58#", "ERR,7#mot.1.usteps#");
  ASK(r, ":52,mot.1.run_ma,1101#:58#", "ERR,7#mot.1.run_ma#");
  ASK(r, ":52,po.1.name,sixteen letters!#:58#", "ERR,7#po.1.name#");
  ASK(r, ":52,nonsense#", "ERR,7#");
  check_old_everywhere(r);
  ASK(r, ":55," + crc_of(kNew) + "#", "OK#");
  ASK(r, ":57#", new_active().c_str());
  ASK(r, ":51,box.name#", "Shed#");
}

void test_bad_crc() {
  FakeEeprom e = old_box();
  Rig r(e);
  const int writes = e.writes;
  send(r, ":54,New rig,7#", kNew);
  const std::string crc = crc_of(kNew);
  ASK(r, ":55,00000000#:58#", "ERR,20##");
  ASK(r, ":55," + crc_of(kOld) + "#", "ERR,20#");
  for (const std::string& c : {std::string(), crc.substr(1), crc + "0", std::string("0000000g"), std::string("abcdef01")}) {
    ASK(r, ":55," + c + "#", "ERR,7#");
  }
  TEST_ASSERT_EQUAL_INT(writes, e.writes);
  check_old_everywhere(r);
  ASK(r, ":55," + crc + "#", "OK#");  // the load was still open
}

void test_a_lost_setting_is_noticed() {
  FakeEeprom e = old_box();
  Rig r(e);
  send(r, ":54,New rig,7#", {kNew[0]});
  ASK(r, ":55," + crc_of(kNew) + "#", "ERR,20#");
  check_old_everywhere(r);
}

void test_rules_between_settings_are_checked_at_the_end() {
  const std::vector<std::pair<Values, const char*>> cases = {
      {{{"mot.1.run_ma", "100"}}, "mot.1.hold_ma#"},
      {{{"mot.3.home_pos", "10001"}}, "mot.3.home_pos#"},
      {{{"in.trip_ma", "9000"}}, "in.trip_ma#"},
      {{{"mot.2.role", "1"}, {"mot.3.fitted", "1"}}, "mot.2.role#"},
  };
  FakeEeprom e = old_box();
  Rig r(e);
  for (const auto& [values, key] : cases) {
    send(r, ":54,Bad rig,1#", values);  // each `:52` is accepted
    ASK(r, ":55," + crc_of(values) + "#", "ERR,20#");
    ASK(r, ":58#", key);
    check_old_everywhere(r);
  }
  // corrected in the same load
  ASK(r, ":52,mot.3.fitted,0#:55," + crc_of({{"mot.2.role", "1"}}) + "#", "OK#OK#");
}

void test_dropped_and_restarted_loads() {
  FakeEeprom e = old_box();
  Rig r(e);
  send(r, ":54,New rig,7#", kNew);
  ASK(r, ":56#", "OK#");
  ASK(r, ":55," + crc_of(kNew) + "#", "ERR,20#");
  check_old_everywhere(r);

  send(r, ":54,Other rig,2#", {{"mot.3.max", "1234"}});
  send(r, ":54,New rig,7#", kNew);  // starts from the defaults again
  ASK(r, ":54,refused#", "ERR,7#");  // and a refused one ends the load before
  ASK(r, ":55," + crc_of(kNew) + "#", "ERR,20#");
  send(r, ":54,Other rig,2#", {{"mot.3.max", "1234"}});
  send(r, ":54,New rig,7#", kNew);
  ASK(r, ":55," + crc_of(kNew) + "#", "OK#");
}

void test_refused_while_moving_and_in_safe_mode() {  // FW-53
  FakeEeprom e = old_box();
  Rig r(e);
  r.motion.busy = true;
  ASK(r, ":54,New rig,7#", "ERR,8#");
  r.motion.busy = false;
  send(r, ":54,New rig,7#", kNew);
  r.motion.busy = true;
  ASK(r, ":55," + crc_of(kNew) + "#", "ERR,8#");
  check_old_everywhere(r);
  r.motion.busy = false;
  ASK(r, ":55," + crc_of(kNew) + "#", "OK#");
  r.board.safe = true;
  ASK(r, ":54,New rig,7#", "ERR,19#");
}

void test_a_load_switches_nothing() {  // FW-53
  FakeEeprom e = old_box();
  {
    Rig r(e);
    TEST_ASSERT_EQUAL_HEX8(5, r.switches.on);  // the old profile: output 3 on at power-up
    const Values values = {{"po.2.boot", "1"}, {"po.3.protect", "1"}};
    send(r, ":54,New rig,7#", values);
    ASK(r, ":55," + crc_of(values) + "#", "OK#");
    TEST_ASSERT_EQUAL_HEX8(5, r.switches.on);
    ASK(r, ":61,3,0#", "ERR,18#");  // but the new protection holds at once
  }
  Rig r(e);
  TEST_ASSERT_EQUAL_HEX8(3, r.switches.on);
}

void test_changed_axes_lose_their_position() {  // FW-54
  FakeEeprom e = old_box();
  Rig r(e);
  send(r, ":54,New rig,7#", kNew);  // mot.1.max back to its default, mot.2.max changed
  TEST_ASSERT_TRUE(r.motion.distrusted.empty());
  ASK(r, ":55," + crc_of(kNew) + "#", "OK#");
  TEST_ASSERT_TRUE(r.motion.distrusted == (std::set<int>{1, 2}));

  r.motion.distrusted.clear();
  Values values = kNew;
  values.insert(values.end(), {{"mot.1.run_ma", "500"}, {"mot.2.speed", "50"}, {"mot.3.name", "Rotator"}});
  send(r, ":54,New rig,8#", values);
  ASK(r, ":55," + crc_of(values) + "#", "OK#");
  TEST_ASSERT_TRUE(r.motion.distrusted.empty());

  for (const char* setting : {"usteps", "step_size", "reverse", "max", "home", "home_dir", "cdeg_per_rev",
                              "steps_per_rev"}) {
    Settings a, b;
    Key key;
    TEST_ASSERT_TRUE(find_setting((std::string("mot.3.") + setting).c_str(), key));
    TEST_ASSERT_TRUE(b.set_value(key, a.value(key) == 1 ? 2 : 1));
    TEST_ASSERT_TRUE_MESSAGE(axis_changed(a, b, 3), setting);
    TEST_ASSERT_FALSE(axis_changed(a, b, 2));
  }
  Settings a, b;
  b.set_value(Key::mot_2_role, 1);
  b.set_value(Key::mot_1_home_pos, 5);
  TEST_ASSERT_TRUE(axis_changed(a, b, 1));
  TEST_ASSERT_TRUE(axis_changed(a, b, 2));
  TEST_ASSERT_FALSE(axis_changed(a, b, 3));
}

void test_changes_since_the_load_are_reported() {  // FW-56
  FakeEeprom e = old_box();
  const std::string changed = "F,Old rig,1," + [] {
    Values v = kOld;
    v.emplace_back("mot.1.speed", "900");
    return crc_of(v);
  }();
  {
    Rig r(e);
    ASK(r, ":52,mot.1.speed,900#", "OK#");
    ASK(r, ":33#", "S,1,0,C1,0#");  // flag 7, flag 6 not saved, 12 V
    ASK(r, ":57#", (changed + ",1,0#").c_str());
    ASK(r, ":52,mot.1.speed,1000#", "OK#");
    ASK(r, ":33#", "S,1,0,41,0#");  // the same as loaded again
    ASK(r, ":52,mot.1.speed,900#:23#", "OK#OK#");
    ASK(r, ":33#", "S,1,0,81,0#");
  }
  Rig r(e);
  ASK(r, ":57#", (changed + ",1,1#").c_str());
  ASK(r, ":24#:33#", "OK#S,1,0,C1,0#");
}

void test_box_settings_are_not_saved_by_a_load() {
  FakeEeprom e = old_box();
  {
    Rig r(e);
    ASK(r, ":52,box.name,Not saved#", "OK#");
    send(r, ":54,New rig,7#", kNew);
    ASK(r, ":55," + crc_of(kNew) + "#", "OK#");
    ASK(r, ":57#", new_active().c_str());
    ASK(r, ":33#", "S,1,0,41,0#");  // still something not saved
    ASK(r, ":51,box.name#", "Not saved#");
  }
  Rig r(e);
  ASK(r, ":51,box.name#:33#", "Shed#S,1,0,1,0#");
}

void test_other_firmware_does_not_look_like_a_change() {  // FW-57
  FakeEeprom e = old_box();
  // As if saved by firmware that knew fewer settings, so with another CRC: change the stored CRC, unmodified.
  Settings s;
  SettingsStore store(e);
  store.load(s);
  const std::uint16_t at = SettingsStore::kAddress[0][e.memory[SettingsStore::kAddress[0][0] + 16 + 1] == 0xFF ? 0 : 1];
  std::uint8_t* const record = &e.memory[at];
  TEST_ASSERT_EQUAL_HEX8(0xFF, record[17]);  // the entry of the loaded profile comes first
  record[16 + 7] ^= 0x55;
  const std::size_t length = record[6] | (record[7] << 8);
  const std::uint32_t crc = crc32(record + 16, length, crc32(record, 12));
  for (int i = 0; i < 4; ++i) record[12 + i] = static_cast<std::uint8_t>(crc >> (8 * i));
  Rig r(e);
  ASK(r, ":57#", old_active().c_str());
}

// ---- Interrupted at every step ------------------------------------------------

static std::string load_commands() {
  std::string s = ":54,New rig,7#";
  for (const auto& [name, value] : kNew) s += ":52," + name + "," + value + "#";
  return s + ":55," + crc_of(kNew) + "#";
}

void test_power_cut_or_disconnect_after_every_byte() {
  const FakeEeprom before = old_box();
  const std::string all = load_commands();
  for (std::size_t n = 0; n < all.size(); ++n) {
    FakeEeprom e = before;
    Rig r(e);
    r.feed(all.substr(0, n));
    TEST_ASSERT_TRUE(r.session.ready());
    FakeEeprom off = e;
    Rig after_power_cut(off);
    check_old(after_power_cut);
    r.session.port_opened();
    ASK(r, ":32#", "UPBOX,BASE1,FW0.1.0,1,206B35645830,18#");
    ASK(r, ":55," + crc_of(kNew) + "#", "ERR,20#");  // the load was dropped
    check_old_everywhere(r);
  }
}

// Power cut at every step of the state machine and at every page: the old profile, or after the last page the new one.
void test_power_cut_during_the_eeprom_write() {
  // What the older copy holds: another profile, the running one, or the one that is loaded now.
  for (int older = 0; older < 3; ++older) {
    FakeEeprom before = old_box();
    if (older > 0) {
      Rig r(before);
      if (older == 2) r.ask(load_commands());
      send(r, ":54,Old rig,1#", kOld);
      ASK(r, ":55," + crc_of(kOld) + "#", "OK#");
    }
    int polls = 0, kept = 0, taken = 0;
    for (int cut = 0;; ++cut) {
      FakeEeprom e = before;
      Rig r(e);
      r.feed(load_commands());
      for (polls = 0; polls < cut && !r.session.ready(); ++polls) r.session.poll(r.now++);
      if (r.session.ready()) break;
      FakeEeprom off = e;
      Rig next(off);
      if (next.ask(":57#") == new_active()) {
        ++taken;
        ASK(next, ":51,mot.1.max#:51,mot.2.max#:51,po.2.name#", "10000#30000#New camera#");
      } else {
        TEST_ASSERT_EQUAL_INT(0, taken);
        ++kept;
        check_old(next);
      }
      TEST_ASSERT_EQUAL_STRING("Old camera", r.settings.text(Key::po_2_name));  // applied only once all is stored
    }
    TEST_ASSERT_GREATER_THAN_INT(100, kept);
    TEST_ASSERT_LESS_THAN_INT(20, taken);  // only the read-back of the last page
  }
}

// A page that is only partly written when the power goes.
void test_power_cut_inside_every_page() {
  const FakeEeprom before = old_box();
  FakeEeprom full = before;
  {
    Rig r(full);
    r.ask(load_commands());
  }
  const int pages = full.writes - before.writes;
  TEST_ASSERT_GREATER_THAN_INT(10, pages);
  for (int page = 0; page < pages; ++page) {
    FakeEeprom e = before;
    e.cut_after_writes = before.writes + page;
    {
      Rig r(e);
      r.feed(load_commands());
      for (int i = 0; i < 2000 && !r.session.ready(); ++i) r.session.poll(r.now++);
    }
    // the first half of the next page; page 0 is written last
    for (std::uint16_t base : {SettingsStore::kAddress[0][0], SettingsStore::kAddress[0][1]}) {
      const std::size_t at = base + (page + 1) % pages * SettingsStore::kPage;
      for (std::size_t i = at; i < at + SettingsStore::kPage / 2; ++i) e.memory[i] = full.memory[i];
    }
    e.cut_after_writes = -1;
    Rig next(e);
    const bool whole = next.ask(":57#") == new_active();  // half of the last page is the whole header
    TEST_ASSERT_TRUE(!whole || page == pages - 1);
    if (!whole) check_old(next);
  }
}

void test_disconnect_during_the_eeprom_write() {
  const FakeEeprom before = old_box();
  for (bool reopened : {false, true}) {
    int steps = 0;
    for (int at = 0;; ++at) {
      FakeEeprom e = before;
      Rig r(e);
      r.board.sent.clear();
      r.feed(load_commands());
      for (int i = 0; i < at && !r.session.ready(); ++i) r.session.poll(r.now++);
      if (r.session.ready()) break;
      ++steps;
      if (reopened) {
        r.board.sent.clear();
        r.session.port_opened();
        r.finish();
        TEST_ASSERT_EQUAL_STRING("", r.board.sent.c_str());  // no answer for the Host before
        ASK(r, ":32#", "UPBOX,BASE1,FW0.1.0,1,206B35645830,18#");
      } else {
        r.session.host_gone();
        r.finish();
      }
      ASK(r, ":33#", "S,1,0,1,0#");
      check_old_everywhere(r);
      if (at % 50 == 0) {  // and the next load works
        send(r, ":54,New rig,7#", kNew);
        ASK(r, ":55," + crc_of(kNew) + "#", "OK#");
        Rig next(e);
        ASK(next, ":57#", new_active().c_str());
      }
    }
    TEST_ASSERT_GREATER_THAN_INT(100, steps);
  }
}

void test_a_plain_save_still_ends_without_its_host() {
  FakeEeprom e = old_box();
  Rig r(e);
  r.feed(":52,box.name,Barn#:23#");
  r.session.host_gone();
  r.finish();
  Rig next(e);
  ASK(next, ":51,box.name#", "Barn#");
}

void test_eeprom_failure() {
  const FakeEeprom before = old_box();
  {
    FakeEeprom e = before;
    Rig r(e);
    send(r, ":54,New rig,7#", kNew);
    e.silent = true;
    ASK(r, ":55," + crc_of(kNew) + "#", "ERR,4#");
    ASK(r, ":33#", "S,1,4,11,0#");
    check_old_everywhere(r);
    e.silent = false;
    ASK(r, ":55," + crc_of(kNew) + "#", "OK#");  // the load was still open
    ASK(r, ":57#", new_active().c_str());
  }
  // Failing page writes from any poll on; the box goes on running and is switched off later.
  for (int at = 0;; at += 3) {
    FakeEeprom e = before;
    Rig r(e);
    send(r, ":54,New rig,7#", kNew);
    r.board.sent.clear();
    r.feed(":55," + crc_of(kNew) + "#");
    for (int i = 0; i < at && !r.session.ready(); ++i) r.session.poll(r.now++);
    if (r.session.ready()) break;
    e.fail_writes = 3;  // every attempt at one page; the erase after it works
    r.finish();
    if (r.board.sent == "OK#") break;  // the last page was already written
    TEST_ASSERT_EQUAL_STRING("ERR,4#", r.board.sent.c_str());
    check_old_everywhere(r);
  }
}

// The last page reaches the EEPROM, but it cannot be read back: `ERR,4`, and the next start must agree.
void test_a_complete_but_unconfirmed_copy_is_not_used() {
  struct BadReads : FakeEeprom {
    int writes_until_bad = -1;
    void start_read(std::uint16_t address, std::uint8_t* data, std::uint16_t size) override {
      FakeEeprom::start_read(address, data, size);
      if (writes_until_bad >= 0 && writes >= writes_until_bad && data[0] != 0xFF) data[0] ^= 1;
    }
  };
  BadReads e;
  static_cast<FakeEeprom&>(e) = old_box();
  FakeEeprom full = e;
  {
    Rig r(full);
    r.ask(load_commands());
  }
  Rig r(e);
  e.writes_until_bad = full.writes;
  ASK(r, load_commands(), "OK#OK#OK#ERR,4#");
  e.writes_until_bad = -1;
  check_old_everywhere(r);
}

void test_the_largest_profile_fits() {
  FakeEeprom e;
  Values values;
  for (std::size_t i = 0; i < kSettingCount; ++i) {
    const SettingDef& d = setting_def(static_cast<Key>(i));
    if (d.scope == Scope::kProfile && d.type == Type::kText) values.emplace_back(d.key, "fifteen letters");
  }
  const std::string active = "F,twenty-four characters !,2147483647," + crc_of(values) + ",0,1#";
  {
    Rig r(e);
    send(r, ":54,twenty-four characters !,2147483647#", values);
    ASK(r, ":55," + crc_of(values) + "#", "OK#");
  }
  Rig r(e);
  ASK(r, ":57#", active.c_str());
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_crc_matches_the_stored_vector);
  RUN_TEST(test_crc_matches_the_net_library);
  RUN_TEST(test_the_example_loads_and_survives_a_restart);
  RUN_TEST(test_a_missing_key_gets_the_default);
  RUN_TEST(test_the_same_profile_gives_the_same_crc_on_another_box);
  RUN_TEST(test_no_profile);
  RUN_TEST(test_bad_begin);
  RUN_TEST(test_refused_settings_are_named_and_the_load_goes_on);
  RUN_TEST(test_bad_crc);
  RUN_TEST(test_a_lost_setting_is_noticed);
  RUN_TEST(test_rules_between_settings_are_checked_at_the_end);
  RUN_TEST(test_dropped_and_restarted_loads);
  RUN_TEST(test_refused_while_moving_and_in_safe_mode);
  RUN_TEST(test_a_load_switches_nothing);
  RUN_TEST(test_changed_axes_lose_their_position);
  RUN_TEST(test_changes_since_the_load_are_reported);
  RUN_TEST(test_box_settings_are_not_saved_by_a_load);
  RUN_TEST(test_other_firmware_does_not_look_like_a_change);
  RUN_TEST(test_power_cut_or_disconnect_after_every_byte);
  RUN_TEST(test_power_cut_during_the_eeprom_write);
  RUN_TEST(test_power_cut_inside_every_page);
  RUN_TEST(test_disconnect_during_the_eeprom_write);
  RUN_TEST(test_a_plain_save_still_ends_without_its_host);
  RUN_TEST(test_eeprom_failure);
  RUN_TEST(test_a_complete_but_unconfirmed_copy_is_not_used);
  RUN_TEST(test_the_largest_profile_fits);
  return UNITY_END();
}
