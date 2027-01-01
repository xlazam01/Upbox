// SPDX-License-Identifier: GPL-3.0-or-later
// `:75`, and what the home switch does to all other moves, over the protocol (FW-36, FW-32 to FW-35; #288). The motor, its
// driver and the switch are simulated; test_homing has the parts of a homing alone.
#include <unity.h>

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

#include "../support/move_rig.h"

using Trouble = sim::Tmc2209::Trouble;

void setUp() {}
void tearDown() {}

char text[400];
#define SAY(...) (std::snprintf(text, sizeof text, __VA_ARGS__), text)

struct Random {
  std::uint32_t seed;
  std::int32_t operator()(std::int32_t below) {
    seed = seed * 1664525U + 1013904223U;
    return static_cast<std::int32_t>((seed >> 8) % static_cast<std::uint32_t>(below));
  }
};

struct Setup {
  int kind = 2;          // `mot.n.home`
  bool up = false;       // `home_dir`
  bool reverse = false;
  int usteps = 16;
  std::int32_t home_pos = 0;
  std::int32_t from = 20;  // full steps from the switch, outward; below 0 behind it
  std::int32_t count = 5000;
  int backlash = 0;
  int speed = 4000, accel = 40000;
  int channel = 1;
};

// One motor with a home switch, trusted at `count`, whether that is right or not.
struct HomeRig : Rig {
  Setup s;
  explicit HomeRig(const Setup& setup) : s(setup) { begin(); }
  HomeRig(FakeEeprom& e, const Setup& setup) : Rig(e), s(setup) {}

  void begin() {
    fitted();
    set("usteps", s.usteps), set("max", 60000), set("home", s.kind), set("home_dir", s.up), set("home_pos", s.home_pos);
    set("reverse", s.reverse), set("backlash", s.backlash), set("speed", s.speed), set("accel", s.accel);
    place(s.from);
    sync(s.count);
  }
  void set(const char* key, int value) {
    const std::string command = ":52,mot." + std::to_string(s.channel) + "." + key + "," + std::to_string(value) + "#";
    TEST_ASSERT_EQUAL_STRING_MESSAGE("OK#", ask(command).c_str(), command.c_str());
  }
  std::string on(int command) { return ":" + std::to_string(command) + "," + std::to_string(s.channel) + "#"; }
  std::string on(int command, std::int32_t value) {
    return ":" + std::to_string(command) + "," + std::to_string(s.channel) + "," + std::to_string(value) + "#";
  }
  void sync(std::int32_t count) { TEST_ASSERT_EQUAL_STRING("OK#", ask(on(74, count)).c_str()); }
  std::int64_t shaft() const { return motors.driver[s.channel - 1].shaft; }
  sim::HomeContact& contact() { return home_switches.contact[s.channel - 1]; }
  // The switch goes where the motor is then `full` steps outward of it.
  void place(std::int32_t full) {
    const bool rises = s.up != s.reverse;  // the shaft, towards home
    contact().fit(s.kind == 2, shaft(), rises ? 1 : -1);
    contact().play = std::int64_t{s.backlash} * 256 / s.usteps;
    contact().edge = shaft() + (rises ? 1 : -1) * (std::int64_t{full} * 256 - contact().play);
    contact().place(shaft(), true);
    run(10);
  }
  // Steps from where the position is home_pos, outward.
  double out() const {
    return static_cast<double>((shaft() - home_switches.contact[s.channel - 1].home()) * (s.up != s.reverse ? -1 : 1)) * s.usteps / 256;
  }
  double error() { return std::abs(position(s.channel) - (s.home_pos + (s.up ? -1 : 1) * out())); }
  bool sure() { return trusted(s.channel); }
  std::string sticky() { return ask(":34#"); }
  void expect_home(const char* what, double within = 1) {
    run(400);  // until the end is sure
    TEST_ASSERT_TRUE_MESSAGE(sure(), what);
    TEST_ASSERT_TRUE_MESSAGE(error() <= within, what);
  }
};

const char* say(const Setup& s) {
  return SAY("kind %d up %d reverse %d usteps %d home_pos %d from %d backlash %d", s.kind, s.up, s.reverse, s.usteps,
             static_cast<int>(s.home_pos), static_cast<int>(s.from), s.backlash);
}

// ---- the answers

void test_a_homing_from_command_to_end() {
  Setup s;
  s.home_pos = 100;
  HomeRig r(s);
  ASK(r, ":75,1#:70,1#:33#", "OK#M,3,5000,100,0#S,2,0,41,0#");  // trusted until its first step
  r.first_step();
  TEST_ASSERT_EQUAL(5, r.flags());  // and not from then on, with current
  ASK(r, ":71,1,1#:72,1,1#:75,1#:75,2#:71,2,5#:74,1,5#:52,mot.1.home,1#:22#:24#:54,Rig,1#",
      "ERR,8#ERR,8#ERR,8#ERR,8#ERR,8#ERR,8#ERR,8#ERR,8#ERR,8#ERR,8#");
  while (r.busy()) {
    if (r.state() == 3) TEST_ASSERT_EQUAL(1, r.flags() & 1);
    r.run(7);
  }
  ASK(r, ":70,1#:33#:34#", "M,1,100,,6#S,1,0,41,0#E,0#");  // on the switch, with its current
  r.expect_home("home");
  ASK(r, ":71,1,3000#", "OK#");
  r.finish();
  TEST_ASSERT_EQUAL_INT32(3000, r.position());
  r.expect_home("and the move after it");
}

void test_what_75_refuses() {
  Rig r;
  for (const char* c : {":75#", ":75,#", ":75,0#", ":75,4#", ":75,11#", ":75,x#", ":75,1,1#"}) ASK(r, c, "ERR,7#");
  ASK(r, ":75,1#:75,2#:75,3#", "ERR,19#ERR,19#ERR,19#");  // not fitted
  r.placed();
  ASK(r, ":75,1#:75,3#", "ERR,12#ERR,19#");  // no home switch in the settings
  ASK(r, ":52,mot.2.home,1#:52,mot.2.max,10000000#:52,mot.2.speed,1#", "OK#OK#OK#");
  ASK(r, ":75,2#:75,1#", "ERR,23#ERR,12#");  // too long at any current; 12 comes before 23
  ASK(r, ":52,mot.2.speed,1000#:72,2,-3000#", "OK#OK#");
  ASK(r, ":75,1#:75,2#", "ERR,8#ERR,8#");  // before 12 and 23
  r.motors.driver[0].trouble = Trouble::kAbsent;
  r.run(1000);
  TEST_ASSERT_TRUE(r.busy());
  ASK(r, ":75,1#", "ERR,21#");  // before 8 and 12
  r.power(false);
  r.run(200);
  ASK(r, ":75,1#:75,2#:75,x#", "ERR,19#ERR,19#ERR,7#");  // before 21
  Rig safe(true);
  ASK(safe, ":52,mot.1.fitted,1#:52,mot.1.home,1#:75,1#", "OK#OK#ERR,19#");
}

// ---- it finds home

void test_home_from_everywhere() {
  int longest = 0;
  for (const int kind : {1, 2}) {
    for (const bool up : {false, true}) {
      for (const bool reverse : {false, true}) {
        for (const int usteps : {1, 16, 256}) {
          for (const int from : {-3, 0, 5, 14, 40}) {
            if (up == reverse && usteps != 16) continue;
            Setup s;
            s.kind = kind, s.up = up, s.reverse = reverse, s.usteps = usteps, s.from = from;
            s.home_pos = up ? 60000 : from == 5 ? 100 : 0;
            s.channel = 1 + from % 2 * from % 2;
            s.backlash = from == 40 ? 3 * usteps : 0;
            s.speed = 250 * usteps > 20000 ? 20000 : 250 * usteps;
            HomeRig r(s);
            const std::uint32_t since = r.now;
            ASK(r, r.on(75), "OK#");
            r.finish();
            longest = std::max(longest, static_cast<int>(r.now - since));
            TEST_ASSERT_EQUAL_INT32_MESSAGE(s.home_pos, r.position(s.channel), say(s));
            r.expect_home(say(s), 1 + usteps / 32);
            ASK(r, r.on(71, up ? 60000 - 70 : s.home_pos + 70), "OK#");
            r.finish();
            r.expect_home(say(s), 1 + usteps / 32);
            TEST_ASSERT_EQUAL_STRING("E,0#", r.sticky().c_str());
          }
        }
      }
    }
  }
  std::printf("the longest took %d ms\n", longest);
}

// The position of the box need not be known, and the record is right after a restart.
void test_home_without_trust_and_after_a_restart() {
  FakeEeprom e;
  HomeRig r(e, Setup());
  r.begin();
  r.set("home_pos", r.s.home_pos = 300);
  ASK(r, ":70,1#:71,1,5000#", "M,1,5000,,1#ERR,17#");
  ASK(r, ":23#:75,1#", "OK#OK#");
  r.finish();
  r.expect_home("home");
  ASK(r, ":22#", "OK#");
  Rig again(e);
  ASK(again, ":70,1#", "M,1,300,,2#");
}

void test_the_times() {
  Setup s;
  s.speed = 1000, s.accel = 2000;
  for (const int from : {0, 5000 / 16}) {
    s.from = from;
    HomeRig r(s);
    const std::uint32_t since = r.now;
    ASK(r, ":75,1#", "OK#");
    r.finish();
    std::printf("defaults, from %d full steps: %.1f s\n", from, (r.now - since) * 1e-3);
  }
}

// Towards the switch, also where that is the direction in which positions fall. The play is then left for the next move.
void test_the_last_motion_is_towards_the_switch() {
  for (const bool up : {false, true}) {
    for (const int backlash : {0, 100}) {
      for (const int from : {-20, 0, 40}) {
        Setup s;
        s.up = up, s.backlash = backlash, s.from = from, s.home_pos = up ? 60000 : 0;
        HomeRig r(s);
        ASK(r, ":75,1#", "OK#");
        std::int64_t before = r.shaft();
        bool inward = false;
        while (r.busy()) {
          r.run(1);
          if (r.shaft() != before) inward = (r.shaft() > before) == up;
          before = r.shaft();
        }
        TEST_ASSERT_TRUE_MESSAGE(inward, say(s));
        r.expect_home(say(s));
      }
    }
  }
}

// ---- the switch in `:70`

void test_bit_1_shows_the_switch() {
  Setup s;
  HomeRig r(s);
  const auto bit = [](Rig& rig, int c = 1) { return (rig.flags(c) & 2) != 0; };
  TEST_ASSERT_FALSE(bit(r));
  r.contact().cable_off = true;  // it opens at home
  r.run(10);
  TEST_ASSERT_TRUE(bit(r) && !bit(r, 2));
  ASK(r, ":70,1#", "M,1,5000,,2#");  // and nothing else changes
  r.power(false);
  r.run(300);
  ASK(r, ":70,1#", "M,0,5000,,2#");
  r.contact().cable_off = false;
  r.run(10);
  ASK(r, ":70,1#", "M,0,5000,,0#");
  r.power(true);
  r.run(500);
  r.contact().cable_off = true;
  r.set("home", 1);
  r.run(10);
  TEST_ASSERT_FALSE(bit(r));
  r.set("home", 0);
  r.run(10);
  TEST_ASSERT_FALSE(bit(r));
  r.set("home", 2);
  r.set("fitted", 0);
  r.run(10);
  TEST_ASSERT_TRUE(bit(r));
  Rig safe(true);
  ASK(safe, ":52,mot.1.home,2#", "OK#");
  safe.run(20);
  ASK(safe, ":70,1#", "M,0,0,,1#");
}

// ---- the travel (D2)

void test_the_travel_ends_at_the_switch() {
  Setup s;
  s.home_pos = 200;
  s.from = 300, s.count = 5000;  // right: 200 + 4800
  HomeRig r(s);
  ASK(r, ":71,1,199#:72,1,-4801#:71,1,60001#", "ERR,7#ERR,7#ERR,7#");
  ASK(r, ":71,1,200#", "OK#");
  r.finish();
  ASK(r, ":70,1#", "M,1,200,,6#");
  r.expect_home("at the switch");
  ASK(r, ":71,1,60000#:73,1#", "OK#OK#");
  ASK(r, ":74,1,0#:74,1,60000#:74,1,60001#", "OK#OK#ERR,7#");  // as without a switch
  s.up = true, s.home_pos = 50000, s.count = 45200;
  HomeRig up(s);
  ASK(up, ":71,1,50001#:72,1,4801#:71,1,-1#", "ERR,7#ERR,7#ERR,7#");
  ASK(up, ":71,1,50000#", "OK#");
  up.finish();
  up.expect_home("at the switch, upward");
  TEST_ASSERT_EQUAL_INT32(50000, up.position());
}

void test_the_play_is_not_taken_out_behind_the_switch() {
  Setup s;
  s.home_pos = 200, s.backlash = 100, s.from = 300;
  HomeRig r(s);
  std::int32_t lowest = 5000;
  for (const int to : {250, 200, 320, 200, 4000, 201}) {
    ASK(r, r.on(71, to), "OK#");
    while (r.busy()) r.run(1), lowest = std::min(lowest, r.position());
    TEST_ASSERT_EQUAL_INT32(to, r.position());
    r.expect_home("no homing");
  }
  TEST_ASSERT_EQUAL_INT32(200, lowest);
  TEST_ASSERT_EQUAL_STRING("E,0#", r.sticky().c_str());
}

// ---- the cable

void test_the_cable_is_off() {
  for (const int kind : {1, 2}) {
    Setup s;
    s.kind = kind;
    HomeRig r(s);
    r.set("max", 5000);
    r.sync(320);
    r.contact().cable_off = true;
    r.run(10);
    ASK(r, ":75,1#", "OK#");
    r.finish();
    ASK(r, ":33#:34#", "S,1,1,41,0#E,1#");
    TEST_ASSERT_FALSE(r.sure());
    TEST_ASSERT_EQUAL_INT32(kind == 1 ? 320 - 5500 : 320 + 1600, r.position());
    ASK(r, ":71,1,500#:34,0#:34#", "ERR,17#OK#E,0#");
    r.run(1000);
    TEST_ASSERT_FALSE(r.sure());
    ASK(r, ":34#", "E,0#");  // it came once
    r.contact().cable_off = false;
    r.run(20);
    if (kind == 1) ASK(r, ":72,1,5000#", "OK#");
    r.finish();
    ASK(r, ":75,1#", "OK#");
    r.finish();
    r.expect_home("with the cable again");
  }
}

// An opening switch whose cable comes off: the next move ends with error 1, without the switch `home` 0 helps.
void test_the_cable_comes_off_in_a_move() {
  Setup s;
  s.from = 300, s.count = 4800;
  HomeRig r(s);
  ASK(r, ":71,1,1000#", "OK#");
  r.first_step();
  r.run(300);
  r.contact().cable_off = true;
  r.run(15);
  TEST_ASSERT_EQUAL(1, r.flags() & 1);
  r.finish();
  ASK(r, ":34#:71,1,100#", "E,1#ERR,17#");
  ASK(r, ":52,mot.1.home,0#:74,1,1000#:71,1,2000#", "OK#OK#OK#");
  r.finish();
  ASK(r, ":70,1#", "M,1,2000,,4#");
}

// The rule over the whole box: a trusted position is right, whenever the cable comes off, and back.
void test_the_cable_at_every_moment() {
  int runs = 0, homed = 0;
  for (const int kind : {1, 2}) {
    for (const int what : {0, 1, 2}) {  // `:75`, a move inward, a move outward from on top
      for (int off = 1; off < 3000; off += 67) {
        for (const int gap : {3, 40, 400, 100000}) {
          Setup s;
          s.kind = kind;
          s.from = what == 2 ? 0 : 100;
          s.count = s.from * 16;
          HomeRig r(s);
          ASK(r, what == 0 ? ":75,1#" : what == 1 ? ":71,1,0#" : ":71,1,3000#", "OK#");
          for (int ms = 0; r.control.bus_idle() && ms < 9000; ++ms) {
            if (ms == off) r.contact().cable_off = true;
            if (ms == off + gap) r.contact().cable_off = false;
            r.step();
            if (ms % 50 == 0 && ms > off + gap && !r.busy()) break;
          }
          r.finish();
          r.run(400);
          SAY("kind %d what %d off %d gap %d: %s %.1f", kind, what, off, gap, r.ask(":70,1#").c_str(), r.error());
          TEST_ASSERT_TRUE_MESSAGE(!r.sure() || r.error() <= 33, text);
          TEST_ASSERT_TRUE_MESSAGE(r.sure() || r.sticky() == "E,1#", text);
          homed += r.sure();
          ++runs;
        }
      }
    }
  }
  std::printf("%d runs, %d trusted\n", runs, homed);
  TEST_ASSERT_TRUE(homed > runs / 4 && homed < runs);
}

// ---- a wrong position

void test_a_wrong_position_is_found_at_the_switch() {
  for (const int kind : {1, 2}) {
    for (const bool up : {false, true}) {
      for (const int error : {3, 40, 1000}) {  // full steps: the box thinks that it is so much further out
        Setup s;
        s.kind = kind, s.up = up, s.from = 100, s.home_pos = up ? 60000 : 50;
        const std::int32_t out = (s.from + error) * 16;
        s.count = up ? s.home_pos - out : s.home_pos + out;
        HomeRig r(s);
        ASK(r, r.on(71, s.home_pos), "OK#");
        bool seen = false;
        while (r.busy()) {
          const std::vector<std::string> m = r.read(1);
          if (m[1] == "3") {
            seen = true;
            TEST_ASSERT_EQUAL_STRING(std::to_string(s.home_pos).c_str(), m[3].c_str());
            TEST_ASSERT_EQUAL(1, std::stoi(m[4], nullptr, 16) & 1);
          }
          r.run(3);
        }
        TEST_ASSERT_TRUE_MESSAGE(seen, SAY("error %d", error));
        TEST_ASSERT_EQUAL_INT32(s.home_pos, r.position());
        r.expect_home(say(s));
        ASK(r, ":34#", "E,0#");
      }
    }
  }
}

// The slow motor shows the order of what `:70` says: at the hit only bit 0, and state 3 once it stands. A halt before that
// leaves a position that is not trusted, and only a finished homing changes the number.
void test_70_from_the_hit_to_the_homing() {
  for (const bool halt : {false, true}) {
    Setup s;
    s.speed = 4000, s.accel = 2000, s.from = 600, s.count = 30000;
    HomeRig r(s);
    ASK(r, ":71,1,100#", "OK#");
    while (r.sure()) r.run(1);
    TEST_ASSERT_EQUAL(2, r.state());
    TEST_ASSERT_EQUAL_STRING("100", r.read(1)[3].c_str());
    const std::uint32_t hit = r.now;
    while (r.state() == 2 && r.now - hit < (halt ? 1000 : 9000)) r.run(1);
    if (!halt) {
      TEST_ASSERT_INT_WITHIN(60, 2020, static_cast<int>(r.now - hit));
      TEST_ASSERT_EQUAL(3, r.state());
      TEST_ASSERT_EQUAL_STRING("0", r.read(1)[3].c_str());
      r.first_step();
      ASK(r, ":73,1#", "OK#");
      TEST_ASSERT_EQUAL(4, r.state());
      TEST_ASSERT_EQUAL_STRING("0", r.read(1)[3].c_str());
    } else {
      ASK(r, ":73,1#", "OK#");
      TEST_ASSERT_EQUAL(4, r.state());
    }
    r.finish();
    r.run(400);
    TEST_ASSERT_FALSE(r.sure());
    TEST_ASSERT_TRUE(r.position() > 10000);
    // It stands up to 4200 steps behind the switch, and each homing moves it 1600 outward.
    int tries = 1;
    for (; tries < 9; ++tries) {
      ASK(r, ":75,1#", "OK#");
      r.finish();
      if (r.sticky() == "E,0#") break;
      ASK(r, ":34,0#", "OK#");
    }
    TEST_ASSERT_EQUAL_INT(3, tries);
    r.expect_home("after three homings");
  }
}

// 20 ms after its last step, but not if it was halted. Without a switch at once.
void test_when_a_move_ends() {
  for (const int kind : {0, 2}) {
    for (const bool halt : {false, true}) {
      Setup s;
      s.kind = kind, s.from = 300, s.count = 4800;
      HomeRig r(s);
      ASK(r, ":71,1,4000#", "OK#");
      r.first_step();
      if (halt) r.run(60), ASK(r, ":73,1#", "OK#");
      std::uint32_t last = r.now;
      for (std::uint32_t edges = 0; r.busy(); r.run(1)) {
        if (r.steps.edges[0] != edges) last = r.now;
        edges = r.steps.edges[0];
      }
      const int after = static_cast<int>(r.now - last);
      const bool pause = kind != 0 && !halt;
      TEST_ASSERT_TRUE_MESSAGE(pause ? after >= 20 && after <= 24 : after <= 8, SAY("home %d halt %d: %d ms", kind, halt, after));
    }
  }
}

// The target is somewhere else, but the switch is in the way: it ends at home.
void test_a_move_that_hits_the_switch_ends_at_home() {
  Setup s;
  s.from = 30, s.count = 9000;
  HomeRig r(s);
  ASK(r, ":71,1,6000#", "OK#");
  r.finish();
  ASK(r, ":70,1#", "M,1,0,,6#");
  r.expect_home("home");
}

// It stands 250 full steps behind the switch, more than the switch may need to release, so the place of the hit has to count.
void test_a_fast_move_hits_the_switch() {
  Setup s;
  s.speed = 20000, s.accel = 50000, s.from = 600, s.count = 30000;
  HomeRig r(s);
  ASK(r, ":71,1,0#", "OK#");
  r.finish();
  ASK(r, ":70,1#:34#", "M,1,0,,6#E,0#");
  r.expect_home("home");
}

void test_without_trust() {
  Setup s;
  s.from = 0;
  HomeRig r(s);
  r.set("home_pos", 1);
  r.set("home_pos", 0);
  ASK(r, ":72,1,3000#", "OK#");  // away from the active switch
  r.finish();
  ASK(r, ":70,1#:34#", "M,1,8000,,5#E,0#");
  ASK(r, ":72,1,-500#", "OK#");  // the switch is further
  r.finish();
  ASK(r, ":70,1#", "M,1,7500,,5#");
  ASK(r, ":72,1,-6000#", "OK#");  // a hit
  r.finish();
  ASK(r, ":70,1#", "M,1,0,,6#");
  r.expect_home("home");
}

void test_right_moves_never_home() {
  Random pick{288};
  for (int i = 0; i < 24; ++i) {
    Setup s;
    s.kind = 1 + i % 2, s.up = i % 4 > 1, s.backlash = i % 3 * 100, s.from = 100;
    s.home_pos = s.up ? 60000 : 0;
    s.count = s.up ? 60000 - 1600 : 1600;
    HomeRig r(s);
    for (int k = 0; k < 12; ++k) {
      const std::int32_t out = pick(3) == 0 ? 0 : pick(pick(2) == 0 ? 300 : 3000);
      const std::int32_t to = s.up ? 60000 - out : out;
      ASK(r, r.on(71, to), "OK#");
      while (r.busy()) {
        TEST_ASSERT_TRUE(r.state() != 3);
        r.run(11);
      }
      r.run(pick(300));
      TEST_ASSERT_EQUAL_INT32(to, r.position());
      TEST_ASSERT_TRUE(r.sure() && r.error() == 0);
    }
  }
}

// ---- how it ends

enum class Event { kHalt, kHaltAll, kLoss1, kLoss6, kLoss60, kLoss700, kReset, kFault8, kSave, kOther };

void happen(HomeRig& r, Event event) {
  const auto lose = [&r](int ms) { r.power(false), r.run(ms), r.power(true); };
  switch (event) {
    case Event::kHalt: ASK(r, ":73,1#", "OK#"); break;
    case Event::kHaltAll: ASK(r, ":30#", "OK#"); break;
    case Event::kLoss1: lose(1); break;
    case Event::kLoss6: lose(6); break;
    case Event::kLoss60: lose(60); break;
    case Event::kLoss700: lose(700); break;
    case Event::kReset: r.motors.driver[0].reset(); break;
    case Event::kFault8: r.motors.shorted = true, r.run(400), r.motors.shorted = false; break;
    case Event::kSave: ASK(r, ":23#", "OK#"); break;
    case Event::kOther: r.motors.driver[1].trouble = Trouble::kAbsent; break;
  }
}

// What a move of each kind leaves when something ends it in any millisecond. `what`: `:75`, a move with a wrong position into
// the switch, a right one to the switch.
void ends(Event event, int first, int step) {
  int homed = 0, kept = 0, cut = 0;
  for (const int what : {0, 1, 2}) {
    for (int at = first; at < 3400; at += at < 60 ? 1 + step / 20 : step) {
      Setup s;
      s.from = 30, s.count = what == 1 ? 9000 : 480;
      HomeRig r(s);
      const std::uint32_t before = r.steps.edges[0];
      ASK(r, what == 0 ? ":75,1#" : ":71,1,0#", "OK#");
      r.run(at);
      const bool ran = r.busy(), stepped = r.steps.edges[0] != before, trusted = r.sure();
      const int state = r.state();
      SAY("event %d what %d at %d: state %d", static_cast<int>(event), what, at, state);
      happen(r, event);
      r.finish();
      r.run(1200);
      const std::int32_t stands = r.position();
      r.run(2500);
      TEST_ASSERT_EQUAL_INT32_MESSAGE(stands, r.position(), text);  // it does not go on
      const bool halt = event == Event::kHalt || event == Event::kHaltAll;
      if (what != 1) TEST_ASSERT_TRUE_MESSAGE(!r.sure() || r.error() <= 1, text);
      if (event == Event::kSave || event == Event::kOther) {
        TEST_ASSERT_TRUE_MESSAGE(r.sure() && stands == 0, text);
      } else if (ran && !stepped && halt) {
        TEST_ASSERT_TRUE_MESSAGE(r.sure() && stands == s.count, text);  // before the first step: as it was
        ++kept;
      } else if (ran && state == 3) {
        if (halt || stepped) TEST_ASSERT_FALSE_MESSAGE(r.sure(), text);
        ++cut;
      } else if (ran && stepped && !trusted) {
        TEST_ASSERT_FALSE_MESSAGE(r.sure(), text);
      }
      if (ran && r.sure() && what == 1 && stands == 0) TEST_ASSERT_TRUE_MESSAGE(r.error() <= 1, text);
      homed += !ran;
      if (event == Event::kSave || event == Event::kOther) continue;
      r.ask(":76,1#");
      r.run(2500);
      TEST_ASSERT_TRUE_MESSAGE(r.ask(":75,1#") == "OK#", text);
      r.finish();
      r.expect_home(text);
    }
  }
  std::printf("event %d: %d before the first step, %d cut in a homing, %d too late\n", static_cast<int>(event), kept, cut, homed);
}

void test_a_halt_at_every_moment() { ends(Event::kHalt, 0, 37); }
void test_halt_everything() { ends(Event::kHaltAll, 0, 97); }
void test_a_loss_of_1_ms() { ends(Event::kLoss1, 0, 53); }
void test_a_loss_of_6_ms() { ends(Event::kLoss6, 1, 83); }
void test_a_loss_of_60_ms() { ends(Event::kLoss60, 2, 83); }
void test_a_loss_of_700_ms() { ends(Event::kLoss700, 3, 83); }
void test_a_reset_of_the_driver() { ends(Event::kReset, 0, 61); }
void test_a_short_of_the_supply() { ends(Event::kFault8, 0, 97); }
void test_a_save() { ends(Event::kSave, 0, 97); }
void test_a_silent_driver_of_the_other_motor() { ends(Event::kOther, 0, 197); }

// The box loses all power: the number is that from before, and not trusted, unless the end was stored.
void test_a_restart_at_every_moment() {
  int old = 0, home = 0;
  for (int at = 0; at < 4200; at += at < 60 ? 3 : 41) {
    FakeEeprom e;
    {
      Setup s;
      s.home_pos = 40;
      HomeRig r(e, s);
      r.begin();
      ASK(r, ":23#", "OK#");
      r.run(500);
      ASK(r, ":75,1#", "OK#");
      r.run(at);
    }
    Rig again(e);
    const bool trusted = again.trusted();
    const std::int32_t position = again.position();
    TEST_ASSERT_TRUE_MESSAGE(position == 5000 || (position == 40 && trusted), SAY("at %d: %d", at, static_cast<int>(position)));
    TEST_ASSERT_TRUE_MESSAGE(position == 40 || !trusted || at < 60, text);
    ++(position == 40 ? home : old);
  }
  TEST_ASSERT_TRUE(old > 20 && home > 5);
}

void test_two_commands_in_one_packet() {
  for (const char* halt : {":73,1#", ":30#"}) {
    HomeRig r{Setup()};
    ASK(r, std::string(":75,1#") + halt + ":70,1#", "OK#OK#M,1,5000,,0#");
    r.run(1000);
    TEST_ASSERT_EQUAL_UINT32(0, r.steps.edges[0]);
    TEST_ASSERT_FALSE(r.motors.enabled);
    ASK(r, std::string(":75,1#") + halt + ":75,1#", "OK#OK#OK#");
    r.finish();
    r.expect_home("the second one counts");
    ASK(r, std::string(":71,1,500#") + halt + ":75,1#" + halt + ":71,1,600#", "OK#OK#OK#OK#OK#");
    r.finish();
    TEST_ASSERT_EQUAL_INT32(600, r.position());
    r.expect_home("no homing is left over");
  }
}

// Right behind a move, whose end is not sure yet.
void test_a_homing_right_after_a_move() {
  for (int ms = 0; ms < 200; ms += 9) {
    Setup s;
    s.from = 60, s.count = 960;
    HomeRig r(s);
    ASK(r, ":71,1,700#", "OK#");
    r.finish();
    r.run(ms);
    ASK(r, ":75,1#", "OK#");
    r.finish();
    r.expect_home("home");
  }
}

// The driver lost its settings at rest and cannot be set back, so the position is not trusted. A move ends there (#347), but
// a homing needs no position.
void test_a_homing_while_the_driver_is_set_back() {
  int lost = 0;
  for (int ms = 0; ms < 700; ms += 23) {
    Setup s;
    s.from = 60, s.count = 960;
    HomeRig r(s);
    ASK(r, ":71,1,703#", "OK#");
    r.finish();
    r.run(700);
    r.motors.driver[0].counts_off = false;
    r.power(false);
    r.run(300);
    r.power(true);
    while (r.ask(":75,1#") == "ERR,19#") r.run(1);
    ASK(r, ":73,1#", "OK#");
    r.run(ms);
    const bool before = r.sure();
    ASK(r, ":75,1#", "OK#");
    while (r.steps.edges[0] < 260 && r.busy()) lost += before && !r.sure(), r.run(1);
    r.finish();
    ASK(r, ":34#", "E,0#");
    r.expect_home("home");
  }
  TEST_ASSERT_TRUE(lost > 0);
}

void test_it_does_not_start() {
  HomeRig r{Setup()};
  ASK(r, ":52,mot.1.fitted,0#:52,mot.2.fitted,0#", "OK#OK#");
  r.run(1500);
  r.motors.answers = false;  // the I/O expander
  r.set("fitted", 1);
  r.sync(5000);
  ASK(r, ":75,1#", "OK#");
  r.run(2900);
  TEST_ASSERT_EQUAL(3, r.state());
  r.finish();
  ASK(r, ":70,1#:34#", "M,1,5000,,0#E,2#");
  TEST_ASSERT_EQUAL_UINT32(0, r.steps.edges[0]);
}

// The stored positions could not be read at the start: no motor moves until a restart.
void test_without_the_stored_positions() {
  FakeEeprom e;
  {
    HomeRig r(e, Setup());
    r.begin();
    ASK(r, ":23#", "OK#");
    r.run(1000);
  }
  e.fail_reads_from = PositionStore::kAddress;
  Rig again(e);
  ASK(again, ":34,0#", "OK#");
  again.run(1700);
  ASK(again, ":75,1#", "OK#");
  again.run(3500);
  ASK(again, ":33#:34#", "S,1,4,1,0#E,4#");
  TEST_ASSERT_EQUAL_UINT32(0, again.steps.edges[0]);
}

// ---- the heat (D3)

void test_the_heat_of_a_homing() {
  Setup s;
  s.speed = 1000, s.accel = 2000;
  HomeRig r(s);
  r.set("run_ma", 800);
  ASK(r, ":75,1#:71,1,5010#", "ERR,23#ERR,23#");  // the box counts as warm; the move is short, but it can turn into a homing
  r.set("run_ma", 539);
  ASK(r, ":75,1#", "OK#");
  ASK(r, ":73,1#", "OK#");
  ASK(r, ":71,1,6000#:73,1#", "OK#OK#");
  r.set("run_ma", 800);
  std::uint32_t waited = 0;
  for (; r.ask(":75,1#") == "ERR,23#"; waited += 100) r.run(99);
  std::printf("after a start, at 800 mA over 60000 steps: %.0f s\n", (r.now - 0) * 1e-3);
  TEST_ASSERT_TRUE(r.now > 100000 && r.now < 150000);
  ASK(r, ":73,1#", "OK#");
  r.set("run_ma", 1100);
  r.set("max", 1000000);
  r.sync(0);
  r.run(7200000 / 2);  // cold
  const auto longest = [&r] {
    std::int32_t steps = 0;
    for (std::int32_t bit = 1 << 18; bit != 0; bit >>= 1) {
      if (r.ask(r.on(71, steps + bit) + ":73,1#") == "OK#OK#") steps += bit;
    }
    return steps;
  };
  const std::int32_t with = longest();
  r.set("home", 0);
  r.sync(0);
  const std::int32_t without = longest();
  std::printf("the longest move at 1.1 A: %d steps with a switch, %d without\n", static_cast<int>(with), static_cast<int>(without));
  TEST_ASSERT_INT32_WITHIN(1000, 179500, without);
  TEST_ASSERT_INT32_WITHIN(1500, 20000, without - with);
}

// A homing that is too long alone never gets cool enough.
void test_a_homing_that_is_always_too_long() {
  Setup s;
  s.speed = 1000, s.accel = 2000;
  HomeRig r(s);
  r.set("run_ma", 1100);
  r.run(3600000);
  std::int32_t most = 0;
  for (std::int32_t bit = 1 << 18; bit != 0; bit >>= 1) {
    TEST_ASSERT_EQUAL_STRING("OK#", r.ask(":52,mot.1.max," + std::to_string(most + bit) + "#").c_str());
    if (r.ask(":75,1#:73,1#") == "OK#OK#") most += bit;
  }
  std::printf("at 1.1 A and 1000 steps/s `:75` needs a travel of %d steps or less\n", static_cast<int>(most));
  TEST_ASSERT_INT32_WITHIN(5000, 145000, most);
  // And with a low speed and much play any move is, also at 539 mA.
  r.set("run_ma", 539), r.set("max", 60000), r.set("speed", 100), r.set("backlash", 10000);
  r.sync(5000);
  r.run(3600000);
  ASK(r, ":71,1,5016#:75,1#", "ERR,23#ERR,23#");
  r.set("speed", 1000);
  ASK(r, ":71,1,5016#:73,1#:75,1#:73,1#", "OK#OK#OK#OK#");
}

// ---- everything in any order

// A position that is trusted is right, as long as nobody set a wrong one.
void test_random_sequences() {
  Random pick{75};
  int right = 0, lost = 0, homings = 0;
  for (int sequence = 0; sequence < 260; ++sequence) {
    Setup s;
    s.kind = 1 + pick(2), s.up = pick(2) != 0, s.reverse = pick(2) != 0, s.usteps = 1 << pick(7);
    s.backlash = pick(2) * pick(200), s.from = pick(60);
    s.home_pos = s.up ? 60000 : pick(2) * 500;
    s.speed = 20 + pick(std::min(250 * s.usteps, 19980)), s.accel = 2000 + pick(50000);
    s.count = s.home_pos + (s.up ? -1 : 1) * s.from * s.usteps;
    HomeRig r(s);
    r.contact().bounce_ms = pick(5);
    r.save_delays = pick(2) != 0;
    for (int i = 0; i < 14; ++i) {
      switch (pick(9)) {
        case 0:
        case 1: homings += r.ask(":75,1#") == "OK#"; break;
        case 2:
        case 3: {
          const std::int32_t out = pick(3) == 0 ? 0 : pick(80 * s.usteps);
          r.ask(r.on(71, s.home_pos + (s.up ? -out : out)));
          break;
        }
        case 4: r.ask(r.on(72, pick(80 * s.usteps) - 40 * s.usteps)); break;
        case 5: r.ask(pick(2) == 0 ? ":73,1#" : ":30#"); break;
        case 6:
          r.power(false);
          r.run(1 + pick(150));
          r.power(true);
          break;
        case 7: r.motors.driver[pick(2)].reset(); break;
        default: r.ask(":23#");
      }
      r.run(pick(4) == 0 ? 3000 : pick(200));
    }
    r.finish(600000);
    r.run(2500);
    const std::string setup = say(s), now = r.ask(":70,1#");
    SAY("sequence %d: %s %.1f %s", sequence, now.c_str(), r.error(), setup.c_str());
    TEST_ASSERT_TRUE_MESSAGE(!r.sure() || r.error() <= 1 + s.usteps / 8, text);
    ++(r.sure() ? right : lost);
  }
  std::printf("%d trusted and right, %d not trusted, %d homings\n", right, lost, homings);
  TEST_ASSERT_TRUE(right > 60 && lost > 30 && homings > 200);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_a_homing_from_command_to_end);
  RUN_TEST(test_what_75_refuses);
  RUN_TEST(test_home_from_everywhere);
  RUN_TEST(test_home_without_trust_and_after_a_restart);
  RUN_TEST(test_the_times);
  RUN_TEST(test_the_last_motion_is_towards_the_switch);
  RUN_TEST(test_bit_1_shows_the_switch);
  RUN_TEST(test_the_travel_ends_at_the_switch);
  RUN_TEST(test_the_play_is_not_taken_out_behind_the_switch);
  RUN_TEST(test_the_cable_is_off);
  RUN_TEST(test_the_cable_comes_off_in_a_move);
  RUN_TEST(test_the_cable_at_every_moment);
  RUN_TEST(test_a_wrong_position_is_found_at_the_switch);
  RUN_TEST(test_70_from_the_hit_to_the_homing);
  RUN_TEST(test_when_a_move_ends);
  RUN_TEST(test_a_move_that_hits_the_switch_ends_at_home);
  RUN_TEST(test_a_fast_move_hits_the_switch);
  RUN_TEST(test_without_trust);
  RUN_TEST(test_right_moves_never_home);
  RUN_TEST(test_a_halt_at_every_moment);
  RUN_TEST(test_halt_everything);
  RUN_TEST(test_a_loss_of_1_ms);
  RUN_TEST(test_a_loss_of_6_ms);
  RUN_TEST(test_a_loss_of_60_ms);
  RUN_TEST(test_a_loss_of_700_ms);
  RUN_TEST(test_a_reset_of_the_driver);
  RUN_TEST(test_a_short_of_the_supply);
  RUN_TEST(test_a_save);
  RUN_TEST(test_a_silent_driver_of_the_other_motor);
  RUN_TEST(test_a_restart_at_every_moment);
  RUN_TEST(test_two_commands_in_one_packet);
  RUN_TEST(test_a_homing_right_after_a_move);
  RUN_TEST(test_a_homing_while_the_driver_is_set_back);
  RUN_TEST(test_it_does_not_start);
  RUN_TEST(test_without_the_stored_positions);
  RUN_TEST(test_the_heat_of_a_homing);
  RUN_TEST(test_a_homing_that_is_always_too_long);
  RUN_TEST(test_random_sequences);
  return UNITY_END();
}
