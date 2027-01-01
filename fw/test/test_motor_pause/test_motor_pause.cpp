// SPDX-License-Identifier: GPL-3.0-or-later
// How long the motor supply stays off after the box switched it off, and what waits for it (FW-38, #550).
#include <unity.h>

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <string>

#include "../support/move_rig.h"

using Trouble = sim::Tmc2209::Trouble;

void setUp() {}
void tearDown() {}

namespace {

constexpr int kPause = 1000;       // FW-38
constexpr int kFirstStep = 1700;   // PROTOCOL, "Driver reset at rest"
constexpr int kOneMissed = 2800;   // the same, if the I/O expander misses one transfer

unsigned faults(Rig& r) {
  const std::string answer = r.ask(":33#");
  return static_cast<unsigned>(std::stoul(answer.substr(answer.rfind(',') + 1), nullptr, 16));
}

// Why the box switches the supply off. kFed: a motor fed current back (fault 18 with fault 8).
enum class Why { kFitted, kSupply, kSilent1, kSilent2, kFed };
constexpr Why kAll[] = {Why::kFitted, Why::kSupply, Why::kSilent1, Why::kSilent2, Why::kFed};
const char* const kNames[] = {"fitted 0", "fault 8", "fault 14", "fault 15", "fault 18"};
const char* name(Why why) { return kNames[static_cast<int>(why)]; }
int silent(Why why) { return why == Why::kSilent1 ? 1 : why == Why::kSilent2 ? 2 : 0; }

// Both motors hold at 5010. The clock wraps soon.
std::unique_ptr<Rig> holding(FakeEeprom& e) {
  auto r = std::make_unique<Rig>(e, false, false);
  r->now = 0xFFFFE000;
  r->ask(":32#");
  r->placed();
  ASK(*r, ":71,1,5010#", "OK#");
  r->finish();
  ASK(*r, ":71,2,5010#", "OK#");
  r->finish();
  r->run(500);
  TEST_ASSERT_TRUE(r->trusted(1) && r->trusted(2) && r->motors.coil_ma(1) > 0 && r->motors.coil_ma(2) > 0);
  r->motors.shortest_off = 1000000;
  return r;
}

// Until the fault shows, or the supply is off. What caused it is over then, but a silent driver stays silent.
void switch_off(Rig& r, Why why) {
  const unsigned bit = why == Why::kSilent1 ? 1U << 14 : why == Why::kSilent2 ? 1U << 15 : 1U << 8;
  if (why == Why::kFitted) {
    ASK(r, ":52,mot.1.fitted,0#:52,mot.2.fitted,0#", "OK#OK#");
    while (r.motors.on) r.step();
    r.run(3);  // a move that comes before the box knows that it is off ends with it
    return;
  }
  if (why == Why::kSupply) r.motors.shorted = true;
  if (silent(why) != 0) r.motors.driver[silent(why) - 1].trouble = Trouble::kAbsent;
  if (why == Why::kFed) {
    ASK(r, ":52,mot.1.max,1000000#:52,mot.1.speed,20000#:52,mot.1.accel,100000#:74,1,0#", "OK#OK#OK#OK#");
    r.motors.feeds_back = true;
    ASK(r, ":71,1,900000#", "OK#");
  }
  for (int ms = 0; (faults(r) & bit) == 0; ++ms) TEST_ASSERT_TRUE_MESSAGE(ms < 5000, name(why));
  r.motors.shorted = r.motors.feeds_back = false;
}
// A new `fitted` ends the trust in a position.
const char* back_on(Why why) {
  return why == Why::kFitted ? ":52,mot.1.fitted,1#:52,mot.2.fitted,1#:74,1,5010#:74,2,5010#" : ":76,1#";
}
const char* back_on_answer(Why why) { return why == Why::kFitted ? "OK#OK#OK#OK#" : "OK#"; }

void lose(Rig& r, int ms) {
  r.power(false);
  r.run(static_cast<std::uint32_t>(ms));
  r.power(true);
}

// No current in the coils of `channel`, neither at rest nor in a step.
void run_without_current(Rig& r, int channel, int ms, const char* what) {
  for (; ms > 0; --ms) {
    r.step();
    TEST_ASSERT_TRUE_MESSAGE(r.motors.coil_ma(channel) == 0 && r.motors.coil_ma(channel, true) == 0, what);
  }
}

// From now to the first step of `channel`, or -1 if none comes. Another command, or nothing, comes after `later` ms.
int until_the_first_step(Rig& r, int channel, const char* another = "", int later = 0) {
  const std::uint32_t before = r.steps.edges[channel - 1];
  for (int ms = 0; ms < 3500 + later; ++ms) {
    if (ms == later) r.host.bytes += another;
    r.step();
    if (r.steps.edges[channel - 1] != before) return ms + 1;
  }
  return -1;
}

// So long a save takes about 0.4 s, and it ends with the first free millisecond.
constexpr int kSlowEeprom = 9;
int save_length(bool slow = true) {
  static int lengths[2] = {};
  int& length = lengths[slow];
  if (length == 0) {
    FakeEeprom e;
    auto r = holding(e);
    if (slow) e.busy_polls = kSlowEeprom;
    const std::uint32_t since = r->now;
    ASK(*r, ":23#", "OK#");
    length = static_cast<int>(r->now - since);
    std::printf("a save takes %d ms\n", length);
    TEST_ASSERT_TRUE(slow ? length > 300 && length < 500 : length > 50 && length < 300);
  }
  return length;
}

}  // namespace

// ---- the pause

void test_the_pause_at_every_millisecond() {
  for (const Why why : kAll) {
    int least = 1000000, most = 0;
    FakeEeprom e;
    for (int at = 0; at < kPause + 100; at += why == Why::kFitted || why == Why::kSupply ? 1 : 7) {
      FakeEeprom own = e;
      auto r = holding(own);
      switch_off(*r, why);
      r->run(static_cast<std::uint32_t>(at));
      ASK(*r, back_on(why), back_on_answer(why));
      r->run(kPause + 100);
      TEST_ASSERT_TRUE_MESSAGE(r->motors.on, name(why));
      TEST_ASSERT_TRUE_MESSAGE(r->motors.shortest_off >= kPause, name(why));
      least = std::min(least, r->motors.shortest_off);
      if (at == 0) most = r->motors.shortest_off;  // after fault 8 it counts from when that is sure
    }
    std::printf("%s: off for at least %d ms, and %d ms if it is wanted again at once\n", name(why), least, most);
    TEST_ASSERT_TRUE(most <= kPause + (why == Why::kSupply || why == Why::kFed ? 260 : 10));  // and not longer than it has to be
  }
}

// Something else happens in the pause, or just before it.
void test_the_pause_with_a_second_event() {
  int runs = 0;
  for (const Why why : kAll) {
    for (int event = 0; event < 7; ++event) {
      for (const int at : {0, 300, 900}) {
        for (int second = 0; second < kPause + 200; second += 41) {
          FakeEeprom e;
          auto r = holding(e);
          switch_off(*r, why);
          const auto happens = [&] {
            if (event == 0) lose(*r, 1);
            if (event == 1) lose(*r, 90);
            if (event == 2) lose(*r, 700);
            if (event == 3) e.busy_polls = kSlowEeprom, r->host.bytes += ":23#";
            if (event == 4) r->motors.fails = 1;
            if (event == 5) r->motors.fails = 2;
            if (event == 6) r->motors.driver[0].reset();
          };
          for (int ms = 0; ms <= std::max(at, second); ++ms) {
            if (ms == at) r->host.bytes += back_on(why);
            if (ms == second) happens();
            r->step();
          }
          r->run(3500);
          const std::string what = std::string(name(why)) + ", event " + std::to_string(event) + ", " + std::to_string(at) + ", " + std::to_string(second);
          TEST_ASSERT_TRUE_MESSAGE(r->motors.on, what.c_str());
          // A loss while the supply is on again switches it off for less, and that is right.
          const bool alone = event < 3 && r->motors.switched_on > 2;
          TEST_ASSERT_TRUE_MESSAGE(r->motors.shortest_off >= kPause || alone, what.c_str());
          ++runs;
        }
      }
    }
  }
  std::printf("%d pairs of events\n", runs);
}

// The reset of the box switched the supply off.
void test_the_pause_after_a_start() {
  FakeEeprom e;
  {
    auto r = holding(e);
    ASK(*r, ":23#", "OK#");
    r->run(500);
  }
  Rig r(e, false, false);
  r.run(3000);
  TEST_ASSERT_TRUE(r.motors.on);
  TEST_ASSERT_TRUE(r.motors.shortest_off >= kPause && r.motors.shortest_off <= kPause + 100);
}

// A loss of 12 V alone needs no pause (MartinLaza, D1 of #550). The box knows only 0.15 to 0.25 s after the second read of
// the eFuse whether 12 V was there: if it goes away before that, the box takes the signal for a part of the loss.
void test_no_pause_after_a_loss_of_12_v() {
  for (const int ms : {200, 500}) {
    FakeEeprom e;
    auto r = holding(e);
    lose(*r, ms);
    r->run(300);
    TEST_ASSERT_TRUE(r->motors.on && r->motors.shortest_off < ms + 200);
  }
  int early = 0, last = 0;
  for (int at = 0; at < 300; ++at) {
    FakeEeprom e;
    auto r = holding(e);
    r->motors.driver[0].trouble = Trouble::kAbsent;  // and it would keep its current
    r->motors.driver[0].retain_ms = r->motors.driver[0].retain_on_ms = 940;
    r->motors.signal_reads = 1000;
    while (r->motors.enabled) r->step();
    r->motors.signal_reads = 0;
    r->run(static_cast<std::uint32_t>(at));
    r->power(false);
    run_without_current(*r, 1, 200, "12 V away");
    r->power(true);
    run_without_current(*r, 1, 2500, "12 V back");
    if (r->motors.shortest_off < kPause) ++early, last = at;
  }
  std::printf("a loss up to %d ms after the eFuse switched the coils off: %d times no pause, never current\n", last, early);
  TEST_ASSERT_TRUE(early > 0 && last < 250);
}

// The same for each kind of signal, from the second of the two reads that lead to fault 8. The box reads the eFuse every 50 ms
// and measures 12 V every 100 ms, and how the two lie to each other is a matter of chance: `shift` and `phase`.
enum class Signal { kLasts, kLastsCoilsOff, kPulses, kPulsesCoilsOff };
constexpr Signal kSignals[] = {Signal::kLasts, Signal::kLastsCoilsOff, Signal::kPulses, Signal::kPulsesCoilsOff};
const char* const kSignalNames[] = {"it lasts", "it lasts, coils off", "pulses", "pulses, coils off"};
enum class Save { kNone, kNormal, kSlow };

// Is there a pause if 12 V goes away for `length` ms, `later` ms after the second read? A save begins `save_at` ms after it.
bool paused(Signal signal, int shift, int phase, int later, Save save = Save::kNone, int save_at = 0, int length = 100) {
  FakeEeprom e;
  auto r = holding(e);
  const bool off = signal == Signal::kLastsCoilsOff || signal == Signal::kPulsesCoilsOff;
  if (off) ASK(*r, ":52,mot.1.hold_ma,0#:52,mot.2.hold_ma,0#", "OK#OK#");
  if (signal == Signal::kPulses) ASK(*r, ":52,mot.1.max,1000000#:52,mot.1.speed,20000#:52,mot.1.accel,100000#:74,1,0#", "OK#OK#OK#OK#");
  const int busy = r->motors.busy, reads = r->motors.reads;
  r->motors.busy = 51 + shift;  // one slow read moves all later ones
  while (r->motors.reads == reads) r->step();
  r->motors.busy = busy;
  r->run(static_cast<std::uint32_t>(150 + phase));
  TEST_ASSERT_TRUE(r->motors.enabled != off && r->motors.signalled == 0);
  if (signal == Signal::kLasts || signal == Signal::kLastsCoilsOff) r->motors.shorted = true;
  if (signal == Signal::kPulses) {  // a motor that feeds current back
    r->motors.feeds_back = true;
    r->motors.phase_ms = shift % 44 / 10.0;
    ASK(*r, ":71,1,900000#", "OK#");
  }
  if (signal == Signal::kPulsesCoilsOff) {  // no motor can do it then: the first read falls into a pulse, the second does not
    r->motors.signal_reads = 2;  // one read: the box asks twice for each
    while (r->motors.signalled == 0) r->step();
    while (r->motors.signalled > 0) r->step();
    r->motors.signal_reads = 4;
  }
  for (int ms = 0; r->motors.signalled < 2; ++ms) {
    TEST_ASSERT_TRUE(ms < 5000);
    r->step();
  }
  TEST_ASSERT_FALSE(r->motors.enabled);  // the coils go off with the second read
  r->save_delays = true;
  if (save == Save::kSlow) e.busy_polls = kSlowEeprom;
  for (int ms = 0; ms < later; ++ms) {
    if (save != Save::kNone && ms == save_at) r->host.bytes += ":23#";
    r->step();
  }
  r->power(false);
  r->run(static_cast<std::uint32_t>(length));
  r->motors.shorted = r->motors.feeds_back = false;
  r->power(true);
  r->run(2500);
  TEST_ASSERT_TRUE(r->motors.on || (faults(*r) & 1U << 8) != 0);
  return r->motors.shortest_off >= kPause;
}

// PROTOCOL, "Motor supply": up to about 0.25 s, and a save in that time adds up to its length. A sweep of every shift and ms
// with each third phase found 248 ms at most for every signal, and with a save 247 ms and its length.
void test_the_latest_loss_that_hides_a_signal() {
  constexpr int kLimit = 250;
  for (const Signal signal : kSignals) {
    const char* const what = kSignalNames[static_cast<int>(signal)];
    int last = 0;
    for (int shift = 0; shift < 50; ++shift) {
      for (int phase = shift % 9; phase < 100; phase += 9) {
        for (const int later : {240, 244, 246, 248}) {
          if (!paused(signal, shift, phase, later)) last = std::max(last, later);
        }
        for (const int later : {1, 20, 100}) TEST_ASSERT_TRUE_MESSAGE(paused(signal, shift, phase, kLimit + later), what);
        TEST_ASSERT_TRUE_MESSAGE(paused(signal, shift, phase, kLimit + 1, Save::kNone, 0, 2), what);
      }
    }
    std::printf("%s: no pause after a loss up to %d ms after the second read", what, last);
    TEST_ASSERT_TRUE_MESSAGE(last > kLimit - 10, what);
    for (const Save save : {Save::kNormal, Save::kSlow}) {
      const int length = save_length(save == Save::kSlow);
      last = 0;
      for (int shift = 3; shift < 50; shift += 10) {
        for (int phase = shift % 9; phase < 100; phase += 9) {
          for (const int at : {0, 120, 210, 247}) {
            if (!paused(signal, shift, phase, length + 246, save, at)) last = length + 246;
            for (const int later : {1, 20, 100}) {
              TEST_ASSERT_TRUE_MESSAGE(paused(signal, shift, phase, kLimit + length + later, save, at), what);
            }
          }
        }
      }
      std::printf(", %d ms with a save of %d ms", last, length);
      TEST_ASSERT_TRUE_MESSAGE(last > length, what);  // it does add to the time
    }
    std::printf("\n");
  }
}

// ---- what the pause is for

// The driver does not answer any more and its bridges are on. It keeps its registers for 940 ms, the slowest case that is
// calculated for 15.5 V and a reset level of 2.5 V. The other motor needs ENN.
void test_a_silent_driver_forgets() {
  for (const Why why : {Why::kSilent1, Why::kSilent2}) {
    const int quiet = silent(why), other = 3 - quiet;
    for (const bool moving : {false, true}) {
      for (int way = 0; way < 4; ++way) {  // at once, late, 12 V goes away around the clear, a save around it
        for (int at = 0; at < 200; at += 23) {
          FakeEeprom e;
          auto r = holding(e);
          for (sim::Tmc2209& d : r->motors.driver) d.retain_ms = 940;
          r->run(static_cast<std::uint32_t>(at));
          if (moving) {
            ASK(*r, ":71," + std::to_string(quiet) + ",9000#", "OK#");
            r->first_step(quiet);
            r->run(100);
          }
          switch_off(*r, why);
          TEST_ASSERT_TRUE(r->motors.driver[quiet - 1].bridges() && !r->motors.enabled);
          const int resets = r->motors.driver[quiet - 1].resets;
          if (way == 1) r->run(2000);
          if (way == 2) r->power(false), r->run(static_cast<std::uint32_t>(at));
          if (way == 3) e.busy_polls = kSlowEeprom, r->host.bytes += ":23#", r->run(static_cast<std::uint32_t>(at));
          r->host.bytes += ":76,1#";
          run_without_current(*r, quiet, 500, "after the clear");
          r->power(true);
          r->board.sent.clear();
          const std::string target = "," + std::to_string(other) + ",5100#";
          while (r->ask(":71" + target) != "OK#") run_without_current(*r, quiet, 1, "refused");
          run_without_current(*r, quiet, 4000, "the other motor moves");
          TEST_ASSERT_EQUAL_INT32(5100, r->position(other));
          TEST_ASSERT_TRUE(r->trusted(other) && r->motors.coil_ma(other) > 0);
          TEST_ASSERT_TRUE(r->motors.driver[quiet - 1].resets > resets);
        }
      }
    }
  }
}

// ---- the first step

void test_the_first_step_after_the_pause() {
  for (const bool saves : {false, true}) {
    const int save = saves ? save_length() : 0;
    for (const Why why : kAll) {
      const int channel = why == Why::kSilent2 || why == Why::kFitted || why == Why::kSupply ? 1 : 2;
      int longest = 0;
      for (int at = 0; at < kPause + 200; at += saves ? 7 : 1) {
        FakeEeprom e;
        auto r = holding(e);
        switch_off(*r, why);
        r->run(static_cast<std::uint32_t>(at));
        if (saves) e.busy_polls = kSlowEeprom;
        r->host.bytes += std::string(back_on(why)) + ":71," + std::to_string(channel) + ",5020#";
        // Not before the supply is off: see the save right after the clear of a silent driver.
        const int ms = until_the_first_step(*r, channel, saves ? ":23#" : "", at % 2 == 0 ? 5 : 5 + at * 3 % 1700);
        const std::string what = std::string(name(why)) + " at " + std::to_string(at) + ": " + std::to_string(ms);
        TEST_ASSERT_TRUE_MESSAGE(ms > 0, what.c_str());
        longest = std::max(longest, ms);
        TEST_ASSERT_TRUE_MESSAGE(ms < kFirstStep + save, what.c_str());
        r->finish();
        r->run(500);
        TEST_ASSERT_TRUE_MESSAGE(r->position(channel) == 5020 && r->trusted(channel), what.c_str());
      }
      std::printf("%s%s: the first step after %d ms at most\n", name(why), saves ? " and a save" : "", longest);
    }
  }
}

void test_the_first_step_after_a_start() {
  FakeEeprom stored;
  {
    auto r = holding(stored);
    ASK(*r, ":23#", "OK#");
    r->run(500);
  }
  int longest = 0;
  for (int at = 0; at < 1200; ++at) {
    FakeEeprom e = stored;
    Rig r(e, false, false);
    r.run(static_cast<std::uint32_t>(at));
    r.host.bytes = ":32#:71,1,5020#";
    const int ms = until_the_first_step(r, 1);
    TEST_ASSERT_TRUE(ms > 0 && ms < kFirstStep);
    longest = std::max(longest, ms);
  }
  std::printf("a start: the first step after %d ms at most\n", longest);
}

// A save right after the clear keeps the I2C bus, so the supply goes off only after it. The box finds the silent driver once
// more before that, and ends the move of the other motor, which has not started (as before #550).
void test_a_save_right_after_the_clear_of_a_silent_driver() {
  int ended = 0, last = -1;
  for (int phase = 0; phase < 200; phase += 13) {
    for (int later = 0; later < 60; ++later) {
      FakeEeprom e;
      auto r = holding(e);
      r->run(static_cast<std::uint32_t>(phase));
      switch_off(*r, Why::kSilent1);
      e.busy_polls = kSlowEeprom;
      r->host.bytes += ":76,1#:71,2,5020#";
      const int ms = until_the_first_step(*r, 2, ":23#", later);
      const std::string what = std::to_string(phase) + ", " + std::to_string(later) + ": " + std::to_string(ms);
      TEST_ASSERT_TRUE_MESSAGE(ms < 0 || (ms > kPause && ms < kFirstStep + save_length()), what.c_str());
      r->finish();
      r->run(500);
      if (ms < 0) ++ended, last = std::max(last, later);
      TEST_ASSERT_TRUE_MESSAGE(r->trusted(2) && r->position(2) == (ms < 0 ? 5010 : 5020), what.c_str());
      ASK(*r, ":71,2,5030#", "OK#");  // the next one works
      r->finish();
      r->run(500);
      TEST_ASSERT_TRUE_MESSAGE(r->trusted(2) && r->position(2) == 5030, what.c_str());
    }
  }
  std::printf("a save up to %d ms after the clear and the move ended %d moves\n", last, ended);
}

// A dip of the motor supply while the coils are off, just before a second move: its driver keeps its settings for longer
// than with current, so only its step counter shows the steps that it missed. PROTOCOL, "What the box cannot see".
void test_dips_just_before_a_move() {
  for (const int keep : {240, 1000}) {
    int kept = 0, longest = 0, most = 0;
    for (int off = -1; off < 12; off += 2) {  // the dip starts so long after the coils went off
      for (int length = 5; length <= 320; length += length < 20 ? 2 : 7) {
        for (int before = 0; before < 12; before += 2) {  // the command comes so long before the end of the dip
          Rig r;
          r.fitted();
          ASK(r, ":52,mot.1.speed,20000#:52,mot.1.accel,100000#:52,mot.1.mode,1#:52,mot.1.hold_ma,0#", "OK#OK#OK#OK#");
          r.run(600);
          ASK(r, ":74,1,5000#", "OK#");
          sim::Tmc2209& driver = r.motors.driver[0];
          for (sim::Tmc2209& d : r.motors.driver) d.retain_ms = keep;
          r.motors.quiet = true;  // the eFuse does not see it
          const std::int64_t zero = driver.shaft - 5000 * 16;
          ASK(r, ":71,1,5010#", "OK#");
          while (r.steps.edges[0] < 10) r.step();
          r.run(static_cast<std::uint32_t>(50 + off));  // the run current ends 50 ms after the last step
          int resets = driver.resets;
          r.motors.shorted = true;
          for (int ms = 0; ms < length; ++ms) {
            if (ms == length - before) r.host.bytes += ":71,1,5410#";
            r.step();
          }
          if (before == 0) r.host.bytes += ":71,1,5410#";
          r.motors.shorted = false;
          resets = driver.resets - resets;
          r.run(1500);
          const std::int64_t missed = zero + std::int64_t{r.position()} * 16 - driver.shaft;
          if (missed == 0 || resets != 0) continue;
          ++kept;
          longest = std::max(longest, length);
          most = std::max(most, static_cast<int>(std::abs(missed) / 16));
          TEST_ASSERT_TRUE(!r.trusted() || missed % 1024 == 0);
        }
      }
    }
    std::printf("settings kept for %d ms: %d dips up to %d ms cost steps with them, %d steps at most\n", keep, kept, longest, most);
    TEST_ASSERT_TRUE(kept > 0 && most <= 16);
    TEST_ASSERT_TRUE(longest < 260);
  }
}

// The I/O expander does not answer when the box wants to switch: once, twice, and once with a save.
void test_switchings_that_are_missed() {
  int longest = 0;
  int late[3] = {}, runs[3] = {};
  for (int kind = 0; kind < 3; ++kind) {
    for (const Why why : kAll) {
      const int channel = why == Why::kSilent2 || why == Why::kFitted || why == Why::kSupply ? 1 : 2;
      for (int at = 0; at < kPause; at += kind == 0 ? 3 : 31) {
        for (int second = kind == 0 ? 0 : 20; second < (kind == 0 ? 1 : 2700); second += 170) {
          FakeEeprom e;
          auto r = holding(e);
          switch_off(*r, why);
          r->run(static_cast<std::uint32_t>(at));
          r->motors.fails = 1;
          const std::uint32_t before = r->steps.edges[channel - 1];
          r->host.bytes += std::string(back_on(why)) + ":71," + std::to_string(channel) + ",5020#";
          r->run(static_cast<std::uint32_t>(second));
          int ms = second;
          if (r->steps.edges[channel - 1] == before) {
            if (kind == 1) ++r->motors.fails;
            if (kind == 2) e.busy_polls = kSlowEeprom, r->host.bytes += ":23#";
            const int more = until_the_first_step(*r, channel);
            ms = more < 0 ? more : ms + more;
          }
          const std::string what = std::string(name(why)) + ", " + std::to_string(kind) + ", " + std::to_string(at) + ", " + std::to_string(second);
          ++runs[kind];
          if (kind == 0) {
            TEST_ASSERT_TRUE_MESSAGE(ms > 0 && ms < kOneMissed, what.c_str());
            longest = std::max(longest, ms);
          }
          if (ms < 0) ++late[kind];
          r->finish();
          r->run(500);
          TEST_ASSERT_TRUE_MESSAGE(r->trusted(channel), what.c_str());
          TEST_ASSERT_EQUAL_INT32_MESSAGE(ms < 0 ? 5010 : 5020, r->position(channel), what.c_str());
          if (silent(why) == 0) {
            TEST_ASSERT_EQUAL_STRING_MESSAGE(ms < 0 ? "S,1,2," : "S,1,0,", r->ask(":33#").substr(0, 6).c_str(), what.c_str());
          }
          r->motors.fails = 0;
        }
      }
    }
  }
  std::printf("one missed: the first step after %d ms at most; a second one: error 2 in %d of %d; with a save: in %d of %d\n",
              longest, late[1], runs[1], late[2], runs[2]);
  TEST_ASSERT_TRUE(late[1] > 0);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_the_pause_at_every_millisecond);
  RUN_TEST(test_the_pause_with_a_second_event);
  RUN_TEST(test_the_pause_after_a_start);
  RUN_TEST(test_no_pause_after_a_loss_of_12_v);
  RUN_TEST(test_the_latest_loss_that_hides_a_signal);
  RUN_TEST(test_a_silent_driver_forgets);
  RUN_TEST(test_the_first_step_after_the_pause);
  RUN_TEST(test_the_first_step_after_a_start);
  RUN_TEST(test_a_save_right_after_the_clear_of_a_silent_driver);
  RUN_TEST(test_dips_just_before_a_move);
  RUN_TEST(test_switchings_that_are_missed);
  return UNITY_END();
}
