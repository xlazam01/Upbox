// SPDX-License-Identifier: GPL-3.0-or-later
// The supply that the light and the servo share, its fault, and the test of the servo (FW-38, FW-42, FW-43).
#include <unity.h>

#include "../support/fake_input.h"
#include "../support/fake_light.h"
#include "../support/fake_mcu.h"
#include "../support/fake_servo.h"

using namespace upbox;
using Error = protocol::Error;
using Test = FlatPanel::Test;

void setUp() {}
void tearDown() {}

// The input as the box sees it: measured every 100 ms, so a loss of 12 V shows that late.
struct Rig {
  Settings settings;
  FakeLight sink;
  FakePanelSupply supply;
  FakeServo servo;
  FakeInput input;
  FakeMcu mcu;
  LightOutput light{sink, settings, input, mcu};
  FlatPanel panel{supply, servo, light, settings, input};
  bool powered = true;  // 12 V is there
  bool seen = true;     // for the box
  bool pin2 = false;
  bool saving = false;
  std::uint32_t now = 0xFFFFF000;  // the clock wraps in every test

  explicit Rig(bool safe = false) {
    settings.set_value(Key::fp_fitted, 1);
    servo.supply = &pin2;
    light.start(safe);
    panel.start(safe);
    run(5);
  }
  void step() {
    if (!saving && now % 100 == 0) {
      seen = powered;
      input.sample.bus = powered ? 9600 : 0;
      input.sample.at_ms = now;
    }
    sink.rail = powered ? 12000 : 0;
    pin2 = powered && !supply.tripping && (supply.on || sink.on);
    light.tick(seen);
    panel.regulate(now, seen);
    if (!light.poll(now, !saving && !panel.on_bus())) panel.poll(now, !saving);
    ++now;
  }
  void run(std::uint32_t ms) {
    for (; ms > 0; --ms) step();
  }
  Test test() const { return panel.read().test; }
  Error ping(std::int32_t pings) { return panel.test(pings, seen); }
  std::uint32_t until(Test wanted, std::uint32_t limit) {
    std::uint32_t ms = 0;
    for (; ms < limit && test() != wanted; ++ms) step();
    return ms;
  }
};

#define EXPECT_ERROR(expected, actual) TEST_ASSERT_EQUAL(static_cast<int>(expected), static_cast<int>(actual))
#define EXPECT_TEST(expected, rig) TEST_ASSERT_EQUAL(static_cast<int>(expected), static_cast<int>((rig).test()))

void expect_no_fault(const Rig& r) {
  TEST_ASSERT_FALSE(r.panel.supply_faulty());
  TEST_ASSERT_FALSE(r.panel.servo_faulty());
  TEST_ASSERT_FALSE(r.light.faulty());
}

void test_nothing_starts_by_itself() {
  Rig r;
  r.run(60000);
  TEST_ASSERT_EQUAL(0, r.supply.switches);
  TEST_ASSERT_EQUAL(0, r.supply.reads);
  TEST_ASSERT_EQUAL_size_t(0, r.servo.sent.size());
}

void test_a_thousand_pings() {
  Rig r;
  EXPECT_ERROR(Error::kNone, r.ping(1000));
  EXPECT_ERROR(Error::kBusy, r.ping(1));
  r.run(990);
  TEST_ASSERT_TRUE(r.supply.on);
  TEST_ASSERT_EQUAL_size_t(0, r.servo.sent.size());  // it starts up
  TEST_ASSERT_TRUE(r.until(Test::kDone, 20000) < 8000);
  const FlatPanel::Reading s = r.panel.read();
  TEST_ASSERT_EQUAL_INT32(1000, s.sent);
  TEST_ASSERT_EQUAL_INT32(1000, s.answered);
  TEST_ASSERT_TRUE(s.known);
  TEST_ASSERT_EQUAL_HEX8(0, s.status);
  r.run(5);
  TEST_ASSERT_FALSE(r.supply.on);
  r.run(60000);
  TEST_ASSERT_EQUAL_size_t(1000, r.servo.sent.size());
  expect_no_fault(r);
}

// While the light is off nobody sees LED- touch ground, so the supply for the servo must not stay (#354, point 5).
void test_the_supply_goes_off_after_every_end_of_a_test() {
  std::uint32_t longest = 0;
  for (int way = 0; way < 7; ++way) {
    Rig r;
    if (way == 1) r.servo.there = false;
    r.ping(way == 6 ? 1 : 1000);
    std::uint32_t on = 0, off = 0;  // the supply was on so long, and still after the end of the test
    for (std::uint32_t ms = 0; ms < 300000 && (r.test() == Test::kRunning || r.supply.on); ++ms) {
      if (way == 2 && r.servo.sent.size() % 3 == 0) r.servo.lose = 2;  // never three in a row
      if (ms == 3000) {
        if (way == 3) r.settings.set_value(Key::fp_fitted, 0);
        if (way == 4) r.powered = false;
        if (way == 5) r.supply.tripping = true;
      }
      r.step();
      if (r.supply.on) ++on;
      if (r.supply.on && r.test() != Test::kRunning) ++off;
    }
    char text[60];
    std::snprintf(text, sizeof text, "way %d: on %u ms, %u ms after the end", way, unsigned(on), unsigned(off));
    TEST_MESSAGE(text);
    TEST_ASSERT_TRUE_MESSAGE(on > 900 && !r.supply.on && off <= 5, text);
    if (on > longest) longest = on;
    r.run(5000);
    TEST_ASSERT_FALSE(r.supply.on);
  }
  TEST_ASSERT_TRUE(longest <= 8010);
}

void test_lost_answers_are_counted() {
  Rig r;
  r.servo.lose = 2;
  r.ping(10);
  r.until(Test::kDone, 5000);
  TEST_ASSERT_EQUAL_INT32(12, r.panel.read().sent);
  TEST_ASSERT_EQUAL_INT32(10, r.panel.read().answered);
  expect_no_fault(r);
}

void test_bad_commands() {
  Rig r;
  EXPECT_ERROR(Error::kBadParameter, r.ping(0));
  EXPECT_ERROR(Error::kBadParameter, r.ping(-1));
  EXPECT_ERROR(Error::kBadParameter, r.ping(1001));
  EXPECT_ERROR(Error::kNotAvailable, r.panel.test(1, false));
  r.settings.set_value(Key::fp_fitted, 0);
  EXPECT_ERROR(Error::kNotAvailable, r.ping(1));
  Rig s(true);
  EXPECT_ERROR(Error::kNotAvailable, s.ping(1));
  s.run(2000);
  TEST_ASSERT_EQUAL(0, s.supply.switches);
}

void test_a_silent_servo_is_a_fault() {
  Rig r;
  r.servo.there = false;
  r.ping(1000);
  TEST_ASSERT_TRUE(r.until(Test::kSilent, 5000) < 1700);
  TEST_ASSERT_TRUE(r.panel.servo_faulty());
  TEST_ASSERT_FALSE(r.panel.supply_faulty());
  r.run(60000);
  TEST_ASSERT_EQUAL_size_t(3, r.servo.sent.size());
  TEST_ASSERT_FALSE(r.supply.on);
  EXPECT_ERROR(Error::kLatchedFault, r.ping(1));
  r.servo.there = true;
  r.panel.clear();
  TEST_ASSERT_FALSE(r.panel.servo_faulty());
  r.run(5000);
  TEST_ASSERT_EQUAL_size_t(3, r.servo.sent.size());  // the clear alone sends nothing
  EXPECT_ERROR(Error::kNone, r.ping(1));
  r.until(Test::kDone, 5000);
  EXPECT_TEST(Test::kDone, r);
}

// After the third unanswered packet only `:86#` or a restart allows new tries, a loss of 12 V does not (FW-43).
void test_a_loss_of_12_v_does_not_end_the_fault_of_the_servo() {
  Rig r;
  r.servo.there = false;
  r.ping(1000);
  r.until(Test::kSilent, 5000);
  r.powered = false;
  r.run(3000);
  r.powered = r.servo.there = true;
  r.run(3000);
  TEST_ASSERT_TRUE(r.panel.servo_faulty());
  EXPECT_ERROR(Error::kLatchedFault, r.ping(1));
  r.run(5000);
  TEST_ASSERT_EQUAL_size_t(3, r.servo.sent.size());
  r.panel.clear();
  EXPECT_ERROR(Error::kNone, r.ping(1));
  r.until(Test::kDone, 3000);
  EXPECT_TEST(Test::kDone, r);
}

// Before the third one it gives three new tries.
void test_a_loss_of_12_v_ends_the_count_before_the_fault() {
  Rig r;
  r.servo.there = false;
  r.ping(1000);
  while (r.servo.sent.size() < 2) r.step();
  r.run(20);
  r.powered = false;
  r.run(3000);
  r.powered = true;
  r.run(1000);
  expect_no_fault(r);
  EXPECT_ERROR(Error::kNone, r.ping(1));
  r.until(Test::kSilent, 5000);
  TEST_ASSERT_EQUAL_INT32(3, r.panel.read().sent);
}

// `fp.fitted` 0 and 1 and a new test in one packet, right after a ping went out: its answer is none for the new test.
void test_an_answer_counts_only_for_its_own_test() {
  for (const std::int32_t pings : {1, 5}) {
    Rig r;
    r.ping(1000);
    while (r.servo.sent.size() < 7) r.step();
    r.panel.stop();
    EXPECT_ERROR(Error::kNone, r.ping(pings));
    for (int ms = 0; ms < 3000; ++ms) {
      r.step();
      TEST_ASSERT_LESS_OR_EQUAL_INT32(r.panel.read().sent, r.panel.read().answered);
    }
    EXPECT_TEST(Test::kDone, r);
    TEST_ASSERT_EQUAL_INT32(pings, r.panel.read().sent);
    TEST_ASSERT_EQUAL_size_t(static_cast<std::size_t>(7 + pings), r.servo.sent.size());
    expect_no_fault(r);
  }
}

// Whatever a Host sends in every millisecond, with the light keeping the supply on: no more than three packets per second.
void test_a_host_in_a_loop_does_not_get_around_the_limit() {
  for (int way = 0; way < 4; ++way) {
    Rig r;
    r.servo.there = false;
    r.light.set(100, true);
    for (int ms = 0; ms < 60000; ++ms) {
      if (way == 1 || way == 3) r.panel.stop();  // `fp.fitted` 0 and 1 in one packet
      if (way >= 2) r.panel.clear();
      r.ping(1);
      r.step();
    }
    TEST_ASSERT_TRUE(r.servo.sent.size() >= 1);
    TEST_ASSERT_LESS_OR_EQUAL(way < 2 ? 3 : 3 * 60, r.servo.sent.size());
  }
}

void test_an_error_of_the_servo_is_a_fault() {
  Rig r;
  r.servo.status = 0x20;
  r.ping(5);
  r.until(Test::kDone, 5000);
  EXPECT_TEST(Test::kDone, r);
  TEST_ASSERT_TRUE(r.panel.servo_faulty());
  TEST_ASSERT_EQUAL_HEX8(0x20, r.panel.read().status);
  EXPECT_ERROR(Error::kLatchedFault, r.ping(1));
  r.panel.clear();
  expect_no_fault(r);
}

void test_the_supply_without_a_cover() {
  Rig r;
  r.ping(1000);
  r.run(1500);
  TEST_ASSERT_TRUE(r.supply.on);
  r.settings.set_value(Key::fp_fitted, 0);
  r.run(5);
  TEST_ASSERT_FALSE(r.supply.on);
  EXPECT_TEST(Test::kBroken, r);
  const std::size_t sent = r.servo.sent.size();
  r.run(5000);
  TEST_ASSERT_EQUAL_size_t(sent, r.servo.sent.size());
  r.settings.set_value(Key::fp_fitted, 1);
  r.run(5000);
  TEST_ASSERT_FALSE(r.supply.on);
  expect_no_fault(r);
}

// 12 V goes away for 1 ms to 2 s, at many moments between two measurements of the input.
// The eFuse signals meanwhile, because of the reverse current.
void test_a_loss_of_12_v_is_no_fault() {
  for (const std::uint32_t gap : {1, 5, 20, 90, 150, 300, 2000}) {
    for (std::uint32_t phase = 0; phase < 110; phase += 7) {
      Rig r;
      r.ping(1000);
      r.run(1500 + phase);
      r.powered = r.seen = false;  // HSWAP_PGD shows the end of it
      if (phase % 2 == 0) r.seen = true;  // or the measurement alone
      r.supply.tripping = true;
      r.run(gap);
      r.supply.tripping = false;
      r.powered = true;
      r.seen = false;
      r.run(1);
      r.seen = true;
      r.run(3000);
      expect_no_fault(r);
      EXPECT_TEST(Test::kBroken, r);
      TEST_ASSERT_FALSE(r.supply.on);
      EXPECT_ERROR(Error::kNone, r.ping(1));
      r.until(Test::kDone, 3000);
      EXPECT_TEST(Test::kDone, r);
    }
  }
}

void test_no_verdict_while_a_save_keeps_the_bus() {
  Rig r;
  r.servo.there = false;
  r.ping(5);
  r.run(1010);
  r.saving = true;
  r.run(3000);
  TEST_ASSERT_EQUAL_size_t(3, r.servo.sent.size());
  EXPECT_TEST(Test::kRunning, r);
  r.saving = false;
  r.run(150);
  EXPECT_TEST(Test::kSilent, r);
}

void test_an_efuse_fault_switches_both_off() {
  for (const bool with_light : {false, true}) {
    Rig r;
    if (with_light) r.light.set(100, true);
    r.ping(1000);
    r.run(1500);
    TEST_ASSERT_TRUE(r.supply.on);
    TEST_ASSERT_EQUAL(with_light, r.sink.on);
    const int switches = r.supply.switches;
    r.supply.tripping = true;
    r.run(110);
    r.supply.tripping = false;  // the eFuse tries again by itself
    TEST_ASSERT_EQUAL(switches + 1, r.supply.switches);
    TEST_ASSERT_FALSE(r.supply.on);
    TEST_ASSERT_FALSE(r.sink.on);
    r.run(300);
    TEST_ASSERT_TRUE(r.panel.supply_faulty());
    TEST_ASSERT_FALSE(r.panel.servo_faulty());
    TEST_ASSERT_FALSE(r.light.faulty());
    EXPECT_ERROR(Error::kLatchedFault, r.ping(1));
    EXPECT_ERROR(Error::kLatchedFault, r.light.set(100, true));
    EXPECT_ERROR(Error::kNone, r.light.set(0, true));
    r.run(60000);
    TEST_ASSERT_FALSE(r.supply.on || r.sink.on);
    r.light.clear();
    r.panel.clear();
    r.run(2000);
    TEST_ASSERT_FALSE(r.supply.on || r.sink.on);  // the clear switches nothing on
    expect_no_fault(r);
    EXPECT_ERROR(Error::kNone, r.light.set(100, true));
    EXPECT_ERROR(Error::kNone, r.ping(1));
    r.until(Test::kDone, 3000);
    EXPECT_TEST(Test::kDone, r);
    TEST_ASSERT_EQUAL_INT32(100, r.light.read().actual);
  }
}

void test_the_efuse_is_watched_for_the_light_alone() {
  Rig r;
  r.light.set(100, true);
  r.run(500);
  TEST_ASSERT_FALSE(r.supply.on);
  TEST_ASSERT_TRUE(r.supply.reads > 5);
  r.supply.tripping = true;
  r.run(400);
  TEST_ASSERT_TRUE(r.panel.supply_faulty());
  TEST_ASSERT_FALSE(r.sink.on);
}

void test_one_signal_of_the_efuse_is_none() {
  Rig r;
  r.servo.supply = nullptr;  // it answers all the time
  r.ping(1000);
  r.run(1510);  // no read is under way now
  for (int i = 0; i < 20; ++i) {
    r.supply.tripping = true;
    const int reads = r.supply.reads;
    for (int ms = 0; ms < 100 && r.supply.reads == reads; ++ms) r.step();
    r.step();
    r.supply.tripping = false;
    r.run(60);
  }
  TEST_ASSERT_TRUE(r.supply.on);
  TEST_ASSERT_FALSE(r.panel.supply_faulty());
}

// LED- on GND: no sink limits the current of the LEDs, so the servo has to give the supply up too.
void test_a_grounded_panel_takes_the_supply_from_the_servo() {
  Rig r;
  r.light.set(100, true);
  r.ping(1000);
  r.run(1500);
  r.sink.wire = FakeLight::Wire::kGround;
  r.run(15);
  TEST_ASSERT_FALSE(r.supply.on || r.sink.on);
  EXPECT_TEST(Test::kBroken, r);
  r.run(2000);
  TEST_ASSERT_TRUE(r.light.faulty());
  TEST_ASSERT_FALSE(r.panel.supply_faulty() || r.panel.servo_faulty());
  EXPECT_ERROR(Error::kLatchedFault, r.ping(1));
  r.light.clear();
  EXPECT_ERROR(Error::kNone, r.ping(1));
}

void test_a_shorted_panel_leaves_the_servo_alone() {
  Rig r;
  r.light.set(100, true);
  r.run(500);
  r.sink.wire = FakeLight::Wire::kShorted;
  r.run(500);
  TEST_ASSERT_TRUE(r.light.faulty());
  EXPECT_ERROR(Error::kNone, r.ping(1));
  r.until(Test::kDone, 3000);
  EXPECT_TEST(Test::kDone, r);
}

void test_the_light_and_the_servo_do_not_switch_each_other() {
  Rig r;
  r.light.set(100, true);
  r.run(500);
  TEST_ASSERT_EQUAL_INT32(100, r.light.read().actual);
  r.ping(10);
  for (int ms = 0; ms < 3000; ++ms) {
    r.step();
    TEST_ASSERT_EQUAL_INT32(100, r.light.read().actual);
  }
  TEST_ASSERT_FALSE(r.supply.on);
  r.ping(1000);
  r.run(1500);
  r.light.set(0, true);
  r.run(100);
  TEST_ASSERT_TRUE(r.supply.on);
  TEST_ASSERT_FALSE(r.sink.on);
  r.until(Test::kDone, 10000);
  EXPECT_TEST(Test::kDone, r);
}

void test_an_expander_that_does_not_answer() {
  Rig r;
  r.supply.answers = false;
  r.supply.busy = 2;
  r.ping(3);
  r.run(2000);
  TEST_ASSERT_TRUE(r.supply.switches >= 15 && r.supply.switches <= 21);
  TEST_ASSERT_EQUAL_size_t(0, r.servo.sent.size());
  r.supply.answers = true;
  r.until(Test::kDone, 3000);
  EXPECT_TEST(Test::kDone, r);
  r.run(200);
  TEST_ASSERT_FALSE(r.supply.on);
  expect_no_fault(r);
}

// The supply never comes on, so its 8 s never begin: the test ends 8 s after its command.
void test_an_expander_that_never_answers_ends_the_test() {
  Rig r;
  r.supply.answers = false;
  r.ping(1);
  r.run(7000);
  r.panel.stop();  // in one packet with a new test, which has its own 8 s
  EXPECT_ERROR(Error::kNone, r.ping(1));
  r.run(7990);
  EXPECT_TEST(Test::kRunning, r);
  r.run(20);
  EXPECT_TEST(Test::kBroken, r);
  TEST_ASSERT_EQUAL_INT32(0, r.panel.read().sent);
  expect_no_fault(r);
  EXPECT_ERROR(Error::kNone, r.ping(3));
  r.run(7900);
  r.supply.answers = true;  // late, but the 8 s with supply begin now
  r.until(Test::kDone, 3000);
  EXPECT_TEST(Test::kDone, r);
  r.run(200);
  TEST_ASSERT_FALSE(r.supply.on);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_nothing_starts_by_itself);
  RUN_TEST(test_a_thousand_pings);
  RUN_TEST(test_the_supply_goes_off_after_every_end_of_a_test);
  RUN_TEST(test_lost_answers_are_counted);
  RUN_TEST(test_bad_commands);
  RUN_TEST(test_a_silent_servo_is_a_fault);
  RUN_TEST(test_a_loss_of_12_v_does_not_end_the_fault_of_the_servo);
  RUN_TEST(test_a_loss_of_12_v_ends_the_count_before_the_fault);
  RUN_TEST(test_an_answer_counts_only_for_its_own_test);
  RUN_TEST(test_a_host_in_a_loop_does_not_get_around_the_limit);
  RUN_TEST(test_an_error_of_the_servo_is_a_fault);
  RUN_TEST(test_the_supply_without_a_cover);
  RUN_TEST(test_a_loss_of_12_v_is_no_fault);
  RUN_TEST(test_no_verdict_while_a_save_keeps_the_bus);
  RUN_TEST(test_an_efuse_fault_switches_both_off);
  RUN_TEST(test_the_efuse_is_watched_for_the_light_alone);
  RUN_TEST(test_one_signal_of_the_efuse_is_none);
  RUN_TEST(test_a_grounded_panel_takes_the_supply_from_the_servo);
  RUN_TEST(test_a_shorted_panel_leaves_the_servo_alone);
  RUN_TEST(test_the_light_and_the_servo_do_not_switch_each_other);
  RUN_TEST(test_an_expander_that_does_not_answer);
  RUN_TEST(test_an_expander_that_never_answers_ends_the_test);
  return UNITY_END();
}
