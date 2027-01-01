// SPDX-License-Identifier: GPL-3.0-or-later
// What the moves, and all that can happen to them, add to the heat sum of ST-14, on the simulated drivers and step timers
// (FW-33, #351). Beside it runs the current that the simulated coils really have: the sum must never be below its heat.
#include <unity.h>

#include <algorithm>
#include <cmath>
#include <cstdio>

#include "../../sim/home_switches.h"
#include "../../sim/step_timer.h"
#include "../support/fake_eeprom.h"
#include "../support/fake_input.h"
#include "../support/fake_motors.h"
#include "upbox/stepper.h"

using namespace upbox;
using Error = protocol::Error;
using End = Stepper::End;
using Trouble = sim::Tmc2209::Trouble;

void setUp() {}
void tearDown() {}

#define EXPECT_ERROR(expected, actual) TEST_ASSERT_EQUAL(static_cast<int>(expected), static_cast<int>(actual))

constexpr Key kRun[] = {Key::mot_1_run_ma, Key::mot_2_run_ma}, kHold[] = {Key::mot_1_hold_ma, Key::mot_2_hold_ma};
constexpr double kTau = 680;

// What 1.1 A for so long adds, when the sum has fallen for about 1 s since.
double heat(std::uint32_t ms) { return 1.21 * kTau * (1 - std::exp(-(ms * 1e-3) / kTau)) * std::exp(-1 / kTau); }

struct Rig {
  Settings settings;
  FakeMotors motors;
  sim::StepTimer timer{motors};
  FakeInput input;
  MotorDrivers drivers;
  FakeEeprom eeprom;
  PositionStore store{eeprom, settings};
  sim::HomeSwitches switches;
  Stepper stepper{timer, drivers, settings, store, switches};
  std::uint16_t volts = 9600;
  bool powered = true, seen = true, notch = false;
  std::uint32_t now = 0xFFFFF000;  // the clock wraps in every test
  double real = 198;     // A2s: what the coils had above their hold current, which the limit has in it
  double least = 1e9;    // of the sum above `real`

  explicit Rig(std::int32_t ma = 1100, std::int32_t hold = 240) : drivers(motors, motors, settings, input, stepper) {
    settings.set_value(Key::mot_1_fitted, 1);
    settings.set_value(Key::mot_2_fitted, 1);
    for (int i = 0; i < 2; ++i) {
      settings.set_value(kHold[i], hold);
      settings.set_value(kRun[i], ma);
    }
    drivers.start(false);
    stepper.restore();
    motors.busy = 1;
    input.sample.at_ms = now - 100;
    run(1700);
  }
  double sum() const { return static_cast<double>(stepper.heat().sum()) * 1e-9; }
  void power(bool on) {
    notch = on && !powered;
    powered = on;
  }
  void step() {
    timer.run(sim::StepTimer::kTicksPerMs, [this] { stepper.on_timer(); });
    if (now % 100 == 0) {
      seen = powered;
      input.sample.bus = powered ? volts : 0;
      input.sample.at_ms = now;
    }
    motors.step(powered);
    const bool good = seen && !notch;
    notch = false;
    stepper.tick(good), drivers.tick(good);
    if (!drivers.on_bus()) store.poll(now, true);
    if (!store.on_bus()) drivers.poll(now, true);
    drivers.regulate(now, good);
    stepper.regulate(now, good);
    ++now;
    double square = 0;
    for (int i = 0; i < 2; ++i) {
      const double ma = motors.driver[i].current_ma(motors.enabled), hold = settings.value(kHold[i]);
      square += std::max(0.0, ma * ma - hold * hold) * 1e-6;
    }
    real += square * 1e-3 - real * 1e-3 / kTau;
    least = std::min(least, sum() - real);
  }
  void run(std::uint32_t ms) {
    for (; ms > 0; --ms) step();
  }
  Error go(std::int32_t steps, int channel = 1) { return stepper.start(channel, stepper.read(channel).position + steps); }
  std::uint32_t finish() {
    std::uint32_t ms = 0;
    for (; stepper.moving(); ++ms) {
      TEST_ASSERT_TRUE(ms < 200000);
      step();
    }
    return ms;
  }
  // What the next part adds, without the fall of what was there.
  template <typename F>
  double added(F&& part) {
    const double before = sum();
    const std::uint32_t since = now;
    part();
    return sum() - before * std::exp(-static_cast<double>(now - since) * 1e-3 / kTau);
  }
};

// 1000 steps/s and 2000 steps/s2: 500 steps take 1 s, and each 1000 more another second.

void test_a_move_counts_from_its_command_until_after_its_last_step() {
  for (const int channel : {1, 2}) {
    Rig r;
    r.run(60000);
    std::uint32_t ms = 0;
    const double added = r.added([&] {
      EXPECT_ERROR(Error::kNone, r.go(500, channel));
      ms = r.finish();
      r.run(1000);
    });
    TEST_ASSERT_TRUE(ms > 1150 && ms < 1300);
    TEST_ASSERT_FLOAT_WITHIN(0.01, heat(ms + 600), added);
    TEST_ASSERT_FLOAT_WITHIN(0.001, 0, r.added([&] { r.run(5000); }));  // at rest nothing
  }
}

void test_a_halt_counts_what_was_driven() {
  for (const int at : {0, 1, 50, 150, 300, 1000, 10000}) {
    Rig r;
    r.run(120000);
    std::uint32_t ms = 0;
    const double added = r.added([&] {
      EXPECT_ERROR(Error::kNone, r.go(30000));
      r.run(at);
      r.stepper.halt(1);
      ms = at + r.finish();
      r.run(1000);
    });
    TEST_ASSERT_TRUE(ms < static_cast<std::uint32_t>(at) + 600);
    TEST_ASSERT_FLOAT_WITHIN(0.02, at == 0 ? 0 : heat(ms + 600), added);
  }
}

void test_a_loss_or_a_fault_counts_what_was_driven() {
  for (const int kind : {0, 1, 2}) {
    Rig r;
    r.run(120000);
    std::uint32_t ms = 0;
    const double added = r.added([&] {
      EXPECT_ERROR(Error::kNone, r.go(30000));
      r.run(3000);
      if (kind == 0) r.power(false);
      if (kind == 1) r.motors.driver[0].trouble = Trouble::kAbsent;
      if (kind == 2) r.motors.shorted = true;
      ms = 3000 + r.finish();
      r.run(3000);
    });
    TEST_ASSERT_TRUE(ms < 3600);
    TEST_ASSERT_FLOAT_WITHIN(0.015, heat(ms + 600), added);
    // While it is off, and after a clear, the sum only falls.
    TEST_ASSERT_FLOAT_WITHIN(0.001, 0, r.added([&] { r.run(5000); }));
    r.power(true);
    r.motors.driver[0].trouble = Trouble::kNone;
    r.motors.shorted = false;
    TEST_ASSERT_FLOAT_WITHIN(0.001, 0, r.added([&] {
      r.drivers.clear();
      r.run(5000);
    }));
  }
}

// A start that the I/O expander holds up for 3 s, the longest there is.
void test_a_start_that_times_out() {
  Rig r;
  r.run(120000);
  r.settings.set_value(Key::mot_1_fitted, 0);
  r.settings.set_value(Key::mot_2_fitted, 0);
  r.run(1500);
  r.motors.answers = false;
  r.settings.set_value(Key::mot_1_fitted, 1);
  r.run(10);
  const double added = r.added([&] {
    EXPECT_ERROR(Error::kNone, r.go(500));
    TEST_ASSERT_UINT32_WITHIN(2, 3000, r.finish());
    r.run(1000);
  });
  EXPECT_ERROR(End::kTimeout, r.stepper.read(1).end);
  TEST_ASSERT_EQUAL_UINT32(0, r.timer.edges[0]);
  TEST_ASSERT_FLOAT_WITHIN(0.01, heat(3600), added);
}

// How long the coils have the run current before the first step: T_BEFORE of power_budget.py, which has to fit into
// MoveHeat::kMarginMs beside kTailMs. The longest waits are for the supply and have no current.
void test_the_current_before_the_first_step() {
  int longest = 0, longest_wait = 0;
  for (const int before : {0, 1, 2, 3, 4}) {  // nothing, it holds, 12 V came back, a clear, `fitted`
    for (int at = 0; at < 200; at += 3) {
      Rig r;
      while (!r.stepper.cool_enough(1, 1000)) r.run(50);
      r.run(at);
      if (before == 1) {
        EXPECT_ERROR(Error::kNone, r.go(1));
        r.finish();
        r.run(1000 + at);
      }
      if (before == 2) r.power(false), r.run(1000), r.power(true), r.run(2);
      if (before == 3) {
        r.motors.shorted = true, r.run(1000), r.motors.shorted = false;
        r.drivers.clear();
        r.run(2);
      }
      if (before == 4) {
        for (const int on : {0, 1}) {
          r.settings.set_value(Key::mot_1_fitted, on), r.settings.set_value(Key::mot_2_fitted, on);
          r.run(5);
        }
      }
      while (r.stepper.check(1) != Error::kNone) r.step();  // until 12 V was measured again
      const std::uint32_t edges = r.timer.edges[0];
      EXPECT_ERROR(Error::kNone, r.go(1));
      int current = 0, waited = 0;
      for (; r.timer.edges[0] == edges; ++waited) {
        TEST_ASSERT_TRUE(waited < 3000);
        r.step();
        current += r.motors.driver[0].coil_ma(r.motors.enabled) > 500;
      }
      longest = std::max(longest, current);
      longest_wait = std::max(longest_wait, waited);
    }
  }
  std::printf("before the first step: run current for %d ms at most, of a wait of %d ms at most\n", longest, longest_wait);
  TEST_ASSERT_TRUE(longest_wait > 1000);
  TEST_ASSERT_TRUE(longest <= static_cast<int>(MoveHeat::kMarginMs - MoveHeat::kTailMs));
}

// The reason for the rule on 539 mA (#351): such a start can leave the sum above its limit.
void test_a_low_current_after_a_late_start() {
  Rig r;
  while (!r.stepper.cool_enough(1, 170000)) r.run(1000);
  EXPECT_ERROR(Error::kNone, r.go(169500));
  while (r.stepper.moving()) r.step();
  while (!r.stepper.cool_enough(1, 1000)) r.run(1);
  r.motors.answers = false;  // and at the limit a start that waits for 3 s
  r.drivers.stop();
  r.settings.set_value(Key::mot_1_fitted, 0);
  r.settings.set_value(Key::mot_2_fitted, 0);
  r.run(200);
  r.settings.set_value(Key::mot_1_fitted, 1);
  r.settings.set_value(Key::mot_2_fitted, 1);
  r.settings.set_value(kRun[1], 400);
  r.go(500);
  r.finish();
  EXPECT_ERROR(End::kTimeout, r.stepper.read(1).end);
  TEST_ASSERT_TRUE(r.sum() > 198.5);
  r.motors.answers = true;
  r.run(1500);
  TEST_ASSERT_TRUE(r.sum() > 198);
  EXPECT_ERROR(Error::kThermalLimit, r.go(1));
  EXPECT_ERROR(Error::kNone, r.go(2000, 2));
  r.finish();
  EXPECT_ERROR(End::kDone, r.stepper.read(2).end);
}

void test_what_adds_nothing() {
  Rig r;
  const double added = r.added([&] {
    EXPECT_ERROR(Error::kThermalLimit, r.go(5000));
    EXPECT_ERROR(Error::kThermalLimit, r.stepper.start(2, 100, -100));
    EXPECT_ERROR(Error::kNone, r.go(0));
    r.stepper.set_position(1, 100);
    r.drivers.clear();
    r.stepper.distrust_position(2);
    r.run(3000);
  });
  TEST_ASSERT_FLOAT_WITHIN(0.001, 0, added);
  TEST_ASSERT_FALSE(r.motors.enabled);
  TEST_ASSERT_EQUAL_UINT32(0, r.timer.edges[0] + r.timer.edges[1]);
}

// StealthChop is tuned at the run current, also at rest: that counts, with the time in which the current falls.
void test_the_run_current_at_rest_counts() {
  Rig r;
  r.run(60000);
  EXPECT_ERROR(Error::kNone, r.go(500));
  r.finish();
  r.run(2000);
  const double up = r.added([&] { r.volts = 10400, r.run(2000); });
  const double loss = r.added([&] {
    r.power(false);
    r.run(20);
    r.power(true);
    r.run(2000);
  });
  const double changed = r.added([&] { r.settings.set_value(kRun[0], 1000), r.run(2000); });
  std::printf("at rest: 12 V up by 8 %% adds %.2f A2s, a loss of 12 V %.2f A2s, a new run_ma %.2f A2s\n", up, loss, changed);
  for (const double added : {up, loss, changed}) TEST_ASSERT_TRUE(added > 0.7 && added < 1.3);
  r.settings.set_value(Key::mot_1_mode, 1);  // SpreadCycle needs no tuning
  r.run(2000);
  TEST_ASSERT_FLOAT_WITHIN(0.001, 0, r.added([&] { r.volts = 11600, r.run(2000); }));
}

// 12 V that goes away again and again while both motors hold. After up to 4 ms the drivers still have their settings, so the
// motors hold again and StealthChop is tuned each time. Losses less than 1 s apart end in fault 8 after the third.
void test_losses_again_and_again() {
  const auto lose = [](Rig& r, std::uint32_t off, std::uint32_t on) { r.power(false), r.run(off), r.power(true), r.run(on); };
  const auto hold = [](Rig& r) {
    for (const int channel : {1, 2}) {
      while (!r.stepper.cool_enough(channel, 1000)) r.run(1000);
      EXPECT_ERROR(Error::kNone, r.go(1, channel));
      r.finish();
      r.run(2000);
    }
    r.least = 1e9;
  };
  {
    Rig r;  // every 7 s: it never reaches the limit
    hold(r);
    for (int i = 0; i < 250; ++i) {
      lose(r, 2, 6998);
      TEST_ASSERT_TRUE(r.sum() < 198);
    }
    TEST_ASSERT_TRUE(r.sum() > 150 && r.least > 0);
    EXPECT_ERROR(Error::kNone, r.go(1));
  }
  Rig r;  // about as often as it can be without the fault
  hold(r);
  for (int i = 0; i < 1000; ++i) {
    const double added = r.added([&] { lose(r, 1 + i % 4, 1100); });
    TEST_ASSERT_TRUE(added > 1.7 && added < 2);  // both motors
  }
  std::printf("after 1000 losses in 18 minutes: %.1f A2s, the real current gives %.1f A2s\n", r.sum(), r.real);
  TEST_ASSERT_TRUE(r.sum() > 800 && r.sum() < 1.84 * kTau / 1.1);
  TEST_ASSERT_TRUE(r.least > 0);
  EXPECT_ERROR(Error::kThermalLimit, r.go(1));
  r.settings.set_value(kRun[1], 539);
  for (int i = 0; i < 20; ++i) {  // at 539 mA no wait, also between two losses
    lose(r, 2, 300);
    EXPECT_ERROR(Error::kNone, r.go(50, 2));
    r.finish();
    EXPECT_ERROR(End::kDone, r.stepper.read(2).end);
    r.run(800);
    TEST_ASSERT_TRUE(r.sum() > 198);
  }
  // Then it only falls, and a loss after which the motors do not hold again adds nothing.
  TEST_ASSERT_FLOAT_WITHIN(0.001, 0, r.added([&] { r.run(5000); }));
  TEST_ASSERT_FLOAT_WITHIN(0.001, 0, r.added([&] { lose(r, 20, 3000); }));
  EXPECT_ERROR(MotorDrivers::Coils::kOff, r.drivers.coils(1));
  const double most = kTau * std::log(r.sum() / 195);
  std::uint32_t ms = 0;
  for (; !r.stepper.cool_enough(1, 1000); ms += 100) r.run(100);
  TEST_ASSERT_TRUE(ms * 1e-3 < most);
  std::printf("1.1 A waits for %.1f minutes after the last loss\n", ms / 6e4);
  EXPECT_ERROR(Error::kNone, r.go(1));
}

// Both parts of a move with backlash and the turn: the same answer as for one move of that time.
void test_a_move_with_backlash() {
  Rig r;
  r.stepper.set_position(1, 100000);
  while (!r.stepper.cool_enough(1, 20000)) r.run(1);
  // At 1000 steps/s and a ramp of 0.5 s in each part. What one part alone could do is refused with the other one.
  EXPECT_ERROR(Error::kThermalLimit, r.stepper.start(1, 90000, 85000));  // 15.5 s and 5.5 s
  EXPECT_ERROR(Error::kThermalLimit, r.stepper.start(1, 90000, 85500));  // 15 s, 20 ms and 5 s
  EXPECT_ERROR(Error::kNone, r.stepper.start(1, 90000, 85511));          // 20 s in all, 2 ms less
  r.run(300);
  TEST_ASSERT_TRUE(r.timer.edges[0] > 0);
}

// As in test_move_heat, where they wait 41.5 s: here the run current flows for less than 0.4 s before each first step.
void test_ten_moves_right_after_a_start() {
  Rig r(800);
  double waited = 1.7, before = 0;  // the rig has run for so long
  for (int i = 0; i < 10; ++i) {
    for (; r.go(i % 2 == 0 ? 1500 : -1500) != Error::kNone; waited += 1e-3) r.step();
    for (const std::uint32_t edges = r.timer.edges[0]; r.timer.edges[0] == edges; before += 1e-3) r.step();
    r.finish();
  }
  std::printf("after a start, ten moves of 2 s at 800 mA wait %.1f s, with %.2f s before the first step of each\n", waited, before / 10);
  TEST_ASSERT_TRUE(before < 1);
  TEST_ASSERT_TRUE(waited > 34 && waited < 41.5);
}

// A move is judged without what comes later: 12 V that rises during it tunes the motor at rest, and that counts too.
void test_12_v_rises_during_a_move() {
  double top[2] = {};
  for (const int rises : {0, 1}) {
    Rig r;
    while (!r.stepper.cool_enough(2, 1000)) r.run(100);
    EXPECT_ERROR(Error::kNone, r.go(1, 2));
    r.finish();
    r.run(2000);
    while (!r.stepper.cool_enough(1, 20000)) r.run(1);
    EXPECT_ERROR(Error::kNone, r.go(19500));
    for (int ms = 0; ms < 22000; ++ms) {
      if (ms == 15000 && rises == 1) r.volts = 10400;
      r.step();
      top[rises] = std::max(top[rises], r.sum());
    }
    EXPECT_ERROR(End::kDone, r.stepper.read(1).end);
  }
  std::printf("the sum in a move of 20 s: at most %.2f A2s, and %.2f when 12 V rises\n", top[0], top[1]);
  TEST_ASSERT_TRUE(top[0] < 198);
  TEST_ASSERT_TRUE(top[1] > 198 && top[1] < 199);
}

// Everything in any order. The sum is never below the heat of the real current. An accepted move can take it above 198 A2s,
// because nobody judges ahead that its start takes up to 3 s instead of 0.4 s, nor that both motors are tuned at rest.
// Losses of 12 V in a row can add more (test_losses_again_and_again), but not as few as there are here.
void test_random_events() {
  std::uint32_t seed = 351;
  const auto pick = [&seed](std::uint32_t below) {
    seed = seed * 1664525U + 1013904223U;
    return (seed >> 8) % below;
  };
  int moves = 0, refused = 0, events = 0;
  double least = 1e9, highest = 0;
  for (int round = 0; round < 150; ++round) {
    Rig r(540 + static_cast<std::int32_t>(pick(561)), static_cast<std::int32_t>(pick(331)));
    r.settings.set_value(Key::mot_2_mode, static_cast<std::int32_t>(pick(2)));
    r.run(pick(60000));
    r.least = 1e9;
    for (int i = 0; i < 60; ++i) {
      const int c = 1 + static_cast<int>(pick(2));
      switch (pick(12)) {
        case 0: r.stepper.halt(); break;
        case 1:
          r.power(false);
          r.run(1 + pick(pick(2) == 0 ? 5 : 800));
          r.power(true);
          break;
        case 2: r.motors.driver[c - 1].trouble = r.motors.driver[c - 1].trouble == Trouble::kNone ? Trouble::kAbsent : Trouble::kNone; break;
        case 3: r.drivers.clear(); break;
        case 4: r.volts = static_cast<std::uint16_t>(8800 + pick(3400)); break;
        case 5:
          if (!r.stepper.moving(c)) r.settings.set_value(kRun[c - 1], 540 + static_cast<std::int32_t>(pick(561)));
          break;
        case 6: r.motors.driver[c - 1].trouble = Trouble::kNone, r.drivers.clear(); break;
        default: {
          const Error error = r.go(1 + static_cast<std::int32_t>(pick(pick(2) == 0 ? 3 : 4000)), c);
          moves += error == Error::kNone;
          refused += error == Error::kThermalLimit;
        }
      }
      ++events;
      r.run(pick(pick(3) == 0 ? 30 : 1500));
      highest = std::max(highest, r.sum());
    }
    least = std::min(least, r.least);
  }
  std::printf("%d events, %d moves, %d refused for the heat; the sum is %.4f A2s above the real one at least, and %.2f at most\n",
              events, moves, refused, least, highest);
  TEST_ASSERT_TRUE(moves > 1000 && refused > 100);
  TEST_ASSERT_TRUE(highest < 198 + 1.21 * (3 - 0.4) + 2 * 1);
  TEST_ASSERT_TRUE(least > -0.01);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_a_move_counts_from_its_command_until_after_its_last_step);
  RUN_TEST(test_a_halt_counts_what_was_driven);
  RUN_TEST(test_a_loss_or_a_fault_counts_what_was_driven);
  RUN_TEST(test_a_start_that_times_out);
  RUN_TEST(test_the_current_before_the_first_step);
  RUN_TEST(test_a_low_current_after_a_late_start);
  RUN_TEST(test_what_adds_nothing);
  RUN_TEST(test_the_run_current_at_rest_counts);
  RUN_TEST(test_losses_again_and_again);
  RUN_TEST(test_a_move_with_backlash);
  RUN_TEST(test_ten_moves_right_after_a_start);
  RUN_TEST(test_12_v_rises_during_a_move);
  RUN_TEST(test_random_events);
  return UNITY_END();
}
