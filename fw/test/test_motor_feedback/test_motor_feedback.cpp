// SPDX-License-Identifier: GPL-3.0-or-later
// A motor that moves feeds current back into its supply: fault 8 as for an overload, and bit 18 with it (FW-38, #548).
#include <unity.h>

#include <algorithm>
#include <cstdio>
#include <functional>
#include <string>

#include "../support/move_rig.h"

using Trouble = sim::Tmc2209::Trouble;

void setUp() {}
void tearDown() {}

namespace {

constexpr unsigned kSupply = 1U << 8, kFedBack = 1U << 18, kBoth = kSupply | kFedBack;

// One millisecond of the box, unless a save runs.
unsigned faults(Rig& r) {
  const std::string answer = r.ask(":33#");
  return static_cast<unsigned>(std::stoul(answer.substr(answer.rfind(',') + 1), nullptr, 16));
}

void fast(Rig& r, int speed = 20000, int mode = 0) {
  r.fitted();
  ASK(r, ":52,mot.1.max,1000000#:52,mot.1.speed," + std::to_string(speed) + "#:52,mot.1.accel,100000#:52,mot.1.mode," +
             std::to_string(mode) + "#", "OK#OK#OK#OK#");
  r.run(600);
  ASK(r, ":74,1,5000#", "OK#");
}

// To the second low read: the coils have just gone off.
void until_the_coils_are_off(Rig& r) {
  for (int ms = 0; r.motors.enabled; ++ms) {
    TEST_ASSERT_TRUE(ms < 5000);
    r.step();
  }
}
void until_the_supply_is_off(Rig& r, int& ms) {
  for (ms = 0; r.motors.on; ++ms) {
    TEST_ASSERT_TRUE(ms < 5000);
    r.step();
  }
}
void until_the_stop(Rig& r) {
  ASK(r, ":71,1,900000#", "OK#");
  r.first_step();
  until_the_coils_are_off(r);
}
void feed_back(Rig& r) {
  fast(r);
  r.motors.feeds_back = true;
  until_the_stop(r);
}

// So long, with both bits looked at whenever the box can answer at once. Returns the last faults. `lost`: 12 V was away before
// the fault was sure, so there may be none, and a motor that held may hold again.
unsigned watch(Rig& r, int ms, const char* what = "", bool lost = false) {
  unsigned now = 0;
  for (const std::uint32_t end = r.now + static_cast<std::uint32_t>(ms); r.now < end;) {
    if (r.control.bus_idle() && !r.control.positions_on_bus()) {
      now = faults(r);
    } else {
      r.step();
    }
    TEST_ASSERT_TRUE_MESSAGE((now & kFedBack) == 0 || (now & kSupply) != 0, what);
    if (lost && (now & kSupply) == 0) continue;
    TEST_ASSERT_FALSE_MESSAGE(r.motors.enabled, what);
    TEST_ASSERT_TRUE_MESSAGE(r.motors.coil_ma(1) == 0 && r.motors.coil_ma(2) == 0, what);
  }
  return now;
}

}  // namespace

// ---- feedback

void test_feedback_at_every_phase() {
  int longest_move = 0, longest_off = 0, shown = 0;
  for (const double width : {1.4, 1.8, 2.2}) {
    for (int phase = 0; phase < 44; ++phase) {
      Rig r;
      fast(r);
      r.motors.feeds_back = true;
      r.motors.pulse_ms = width;
      r.motors.phase_ms = phase / 10.0;
      const std::uint32_t from = r.now;
      until_the_stop(r);
      longest_move = std::max(longest_move, static_cast<int>(r.now - from));
      int off;
      until_the_supply_is_off(r, off);
      longest_off = std::max(longest_off, off);
      const int switched_on = r.motors.switched_on;
      unsigned now = 0;
      int ms = off;
      for (; now == 0 && ms < 1000; ++ms) now = faults(r);
      TEST_ASSERT_EQUAL_HEX(kBoth, now);  // from the first moment that fault 8 shows
      shown = std::max(shown, ms);
      TEST_ASSERT_EQUAL_HEX(kBoth, watch(r, 3000));
      TEST_ASSERT_EQUAL(switched_on, r.motors.switched_on);
      TEST_ASSERT_FALSE(r.busy());
      TEST_ASSERT_FALSE(r.trusted());
    }
  }
  std::printf("feedback stops a move after %d ms at most; the supply is off %d ms later, the faults show after %d ms\n", longest_move,
              longest_off, shown);
  TEST_ASSERT_TRUE(longest_off <= 20 && shown <= 250);
}

// Each motor as the one that moved, and each driver silent from the second low read on. Only the one that moved is asked.
void test_each_channel_with_a_silent_driver() {
  for (const int channel : {1, 2}) {
    for (const int silent : {0, 1, 2}) {
      const std::string n = std::to_string(channel), what = "channel " + n + ", silent " + std::to_string(silent);
      Rig r;
      r.fitted();
      ASK(r, ":52,mot." + n + ".max,1000000#:52,mot." + n + ".speed,20000#:52,mot." + n + ".accel,100000#", "OK#OK#OK#");
      r.run(600);
      ASK(r, ":74,1,5000#:74,2,5000#", "OK#OK#");
      r.motors.feeds_back = true;
      ASK(r, ":71," + n + ",900000#", "OK#");
      r.first_step(channel);
      until_the_coils_are_off(r);
      if (silent != 0) r.motors.driver[silent - 1].trouble = Trouble::kAbsent;
      TEST_ASSERT_EQUAL_HEX_MESSAGE(silent == channel ? kSupply : kBoth, watch(r, 500, what.c_str()), what.c_str());
      TEST_ASSERT_FALSE(r.trusted(channel));
      TEST_ASSERT_TRUE_MESSAGE(r.trusted(3 - channel), what.c_str());
    }
  }
}

void test_no_feedback_in_mode_1() {
  Rig r;
  fast(r, 20000, 1);
  r.motors.feeds_back = true;
  ASK(r, ":71,1,60000#", "OK#");
  r.finish();
  TEST_ASSERT_EQUAL_HEX(0, faults(r));
  TEST_ASSERT_TRUE(r.trusted());
}

void test_the_position_after_feedback() {
  Rig r;
  feed_back(r);
  r.run(300);
  ASK(r, ":71,1,5000#:72,1,5#", "ERR,21#ERR,21#");
  TEST_ASSERT_FALSE(r.trusted());
  r.motors.feeds_back = false;
  ASK(r, ":76,1#", "OK#");
  TEST_ASSERT_EQUAL_HEX(0, faults(r));
  ASK(r, ":71,1,5000#", "ERR,17#");
  r.run(1500);
  ASK(r, ":71,1,5000#", "ERR,17#");
  ASK(r, ":74,1,5000#:71,1,5100#", "OK#OK#");
  r.finish();
  r.run(300);
  TEST_ASSERT_EQUAL(5100, r.position());
  TEST_ASSERT_TRUE(r.trusted());
}

// The supply was off for 1 s at least, so the driver has forgotten where the motor stood.
void test_a_position_set_too_early() {
  for (const bool before : {false, true}) {
    Rig r;
    feed_back(r);
    r.run(300);
    ASK(r, before ? ":74,1,5000#:76,1#" : ":76,1#:74,1,5000#", "OK#OK#");
    r.run(1700);
    TEST_ASSERT_FALSE(r.trusted());
    ASK(r, ":74,1,5000#", "OK#");
    r.run(1000);
    TEST_ASSERT_TRUE(r.trusted());
  }
}

void test_a_restart_clears_both() {
  Rig r;
  feed_back(r);
  TEST_ASSERT_EQUAL_HEX(kBoth, watch(r, 300));
  Rig again(r.eeprom);
  TEST_ASSERT_EQUAL_HEX(0, faults(again));
  again.fitted();
  TEST_ASSERT_EQUAL_HEX(0, faults(again));
  TEST_ASSERT_FALSE(again.trusted());
}

// ---- real faults

// From 60 ms before the first step to 150 ms after the last one.
void test_an_overload_at_every_millisecond_of_a_move() {
  int runs = 0;
  for (const int ohm : {0, 1, 2, 3}) {
    for (const bool large : {false, true}) {
      for (int at = 0; at < 520; ++at) {
        Rig r;
        r.placed();
        r.motors.limit_a = ohm == 3 ? 3.96 : large ? 4.84 : 3.96;
        r.motors.capacitors_uf = large ? 480 : 224;
        r.motors.slow_ms = large ? 7 : 2;
        ASK(r, ":52,mot.1.speed,4000#:52,mot.1.accel,40000#", "OK#OK#");
        ASK(r, ":71,1,6000#", "OK#");
        r.run(static_cast<std::uint32_t>(at));
        (ohm == 0 ? static_cast<void>(r.motors.shorted = true) : static_cast<void>(r.motors.load_ohm = ohm));
        r.run(450);
        TEST_ASSERT_EQUAL_HEX_MESSAGE(kSupply, faults(r), (std::to_string(ohm) + " ohm at " + std::to_string(at)).c_str());
        ++runs;
      }
    }
  }
  std::printf("%d overloads in a move: none looks like feedback\n", runs);
}

// The eFuse signals although nothing is wrong, so that only the time since the last step tells the two apart.
void test_how_long_after_the_last_step() {
  bool seen[200] = {};
  for (int wait = 0; wait < 200; ++wait) {  // the reads of the eFuse, every 50 ms, do not wait for the move
    Rig r;
    r.placed();
    ASK(r, ":71,1," + std::to_string(5100 + wait % 50) + "#", "OK#");
    r.finish();
    r.run(static_cast<std::uint32_t>(wait / 50 * 30));
    r.motors.signal_reads = 1000;
    until_the_coils_are_off(r);
    r.motors.signal_reads = 0;
    const std::uint64_t since = r.steps.time() / sim::StepTimer::kTicksPerMs - 1 - (r.steps.last_edge - 1) / sim::StepTimer::kTicksPerMs;
    r.run(300);
    TEST_ASSERT_EQUAL_HEX_MESSAGE(since <= 60 ? kBoth : kSupply, faults(r), std::to_string(since).c_str());
    if (since < 200) seen[since] = true;
    TEST_ASSERT_FALSE(r.trusted() && since <= 60);
  }
  TEST_ASSERT_TRUE(seen[59] && seen[60] && seen[61] && seen[62]);
}

void test_the_same_signal_at_rest() {
  for (const bool moved : {false, true}) {
    for (int at = 0; at < 60; ++at) {
      Rig r;
      r.placed();
      if (moved) {
        ASK(r, ":71,1,5100#", "OK#");
        r.finish();
        r.run(500);
      }
      r.run(static_cast<std::uint32_t>(at));
      r.motors.signal_reads = 4;  // each read counts twice
      r.run(400);
      TEST_ASSERT_EQUAL_HEX(kSupply, faults(r));
    }
  }
}

void test_a_real_fault_after_a_cleared_feedback() {
  for (const int kind : {0, 1, 2, 3}) {
    Rig r;
    feed_back(r);
    TEST_ASSERT_EQUAL_HEX(kBoth, watch(r, 300));
    r.motors.feeds_back = false;
    ASK(r, ":76,1#", "OK#");
    r.run(1500);
    if (kind == 1) {
      ASK(r, ":72,1,5000#", "OK#");
      r.first_step();
      r.run(20);
    }
    if (kind == 2) {  // three losses of 12 V
      ASK(r, ":52,mot.1.fitted,0#:52,mot.2.fitted,0#", "OK#OK#");
      r.run(500);
      ASK(r, ":52,mot.1.fitted,1#", "OK#");
      for (int i = 0; i < 3; ++i) {
        r.run(500);
        r.power(false);
        r.run(300);
        r.power(true);
      }
    } else if (kind == 3) {
      r.motors.signal_reads = 4;
    } else {
      r.motors.shorted = true;
    }
    r.run(500);
    TEST_ASSERT_EQUAL_HEX_MESSAGE(kSupply, faults(r), std::to_string(kind).c_str());
  }
}

// ---- the check

struct Event {
  const char* name;
  bool general;  // before the driver was asked it leaves the general fault
  bool lost;
  std::function<void(Rig&)> happens;
};
void lose(Rig& r, int ms) {
  r.power(false);
  r.run(static_cast<std::uint32_t>(ms));
  r.power(true);
}
const Event kEvents[] = {
    {"silent", true, false, [](Rig& r) { r.motors.driver[0].trouble = Trouble::kAbsent; }},
    {"broken", true, false, [](Rig& r) { r.motors.driver[0].trouble = Trouble::kBroken; }},
    {"late", true, false, [](Rig& r) { r.motors.late = 6; }},
    {"reset", true, false, [](Rig& r) { r.motors.driver[0].reset(); }},
    {"drv_err", true, false, [](Rig& r) { r.motors.driver[0].reg[1] |= 2; }},
    {"uv_cp", true, false, [](Rig& r) { r.motors.driver[0].reg[1] |= 4; }},
    {"other silent", false, false, [](Rig& r) { r.motors.driver[1].trouble = Trouble::kAbsent; }},
    {":76,1#", false, false, [](Rig& r) { ASK(r, ":76,1#", "OK#"); }},
    {":30#", false, false, [](Rig& r) { ASK(r, ":30#", "OK#"); }},
    {":74,1,7#", false, false, [](Rig& r) { r.ask(":74,1,7#"); }},
    {"fitted 0", false, false, [](Rig& r) { ASK(r, ":52,mot.1.fitted,0#", "OK#"); }},
    {"none fitted", false, false, [](Rig& r) { ASK(r, ":52,mot.1.fitted,0#:52,mot.2.fitted,0#", "OK#OK#"); }},
    {"loss of 1", false, true, [](Rig& r) { lose(r, 1); }},
    {"loss of 20", false, true, [](Rig& r) { lose(r, 20); }},
    {"loss of 90", false, true, [](Rig& r) { lose(r, 90); }},
    {"loss of 300", false, true, [](Rig& r) { lose(r, 300); }},
    {"save", false, false, [](Rig& r) { ASK(r, ":23#", "OK#"); }},
};

// From the second low read to after the fault has shown.
void test_an_event_at_every_millisecond_of_the_check() {
  for (const Event& e : kEvents) {
    int with = 0, without = 0, none = 0;
    for (int at = 0; at < 280; at += at < 60 ? 1 : 7) {
      const std::string what = std::string(e.name) + " at " + std::to_string(at);
      Rig r;
      feed_back(r);
      r.motors.feeds_back = false;
      r.run(static_cast<std::uint32_t>(at));  // no command: it would wait while the position is stored
      e.happens(r);
      const unsigned now = watch(r, 1500, what.c_str(), e.lost) & kBoth;
      ++(now == kBoth ? with : now == kSupply ? without : none);
      if (e.general && at <= 10) TEST_ASSERT_EQUAL_HEX_MESSAGE(kSupply, now, what.c_str());
      if (e.general && at > 15) TEST_ASSERT_EQUAL_HEX_MESSAGE(kBoth, now, what.c_str());
    }
    std::printf("%s: %d as feedback, %d general, %d no fault\n", e.name, with, without, none);
    const std::string name = e.name;
    if (e.general) TEST_ASSERT_EQUAL_MESSAGE(0, none, e.name);
    if (name == "other silent" || name == ":30#" || name == ":74,1,7#" || name == "fitted 0" || name == "none fitted") {
      TEST_ASSERT_TRUE_MESSAGE(without == 0 && none == 0, e.name);
    }
  }
}

void test_two_events_in_the_check() {
  int runs = 0;
  for (const Event& first : kEvents) {
    for (const Event& second : kEvents) {
      for (int at = 0; at < 46; at += 5) {
        for (const int gap : {0, 3, 11, 40, 200}) {
          const std::string what = std::string(first.name) + " at " + std::to_string(at) + ", " + second.name + " +" + std::to_string(gap);
          Rig r;
          feed_back(r);
          r.motors.feeds_back = false;
          r.run(static_cast<std::uint32_t>(at));
          first.happens(r);
          r.run(static_cast<std::uint32_t>(gap));
          second.happens(r);
          watch(r, 700, what.c_str(), first.lost || second.lost);
          ++runs;
        }
      }
    }
  }
  std::printf("%d pairs of events: no bit 18 alone, and no coil came on\n", runs);
}

// A save keeps the I/O expander, so the supply goes off later. It has no say in when the coils go off.
void test_a_save_that_delays_the_switch_off() {
  int general = 0, longest = 0, kept = 0;
  for (int at = 0; at < 200; ++at) {
    Rig r;
    fast(r);
    ASK(r, ":71,1,900000#", "OK#");
    r.first_step();
    r.run(200);
    r.motors.signal_reads = 1000;
    r.eeprom.busy_polls = at % 5;  // so the save is shorter or longer
    r.run(static_cast<std::uint32_t>(at % 70));
    r.host.bytes += ":52,led.on,0#:23#";
    until_the_coils_are_off(r);
    int off;
    until_the_supply_is_off(r, off);
    longest = std::max(longest, off);
    r.motors.signal_reads = 0;
    r.run(400);
    const unsigned now = faults(r);
    TEST_ASSERT_EQUAL_HEX(off <= 20 ? kBoth : kSupply, now);
    ++(now == kBoth ? kept : general);
  }
  std::printf("the supply went off up to %d ms late: %d as feedback, %d general\n", longest, kept, general);
  TEST_ASSERT_TRUE(kept > 0 && general > 0);
}

// The limit of 20 ms in the code, with an I/O expander that takes so long: each delay up to 60 ms, at eleven phases.
void test_each_delay_of_the_switch_off() {
  bool seen[61] = {};
  for (int busy = 0; busy <= 60; ++busy) {
    for (int phase = 0; phase < 44; phase += 4) {
      Rig r;
      fast(r);
      r.motors.feeds_back = true;
      r.motors.phase_ms = phase / 10.0;
      until_the_stop(r);
      r.motors.left = busy;  // of the transfer that switches it off, sent in this millisecond
      int off;
      until_the_supply_is_off(r, off);
      if (off <= 60) seen[off] = true;
      r.run(400);
      TEST_ASSERT_EQUAL_HEX(off <= 20 ? kBoth : kSupply, faults(r));
    }
  }
  for (int ms = 1; ms <= 60; ++ms) TEST_ASSERT_TRUE_MESSAGE(seen[ms], std::to_string(ms).c_str());
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_feedback_at_every_phase);
  RUN_TEST(test_each_channel_with_a_silent_driver);
  RUN_TEST(test_no_feedback_in_mode_1);
  RUN_TEST(test_the_position_after_feedback);
  RUN_TEST(test_a_position_set_too_early);
  RUN_TEST(test_a_restart_clears_both);
  RUN_TEST(test_an_overload_at_every_millisecond_of_a_move);
  RUN_TEST(test_how_long_after_the_last_step);
  RUN_TEST(test_the_same_signal_at_rest);
  RUN_TEST(test_a_real_fault_after_a_cleared_feedback);
  RUN_TEST(test_an_event_at_every_millisecond_of_the_check);
  RUN_TEST(test_two_events_in_the_check);
  RUN_TEST(test_a_save_that_delays_the_switch_off);
  RUN_TEST(test_each_delay_of_the_switch_off);
  return UNITY_END();
}
