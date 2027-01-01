// SPDX-License-Identifier: GPL-3.0-or-later
// Motors at rest: `mot.n.idle_off`, and no setting switches coils on (FW-31, FW-53; #348).
#include <unity.h>

#include <cstdio>
#include <string>

#include "../support/move_rig.h"

using Trouble = sim::Tmc2209::Trouble;

void setUp() {}
void tearDown() {}

std::string set(int channel, const char* name, int value) {
  return ":52,mot." + std::to_string(channel) + "." + name + "," + std::to_string(value) + "#";
}
bool holds(Rig& r, int channel = 1) { return r.motors.coil_ma(channel) > 0; }

// Holding at 5100, or without current if hold_ma is too low.
void moved(Rig& r, int channel = 1) {
  ASK(r, ":71," + std::to_string(channel) + ",5100#", "OK#");
  r.finish();
  r.run(1200);
}
// No current for so long, in any millisecond.
void expect_off(Rig& r, std::uint32_t ms, const std::string& what, int channel = 1) {
  for (; ms > 0; --ms) {
    r.step();
    TEST_ASSERT_FALSE_MESSAGE(holds(r, channel), what.c_str());
  }
}
// Until the coils go off, from the end of the move on.
std::uint32_t time_until_off(Rig& r, std::uint32_t limit, int channel = 1) {
  std::uint32_t ms = 0;
  for (; holds(r, channel) && ms < limit; ++ms) r.step();
  return ms;
}

// ---- `idle_off`

void test_the_coils_go_off_after_the_time() {
  for (const int channel : {1, 2}) {
    for (const int seconds : {1, 3, 60}) {
      Rig r;
      r.placed();
      ASK(r, set(channel, "idle_off", seconds) + ":71," + std::to_string(channel) + ",5100#", "OK#OK#");
      r.finish();
      const std::uint32_t ms = time_until_off(r, 70000, channel);
      TEST_ASSERT_UINT32_WITHIN(40, seconds * 1000 + 30, ms);
      expect_off(r, 2000, "after the time", channel);
      TEST_ASSERT_FALSE(r.motors.enabled);
      ASK(r, ":70," + std::to_string(channel) + "#", "M,1,5100,,0#");  // trusted
      ASK(r, ":71," + std::to_string(channel) + ",5000#", "OK#");
      r.finish();
      TEST_ASSERT_TRUE(holds(r, channel));
      TEST_ASSERT_EQUAL_INT32(5000, r.position(channel));
      TEST_ASSERT_UINT32_WITHIN(40, seconds * 1000 + 30, time_until_off(r, 70000, channel));
    }
  }
}

void test_0_keeps_holding() {
  Rig r;
  r.placed();
  moved(r);
  r.run(20000);
  TEST_ASSERT_TRUE(holds(r));
}

void test_a_halt_and_a_move_that_did_not_start_begin_the_time_again() {
  for (const int what : {0, 1, 2}) {
    Rig r;
    r.placed();
    ASK(r, set(1, "idle_off", 3), "OK#");
    moved(r);
    r.run(1000);
    ASK(r, ":71,1,9000#", "OK#");
    if (what == 0) r.first_step(), r.run(300);  // else before the first step
    ASK(r, what == 2 ? ":73,1#" : ":30#", "OK#");
    r.finish();
    TEST_ASSERT_UINT32_WITHIN(80, 3000, time_until_off(r, 10000));
  }
  // The move and its halt in one packet: the main loop never sees that the coils were to have the run current.
  for (const int channel : {1, 2}) {
    for (const int seconds : {3, 60}) {
      for (const std::string& halt : {std::string(":30#"), ":73," + std::to_string(channel) + "#"}) {
        Rig r;
        r.placed();
        ASK(r, set(channel, "idle_off", seconds), "OK#");
        moved(r, channel);
        r.run(seconds * 1000 - 1300);
        TEST_ASSERT_TRUE(holds(r, channel));
        const std::uint32_t edges = r.steps.edges[channel - 1];
        ASK(r, ":71," + std::to_string(channel) + ",9000#" + halt, "OK#OK#");
        TEST_ASSERT_UINT32_WITHIN(80, seconds * 1000, time_until_off(r, 70000, channel));
        TEST_ASSERT_EQUAL_UINT32(edges, r.steps.edges[channel - 1]);
      }
    }
  }
}

// What moves nothing, and what is refused, leaves the time as it is.
void test_what_does_not_begin_the_time_again() {
  for (const char* command : {":71,1,5100#", ":72,1,0#", ":71,1,-1#", ":74,1,5100#", ":73,1#", ":30#", ":76,1#", ":23#",
                              ":52,mot.1.speed,900#", ":52,mot.1.idle_off,3#"}) {
    Rig r;
    r.placed();
    ASK(r, set(1, "idle_off", 3) + ":71,1,5100#", "OK#OK#");
    r.finish();
    r.run(2000);
    r.ask(command);
    TEST_ASSERT_TRUE_MESSAGE(holds(r), command);
    TEST_ASSERT_TRUE_MESSAGE(time_until_off(r, 10000) <= 1080, command);
  }
}

void test_the_time_ends_while_the_other_motor_moves() {
  Rig r;
  r.placed();
  ASK(r, set(1, "idle_off", 2), "OK#");
  ASK(r, ":71,1,5100#", "OK#");
  r.finish();
  ASK(r, ":71,2,9000#", "OK#");
  r.run(2200);
  TEST_ASSERT_TRUE(r.busy());
  TEST_ASSERT_FALSE(holds(r, 1));
  TEST_ASSERT_TRUE(holds(r, 2));
  r.finish();
  r.run(1000);
  ASK(r, ":70,1#:70,2#", "M,1,5100,,0#M,1,9000,,4#");
  TEST_ASSERT_EQUAL_UINT32(4000, r.steps.edges[1]);
}

void test_a_move_is_never_cut_by_the_time() {
  Rig r;
  r.placed();
  ASK(r, set(1, "idle_off", 1) + set(1, "backlash", 200) + set(1, "speed", 500), "OK#OK#OK#");
  moved(r);
  ASK(r, ":71,1,2000#", "OK#");
  r.finish();
  TEST_ASSERT_EQUAL_INT32(2000, r.position());
  r.run(500);
  TEST_ASSERT_TRUE(r.trusted() && holds(r));
}

// The time counts from the last move, whatever was set meanwhile.
void test_a_new_time_after_a_long_rest() {
  Rig r;
  r.placed();
  moved(r);
  r.run(5000);
  ASK(r, set(1, "idle_off", 20), "OK#");
  r.run(1000);
  TEST_ASSERT_TRUE(holds(r));
  ASK(r, set(1, "idle_off", 5), "OK#");
  r.run(20);
  expect_off(r, 1000, "shorter than it has rested");
}

// The clock wraps after 49.7 days.
void test_a_rest_of_50_days() {
  Rig r;
  r.placed();
  moved(r);
  for (int hours = 0; hours < 1193; ++hours) {  // up to 2.8 minutes after the clock was where it began
    r.now += 3600000;
    r.run(20);
  }
  r.now += 0U - r.now;
  r.run(8000);
  TEST_ASSERT_TRUE(holds(r));
  ASK(r, set(1, "idle_off", 3600), "OK#");
  r.run(20);
  expect_off(r, 500, "after 50 days");
  TEST_ASSERT_TRUE(r.trusted());
}

// A loss of 12 V does not begin the time again, and coils that went off meanwhile stay off.
void test_a_loss_of_12_v_during_the_time() {
  for (const std::uint32_t away : {1U, 3U, 300U, 3000U}) {
    Rig r;
    r.placed();
    ASK(r, set(1, "idle_off", 3) + ":71,1,5100#", "OK#OK#");
    r.finish();
    r.run(1500);
    r.power(false);
    r.run(away);
    r.power(true);
    if (away < 300) {
      r.run(500);
      TEST_ASSERT_TRUE(holds(r));  // the driver kept its settings
    }
    r.run(1700);
    expect_off(r, 2000, std::to_string(away));
    TEST_ASSERT_TRUE(r.trusted());
  }
}

// The load turns the shaft while it has no current. Up to two full steps the coils pull it back; more, and the motor is off
// by four full steps, which the box cannot see (decision 4 of #348).
void test_a_shaft_that_turns_without_current() {
  for (const int turned : {-1600, -520, -500, -256, -100, 0, 100, 256, 500, 520, 1600}) {
    Rig r;
    r.placed();
    const std::int64_t zero = r.motors.driver[0].shaft - 5000 * 16;
    ASK(r, set(1, "idle_off", 1), "OK#");
    moved(r);
    r.run(500);
    TEST_ASSERT_FALSE(holds(r));
    r.motors.driver[0].shaft += turned;
    ASK(r, ":71,1,5200#", "OK#");
    r.finish();
    r.run(500);
    const std::int64_t off = r.motors.driver[0].shaft - zero - 5200 * 16;
    TEST_ASSERT_EQUAL_INT64(turned < -1500 ? -2048 : turned < -512 ? -1024 : turned > 1500 ? 2048 : turned > 512 ? 1024 : 0, off);
    TEST_ASSERT_TRUE(r.trusted());
  }
}

// ---- no setting switches coils on

std::string load(Rig& r, const std::string& settings) {
  FakeEeprom other;
  Rig s(other);  // for the CRC
  s.ask(settings);
  const std::string crc = s.ask(":57#").substr(4, 8);
  r.ask(":54,Rig,1#" + settings);
  return r.ask(":55," + crc + "#");
}

const std::string kBoth = ":52,mot.1.fitted,1#:52,mot.2.fitted,1#";

enum class Off { kNeverOn, kHold, kIdle, kFitted, kHoldByLoad, kIdleByLoad, kDefaults };
constexpr Off kOffs[] = {Off::kNeverOn, Off::kHold, Off::kIdle, Off::kFitted, Off::kHoldByLoad, Off::kIdleByLoad, Off::kDefaults};

void switch_off(Rig& r, Off how) {
  if (how == Off::kNeverOn) return;
  moved(r);
  TEST_ASSERT_TRUE(holds(r));
  switch (how) {
    case Off::kNeverOn: break;
    case Off::kHold: ASK(r, set(1, "hold_ma", 33), "OK#"); break;
    case Off::kIdle: ASK(r, set(1, "idle_off", 1), "OK#"); break;
    case Off::kFitted: ASK(r, set(1, "fitted", 0), "OK#"); break;
    case Off::kHoldByLoad: TEST_ASSERT_EQUAL_STRING("OK#", load(r, kBoth + set(1, "hold_ma", 0)).c_str()); break;
    case Off::kIdleByLoad: TEST_ASSERT_EQUAL_STRING("OK#", load(r, kBoth + set(1, "idle_off", 1)).c_str()); break;
    case Off::kDefaults: ASK(r, ":24#", "OK#"); break;
  }
  r.run(300);
  TEST_ASSERT_FALSE(holds(r));
}

void test_no_setting_switches_coils_on() {
  int cases = 0;
  for (const Off how : kOffs) {
    for (int what = 0; what < 9; ++what) {
      for (const bool other : {false, true}) {  // the other motor holds, so ENN is low
        const std::string text = "off " + std::to_string(static_cast<int>(how)) + ", then " + std::to_string(what);
        Rig r;
        r.placed();
        if (other && how != Off::kDefaults) moved(r, 2);
        switch_off(r, how);
        const std::int32_t position = r.position();
        const std::uint32_t edges = r.steps.edges[0];
        switch (what) {
          case 0: r.ask(set(1, "hold_ma", 34)); break;
          case 1: r.ask(set(1, "hold_ma", 0) + set(1, "hold_ma", 240)); break;
          case 2: r.ask(set(1, "idle_off", 0)); break;
          case 3: r.ask(set(1, "fitted", 1)); break;
          case 4: r.ask(set(1, "fitted", 0) + set(1, "fitted", 1)); break;
          case 5: TEST_ASSERT_EQUAL_STRING("OK#", load(r, kBoth + set(1, "hold_ma", 300)).c_str()); break;
          case 6:
            r.ask(set(1, "hold_ma", 240) + set(1, "idle_off", 0));
            r.power(false);
            r.step();
            r.power(true);
            break;
          case 7:
            r.ask(set(1, "hold_ma", 240));
            r.power(false);
            r.run(500);
            r.power(true);
            break;
          case 8: r.ask(set(1, "hold_ma", 240) + set(1, "idle_off", 0) + ":76,1#"); break;
        }
        expect_off(r, 1500, text);
        r.ask(set(1, "mode", 1) + set(1, "run_ma", 299) + set(1, "usteps", 32));
        expect_off(r, 500, text);
        TEST_ASSERT_EQUAL_INT32_MESSAGE(position, r.position(), text.c_str());
        TEST_ASSERT_EQUAL_UINT32(edges, r.steps.edges[0]);
        // The next move brings the current, and it stays.
        r.ask(kBoth + set(1, "hold_ma", 240) + set(1, "idle_off", 0));
        r.run(1900);
        ASK(r, ":72,1,1#", "OK#");
        r.finish();
        r.run(1500);
        TEST_ASSERT_TRUE_MESSAGE(holds(r), text.c_str());
        ++cases;
      }
    }
  }
  std::printf("%d cases\n", cases);
}

// One packet or two: the answer of the box must not depend on how fast the commands come.
void test_a_setting_that_is_changed_back_at_once() {
  for (const bool at_once : {false, true}) {
    for (const int what : {0, 1, 2}) {
      const char* const names[] = {"hold_ma", "idle_off", "fitted"};
      const int off[] = {33, 1, 0}, on[] = {240, 0, 1};
      Rig r;
      r.placed();
      moved(r);
      if (at_once) {
        ASK(r, set(1, names[what], off[what]) + set(1, names[what], on[what]), "OK#OK#");
      } else {
        ASK(r, set(1, names[what], off[what]), "OK#");
        ASK(r, set(1, names[what], on[what]), "OK#");
      }
      r.run(20);
      expect_off(r, 1500, names[what]);
    }
  }
}

void test_a_lower_hold_current_that_still_holds() {
  Rig r;
  r.placed();
  moved(r);
  ASK(r, set(1, "hold_ma", 34), "OK#");
  r.run(500);
  TEST_ASSERT_TRUE(holds(r));
  ASK(r, set(1, "hold_ma", 240), "OK#");
  r.run(500);
  TEST_ASSERT_TRUE(r.motors.coil_ma(1) > 200);
}

// A move that ends before its first step leaves the coils as they were: off.
void test_a_halt_before_the_first_step_after_the_coils_went_off() {
  for (const Off how : {Off::kHold, Off::kIdle}) {
    Rig r;
    r.placed();
    switch_off(r, how);
    ASK(r, set(1, "hold_ma", 240) + set(1, "idle_off", 0) + ":71,1,6000#:73,1#", "OK#OK#OK#OK#");
    expect_off(r, 1500, "halted");
    TEST_ASSERT_TRUE(r.trusted());
  }
}

// `hold_ma` below 34 and back in each millisecond around the end of a move. The coils are off for good once they were off.
void test_the_hold_current_changes_around_the_end_of_a_move() {
  for (int at = -20; at < 120; ++at) {
    Rig r;
    r.placed();
    ASK(r, set(1, "hold_ma", 0) + ":71,1,5100#", "OK#OK#");
    while (r.steps.edges[0] < 100) {
      r.step();
      if (at < 0 && r.steps.edges[0] >= 80) break;
    }
    r.run(at < 0 ? 20 + at : at);
    const std::string answer = r.ask(set(1, "hold_ma", 240));
    bool off = false;
    for (int ms = 0; ms < 1500; ++ms) {
      r.step();
      if (!holds(r)) off = true;
      TEST_ASSERT_FALSE_MESSAGE(off && holds(r), std::to_string(at).c_str());
    }
    TEST_ASSERT_TRUE(off || answer == "OK#");
  }
}

// A fault, its clear and coils that were off before.
void test_a_fault_and_its_clear_leave_the_coils_off() {
  for (const int kind : {0, 1, 2, 3}) {
    Rig r;
    r.placed();
    switch_off(r, Off::kIdle);
    ASK(r, set(1, "idle_off", 0), "OK#");
    if (kind == 0) r.motors.shorted = true;
    if (kind == 1) r.motors.driver[0].trouble = Trouble::kAbsent;
    if (kind == 2) r.motors.driver[0].hot = 150;
    if (kind == 3) r.motors.driver[0].reset();
    expect_off(r, 1500, "fault");
    r.motors.shorted = false;
    r.motors.driver[0].trouble = Trouble::kNone;
    r.motors.driver[0].hot = 0;
    ASK(r, ":76,1#", "OK#");
    expect_off(r, 1500, "cleared");
  }
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_the_coils_go_off_after_the_time);
  RUN_TEST(test_0_keeps_holding);
  RUN_TEST(test_a_halt_and_a_move_that_did_not_start_begin_the_time_again);
  RUN_TEST(test_what_does_not_begin_the_time_again);
  RUN_TEST(test_the_time_ends_while_the_other_motor_moves);
  RUN_TEST(test_a_move_is_never_cut_by_the_time);
  RUN_TEST(test_a_new_time_after_a_long_rest);
  RUN_TEST(test_a_rest_of_50_days);
  RUN_TEST(test_a_loss_of_12_v_during_the_time);
  RUN_TEST(test_a_shaft_that_turns_without_current);
  RUN_TEST(test_no_setting_switches_coils_on);
  RUN_TEST(test_a_setting_that_is_changed_back_at_once);
  RUN_TEST(test_a_lower_hold_current_that_still_holds);
  RUN_TEST(test_a_halt_before_the_first_step_after_the_coils_went_off);
  RUN_TEST(test_the_hold_current_changes_around_the_end_of_a_move);
  RUN_TEST(test_a_fault_and_its_clear_leave_the_coils_off);
  return UNITY_END();
}
