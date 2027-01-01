// SPDX-License-Identifier: GPL-3.0-or-later
// The supply of the motors, their drivers and the current of the coils (FW-31, FW-38, ST-13; #346).
#include <unity.h>

#include <algorithm>
#include <cstdio>

#include "../support/fake_input.h"
#include "../support/fake_motors.h"

using namespace upbox;
using Error = protocol::Error;
using Coils = MotorDrivers::Coils;
using Trouble = sim::Tmc2209::Trouble;

void setUp() {}
void tearDown() {}

// The input as the box sees it: measured every 100 ms, so a loss of 12 V shows that late, but for its return.
struct Rig {
  Settings settings;
  FakeMotors motors;
  FakeInput input;
  FakeStops stops;
  MotorDrivers drivers{motors, motors, settings, input, stops};
  bool powered = true;  // 12 V is there
  bool seen = true;     // for the box
  bool notch = false;   // the box sees its return
  bool saving = false;
  bool due = false;     // a measurement
  int mv = 12000;
  std::uint32_t now = 0xFFFFF000;  // the clock wraps in every test
  double most_ma[2] = {};          // the coils, since the last look

  explicit Rig(bool one = true, bool two = false, bool safe = false) {
    settings.set_value(Key::mot_1_fitted, one);
    settings.set_value(Key::mot_2_fitted, two);
    drivers.start(safe);
    motors.busy = 1;
  }
  void power(bool on) {
    notch = on && !powered;
    powered = on;
  }
  void step() {
    due = due || now % 100 == 0;  // a save only delays it
    if (due && !saving) {
      due = false;
      seen = powered;
      input.sample.bus = static_cast<std::uint16_t>(powered ? mv * 4 / 5 : 0);
      input.sample.at_ms = now;
    }
    motors.step(powered);
    const bool good = seen && !notch;
    notch = false;
    drivers.tick(good);
    drivers.poll(now, !saving);
    drivers.regulate(now, good);
    for (int i = 0; i < 2; ++i) most_ma[i] = std::max(most_ma[i], powered ? motors.coil_ma(i + 1) : 0.0);
    ++now;
  }
  void run(std::uint32_t ms) {
    for (; ms > 0; --ms) step();
  }
  double peak(int channel) {
    const double ma = most_ma[channel - 1];
    most_ma[channel - 1] = 0;
    return ma;
  }
  // Holding with the default currents.
  void hold(int channel = 1) {
    run(1700);
    TEST_ASSERT_EQUAL(static_cast<int>(Error::kNone), static_cast<int>(drivers.drive(channel, Coils::kRest)));
    run(1000);
    TEST_ASSERT_TRUE(drivers.ready(channel));
  }
  std::uint32_t reg(int channel, int address) { return motors.driver[channel - 1].reg.at(address); }
};

#define EXPECT_ERROR(expected, actual) TEST_ASSERT_EQUAL(static_cast<int>(expected), static_cast<int>(actual))

void expect_no_fault(const Rig& r) {
  TEST_ASSERT_FALSE(r.drivers.supply_faulty());
  TEST_ASSERT_FALSE(r.drivers.faulty(1));
  TEST_ASSERT_FALSE(r.drivers.faulty(2));
}
void expect_dead(const Rig& r) {
  TEST_ASSERT_FALSE(r.motors.on);
  TEST_ASSERT_FALSE(r.motors.enabled);
}

// ---- current

void test_the_current_steps() {
  // 0.180 V / 0.12 ohm / sqrt 2 / 32 = 33.1456 mA
  for (std::int32_t ma = 0; ma <= 1100; ++ma) {
    const int run = tmc::run_step(ma), hold = tmc::hold_step(ma);
    TEST_ASSERT_TRUE((run + 1) * 33.1456 <= ma);
    TEST_ASSERT_TRUE(run == 31 || (run + 2) * 33.1457 > ma);  // rounded down by one step only
    TEST_ASSERT_TRUE((hold + 1) * 33.1456 <= std::min(ma, std::int32_t{330}));
  }
  TEST_ASSERT_EQUAL_INT(-1, tmc::hold_step(0));
  TEST_ASSERT_EQUAL_INT(-1, tmc::hold_step(33));
  TEST_ASSERT_EQUAL_INT(0, tmc::hold_step(34));
  TEST_ASSERT_EQUAL_INT(6, tmc::hold_step(240));
  TEST_ASSERT_EQUAL_INT(8, tmc::hold_step(330));
  TEST_ASSERT_EQUAL_INT(8, tmc::hold_step(100000));
  TEST_ASSERT_EQUAL_INT(0, tmc::run_step(50));
  TEST_ASSERT_EQUAL_INT(8, tmc::run_step(300));
  TEST_ASSERT_EQUAL_INT(31, tmc::run_step(1100));
  TEST_ASSERT_EQUAL_INT(31, tmc::run_step(100000));
}

void test_the_coils_never_carry_more_than_the_settings() {
  Rig r;
  r.hold();
  for (const std::int32_t run : {50, 66, 67, 100, 299, 300, 301, 500, 800, 1060, 1061, 1099, 1100}) {
    for (const std::int32_t hold : {0, 33, 34, 50, 66, 67, 240, 297, 298, 299, 330}) {
      if (hold > run) continue;
      r.settings.set_value(Key::mot_1_run_ma, run);
      r.settings.set_value(Key::mot_1_hold_ma, hold);
      r.drivers.drive(1, Coils::kRest);  // a hold current below 34 mA has switched them off for good
      r.run(1000);
      const double rest = r.motors.coil_ma(1), move = r.motors.coil_ma(1, true);
      TEST_ASSERT_TRUE(rest <= hold && rest <= 330);
      TEST_ASSERT_TRUE(rest > hold - 33.2);
      TEST_ASSERT_TRUE(move <= run && move <= 1100);
      TEST_ASSERT_TRUE(hold < 34 || move > run - 40);  // the highest step gives 1061 mA
      TEST_ASSERT_EQUAL(hold >= 34, r.motors.enabled);
      TEST_ASSERT_EQUAL(run < 300, r.motors.driver[0].spread());
    }
  }
  expect_no_fault(r);
}

void test_the_mode() {
  Rig r;
  r.hold();
  TEST_ASSERT_FALSE(r.motors.driver[0].spread());
  r.settings.set_value(Key::mot_1_mode, 1);
  r.run(300);
  TEST_ASSERT_TRUE(r.motors.driver[0].spread());
  TEST_ASSERT_TRUE(r.drivers.ready(1));
}

void test_the_registers() {
  Rig r;
  r.hold();
  TEST_ASSERT_EQUAL_HEX32(0x1C0, r.reg(1, 0x00));
  TEST_ASSERT_EQUAL_HEX32(0x00010806, r.reg(1, 0x10));  // 298 and 232 mA
  TEST_ASSERT_EQUAL_HEX32(0x14028053, r.reg(1, 0x6C));  // 16 microsteps
  TEST_ASSERT_EQUAL_HEX32(0xC10C0024, r.reg(1, 0x70));
  TEST_ASSERT_EQUAL_HEX32(0x200, r.reg(1, 0x03));
  TEST_ASSERT_EQUAL_HEX32(0x14028050, r.reg(2, 0x6C));  // not fitted: its bridges stay off, as ENN is common
  int code = 0;
  for (std::int32_t steps = 256; steps >= 1; steps /= 2, ++code) {
    r.settings.set_value(Key::mot_1_usteps, steps);
    r.run(300);
    TEST_ASSERT_EQUAL_HEX32(0x10028053U | static_cast<std::uint32_t>(code) << 24, r.reg(1, 0x6C));
  }
}

// At rest at the run current, for more than the 130 ms of the datasheet and not much more.
void test_tuning() {
  Rig r;
  r.settings.set_value(Key::mot_1_run_ma, 1100);
  r.run(1700);
  r.drivers.drive(1, Coils::kRest);
  std::uint32_t high = 0;
  for (int i = 0; i < 2000; ++i) {
    r.step();
    if (r.motors.coil_ma(1) > 330) {
      ++high;
      TEST_ASSERT_FALSE(r.drivers.ready(1));
    }
  }
  TEST_ASSERT_TRUE(high > 140 && high < 220);
  TEST_ASSERT_TRUE(r.drivers.ready(1));
  // SpreadCycle regulates without it
  Rig s;
  s.settings.set_value(Key::mot_1_run_ma, 1100);
  s.settings.set_value(Key::mot_1_mode, 1);
  s.hold();
  TEST_ASSERT_TRUE(s.peak(1) <= 330);
}

void test_12_v_rises_while_holding() {
  Rig r;
  r.mv = 10700;
  r.settings.set_value(Key::mot_1_run_ma, 600);
  r.hold();
  r.peak(1);
  r.mv = 11200;  // 4.7 %
  r.run(2000);
  TEST_ASSERT_TRUE(r.peak(1) < 330);
  r.mv = 14700;
  r.run(2000);
  TEST_ASSERT_TRUE(r.peak(1) > 500);
  r.run(5000);
  TEST_ASSERT_TRUE(r.peak(1) < 330);
  r.mv = 11000;
  r.run(2000);
  TEST_ASSERT_TRUE(r.peak(1) < 330);
  expect_no_fault(r);
}

void test_a_hold_current_below_the_smallest_step() {
  Rig r;
  r.settings.set_value(Key::mot_1_hold_ma, 33);
  r.run(1700);
  r.drivers.drive(1, Coils::kRest);
  r.run(1000);
  TEST_ASSERT_TRUE(r.peak(1) == 0);
  TEST_ASSERT_FALSE(r.motors.enabled);
  r.drivers.drive(1, Coils::kMove);
  r.run(1000);
  TEST_ASSERT_TRUE(r.drivers.ready(1));
  TEST_ASSERT_TRUE(r.motors.coil_ma(1, true) > 260);
  r.drivers.drive(1, Coils::kRest);
  r.run(1000);
  TEST_ASSERT_FALSE(r.motors.enabled);
  r.settings.set_value(Key::mot_1_hold_ma, 240);  // no setting switches them on (MartinLaza, #348)
  r.run(1000);
  TEST_ASSERT_FALSE(r.motors.enabled);
}

// ---- when the supply and the coils are on

void test_the_supply_follows_the_settings() {
  Rig r(false);
  r.run(2000);
  expect_dead(r);
  TEST_ASSERT_EQUAL_INT(0, r.motors.switched_on);
  r.settings.set_value(Key::mot_2_fitted, 1);
  r.run(1700);
  TEST_ASSERT_TRUE(r.motors.on);
  TEST_ASSERT_TRUE(r.drivers.read(2).known);
  TEST_ASSERT_FALSE(r.drivers.read(1).known);
  r.settings.set_value(Key::mot_2_fitted, 0);
  r.run(5);
  expect_dead(r);
  TEST_ASSERT_FALSE(r.drivers.read(2).known);
  r.settings.set_value(Key::mot_2_fitted, 1);  // the drivers forget first
  r.run(950);
  TEST_ASSERT_FALSE(r.motors.on);
  r.run(100);
  TEST_ASSERT_TRUE(r.motors.on);
  r.run(1000);
  TEST_ASSERT_FALSE(r.drivers.read(2).was_reset);  // the box did it
  expect_no_fault(r);
}

void test_the_coils_never_come_on_by_themselves() {
  Rig r(true, true);
  for (int i = 0; i < 40; ++i) {
    r.run(static_cast<std::uint32_t>(97 * i % 900));
    r.power(i % 3 != 0);
    if (i % 7 == 0) r.settings.set_value(Key::mot_1_fitted, i % 2);
    r.motors.driver[1].trouble = i % 11 == 0 ? Trouble::kAbsent : Trouble::kNone;
    r.motors.signal_reads = i % 13 == 0 ? 2 : 0;
    if (i % 17 == 0) r.drivers.clear();
    TEST_ASSERT_TRUE(r.peak(1) == 0 && r.peak(2) == 0);
    TEST_ASSERT_FALSE(r.motors.enabled);
  }
}

void test_safe_mode() {
  Rig r(true, true, true);
  EXPECT_ERROR(Error::kNotAvailable, r.drivers.drive(1, Coils::kMove));
  r.run(2000);
  expect_dead(r);
  TEST_ASSERT_EQUAL_INT(0, r.motors.reads);
}

void test_stop() {
  Rig r(true, true);
  r.hold(1);
  r.hold(2);
  r.drivers.stop(1);
  r.run(100);
  TEST_ASSERT_TRUE(r.motors.coil_ma(1) == 0);
  TEST_ASSERT_TRUE(r.motors.coil_ma(2) > 200);
  r.drivers.stop();
  TEST_ASSERT_FALSE(r.motors.enabled);  // at once: a restart follows
  r.run(1000);
  TEST_ASSERT_FALSE(r.motors.enabled);
}

// `:52,mot.1.fitted,0#:52,mot.1.fitted,1#` in one packet, as the session does it.
void test_not_fitted_and_fitted_again_at_once() {
  Rig r;
  r.hold();
  r.settings.set_value(Key::mot_1_fitted, 0);
  r.drivers.stop(1);
  r.settings.set_value(Key::mot_1_fitted, 1);
  TEST_ASSERT_FALSE(r.motors.enabled);
  r.run(3000);
  TEST_ASSERT_FALSE(r.motors.enabled);
  TEST_ASSERT_FALSE(r.drivers.ready(1));
}

void test_what_drive_refuses() {
  Rig r;
  EXPECT_ERROR(Error::kNotAvailable, r.drivers.drive(1, Coils::kRest));  // 12 V was not seen yet
  r.run(1700);
  EXPECT_ERROR(Error::kBadParameter, r.drivers.drive(0, Coils::kRest));
  EXPECT_ERROR(Error::kBadParameter, r.drivers.drive(3, Coils::kRest));
  EXPECT_ERROR(Error::kNotAvailable, r.drivers.drive(2, Coils::kRest));
  EXPECT_ERROR(Error::kNone, r.drivers.drive(1, Coils::kRest));
  r.motors.driver[0].shorted = true;
  r.run(1000);
  EXPECT_ERROR(Error::kLatchedFault, r.drivers.drive(1, Coils::kRest));
  EXPECT_ERROR(Error::kNone, r.drivers.drive(1, Coils::kOff));
}

// ---- faults of the supply

void test_a_supply_fault_stays_until_it_is_cleared() {
  Rig r;
  r.hold();
  r.motors.shorted = true;
  std::uint32_t ms = 0;
  for (; r.motors.enabled && ms < 1000; ++ms) {
    TEST_ASSERT_TRUE(r.motors.on);  // ENN goes first
    r.step();
  }
  TEST_ASSERT_TRUE(ms <= 70);
  r.run(5);
  expect_dead(r);
  r.run(300);
  TEST_ASSERT_TRUE(r.drivers.supply_faulty());
  const int before = r.motors.switched_on;
  r.motors.shorted = false;
  r.run(600000);
  expect_dead(r);
  TEST_ASSERT_EQUAL_INT(before, r.motors.switched_on);
  TEST_ASSERT_FALSE(r.drivers.faulty(1));
  r.drivers.clear();
  r.run(1500);
  TEST_ASSERT_TRUE(r.motors.on);
  TEST_ASSERT_TRUE(r.drivers.read(1).known);
  TEST_ASSERT_FALSE(r.motors.enabled);
  expect_no_fault(r);
}

void test_one_low_read_is_no_fault() {
  Rig r;
  r.hold();
  for (int i = 0; i < 50; ++i) {
    r.motors.signal_reads = 1;
    r.run(137);
    TEST_ASSERT_TRUE(r.motors.enabled && r.motors.on);
  }
  expect_no_fault(r);
}

void test_the_expander_does_not_answer() {
  Rig r;
  r.motors.answers = false;
  r.run(2000);
  expect_dead(r);
  r.motors.answers = true;
  r.run(1700);
  TEST_ASSERT_TRUE(r.drivers.read(1).known);
  r.drivers.drive(1, Coils::kRest);
  r.run(1000);
  r.motors.answers = false;  // a fault read that fails tells nothing
  r.run(2000);
  TEST_ASSERT_TRUE(r.motors.enabled);
  expect_no_fault(r);
}

// Every length, at every place between two measurements. The eFuse signals a reverse current while 12 V falls.
// `keep`: so long a driver keeps its registers without current. It holds again after a loss of `most` ms, not after more.
void losses_are_no_fault(int keep, std::uint32_t most) {
  int kept = 0, reset = 0;
  std::uint32_t longest = 0;
  for (const std::uint32_t length : {1U, 3U, 5U, 6U, 20U, 50U, 90U, 100U, 110U, 200U, 300U, 600U, 700U, 710U, 1000U, 2000U}) {
    for (std::uint32_t at = 0; at < 100; ++at) {  // each phase to the measurement of 12 V
      for (const int reads : {0, 1, 2, 5}) {
        Rig r(true, true);
        for (sim::Tmc2209& d : r.motors.driver) d.retain_ms = keep;
        r.hold(1);
        r.hold(2);
        r.run(at);
        r.power(false);
        r.motors.signal_reads = reads;
        r.motors.driver[0].reg[0x01] |= 2;  // drv_err
        std::uint32_t with_current = 0;
        for (std::uint32_t ms = 0; ms < length; ++ms) {
          r.step();
          if (r.motors.enabled) with_current = ms + 1;
        }
        r.power(true);
        r.motors.signal_reads = std::min(r.motors.signal_reads, 1);  // 12 V is above VMOT again
        r.run(4000);
        expect_no_fault(r);
        TEST_ASSERT_FALSE(r.drivers.take_failure());
        TEST_ASSERT_TRUE(r.motors.on && r.drivers.read(1).known && r.drivers.read(2).known);
        // The driver kept its place, and holds again; or it did not, and waits for the next move. While it holds, VMOT
        // lasts for some 5 ms only. If the box switches the coils off within that time, it lasts longer.
        const bool was_reset = r.drivers.read(1).was_reset;
        TEST_ASSERT_EQUAL(!was_reset, r.motors.coil_ma(1) > 200);
        ++(was_reset ? reset : kept);
        TEST_ASSERT_TRUE(was_reset || length <= 5 || (with_current < 5 && length <= most));
        TEST_ASSERT_TRUE(!was_reset || length >= 5);
        if (!was_reset) longest = std::max(longest, length);
      }
    }
  }
  std::printf("registers for %d ms: kept %d, reset %d; kept for %u ms at most\n", keep, kept, reset, static_cast<unsigned>(longest));
  TEST_ASSERT_TRUE(reset > 0 && longest == most);
}
void test_a_loss_of_12_v_is_no_fault() {
  losses_are_no_fault(240, 100);
  losses_are_no_fault(1000, 700);
}

// A weak supply goes away each time the box tries.
void test_a_short_that_takes_12_v_down() {
  Rig r;
  r.hold();
  r.motors.shorted = true;
  int losses = 0;
  for (int i = 0; i < 20000; ++i) {
    if (r.motors.on && r.powered && r.seen) {
      r.run(20);
      r.power(false);
      ++losses;
      r.run(150);
      r.power(true);
    }
    r.step();
  }
  // The first ended a supply that was on for long.
  TEST_ASSERT_EQUAL_INT(4, losses);
  TEST_ASSERT_TRUE(r.drivers.supply_faulty());
  expect_dead(r);
  r.motors.shorted = false;
  r.drivers.clear();
  r.run(2000);
  TEST_ASSERT_TRUE(r.motors.on);
  expect_no_fault(r);
}

void test_losses_apart_do_not_count() {
  Rig r;
  for (int i = 0; i < 10; ++i) {
    r.run(1500);
    r.power(false);
    r.run(200);
    r.power(true);
    r.run(500);
    r.power(false);
    r.run(200);
    r.power(true);
  }
  r.run(1000);
  expect_no_fault(r);
}

// ---- faults of a driver

void test_a_driver_that_does_not_answer() {
  for (const Trouble trouble : {Trouble::kAbsent, Trouble::kBroken, Trouble::kStuck, Trouble::kDeaf}) {
    Rig r(true, true);
    r.motors.driver[0].trouble = trouble;
    r.run(2000);
    TEST_ASSERT_TRUE(r.drivers.faulty(1));
    TEST_ASSERT_TRUE(r.drivers.take_failure());
    TEST_ASSERT_FALSE(r.drivers.take_failure() && trouble != Trouble::kStuck);
    TEST_ASSERT_FALSE(r.drivers.supply_faulty());
    TEST_ASSERT_FALSE(r.drivers.read(1).known);
    TEST_ASSERT_FALSE(r.motors.enabled);
    TEST_ASSERT_EQUAL(trouble == Trouble::kStuck, r.drivers.faulty(2));
    if (trouble == Trouble::kStuck) continue;
    r.drivers.drive(2, Coils::kRest);
    r.run(1000);
    TEST_ASSERT_TRUE(r.drivers.ready(2));
    TEST_ASSERT_TRUE(r.motors.coil_ma(1) == 0);
    r.motors.driver[0].trouble = Trouble::kNone;
    r.run(5000);
    TEST_ASSERT_TRUE(r.drivers.faulty(1));
    r.drivers.clear();
    r.run(1000);
    TEST_ASSERT_TRUE(r.drivers.read(1).known);
    TEST_ASSERT_TRUE(r.drivers.ready(2));
    expect_no_fault(r);
  }
}

void test_noise_before_the_answers() {
  Rig r;
  r.motors.driver[0].trouble = Trouble::kNoise;
  r.hold();
  r.run(5000);
  expect_no_fault(r);
}

void test_a_driver_goes_silent() {
  std::uint32_t longest = 0;
  for (std::uint32_t at = 0; at < 300; at += 7) {
    Rig r(true, true);
    r.hold(1);
    r.run(at);
    r.motors.driver[0].trouble = Trouble::kAbsent;
    std::uint32_t ms = 0;
    for (; !r.drivers.faulty(1) && ms < 2000; ++ms) r.step();
    longest = std::max(longest, ms);
    r.run(3);
    TEST_ASSERT_FALSE(r.motors.enabled);  // it cannot be told to switch off
    r.drivers.drive(2, Coils::kRest);
    r.run(2000);
    TEST_ASSERT_FALSE(r.motors.enabled);
    r.motors.driver[0].trouble = Trouble::kNone;
    r.drivers.clear();
    r.drivers.drive(2, Coils::kRest);
    r.run(2200);
    TEST_ASSERT_TRUE(r.drivers.ready(2));
    TEST_ASSERT_TRUE(r.motors.coil_ma(1) == 0);
  }
  std::printf("a silent driver is found after %u ms at most\n", static_cast<unsigned>(longest));
  TEST_ASSERT_TRUE(longest < 550);
}

// Both motors hold, and driver 1 goes silent. ENN is common, so both lose their current, and only a command brings back
// that of motor 2, also while driver 1 stays silent. `way`: 12 V is there at the clear, or away, or the bus is taken.
void test_the_other_motor_after_a_silent_driver() {
  for (const bool repaired : {false, true}) {
    for (int way = 0; way < 3; ++way) {
      for (std::uint32_t at = 0; at < 300; at += 7) {
        Rig r(true, true);
        r.hold(1);
        r.hold(2);
        r.run(at);
        r.motors.driver[0].trouble = Trouble::kAbsent;
        r.run(1000);
        TEST_ASSERT_TRUE(r.drivers.faulty(1));
        TEST_ASSERT_FALSE(r.motors.enabled);
        EXPECT_ERROR(Error::kLatchedFault, r.drivers.drive(2, Coils::kRest));
        if (repaired) r.motors.driver[0].trouble = Trouble::kNone;
        if (way == 1) {
          r.power(false);
          r.run(at + 1);
        }
        r.saving = way == 2;
        r.drivers.clear();
        r.run(500);
        r.saving = false;
        r.power(true);
        r.peak(1), r.peak(2);
        r.run(3000);
        TEST_ASSERT_TRUE(r.peak(1) == 0 && r.peak(2) == 0);  // nobody asked for it
        TEST_ASSERT_EQUAL(!repaired, r.drivers.faulty(1));
        EXPECT_ERROR(Error::kNone, r.drivers.drive(2, Coils::kRest));
        r.run(1000);
        TEST_ASSERT_TRUE(r.drivers.ready(2));
        TEST_ASSERT_TRUE(r.motors.coil_ma(2) > 200);
        TEST_ASSERT_TRUE(r.peak(1) == 0);
        r.drivers.clear();  // motor 2 keeps its current now
        r.run(3000);
        TEST_ASSERT_TRUE(r.drivers.ready(2));
      }
    }
  }
}

void test_a_command_right_after_the_clear_is_kept() {
  for (std::uint32_t wait = 0; wait < 400; wait += 3) {
    Rig r(true, true);
    r.hold(1);
    r.motors.driver[0].trouble = Trouble::kAbsent;
    r.run(1000);
    r.drivers.clear();
    r.run(wait);
    EXPECT_ERROR(Error::kNone, r.drivers.drive(2, Coils::kRest));
    r.run(2000);
    TEST_ASSERT_TRUE(r.drivers.ready(2));
    TEST_ASSERT_TRUE(r.motors.coil_ma(1) == 0);
  }
}

// Nobody can switch its coils off, so the other motor must not keep them on.
void test_a_silent_driver_that_is_no_longer_fitted() {
  Rig r(true, true);
  r.hold(1);
  r.hold(2);
  r.motors.driver[0].trouble = Trouble::kAbsent;
  r.settings.set_value(Key::mot_1_fitted, 0);
  r.drivers.stop(1);
  r.run(1500);
  TEST_ASSERT_FALSE(r.motors.enabled);
  TEST_ASSERT_TRUE(r.drivers.faulty(1));
  r.drivers.clear();
  r.drivers.drive(2, Coils::kRest);
  r.run(3000);
  TEST_ASSERT_TRUE(r.drivers.ready(2));
  TEST_ASSERT_FALSE(r.drivers.faulty(1));
}

// Two bad answers in a row are none.
void test_a_short_disturbance() {
  Rig r;
  r.hold();
  for (int i = 0; i < 30; ++i) {
    r.motors.driver[0].trouble = Trouble::kBroken;
    r.run(12);
    r.motors.driver[0].trouble = Trouble::kNone;
    r.run(213);
    TEST_ASSERT_TRUE(r.motors.enabled);
  }
  expect_no_fault(r);
}

// A new `mode` is written, its check gets a bad answer, and the old `mode` is wanted again. What the driver has is then not
// known, so the very next look writes GCONF again. A look that trusted the old value would fail and need another one.
void test_the_old_mode_after_a_write_that_was_not_checked() {
  for (const std::int32_t mode : {0, 1}) {
    Rig r;
    r.settings.set_value(Key::mot_1_mode, mode);
    r.hold();
    r.settings.set_value(Key::mot_1_mode, 1 - mode);
    int since = -1;  // transfers since GCONF was written
    r.motors.before_send = [&] {
      if (since >= 0 || r.motors.driver[0].spread() != (mode == 1)) ++since;
      r.motors.driver[0].trouble = since == 0 ? Trouble::kBroken : Trouble::kNone;
      if (since == 0) r.settings.set_value(Key::mot_1_mode, mode);
    };
    for (int ms = 0; since < 1 || r.motors.driver[0].spread() != (mode == 1); ++ms) {
      TEST_ASSERT_TRUE(ms < 1000);
      r.step();
    }
    TEST_ASSERT_TRUE(since < 22);  // 14: one look, which has 21 at most. A failed look before it makes it 32
    r.run(1000);
    TEST_ASSERT_TRUE(r.drivers.ready(1));
    expect_no_fault(r);
  }
}

void test_a_shorted_coil() {
  Rig r(true, true);
  r.motors.driver[0].shorted = true;
  r.run(3000);
  expect_no_fault(r);  // nothing shows while the coils are off
  r.hold(2);
  r.drivers.drive(1, Coils::kRest);
  r.run(1000);
  TEST_ASSERT_TRUE(r.drivers.faulty(1));
  TEST_ASSERT_FALSE(r.drivers.faulty(2));
  TEST_ASSERT_TRUE(r.drivers.ready(2));
  TEST_ASSERT_FALSE(r.motors.driver[0].bridges());
  TEST_ASSERT_TRUE(r.drivers.read(1).known);
  r.drivers.clear();
  r.run(1000);
  expect_no_fault(r);
  TEST_ASSERT_TRUE(r.motors.coil_ma(1) == 0);
  r.motors.driver[0].shorted = false;
  r.drivers.drive(1, Coils::kRest);
  r.run(1000);
  TEST_ASSERT_TRUE(r.drivers.ready(1));
}

void test_the_temperature() {
  Rig r(true, true);
  r.hold();
  for (const int t : {0, 120, 0}) {
    r.motors.driver[0].hot = t;
    r.run(500);
    TEST_ASSERT_EQUAL_INT32(t, r.drivers.read(1).temperature);
    TEST_ASSERT_EQUAL(t != 0, r.drivers.read(1).prewarning);
    TEST_ASSERT_EQUAL_INT32(0, r.drivers.read(2).temperature);
    TEST_ASSERT_TRUE(r.drivers.ready(1));
  }
  for (const int t : {143, 150, 157}) {
    r.motors.driver[0].hot = t;
    r.run(1000);
    TEST_ASSERT_EQUAL_INT32(t, r.drivers.read(1).temperature);
    TEST_ASSERT_TRUE(r.drivers.faulty(1));
    r.drivers.clear();
    r.run(1000);
    TEST_ASSERT_TRUE(r.drivers.faulty(1));  // it is still as hot
    r.motors.driver[0].hot = 0;
    r.run(1000);
    TEST_ASSERT_TRUE(r.drivers.faulty(1));
    r.drivers.clear();
    r.run(1000);
    expect_no_fault(r);
  }
}

// The clear can come in the middle of a look: what that look has read before it is old too.
void test_one_clear_is_enough() {
  int again = 0;
  for (const int what : {0, 1, 2}) {
    for (const int channel : {1, 2}) {
      for (std::uint32_t at = 0; at < 450; ++at) {
        Rig r(true, true);
        r.hold(3 - channel);
        sim::Tmc2209& driver = r.motors.driver[channel - 1];
        if (what == 0) driver.hot = 150;
        if (what == 1) driver.shorted = true, r.drivers.drive(channel, Coils::kRest);
        if (what == 2) driver.trouble = Trouble::kDeaf, driver.reset();
        r.run(700);
        TEST_ASSERT_TRUE(r.drivers.faulty(channel));
        driver.hot = 0;
        driver.shorted = false;
        driver.trouble = Trouble::kNone;
        r.run(at);
        r.drivers.clear();
        r.run(1500);
        if (r.drivers.faulty(channel)) ++again;
        TEST_ASSERT_FALSE(r.drivers.faulty(3 - channel));
        if (r.drivers.faulty(channel)) continue;
        EXPECT_ERROR(Error::kNone, r.drivers.drive(channel, Coils::kRest));
        r.run(1000);
        TEST_ASSERT_TRUE(r.drivers.ready(channel));
      }
    }
  }
  std::printf("the fault came again after %d of 2700 clears\n", again);
  TEST_ASSERT_EQUAL_INT(0, again);
}

void test_a_driver_that_was_reset() {
  Rig r(true, true);
  r.hold(1);
  r.hold(2);
  r.motors.driver[0].position = 500;
  r.run(500);
  TEST_ASSERT_EQUAL_UINT16(500, r.drivers.read(1).position);
  r.motors.driver[0].reset();
  r.peak(1);
  r.run(1000);
  TEST_ASSERT_TRUE(r.peak(1) <= 300);  // no register is written before those that keep the current low
  TEST_ASSERT_TRUE(r.motors.coil_ma(1) == 0);
  TEST_ASSERT_TRUE(r.drivers.ready(2));
  TEST_ASSERT_TRUE(r.drivers.read(1).was_reset);
  TEST_ASSERT_FALSE(r.drivers.read(2).was_reset);
  TEST_ASSERT_EQUAL_UINT16(0, r.drivers.read(1).position);
  TEST_ASSERT_EQUAL_HEX32(0x1C1, r.reg(1, 0x00));  // the current follows VREF, which is at ground, until it has to come on
  expect_no_fault(r);
  r.drivers.clear();
  TEST_ASSERT_FALSE(r.drivers.read(1).was_reset);
}

// The interrupt switches the coils off, and nothing before the next look at the drivers switches them on again.
void test_the_tick_alone_sees_a_loss() {
  Rig r;
  r.hold();
  r.drivers.tick(false);
  TEST_ASSERT_FALSE(r.motors.enabled);
  r.drivers.tick(true);
  TEST_ASSERT_FALSE(r.motors.enabled);
  r.run(150);
  TEST_ASSERT_FALSE(r.motors.enabled);
  r.run(1000);
  TEST_ASSERT_TRUE(r.drivers.ready(1));
  TEST_ASSERT_FALSE(r.drivers.read(1).was_reset);
}

void test_a_save_keeps_the_bus() {
  Rig r;
  r.hold();
  r.saving = true;
  r.run(1200);
  TEST_ASSERT_TRUE(r.motors.enabled);
  r.motors.shorted = true;
  r.saving = false;
  r.run(400);
  TEST_ASSERT_TRUE(r.drivers.supply_faulty());
}

// ---- 12 V goes away, or one measurement fails, while registers are written

enum class Loss { kOneBadRead, kReal1Ms, kReal2Ms };
constexpr Loss kEveryLoss[] = {Loss::kOneBadRead, Loss::kReal1Ms, Loss::kReal2Ms};

void lose(Rig& r, Loss loss) {
  if (loss == Loss::kOneBadRead) {
    r.notch = true;
    r.step();
    return;
  }
  r.power(false);
  r.run(loss == Loss::kReal1Ms ? 1 : 2);
  r.power(true);
}

void test_a_loss_while_the_run_current_is_written() {
  for (const Loss loss : kEveryLoss) {
    for (std::uint32_t at = 0; at < 120; ++at) {
      Rig r(true, true);
      r.settings.set_value(Key::mot_1_mode, 1);
      r.run(1700);
      r.settings.set_value(Key::mot_1_run_ma, 1100);
      r.run(at);
      lose(r, loss);
      r.run(20);
      r.settings.set_value(Key::mot_1_run_ma, 300);
      r.run(1000);
      r.drivers.drive(1, Coils::kMove);
      r.run(1000);
      TEST_ASSERT_TRUE(r.drivers.ready(1));
      TEST_ASSERT_TRUE(r.motors.coil_ma(1, true) > 260 && r.motors.coil_ma(1, true) <= 300);
      expect_no_fault(r);
    }
  }
}

void test_a_loss_while_the_coils_are_switched_on() {
  for (const Loss loss : kEveryLoss) {
    for (std::uint32_t at = 0; at < 120; ++at) {
      Rig r(true, true);
      r.hold(2);
      r.drivers.drive(1, Coils::kRest);
      r.run(at);
      r.drivers.stop(1);
      lose(r, loss);
      r.run(3000);
      TEST_ASSERT_TRUE(r.motors.coil_ma(1) == 0);
      TEST_ASSERT_FALSE(r.motors.driver[0].bridges());
      expect_no_fault(r);
    }
  }
}

void test_a_loss_while_the_coils_are_switched_off() {
  int kept = 0;
  for (const Loss loss : kEveryLoss) {
    for (std::uint32_t at = 0; at < 120; ++at) {
      Rig r(true, true);
      r.settings.set_value(Key::mot_1_mode, 1);
      r.settings.set_value(Key::mot_2_mode, 1);
      r.hold(1);
      r.hold(2);
      r.drivers.stop(1);
      r.run(at);
      lose(r, loss);
      r.run(10);
      while (r.drivers.drive(1, Coils::kRest) == Error::kNotAvailable) r.step();  // 12 V measured during the loss
      r.run(2000);
      // Measured at the wrong moment, the loss keeps the supply off for 100 ms, and the driver forgets everything.
      const bool was_reset = r.drivers.read(1).was_reset;
      TEST_ASSERT_TRUE(!was_reset || loss != Loss::kOneBadRead);
      TEST_ASSERT_EQUAL(!was_reset, r.drivers.ready(1));
      TEST_ASSERT_EQUAL(!was_reset, r.motors.coil_ma(1) > 200);
      kept += was_reset ? 0 : 1;
      expect_no_fault(r);
    }
  }
  TEST_ASSERT_TRUE(kept > 350);  // of 360
}

// Settings, commands and losses in any order, a few milliseconds apart. Then the drivers have what the settings say.
void test_random_sequences_with_losses() {
  std::uint32_t seed = 346;
  const auto pick = [&seed](std::uint32_t below) {
    seed = seed * 1664525U + 1013904223U;
    return (seed >> 8) % below;
  };
  constexpr Key kRun[] = {Key::mot_1_run_ma, Key::mot_2_run_ma}, kHold[] = {Key::mot_1_hold_ma, Key::mot_2_hold_ma};
  constexpr Key kMode[] = {Key::mot_1_mode, Key::mot_2_mode}, kSteps[] = {Key::mot_1_usteps, Key::mot_2_usteps};
  constexpr std::int32_t kRuns[] = {300, 500, 800, 1100}, kHolds[] = {0, 100, 240, 300};
  int on = 0, off = 0;
  for (int sequence = 0; sequence < 1500; ++sequence) {
    Rig r(true, true);
    Coils asked[2] = {Coils::kOff, Coils::kOff};
    const auto settled = [&] {  // off at rest is off for good
      for (int c = 0; c < 2; ++c) {
        if (asked[c] == Coils::kRest && r.settings.value(kHold[c]) < 34) asked[c] = Coils::kOff;
      }
    };
    r.run(1200 + pick(200));
    for (int round = 0; round < 3; ++round) {
      std::int32_t highest[2] = {r.settings.value(kRun[0]), r.settings.value(kRun[1])};
      r.peak(1), r.peak(2);
      int losses = 0;  // the third in a row would be a fault of the supply
      for (int i = 0; i < 12; ++i) {
        const std::uint32_t n = pick(2);
        switch (pick(8)) {
          case 0:
          case 1: {
            const std::int32_t run = kRuns[pick(4)];
            r.settings.set_value(kRun[n], run);
            highest[n] = std::max(highest[n], run);
            break;
          }
          case 2:
            r.settings.set_value(kHold[n], kHolds[pick(4)]);
            r.drivers.settle();
            settled();
            break;
          case 3: r.settings.set_value(kMode[n], static_cast<std::int32_t>(pick(2))); break;
          case 4: r.settings.set_value(kSteps[n], 1 << pick(9)); break;
          case 5: {
            const Coils coils = pick(2) != 0 ? Coils::kRest : Coils::kMove;
            if (r.drivers.drive(static_cast<int>(n) + 1, coils) == Error::kNone) asked[n] = coils;
            break;
          }
          case 6:
            r.drivers.stop(static_cast<int>(n) + 1);
            asked[n] = Coils::kOff;
            break;
          default:
            if (++losses <= 2) lose(r, kEveryLoss[pick(3)]), settled();
        }
        const std::uint32_t ms = pick(40);
        r.run(ms);
        if (ms > 0) settled();
      }
      r.run(2500);
      expect_no_fault(r);
      for (int c = 0; c < 2; ++c) {
        TEST_ASSERT_TRUE(r.peak(c + 1) <= highest[c]);
        if (r.drivers.read(c + 1).was_reset) continue;
        const std::int32_t run = r.settings.value(kRun[c]), hold = r.settings.value(kHold[c]);
        const bool wanted = asked[c] == Coils::kMove || (asked[c] == Coils::kRest && hold >= 34);
        ++(wanted ? on : off);
        TEST_ASSERT_EQUAL(wanted, r.motors.enabled && r.motors.driver[c].bridges());
        TEST_ASSERT_EQUAL(wanted, r.drivers.ready(c + 1));
        const std::uint32_t current = r.reg(c + 1, 0x10);
        TEST_ASSERT_EQUAL_UINT32(tmc::run_step(run), current >> 8 & 31);
        const int still = asked[c] == Coils::kMove ? tmc::run_step(run) : std::max(0, tmc::hold_step(hold));
        TEST_ASSERT_EQUAL_UINT32(still, current & 31);
        TEST_ASSERT_EQUAL(r.settings.value(kMode[c]) != 0, r.motors.driver[c].spread());
        TEST_ASSERT_EQUAL_INT32(r.settings.value(kSteps[c]), 256 >> (r.reg(c + 1, 0x6C) >> 24 & 15));
      }
      r.drivers.clear();  // `was_reset`, whose coils are off
      for (int c = 0; c < 2; ++c) r.drivers.stop(c + 1), asked[c] = Coils::kOff;
    }
  }
  std::printf("coils on %d times, off %d times\n", on, off);
  TEST_ASSERT_TRUE(on > 1000 && off > 1000);
}

// ---- the row of three losses

// The supply comes on, and 12 V goes away after `ms`.
void quick_loss(Rig& r, std::uint32_t ms = 500) {
  r.run(ms);
  r.power(false);
  r.run(200);
  r.power(true);
}

void test_a_supply_that_stays_on_ends_the_row() {
  Rig r;
  r.run(10000);
  for (int i = 0; i < 3; ++i) quick_loss(r);  // the first ended a supply that was on for long
  r.run(600000);
  expect_no_fault(r);
  r.settings.set_value(Key::mot_1_fitted, 0);
  r.run(60000);
  r.settings.set_value(Key::mot_1_fitted, 1);
  quick_loss(r);
  r.run(100);
  expect_no_fault(r);
  quick_loss(r);
  r.run(100);
  expect_no_fault(r);
  quick_loss(r);  // the third of a new row
  r.run(100);
  TEST_ASSERT_TRUE(r.drivers.supply_faulty());
}

// Switched off by the setting before the 1 s: that says nothing about the supply, so the row goes on.
void test_not_fitted_before_1_s_keeps_the_row() {
  for (const std::uint32_t on : {500U, 1500U}) {
    Rig r;
    r.run(10000);
    for (int i = 0; i < 3; ++i) quick_loss(r);
    r.run(on);
    r.settings.set_value(Key::mot_1_fitted, 0);
    r.run(5000);
    r.settings.set_value(Key::mot_1_fitted, 1);
    r.run(400);
    quick_loss(r, 300);
    r.run(100);
    TEST_ASSERT_EQUAL(on < 1000, r.drivers.supply_faulty());
  }
}

// Nor does a loss count that comes while the supply is off.
void test_losses_while_the_supply_is_off() {
  Rig r;
  r.run(10000);
  for (int i = 0; i < 3; ++i) quick_loss(r);
  r.settings.set_value(Key::mot_1_fitted, 0);
  for (int i = 0; i < 5; ++i) quick_loss(r);
  r.run(1000);
  r.settings.set_value(Key::mot_1_fitted, 1);
  r.run(100);
  expect_no_fault(r);
  r.run(300);
  quick_loss(r, 300);  // the third
  r.run(100);
  TEST_ASSERT_TRUE(r.drivers.supply_faulty());
}

// ---- a short of the supply and a silent driver, also while a save keeps the I2C bus

constexpr std::uint32_t kNoSave = 0, kOneSave = 1, kManySaves = 2;

// One millisecond. A save of 400 ms begins at 0; the next ones follow with one free millisecond between.
void step_with_saves(Rig& r, std::uint32_t saves, std::uint32_t ms) {
  r.saving = (saves == kOneSave && ms < 400) || (saves == kManySaves && ms < 4000 && ms % 403 >= 3);
  r.step();
}

// `error_bit`: driver 1 also reports an error when its supply collapses.
void test_a_short_of_the_supply_is_no_fault_of_a_driver() {
  for (const std::uint32_t saves : {kNoSave, kOneSave, kManySaves}) {
    std::uint32_t longest = 0;
    for (const int holding : {0, 1, 2}) {
      for (const bool error_bit : {false, true}) {
        for (std::uint32_t at = 0; at < 200; ++at) {
          Rig r(true, true);
          r.run(1700);
          for (int i = 1; i <= holding; ++i) r.hold(i);
          r.run(at);
          std::uint32_t ms = 0;
          for (; ms < 7; ++ms) step_with_saves(r, saves, ms);
          r.motors.shorted = true;
          if (error_bit) r.motors.driver[0].reg[0x01] |= 2;
          const std::uint32_t from = ms;
          for (; ms < 5000; ++ms) {
            step_with_saves(r, saves, ms);
            TEST_ASSERT_FALSE(r.drivers.faulty(1) || r.drivers.faulty(2));
            if (!r.drivers.supply_faulty()) longest = std::max(longest, ms - from);
          }
          TEST_ASSERT_TRUE(r.drivers.supply_faulty());
          TEST_ASSERT_FALSE(r.drivers.take_failure());
          expect_dead(r);
          r.motors.shorted = false;
          r.drivers.clear();
          r.run(1000);
          expect_no_fault(r);
          TEST_ASSERT_TRUE(r.drivers.read(1).known && r.drivers.read(2).known);
        }
      }
    }
    std::printf("saves %u: fault 8 after %u ms at most\n", static_cast<unsigned>(saves), static_cast<unsigned>(longest + 1));
  }
}

// A silent driver is still reported, with one save, with one after the other, and when the I/O expander does not answer.
void test_a_silent_driver_is_reported_during_saves() {
  for (const bool answers : {true, false}) {
    for (const std::uint32_t saves : {kNoSave, kOneSave, kManySaves}) {
      std::uint32_t coils = 0, fault = 0;
      for (std::uint32_t at = 0; at < 200; ++at) {
        Rig r(true, true);
        r.hold(1);
        r.hold(2);
        r.run(at);
        std::uint32_t ms = 0;
        for (; ms < 7; ++ms) step_with_saves(r, saves, ms);
        r.motors.driver[0].trouble = Trouble::kAbsent;
        r.motors.answers = answers;
        const std::uint32_t from = ms;
        for (; ms < 5000; ++ms) {
          step_with_saves(r, saves, ms);
          if (r.motors.enabled) coils = std::max(coils, ms - from + 1);
          if (!r.drivers.faulty(1)) fault = std::max(fault, ms - from + 1);
        }
        TEST_ASSERT_TRUE(r.drivers.faulty(1));
        TEST_ASSERT_FALSE(r.drivers.faulty(2) || r.drivers.supply_faulty());
      }
      std::printf("expander %d, saves %u: coils off after %u ms, reported after %u ms at most\n", answers,
                  static_cast<unsigned>(saves), static_cast<unsigned>(coils), static_cast<unsigned>(fault));
      TEST_ASSERT_TRUE(fault <= coils + (saves == kManySaves ? 850 : 80));
    }
  }
}

// PROTOCOL: until the fault is cleared, commands to either motor are refused, also after the supply was off.
void test_a_silent_driver_locks_both_until_the_clear() {
  Rig r(true, true);
  r.hold(1);
  r.motors.driver[0].trouble = Trouble::kAbsent;
  r.run(1000);
  r.settings.set_value(Key::mot_1_fitted, 0);
  r.settings.set_value(Key::mot_2_fitted, 0);
  r.run(1000);
  r.settings.set_value(Key::mot_2_fitted, 1);
  r.run(1000);
  TEST_ASSERT_TRUE(r.drivers.faulty(1));
  EXPECT_ERROR(Error::kLatchedFault, r.drivers.drive(2, Coils::kRest));
  r.drivers.clear();
  EXPECT_ERROR(Error::kNone, r.drivers.drive(2, Coils::kRest));
  r.run(1000);
  TEST_ASSERT_TRUE(r.drivers.ready(2));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_the_current_steps);
  RUN_TEST(test_the_coils_never_carry_more_than_the_settings);
  RUN_TEST(test_the_mode);
  RUN_TEST(test_the_registers);
  RUN_TEST(test_tuning);
  RUN_TEST(test_12_v_rises_while_holding);
  RUN_TEST(test_a_hold_current_below_the_smallest_step);
  RUN_TEST(test_the_supply_follows_the_settings);
  RUN_TEST(test_the_coils_never_come_on_by_themselves);
  RUN_TEST(test_safe_mode);
  RUN_TEST(test_stop);
  RUN_TEST(test_not_fitted_and_fitted_again_at_once);
  RUN_TEST(test_what_drive_refuses);
  RUN_TEST(test_a_supply_fault_stays_until_it_is_cleared);
  RUN_TEST(test_one_low_read_is_no_fault);
  RUN_TEST(test_the_expander_does_not_answer);
  RUN_TEST(test_a_loss_of_12_v_is_no_fault);
  RUN_TEST(test_a_short_that_takes_12_v_down);
  RUN_TEST(test_losses_apart_do_not_count);
  RUN_TEST(test_a_driver_that_does_not_answer);
  RUN_TEST(test_noise_before_the_answers);
  RUN_TEST(test_a_driver_goes_silent);
  RUN_TEST(test_the_other_motor_after_a_silent_driver);
  RUN_TEST(test_a_command_right_after_the_clear_is_kept);
  RUN_TEST(test_a_silent_driver_that_is_no_longer_fitted);
  RUN_TEST(test_a_short_disturbance);
  RUN_TEST(test_the_old_mode_after_a_write_that_was_not_checked);
  RUN_TEST(test_a_shorted_coil);
  RUN_TEST(test_the_temperature);
  RUN_TEST(test_one_clear_is_enough);
  RUN_TEST(test_a_driver_that_was_reset);
  RUN_TEST(test_the_tick_alone_sees_a_loss);
  RUN_TEST(test_a_save_keeps_the_bus);
  RUN_TEST(test_a_loss_while_the_run_current_is_written);
  RUN_TEST(test_a_loss_while_the_coils_are_switched_on);
  RUN_TEST(test_a_loss_while_the_coils_are_switched_off);
  RUN_TEST(test_random_sequences_with_losses);
  RUN_TEST(test_a_supply_that_stays_on_ends_the_row);
  RUN_TEST(test_not_fitted_before_1_s_keeps_the_row);
  RUN_TEST(test_losses_while_the_supply_is_off);
  RUN_TEST(test_a_short_of_the_supply_is_no_fault_of_a_driver);
  RUN_TEST(test_a_silent_driver_is_reported_during_saves);
  RUN_TEST(test_a_silent_driver_locks_both_until_the_clear);
  return UNITY_END();
}
