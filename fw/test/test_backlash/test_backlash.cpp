// SPDX-License-Identifier: GPL-3.0-or-later
// `mot.n.backlash`: every move ends outward, and both parts are one move (FW-30, FW-32, FW-34, FW-35; #348).
#include <unity.h>

#include <algorithm>
#include <cstdio>
#include <string>

#include "../support/move_rig.h"

using Trouble = sim::Tmc2209::Trouble;

void setUp() {}
void tearDown() {}

// A load behind a drive with play. The motor pushes it outward at once, and inward only once the play is used up. `load` is
// where the scale of the focuser would stand, in steps of the position.
struct Load {
  Rig& r;
  int channel;
  std::int32_t play;
  double load = 0;
  std::int64_t zero = 0;  // the shaft at position 0
  std::int32_t lowest = 1 << 30, highest = -(1 << 30);  // of the motor, since reset()

  // The motor stands at `position`; the worst case for a move outward: all of the play is ahead of it.
  Load(Rig& rig, int c, std::int32_t p, std::int32_t position) : r(rig), channel(c), play(p) {
    zero = r.motors.driver[c - 1].shaft - std::int64_t{position} * 16;
    load = position + play;
  }
  std::int32_t motor() const { return static_cast<std::int32_t>((r.motors.driver[channel - 1].shaft - zero) / 16); }
  void look() {
    const std::int32_t m = motor();
    load = std::min(std::max(load, double(m)), double(m + play));
    lowest = std::min(lowest, m);
    highest = std::max(highest, m);
  }
  void reset() { lowest = 1 << 30, highest = -(1 << 30); }
  void run(std::uint32_t ms) {
    for (; ms > 0; --ms) r.step(), look();
  }
  // Until it stands. Returns the milliseconds.
  std::uint32_t finish() {
    const std::uint32_t since = r.now;
    do {
      r.host.bytes = ":33#";
      r.board.sent.clear();
      run(1);
      TEST_ASSERT_TRUE(r.now - since < 60000);
    } while (r.board.sent.substr(0, 4) != "S,1,");
    return r.now - since;
  }
};

void backlash(Rig& r, int steps, int channel = 1) {
  ASK(r, ":52,mot." + std::to_string(channel) + ".backlash," + std::to_string(steps) + "#", "OK#");
}
// Fast ramps, so that a sweep over each millisecond is short.
void fast(Rig& r) { ASK(r, ":52,mot.1.speed,4000#:52,mot.1.accel,40000#", "OK#OK#"); }

// ---- where a move goes

void test_a_move_inward_goes_past_its_target_and_comes_back() {
  Rig r;
  r.placed();
  backlash(r, 100);
  Load load(r, 1, 100, 5000);
  ASK(r, ":71,1,4000#", "OK#");
  load.finish();
  TEST_ASSERT_EQUAL_INT32(3900, load.lowest);
  TEST_ASSERT_EQUAL_UINT32(1100 + 100, r.steps.edges[0]);
  TEST_ASSERT_EQUAL_INT32(4000, load.motor());
  TEST_ASSERT_TRUE(load.load == 4000);
  ASK(r, ":70,1#", "M,1,4000,,4#");
  r.run(1000);
  TEST_ASSERT_TRUE(r.trusted());

  load.reset();
  ASK(r, ":71,1,4010#", "OK#");  // outward, and nothing is left to take out
  load.finish();
  TEST_ASSERT_EQUAL_INT32(4000, load.lowest);
  TEST_ASSERT_EQUAL_INT32(4010, load.highest);
  TEST_ASSERT_TRUE(load.load == 4010);

  load.reset();
  ASK(r, ":72,1,-1#", "OK#");
  load.finish();
  TEST_ASSERT_EQUAL_INT32(3909, load.lowest);
  TEST_ASSERT_EQUAL_INT32(4009, load.motor());
  TEST_ASSERT_TRUE(load.load == 4009);
}

void test_without_backlash_a_move_is_direct() {
  Rig r;
  r.placed();
  ASK(r, ":71,1,4000#", "OK#");
  r.finish();
  ASK(r, ":71,1,4001#", "OK#");
  r.finish();
  TEST_ASSERT_EQUAL_UINT32(1001, r.steps.edges[0]);
}

void test_the_channels_have_their_own_backlash() {
  Rig r;
  r.placed();
  backlash(r, 50, 2);
  ASK(r, ":71,1,4000#", "OK#");
  r.finish();
  ASK(r, ":71,2,4000#", "OK#");
  r.finish();
  TEST_ASSERT_EQUAL_UINT32(1000, r.steps.edges[0]);
  TEST_ASSERT_EQUAL_UINT32(1100, r.steps.edges[1]);
}

void test_with_reverse_outward_is_still_up() {
  Rig r;
  r.fitted();
  ASK(r, ":52,mot.1.reverse,1#:74,1,5000#", "OK#OK#");
  backlash(r, 100);
  const std::int64_t shaft = r.motors.driver[0].shaft;
  ASK(r, ":71,1,4000#", "OK#");
  std::int64_t farthest = 0;
  while (r.busy()) farthest = std::max(farthest, r.motors.driver[0].shaft - shaft);
  TEST_ASSERT_EQUAL_INT64(1100 * 16, farthest);
  TEST_ASSERT_EQUAL_INT64(1000 * 16, r.motors.driver[0].shaft - shaft);
}

// Never below 0. What play is left there is as if the move had come from 0, so the same target always gives the same place.
void test_near_the_end_of_the_travel() {
  for (const std::int32_t target : {0, 1, 30, 99, 100, 101}) {
    double from_above = 0;
    for (const std::int32_t from : {300, 60, 0}) {
      if (from == target) continue;
      Rig r;
      r.placed();
      ASK(r, ":74,1," + std::to_string(from) + "#", "OK#");
      backlash(r, 100);
      Load load(r, 1, 100, from);
      ASK(r, ":71,1," + std::to_string(target) + "#", "OK#");
      load.finish();
      TEST_ASSERT_EQUAL_INT32(from == 0 ? 0 : std::max(0, target - 100), load.lowest);
      TEST_ASSERT_EQUAL_INT32(target, r.position());
      TEST_ASSERT_TRUE(load.load - target == std::max(0, 100 - target));
      if (from == 300) from_above = load.load;
      TEST_ASSERT_TRUE(load.load == from_above);
      TEST_ASSERT_TRUE(r.trusted());
    }
  }
}

void test_the_upper_end_of_the_travel() {
  Rig r;
  r.placed();
  backlash(r, 100);
  ASK(r, ":71,1,10000#", "OK#");
  r.finish();
  Load load(r, 1, 100, 10000);
  load.load = 10000;
  ASK(r, ":71,1,9999#:73,2#", "OK#OK#");
  load.finish();
  TEST_ASSERT_TRUE(load.highest <= 10000 && load.load == 9999);
}

// Nobody knows how the drive stands after a start of the box, a new `backlash`, a lost position: then the play counts as
// whole, and a short move outward first goes back.
void test_a_short_move_outward_when_the_play_is_not_known() {
  for (const int what : {0, 1, 2, 3}) {
    Rig r;
    if (what == 0) {  // stored before the start
      Rig before(r.eeprom);
      ASK(before, ":52,mot.1.backlash,100#:52,mot.1.fitted,1#:23#", "OK#OK#OK#");
      Rig after(r.eeprom);
      after.run(1900);
      ASK(after, ":74,1,5000#:71,1,5010#", "OK#OK#");
      Load load(after, 1, 100, 5000);
      load.finish();
      TEST_ASSERT_EQUAL_INT32(4910, load.lowest);
      TEST_ASSERT_TRUE(load.load == 5010);
      continue;
    }
    r.placed();
    backlash(r, what == 1 ? 50 : 100);
    ASK(r, ":71,1,5200#", "OK#");
    r.finish();
    r.run(1000);
    if (what == 1) backlash(r, 100);
    if (what == 2) ASK(r, ":52,mot.1.reverse,1#:74,1,5200#", "OK#OK#");  // in one packet
    if (what == 3) {
      ASK(r, ":71,1,9000#", "OK#");
      r.first_step();
      r.run(300);
      r.power(false);
      r.run(3);
      r.power(true);
      r.run(2000);
      TEST_ASSERT_FALSE(r.trusted());
      ASK(r, ":74,1,5200#", "OK#");
    }
    Load load(r, 1, 100, 5200);
    if (what == 2) {
      const std::uint32_t before = r.steps.edges[0];
      ASK(r, ":71,1,5210#", "OK#");
      r.finish();
      TEST_ASSERT_EQUAL_UINT32(90 + 100, r.steps.edges[0] - before);
      continue;
    }
    ASK(r, ":71,1,5210#", "OK#");
    load.finish();
    TEST_ASSERT_EQUAL_INT32(5110, load.lowest);
    TEST_ASSERT_TRUE(load.load == 5210);
  }
}

void test_a_sync_changes_nothing_about_the_play() {
  Rig r;
  r.placed();
  backlash(r, 100);
  ASK(r, ":71,1,5200#", "OK#");
  r.finish();
  r.run(1000);
  ASK(r, ":74,1,700#:71,1,701#", "OK#OK#");
  r.finish();
  TEST_ASSERT_EQUAL_UINT32(201, r.steps.edges[0]);
}

void test_to_where_it_stands_with_play_left() {
  Rig r;
  r.placed();
  backlash(r, 100);
  ASK(r, ":71,1,5000#:72,1,0#:70,1#", "OK#OK#M,1,5000,,0#");
  ASK(r, ":52,mot.1.speed,1#:52,mot.1.run_ma,1100#:52,mot.1.backlash,10000#", "OK#OK#OK#");  // 1.4 hours there and back
  ASK(r, ":71,1,5000#:72,1,0#:71,1,4999#", "OK#OK#ERR,23#");
  r.run(500);
  TEST_ASSERT_EQUAL_UINT32(0, r.steps.edges[0]);
}

// Without trust nobody knows where the end is, so a move goes no further than asked.
void test_no_extra_steps_without_trust() {
  Rig r;
  r.fitted();
  backlash(r, 100);
  Load load(r, 1, 100, 0);
  ASK(r, ":72,1,-500#", "OK#");
  load.finish();
  TEST_ASSERT_EQUAL_INT32(-500, load.lowest);
  TEST_ASSERT_EQUAL_UINT32(500, r.steps.edges[0]);
  ASK(r, ":72,1,30#", "OK#");
  load.finish();
  TEST_ASSERT_EQUAL_UINT32(530, r.steps.edges[0]);
  TEST_ASSERT_EQUAL_INT32(-500, load.lowest);
  {  // the same with room down to 0
    Rig s;
    s.placed();
    backlash(s, 100);
    ASK(s, ":52,mot.1.max,9000#:72,1,-500#", "OK#OK#");
    s.finish();
    ASK(s, ":72,1,10#", "OK#");
    s.finish();
    TEST_ASSERT_EQUAL_UINT32(510, s.steps.edges[0]);
    ASK(s, ":70,1#", "M,1,4510,,5#");
  }
  // The box counted the 30 steps, so 70 more take the rest out.
  ASK(r, ":74,1,3000#", "OK#");
  Load after(r, 1, 100, 3000);
  after.load = 3070;
  ASK(r, ":71,1,3070#", "OK#");
  after.finish();
  TEST_ASSERT_EQUAL_INT32(3000, after.lowest);
  TEST_ASSERT_TRUE(after.load == 3070);
}

// ---- one move

// In every millisecond of both parts and between them.
void test_there_is_no_gap() {
  Rig r;
  r.placed();
  fast(r);
  backlash(r, 100);
  ASK(r, ":71,1,4900#", "OK#");
  int looks = 0, still = 0, longest = 0;
  std::int32_t position = 5000, lowest = 5000;
  while (true) {
    r.host.bytes = ":33#:70,1#:71,2,1#:72,1,5#:74,1,5#:22#:31#:24#:54,Rig,1#:52,mot.1.backlash,3#";
    r.board.sent.clear();
    r.step();
    const std::string& s = r.board.sent;
    if (s.empty()) continue;  // the EEPROM has the bus, for about 10 ms before the first step
    if (s.substr(0, 4) == "S,1,") {
      TEST_ASSERT_EQUAL_STRING("S,1,0,41,0#M,1,4900,,4#", s.substr(0, 23).c_str());
      break;
    }
    TEST_ASSERT_EQUAL(0, r.board.restarts);
    TEST_ASSERT_EQUAL_STRING("S,2,0,41,0#", s.substr(0, 11).c_str());
    TEST_ASSERT_EQUAL_STRING("M,2,", s.substr(11, 4).c_str());
    const std::size_t end = s.find('#', 11), comma = s.find(',', 15);
    const std::int32_t now = std::stoi(s.substr(15, comma - 15));
    TEST_ASSERT_EQUAL_STRING(",4900,", s.substr(comma, 6).c_str());
    TEST_ASSERT_EQUAL_STRING("#ERR,8#ERR,8#ERR,8#ERR,8#ERR,8#ERR,8#ERR,8#ERR,8#", s.substr(end).c_str());
    still = now == position && now < 5000 ? still + 1 : 0;
    longest = std::max(longest, still);
    TEST_ASSERT_TRUE(std::abs(now - position) <= 5);  // no jump at the turn either
    position = now;
    lowest = std::min(lowest, now);
    ++looks;
  }
  TEST_ASSERT_EQUAL_INT32(4800, lowest);
  TEST_ASSERT_TRUE(looks > 100);
  std::printf("%d ms, the motor stands for %d ms at the turn\n", looks, longest);
  TEST_ASSERT_TRUE(longest <= 35);
}

// A profile load that was open before the move.
void test_no_profile_is_loaded_during_the_move() {
  Rig r;
  r.placed();
  fast(r);
  backlash(r, 100);
  ASK(r, ":54,Rig,1#:71,1,4900#", "OK#OK#");
  int looks = 0;
  for (; r.ask(":55,00000000#:33#") == "ERR,8#S,2,0,41,0#"; ++looks) {
  }
  ASK(r, ":33#", "S,1,0,41,0#");
  TEST_ASSERT_TRUE(looks > 50);
  TEST_ASSERT_EQUAL_INT32(4900, r.position());
}

// A halt in every millisecond: no second part, an exact position, and the next move takes the play out.
void test_a_halt_in_every_millisecond() {
  int halted = 0, turned = 0;
  for (const char* halt : {":73,1#", ":30#"}) {
    for (std::uint32_t at = 0;; ++at) {
      Rig r;
      r.placed();
      fast(r);
      backlash(r, 100);
      Load load(r, 1, 100, 5000);
      ASK(r, ":71,1,4900#", "OK#");
      load.run(at);
      if (!r.busy()) break;
      load.look();
      const std::int32_t before = load.motor(), low = load.lowest;
      const bool back = before > low;  // the second part has begun
      r.host.bytes = halt;
      load.run(1);
      TEST_ASSERT_TRUE(load.finish() <= 110);
      const std::int32_t stands = load.motor();
      TEST_ASSERT_EQUAL_INT32(stands, r.position());
      // The steps of one millisecond come before the command.
      TEST_ASSERT_TRUE(back ? stands >= before : stands <= before + 1);
      TEST_ASSERT_TRUE(back || stands <= load.lowest + 1);
      load.run(600);
      TEST_ASSERT_EQUAL_INT32(stands, load.motor());
      TEST_ASSERT_TRUE(r.trusted());
      ++halted;
      if (stands == 4800) ++turned;
      const std::int32_t next = stands + 1 + static_cast<std::int32_t>(at % 40);
      load.reset();
      ASK(r, ":71,1," + std::to_string(next) + "#", "OK#");
      load.finish();
      TEST_ASSERT_TRUE_MESSAGE(load.load == next, (std::string(halt) + " at " + std::to_string(at)).c_str());
      TEST_ASSERT_EQUAL_INT32(next, r.position());
    }
  }
  std::printf("%d halts, %d of them ended at the turn\n", halted, turned);
  TEST_ASSERT_TRUE(halted > 200 && turned > 20);
}

// The halt comes between the last edge of the first part and the main loop: too late to shorten anything.
void test_a_halt_right_after_the_last_step_of_the_first_part() {
  for (int late = 0; late < 3; ++late) {
    Rig r;
    r.placed();
    backlash(r, 100);
    ASK(r, ":71,1,4990#", "OK#");
    for (int ms = 0; r.steps.edges[0] < 109; ++ms) {
      TEST_ASSERT_TRUE(ms < 5000);
      r.step();
    }
    while (r.steps.edges[0] < 110) r.steps.run(8, [&r] { r.control.step(); });
    r.steps.run(8000, [&r] { r.control.step(); });  // the interrupt has counted it
    if (late != 0) r.run(late);
    ASK(r, ":73,1#", "OK#");
    r.run(1000);
    TEST_ASSERT_EQUAL_UINT32(110, r.steps.edges[0]);
    ASK(r, ":70,1#", "M,1,4890,,4#");
  }
}

// ---- 12 V, faults

void test_a_loss_of_12_v_in_every_millisecond() {
  int cut = 0;
  for (const std::uint32_t away : {1, 5, 90, 2000}) {
    for (std::uint32_t at = 0;; at += away == 2000 ? 5 : 1) {
      const std::string what = std::to_string(away) + " ms away at " + std::to_string(at);
      Rig r;
      r.placed();
      fast(r);
      backlash(r, 100);
      ASK(r, ":71,1,4900#", "OK#");
      r.run(at);
      if (!r.busy()) break;
      r.power(false);
      r.run(away);
      r.power(true);
      r.run(1500);
      const std::uint32_t edges = r.steps.edges[0];
      TEST_ASSERT_TRUE_MESSAGE(edges <= 300, what.c_str());
      TEST_ASSERT_EQUAL_UINT32(0, r.steps.without_current);
      const std::int32_t position = edges <= 200 ? 5000 - static_cast<std::int32_t>(edges) : 4600 + static_cast<std::int32_t>(edges);
      ASK(r, ":33#", "S,1,0,41,0#");
      TEST_ASSERT_EQUAL_INT32_MESSAGE(position, r.position(), what.c_str());
      TEST_ASSERT_EQUAL_MESSAGE(edges == 0, r.trusted(), what.c_str());
      if (edges > 0) ++cut;
      r.run(1000);
      TEST_ASSERT_EQUAL_UINT32_MESSAGE(edges, r.steps.edges[0], what.c_str());  // for good
      ASK(r, ":71,1,5000#", edges == 0 ? "OK#" : "ERR,17#");
    }
  }
  std::printf("%d moves cut\n", cut);
  TEST_ASSERT_TRUE(cut > 300);
}

// Faults of either driver and of the supply, and a reset: the move does not go on, or it had ended already.
void test_a_fault_in_every_millisecond() {
  for (const int kind : {0, 1, 2, 3, 4}) {
    for (std::uint32_t at = 0;; at += 3) {
      const std::string what = std::to_string(kind) + " at " + std::to_string(at);
      Rig r;
      r.placed();
      backlash(r, 300);
      ASK(r, ":52,mot.1.speed,1000#:52,mot.1.accel,100000#:71,1,4900#", "OK#OK#OK#");
      r.run(at);
      if (!r.busy()) break;
      if (kind == 0) r.motors.shorted = true;
      if (kind == 1) r.motors.driver[0].trouble = Trouble::kAbsent;
      if (kind == 2) r.motors.driver[0].hot = 150;
      if (kind == 3) r.motors.driver[0].reset();
      if (kind == 4) r.motors.driver[1].trouble = Trouble::kAbsent;  // it has no current, so motor 1 goes on
      r.run(3500);
      TEST_ASSERT_EQUAL_UINT32(0, r.steps.without_current);
      TEST_ASSERT_FALSE_MESSAGE(r.busy(), what.c_str());
      const std::uint32_t edges = r.steps.edges[0];
      if (kind == 4) {
        TEST_ASSERT_EQUAL_INT32(4900, r.position());
        TEST_ASSERT_TRUE(r.trusted());
      } else {
        const std::int32_t position = edges <= 400 ? 5000 - static_cast<std::int32_t>(edges) : 4200 + static_cast<std::int32_t>(edges);
        TEST_ASSERT_EQUAL_INT32_MESSAGE(position, r.position(), what.c_str());
        TEST_ASSERT_TRUE_MESSAGE(edges == 0 || !r.trusted(), what.c_str());
      }
      r.motors.shorted = false;
      r.motors.driver[0].trouble = r.motors.driver[1].trouble = Trouble::kNone;
      r.motors.driver[0].hot = 0;
      ASK(r, ":76,1#", "OK#");
      r.run(2200);
      TEST_ASSERT_EQUAL_UINT32_MESSAGE(edges, r.steps.edges[0], what.c_str());
    }
  }
}

void test_saves_during_both_parts() {
  Rig r;
  r.placed();
  backlash(r, 100);
  ASK(r, ":71,1,4900#", "OK#");
  while (r.busy()) ASK(r, ":23#", "OK#");
  r.run(1000);
  ASK(r, ":70,1#", "M,1,4900,,4#");
  TEST_ASSERT_EQUAL_UINT32(300, r.steps.edges[0]);
}

// ---- the heat

// Both parts and the turn count: 179,500 steps at 1000 steps/s and 1.1 A are the limit for one part (test_motor_moves).
void test_the_extra_steps_count_for_the_heat() {
  Rig r;
  r.fitted();
  ASK(r, ":52,mot.1.run_ma,1100#:52,mot.1.max,1000000#:74,1,500000#", "OK#OK#OK#");
  r.run(2300000);  // so that only the single move counts (#351)
  ASK(r, ":72,1,-179400#:30#", "OK#OK#");
  ASK(r, ":52,mot.1.backlash,10000#", "OK#");
  ASK(r, ":72,1,179400#:30#", "OK#OK#");  // outward: nothing extra
  // 168,980 steps in and 10,000 out at 1000 steps/s, a ramp of 0.5 s in each part, and 20 ms to turn: 180 s.
  ASK(r, ":72,1,-179400#:72,1,-158990#:72,1,-158980#:30#", "ERR,23#ERR,23#OK#OK#");
}

// ---- anything in any order

void test_random_moves_against_a_drive_with_play() {
  std::uint32_t seed = 3482;
  const auto pick = [&seed](std::uint32_t below) {
    seed = seed * 1664525U + 1013904223U;
    return (seed >> 8) % below;
  };
  int reached = 0, halts = 0;
  for (int round = 0; round < 24; ++round) {
    Rig r;
    r.placed();
    const std::int32_t play = round % 4 == 0 ? 1 : 1 + static_cast<std::int32_t>(pick(400));
    ASK(r, ":52,mot.1.accel,20000#:52,mot.2.accel,50000#:52,mot.1.speed,4000#:52,mot.2.speed,9000#", "OK#OK#OK#OK#");
    backlash(r, play, 1);
    backlash(r, play, 2);
    Load load[2] = {Load(r, 1, play, 5000), Load(r, 2, play, 5000)};
    for (int i = 0; i < 120; ++i) {
      const int c = 1 + static_cast<int>(pick(2));
      Load& l = load[c - 1];
      const std::string n = std::to_string(c);
      const std::int32_t from = r.position(c);
      std::int32_t target;
      std::string command;
      if (pick(3) == 0) {
        const std::int32_t by = static_cast<std::int32_t>(pick(500)) - 250;
        target = from + by;
        command = ":72," + n + "," + std::to_string(by) + "#";
      } else {
        target = static_cast<std::int32_t>(pick(4) == 0 ? pick(2 * play + 2) : pick(6000));
        command = ":71," + n + "," + std::to_string(target) + "#";
      }
      const std::string answer = r.ask(command);
      TEST_ASSERT_EQUAL_STRING(target < 0 ? "ERR,7#" : "OK#", answer.c_str());
      if (target < 0) continue;
      l.look();
      l.reset();
      const bool halt = pick(4) == 0;
      if (halt) {
        l.run(pick(500));
        r.ask(pick(2) == 0 ? ":30#" : ":73," + n + "#");
        l.look();
        ++halts;
      }
      l.finish();
      TEST_ASSERT_TRUE(l.lowest >= 0 && l.highest <= 10000);
      TEST_ASSERT_EQUAL_INT32(l.motor(), r.position(c));
      if (l.motor() != target || target == from) {
        TEST_ASSERT_TRUE(halt || target == from);
        continue;
      }
      if (halt) continue;
      TEST_ASSERT_TRUE(l.load - target == std::max(0, play - target));
      ++reached;
    }
    r.run(1000);
    TEST_ASSERT_TRUE(r.trusted(1) && r.trusted(2));
    TEST_ASSERT_EQUAL_UINT32(0, r.steps.without_current);
  }
  std::printf("%d targets reached without play, %d halts\n", reached, halts);
  TEST_ASSERT_TRUE(reached > 1200 && halts > 400);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_a_move_inward_goes_past_its_target_and_comes_back);
  RUN_TEST(test_without_backlash_a_move_is_direct);
  RUN_TEST(test_the_channels_have_their_own_backlash);
  RUN_TEST(test_with_reverse_outward_is_still_up);
  RUN_TEST(test_near_the_end_of_the_travel);
  RUN_TEST(test_the_upper_end_of_the_travel);
  RUN_TEST(test_a_short_move_outward_when_the_play_is_not_known);
  RUN_TEST(test_a_sync_changes_nothing_about_the_play);
  RUN_TEST(test_to_where_it_stands_with_play_left);
  RUN_TEST(test_no_extra_steps_without_trust);
  RUN_TEST(test_there_is_no_gap);
  RUN_TEST(test_no_profile_is_loaded_during_the_move);
  RUN_TEST(test_a_halt_in_every_millisecond);
  RUN_TEST(test_a_halt_right_after_the_last_step_of_the_first_part);
  RUN_TEST(test_a_loss_of_12_v_in_every_millisecond);
  RUN_TEST(test_a_fault_in_every_millisecond);
  RUN_TEST(test_saves_during_both_parts);
  RUN_TEST(test_the_extra_steps_count_for_the_heat);
  RUN_TEST(test_random_moves_against_a_drive_with_play);
  return UNITY_END();
}
