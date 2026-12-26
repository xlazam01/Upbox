// SPDX-License-Identifier: GPL-3.0-or-later
// The table of #291.
#include <unity.h>

#include <initializer_list>

#include "../support/fake_leds.h"
#include "upbox/status_leds.h"

using namespace upbox;

void setUp() {}
void tearDown() {}

struct Rig {
  FakeLeds port;
  Settings settings;
  StatusLeds leds{port, settings};
  StatusLeds::Condition is{false, false, true, false};
  std::uint32_t now;
  int green = 0, red = 0, green_starts = 0, red_starts = 0;  // of the last run: ms lit, and how often it came on

  explicit Rig(std::uint32_t start = 0) : now(start) {}
  void run(std::uint32_t ms, bool may_start = true) {
    green = red = green_starts = red_starts = 0;
    for (; ms > 0; --ms, ++now) {
      const bool g = port.green, r = port.red;
      leds.poll(now, may_start, is);
      if (leds.on_bus()) leds.poll(now, false, is);
      green += port.green, red += port.red;
      green_starts += port.green && !g, red_starts += port.red && !r;
    }
  }
  void expect(int g, int g_starts, int r, int r_starts) const {
    TEST_ASSERT_EQUAL(g, green);
    TEST_ASSERT_EQUAL(g_starts, green_starts);
    TEST_ASSERT_EQUAL(r, red);
    TEST_ASSERT_EQUAL(r_starts, red_starts);
  }
};

void test_a_host_makes_green_steady() {
  Rig r;
  r.is.host = true;
  r.run(10000);
  r.expect(10000, 1, 0, 0);
  TEST_ASSERT_EQUAL(1, r.port.writes);
}

void test_without_a_host_green_blinks_every_2_s() {
  Rig r;
  r.run(10000);
  r.expect(500, 5, 0, 0);
}

void test_without_12_v_red_blinks_every_2_s() {
  Rig r;
  r.is.powered = false;
  r.run(10000);
  r.expect(0, 0, 500, 5);
  r.is.host = true;  // changes nothing
  r.run(10000);
  r.expect(0, 0, 500, 5);
}

void test_a_fault_makes_red_steady() {
  Rig r;
  r.is.fault = true;
  r.run(10000);
  r.expect(0, 0, 10000, 1);
}

void test_defaults_make_red_blink_fast() {
  Rig r;
  r.is.defaults = true;
  r.run(10000);
  r.expect(0, 0, 5000, 25);
}

// All 16 combinations against the rule "the lowest row wins".
void test_the_lowest_row_wins() {
  for (int i = 0; i < 16; ++i) {
    Rig r;
    r.is = {(i & 8) != 0, (i & 4) != 0, (i & 2) == 0, (i & 1) != 0};
    r.run(4000);
    if (r.is.defaults) r.expect(0, 0, 2000, 10);
    else if (r.is.fault) r.expect(0, 0, 4000, 1);
    else if (!r.is.powered) r.expect(0, 0, 200, 2);
    else if (r.is.host) r.expect(4000, 1, 0, 0);
    else r.expect(200, 2, 0, 0);
  }
}

void test_a_dark_site_shows_only_the_last_two_rows() {
  for (int i = 0; i < 16; ++i) {
    Rig r;
    r.settings.set_value(Key::led_on, 0);
    r.is = {(i & 8) != 0, (i & 4) != 0, (i & 2) == 0, (i & 1) != 0};
    r.run(4000);
    if (r.is.defaults) r.expect(0, 0, 2000, 10);
    else if (r.is.fault) r.expect(0, 0, 4000, 1);
    else r.expect(0, 0, 0, 0);
  }
}

void test_the_setting_counts_at_once() {
  Rig r;
  r.is.host = true;
  r.run(100);
  r.settings.set_value(Key::led_on, 0);
  r.run(100);
  r.expect(0, 0, 0, 0);
  r.settings.set_value(Key::led_on, 1);
  r.run(100);
  r.expect(100, 1, 0, 0);
}

void test_a_fault_that_ends_leaves_no_red() {
  Rig r;
  r.is.host = r.is.fault = true;
  r.run(1000);
  r.is.fault = false;
  r.run(1000);
  r.expect(1000, 1, 0, 0);
}

void test_a_short_loss_of_12_v_shows_no_red() {
  for (const std::uint32_t ms : {5U, 100U, 1000U, 1800U}) {
    Rig r;
    r.is.host = true;
    r.run(12345);
    r.is.powered = false;
    r.run(ms);
    r.expect(0, 0, 0, 0);
    r.is.powered = true;
    r.run(1000);
    r.expect(1000, 1, 0, 0);
  }
}

void test_a_lost_host_begins_the_blink_dark() {
  Rig r;
  r.is.host = true;
  r.run(1950);
  r.is.host = false;
  r.run(1900);
  r.expect(0, 0, 0, 0);
  r.run(100);
  r.expect(100, 1, 0, 0);
}

void test_it_waits_for_the_bus() {
  Rig r;
  r.is.fault = true;
  r.run(1000, false);
  TEST_ASSERT_EQUAL(0, r.port.writes);
  r.run(1);
  TEST_ASSERT_TRUE(r.port.red);
}

void test_it_keeps_the_bus_until_the_transfer_ends() {
  Rig r;
  r.is.fault = true;
  r.port.busy = 2;
  TEST_ASSERT_TRUE(r.leds.poll(0, true, r.is));
  TEST_ASSERT_TRUE(r.leds.poll(1, false, r.is));
  TEST_ASSERT_TRUE(r.leds.on_bus());
  TEST_ASSERT_TRUE(r.leds.poll(2, false, r.is));
  TEST_ASSERT_FALSE(r.leds.poll(3, false, r.is));
  TEST_ASSERT_FALSE(r.leds.on_bus());
}

void test_a_silent_expander_is_asked_every_3_s() {
  Rig r;
  r.is.defaults = true;  // the row with the most changes
  r.port.answers = false;
  r.run(9100);
  TEST_ASSERT_EQUAL(3, r.port.writes);  // at 0.2, 3.2 and 6.2 s
  r.port.answers = true;
  r.run(3100);
  r.run(2000);
  r.expect(0, 0, 1000, 5);
}

// A failed transfer may have changed the LEDs or not, so the next one is sent even if it is the same as before.
void test_after_a_failure_the_leds_are_written_again() {
  Rig r;
  r.is.fault = true;
  r.run(10);
  r.port.answers = false;
  r.is.fault = false;
  r.is.host = true;
  r.run(10);
  r.port.answers = true;
  r.is.fault = true;
  r.run(3000);
  TEST_ASSERT_EQUAL(3, r.port.writes);
}

void test_the_clock_may_wrap() {
  Rig r(0xFFFFFFFF - 4999);
  r.run(10000);
  r.expect(500, 5, 0, 0);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_a_host_makes_green_steady);
  RUN_TEST(test_without_a_host_green_blinks_every_2_s);
  RUN_TEST(test_without_12_v_red_blinks_every_2_s);
  RUN_TEST(test_a_fault_makes_red_steady);
  RUN_TEST(test_defaults_make_red_blink_fast);
  RUN_TEST(test_the_lowest_row_wins);
  RUN_TEST(test_a_dark_site_shows_only_the_last_two_rows);
  RUN_TEST(test_the_setting_counts_at_once);
  RUN_TEST(test_a_fault_that_ends_leaves_no_red);
  RUN_TEST(test_a_short_loss_of_12_v_shows_no_red);
  RUN_TEST(test_a_lost_host_begins_the_blink_dark);
  RUN_TEST(test_it_waits_for_the_bus);
  RUN_TEST(test_it_keeps_the_bus_until_the_transfer_ends);
  RUN_TEST(test_a_silent_expander_is_asked_every_3_s);
  RUN_TEST(test_after_a_failure_the_leds_are_written_again);
  RUN_TEST(test_the_clock_may_wrap);
  return UNITY_END();
}
