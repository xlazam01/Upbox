// SPDX-License-Identifier: GPL-3.0-or-later
// Dew Channels: PWM, currents, trips, and the straps that take 12 V down (FW-20, FW-03, FW-10 to FW-12).
#include <unity.h>

#include <cstdlib>
#include <functional>
#include <memory>

#include "../support/fake_dew.h"
#include "upbox/adc.h"

using namespace upbox;
using State = DewChannels::State;
using Mode = DewChannels::Mode;
using protocol::Error;

void setUp() {}
void tearDown() {}

struct Rig {
  FakeDew own;
  FakeDew& port;
  Settings settings;
  DewChannels dew{port, settings};
  std::uint32_t now = 0xFFFFF000;  // the counter wraps 4 s later
  bool powered = true;
  explicit Rig(const std::function<void(Settings&)>& change = nullptr, bool settle = true)
      : Rig(own, change, false, settle) {}
  explicit Rig(FakeDew& p, const std::function<void(Settings&)>& change = nullptr, bool safe = false, bool settle = true)
      : port(p) {
    port.on = 0;  // safe_start() of the box
    if (change) change(settings);
    dew.start(safe);
    if (settle) run(1001);  // 12 V is steady
  }
  ~Rig() {
    TEST_ASSERT_EQUAL(0, port.locks);
    TEST_ASSERT_EQUAL_MESSAGE(0, port.wrong, "measured in the off-time");
  }
  void tick() { dew.tick(now++, powered); }
  void run(int ms) {
    for (; ms > 0; --ms) tick();
  }
  int on_ms(int channel, int ms) {
    int n = 0;
    for (; ms > 0; --ms) tick(), n += port.on >> (channel - 1) & 1;
    return n;
  }
  bool latched(int channel) { return (dew.latched() >> (channel - 1) & 1) != 0; }
  int ms_until_latched(int channel, int limit) {
    int ms = 0;
    for (; ms < limit && !latched(channel); ++ms) tick();
    return ms;
  }
  void on(int channel, int duty) {
    TEST_ASSERT_EQUAL(Error::kNone, dew.set(channel, Mode::kManual, duty, powered));
  }
  void check(int channel, State state, Mode mode, int duty) {
    TEST_ASSERT_EQUAL(state, dew.state(channel, powered));
    TEST_ASSERT_EQUAL(mode, dew.mode(channel));
    TEST_ASSERT_EQUAL(duty, dew.duty(channel, powered));
  }
};

void test_every_duty_is_exact_at_10_hz() {
  Rig r;
  for (int channel = 1; channel <= 2; ++channel) {
    for (int duty = 0; duty <= 100; ++duty) {
      r.on(channel, duty);
      r.run(200);
      TEST_ASSERT_EQUAL(10 * duty, r.on_ms(channel, 1000));
    }
    r.dew.set(channel, Mode::kOff, DewChannels::kSameDuty, true);
  }
}

void test_the_mean_duty_is_right_at_every_frequency() {
  for (int hz = 1; hz <= 100; ++hz) {
    Rig r([&](Settings& s) { s.set_value(Key::dew_pwm_hz, hz); });
    for (const int duty : {1, 7, 50, 99, 100}) {
      r.on(2, duty);
      r.run(2000);
      const int error = r.on_ms(2, 10000) - 100 * duty;  // of 10 s
      TEST_ASSERT_INT_WITHIN_MESSAGE(duty == 100 ? 0 : 12, 0, error, "0.12 % of the time");
    }
  }
}

void test_two_channels_at_50_do_not_overlap() {
  for (const int hz : {1, 2, 5, 10, 20, 50, 100}) {
    Rig r([&](Settings& s) { s.set_value(Key::dew_pwm_hz, hz); });
    r.on(1, 50), r.on(2, 50);
    r.run(2000);
    for (int ms = 0; ms < 2000; ++ms) {
      r.tick();
      TEST_ASSERT_TRUE(r.port.on == 1 || r.port.on == 2);
    }
  }
  // Half a period that is no whole millisecond can overlap by one.
  for (int hz = 1; hz <= 100; ++hz) {
    Rig r([&](Settings& s) { s.set_value(Key::dew_pwm_hz, hz); });
    r.on(1, 50), r.on(2, 50);
    int both = 0, row = 0;
    for (int ms = 0; ms < 3000; ++ms) {
      r.tick();
      row = r.port.on == 3 ? row + 1 : 0;
      if (row > both) both = row;
    }
    TEST_ASSERT_LESS_OR_EQUAL(1, both);
  }
}

void test_max_limits_the_duty_at_once() {
  Rig r;
  r.on(1, 80);
  r.run(500);
  r.settings.set_value(Key::dew_1_max, 25);
  r.check(1, State::kOn, Mode::kManual, 25);
  r.run(200);
  TEST_ASSERT_EQUAL(250, r.on_ms(1, 1000));
  r.settings.set_value(Key::dew_1_max, 100);
  TEST_ASSERT_EQUAL(80, r.dew.duty(1, true));
}

void test_the_current_is_that_of_the_on_time() {
  Rig r([](Settings& s) { s.set_value(Key::cal_dew_2, 1100); });
  std::int32_t ma = -1;
  TEST_ASSERT_TRUE(r.dew.current_ma(1, true, ma));
  TEST_ASSERT_EQUAL(0, ma);
  r.port.load(1, 1000), r.port.load(2, 1000);
  r.on(1, 10), r.on(2, 1);
  TEST_ASSERT_FALSE(r.dew.current_ma(1, true, ma));  // not yet
  r.run(1000);
  TEST_ASSERT_TRUE(r.dew.current_ma(1, true, ma));
  TEST_ASSERT_INT_WITHIN(1, 1000, ma);
  TEST_ASSERT_TRUE(r.dew.current_ma(2, true, ma));
  TEST_ASSERT_INT_WITHIN(1, 1100, ma);
  TEST_ASSERT_FALSE(r.dew.current_ma(1, false, ma));
  r.on(1, 0);
  TEST_ASSERT_TRUE(r.dew.current_ma(1, true, ma));
  TEST_ASSERT_EQUAL(0, ma);
  r.on(1, 10);
  TEST_ASSERT_FALSE(r.dew.current_ma(1, true, ma));  // the old readings are gone
  r.port.uv[0] = -1;
  r.run(200);
  TEST_ASSERT_FALSE(r.dew.current_ma(1, true, ma));
}

void test_a_shorted_strap_latches_only_its_channel() {
  for (const int duty : {1, 10, 50, 100}) {
    Rig r;
    r.port.load(1, 1000);
    r.port.uv[1] = 2000000;
    r.on(1, 50), r.on(2, duty);
    TEST_ASSERT_LESS_OR_EQUAL(duty == 1 ? 260 : 60, r.ms_until_latched(2, 1000));  // 3 ms of on-time
    r.check(2, State::kSwitchFault, Mode::kOff, 0);
    TEST_ASSERT_EQUAL(0, r.on_ms(2, 1000));
    r.check(1, State::kOn, Mode::kManual, 50);
    TEST_ASSERT_EQUAL(500, r.on_ms(1, 1000));
  }
}

void test_a_fault_signal_in_the_first_3_ms_is_not_judged() {
  Rig r;
  r.port.uv[0] = 3000000;
  r.on(1, 100);
  r.run(3);
  r.port.load(1, 1000);
  r.run(100);
  TEST_ASSERT_FALSE(r.latched(1));
}

// Milliseconds of on-time until the trip, or -1.
int on_time_to_trip(int duty, std::int32_t ma, int limit = 100000) {
  Rig r;
  r.port.load(1, ma);
  r.on(1, duty);
  int on = 0;
  for (int ms = 0; ms < limit; ++ms) {
    const bool was = (r.port.on & 1) != 0;
    r.tick();
    if (r.latched(1)) {
      TEST_ASSERT_EQUAL(State::kOvercurrent, r.dew.state(1, true));
      return on + 1;
    }
    on += was;
  }
  return -1;
}

void test_both_stages_count_the_on_time() {
  for (const int duty : {1, 5, 10, 50, 100}) {
    TEST_ASSERT_EQUAL(12, on_time_to_trip(duty, 2260));  // 10 ms after the first 2
    TEST_ASSERT_EQUAL(-1, on_time_to_trip(duty, 1645, 30000));
  }
  for (const int duty : {10, 50, 100}) {
    TEST_ASSERT_EQUAL(2002, on_time_to_trip(duty, 1660));
    TEST_ASSERT_EQUAL(2002, on_time_to_trip(duty, 2240));
  }
}

void test_a_pulse_below_10_ms_does_not_trip() {
  Rig r;
  r.port.load(1, 1000);
  r.on(1, 100);
  r.run(100);
  for (int i = 0; i < 50; ++i) {
    r.port.load(1, 2500);
    r.run(9);
    r.port.load(1, 1000);
    r.run(91);
  }
  TEST_ASSERT_FALSE(r.latched(1));
}

void test_the_whole_range_of_the_current_fits() {
  // The largest sums: 44 readings just below the fault level, and the highest gain and lowest trip level.
  Rig r([](Settings& s) { s.set_value(Key::cal_dew_1, 1200), s.set_value(Key::dew_1_trip_ma, 200); });
  r.port.uv[0] = 1999999;
  r.on(1, 100);
  TEST_ASSERT_EQUAL(13, r.ms_until_latched(1, 100));
  constexpr std::uint32_t kReference = 1240000;
  for (const std::uint32_t reference : {4096U, 5400U, 6018U, 7500U}) {
    const std::uint32_t scale = adc_scale(reference * 12 + 5, 12, kReference);
    for (const std::uint32_t code : {0U, 1U, 100U, 1000U, 8000U, 16380U}) {
      const std::int32_t exact = adc_uv(code * 12, reference * 12 + 5, kReference);
      TEST_ASSERT_INT_WITHIN(exact / 3000 + 65, exact, adc_scaled_uv(static_cast<std::uint16_t>(code), scale));
    }
  }
}

void test_a_latched_channel_waits_for_a_clear() {
  Rig r;
  r.port.load(1, 3000);
  r.on(1, 100);
  r.run(50);
  TEST_ASSERT_TRUE(r.latched(1));
  TEST_ASSERT_EQUAL(Error::kLatchedFault, r.dew.set(1, Mode::kManual, 20, true));
  TEST_ASSERT_EQUAL(Error::kNone, r.dew.set(1, Mode::kOff, DewChannels::kSameDuty, true));
  TEST_ASSERT_EQUAL(0, r.on_ms(1, 60000));  // no retry
  TEST_ASSERT_TRUE(r.latched(1));
  TEST_ASSERT_EQUAL(Error::kNone, r.dew.clear(1));
  r.check(1, State::kOff, Mode::kOff, 0);
  TEST_ASSERT_EQUAL(0, r.on_ms(1, 1000));

  r.on(1, 100);
  r.run(50);
  r.dew.clear(1);
  r.port.load(1, 1000);
  r.on(1, 100);
  r.check(1, State::kOn, Mode::kManual, 0);
  TEST_ASSERT_EQUAL(0, r.on_ms(1, 100));  // the switch forgets its latch only after 100 ms
  TEST_ASSERT_EQUAL(0, r.port.memory >> 7 & 3);  // a reset now would not wait for that
  r.run(5);
  TEST_ASSERT_EQUAL(1, r.port.memory >> 7 & 3);
  TEST_ASSERT_EQUAL(100, r.on_ms(1, 100));
  r.check(1, State::kOn, Mode::kManual, 100);
}

void test_clear_without_a_fault_changes_nothing() {
  Rig r;
  r.on(1, 100);
  r.run(10);
  TEST_ASSERT_EQUAL(Error::kNone, r.dew.clear(1));
  TEST_ASSERT_EQUAL(100, r.on_ms(1, 100));
}

void test_errors() {
  Rig r;
  for (const int channel : {0, 5, 9}) {
    TEST_ASSERT_EQUAL(Error::kBadParameter, r.dew.set(channel, Mode::kOff, 0, true));
    TEST_ASSERT_EQUAL(Error::kBadParameter, r.dew.clear(channel));
  }
  TEST_ASSERT_EQUAL(Error::kBadParameter, r.dew.set(1, Mode::kManual, 101, true));
  TEST_ASSERT_EQUAL(Error::kNotAvailable, r.dew.set(3, Mode::kOff, 0, true));
  TEST_ASSERT_EQUAL(Error::kNotAvailable, r.dew.clear(4));
  TEST_ASSERT_EQUAL(Error::kNotAvailable, r.dew.set(1, Mode::kAutomatic, 0, false));
  TEST_ASSERT_EQUAL(Error::kNotAvailable, r.dew.set(1, Mode::kManual, 10, false));
  TEST_ASSERT_EQUAL(Error::kNone, r.dew.set(1, Mode::kOff, 10, false));
  TEST_ASSERT_EQUAL(0, r.on_ms(1, 1000));
}

void test_boot_settings_apply_after_a_power_on() {
  Rig r([](Settings& s) {
    s.set_value(Key::dew_1_boot, 1), s.set_value(Key::dew_1_manual, 40);
    s.set_value(Key::dew_2_boot, 2), s.set_value(Key::dew_2_manual, 30);
  });
  r.check(1, State::kOn, Mode::kManual, 40);
  r.check(2, State::kOn, Mode::kAutomatic, 0);  // until the control has a duty
  r.run(100);
  TEST_ASSERT_EQUAL(400, r.on_ms(1, 1000));
  r.dew.set(2, Mode::kManual, DewChannels::kSameDuty, true);
  TEST_ASSERT_EQUAL(30, r.dew.duty(2, true));
}

// The trips count the on-time, also when the automatic control changes the duty all the time (FW-10).
void test_an_overload_in_automatic_mode_trips() {
  Rig r;
  r.port.load(1, 1700);  // 1.13 times the rating: 2 s of on-time
  r.dew.set(1, Mode::kAutomatic, DewChannels::kSameDuty, true);
  int on = 0;
  for (int s = 0; s < 100 && !r.latched(1); ++s) {
    r.dew.set_automatic(1, s % 3 == 0 ? 0 : 40);
    on += r.on_ms(1, 1000);
  }
  r.check(1, State::kOvercurrent, Mode::kOff, 0);
  TEST_ASSERT_INT_WITHIN(5, 2000, on);
  r.dew.set_automatic(1, 100);
  r.check(1, State::kOvercurrent, Mode::kOff, 0);
}

void test_a_reset_returns_to_the_last_mode_and_duty() {
  const auto boot = [](Settings& s) { s.set_value(Key::dew_1_boot, 1), s.set_value(Key::dew_1_manual, 40); };
  FakeDew port;
  {
    Rig r(port, boot);
    r.on(2, 73);
    r.dew.set(1, Mode::kOff, 15, true);
    r.run(500);
  }
  {
    Rig r(port, boot);
    r.check(1, State::kOff, Mode::kOff, 0);
    r.check(2, State::kOn, Mode::kManual, 73);
    r.port.uv[1] = 2500000;
    r.run(300);
    r.check(2, State::kSwitchFault, Mode::kOff, 0);
  }
  {
    Rig r(port, boot);
    r.check(2, State::kSwitchFault, Mode::kOff, 0);
    TEST_ASSERT_EQUAL(0, r.on_ms(2, 1000));
    r.dew.set(1, Mode::kManual, DewChannels::kSameDuty, true);
    TEST_ASSERT_EQUAL(15, r.dew.duty(1, true));
  }
  port.memory = 0;  // a reset after firmware that kept nothing
  {
    Rig r(port, boot);
    TEST_ASSERT_EQUAL(0, r.on_ms(1, 1000));
  }
  port.memory = 0xFFFFFFFF;  // nonsense switches nothing on
  {
    Rig r(port, boot);
    TEST_ASSERT_EQUAL(0, r.on_ms(1, 1000) + r.on_ms(2, 1000));
  }
  port.power_on();
  Rig r(port, boot);
  r.check(1, State::kOn, Mode::kManual, 40);
  r.check(2, State::kOff, Mode::kOff, 0);
}

void test_channels_return_with_12_v() {
  Rig r;
  r.on(1, 50);
  r.run(2000);
  r.powered = false;
  r.check(1, State::kNotAvailable, Mode::kManual, 0);
  r.tick();
  TEST_ASSERT_EQUAL(0, r.on_ms(1, 5000));
  r.powered = true;
  r.run(300);
  TEST_ASSERT_EQUAL(500, r.on_ms(1, 1000));
}

// The reply tells what the channel does now, also while it waits.
void test_duty_and_current_while_a_channel_waits() {
  Rig r;
  r.port.load(1, 1000), r.port.load(2, 1000);
  r.on(1, 100), r.on(2, 100);
  r.run(2000);
  const auto reads = [&r](int channel, int duty, int wanted_ma) {
    std::int32_t ma = -1;
    TEST_ASSERT_EQUAL(Mode::kManual, r.dew.mode(channel));
    TEST_ASSERT_EQUAL(duty, r.dew.duty(channel, r.powered));
    TEST_ASSERT_TRUE(r.dew.current_ma(channel, r.powered, ma));
    TEST_ASSERT_INT_WITHIN(1, wanted_ma, ma);
  };
  reads(1, 100, 1000), reads(2, 100, 1000);
  r.powered = false;
  r.tick();
  r.powered = true;
  int waits = 0, alone = 0;
  for (int ms = 0; ms < 1000; ++ms) {
    r.tick();
    for (int channel = 1; channel <= 2; ++channel) {
      const bool on = (r.port.on >> (channel - 1) & 1) != 0;
      reads(channel, on ? 100 : 0, on ? 1000 : 0);
    }
    waits += r.port.on == 0, alone += r.port.on == 1 || r.port.on == 2;
  }
  TEST_ASSERT_INT_WITHIN(1, 200, waits);
  TEST_ASSERT_GREATER_THAN(0, alone);
  reads(1, 100, 1000), reads(2, 100, 1000);

  r.port.uv[0] = 2500000;  // a cleared channel waits too
  r.run(5);
  TEST_ASSERT_TRUE(r.latched(1));
  r.port.load(1, 1000);
  r.dew.clear(1);
  r.on(1, 100);
  r.run(50);
  reads(1, 0, 0);
  r.run(60);
  reads(1, 100, 1000);
}

// A shorted strap: 12 V goes away in the first millisecond of every on-time, and comes back one later.
struct Short : Rig {
  int bad;
  int away = 1;  // for so many milliseconds
  int back = 0;
  int losses = 0, closest = 1 << 30;
  std::uint32_t last = 0;
  explicit Short(int channels, const std::function<void(Settings&)>& change = nullptr, bool settle = true)
      : Rig(change, settle), bad(channels) {
    port.load(1, 1000), port.load(2, 1000);
  }
  void step() {
    const bool lost = powered && (port.on & bad) != 0;
    if (lost) {
      if (losses > 0 && static_cast<int>(now - last) < closest) closest = static_cast<int>(now - last);
      last = now;
      ++losses;
    }
    if (lost) back = away;
    powered = back == 0;
    if (back > 0) --back;
    tick();
  }
  void steps(int ms) {
    for (; ms > 0; --ms) step();
  }
};

void test_a_strap_that_takes_12_v_down_is_found() {
  for (const int hz : {1, 10, 33, 100}) {
    for (const int duty : {1, 10, 50, 100}) {
      for (const int bad : {1, 2}) {
        Short r(0, [&](Settings& s) { s.set_value(Key::dew_pwm_hz, hz); });
        const int good = 3 - bad;
        r.on(bad, duty), r.on(good, 60);
        r.steps(3000);
        r.bad = 1 << (bad - 1);
        r.steps(8000);
        TEST_ASSERT_EQUAL(State::kOvercurrent, r.dew.state(bad, r.powered = true));
        TEST_ASSERT_EQUAL(3, r.losses);
        TEST_ASSERT_GREATER_OR_EQUAL(200, r.closest);  // the Host Output needs five in 100 ms
        TEST_ASSERT_FALSE(r.latched(good));
        TEST_ASSERT_INT_WITHIN(6, 6000, r.on_ms(good, 10000));
      }
    }
  }
}

// As measured in #469. The time without 12 V counts neither as on-time nor against the three losses.
void test_a_strap_is_found_when_12_v_stays_away_for_long() {
  for (const int away : {2, 199, 200, 420, 1500}) {
    for (const int duty : {1, 10, 100}) {
      Short r(0);
      r.away = away;
      r.on(1, duty), r.on(2, 60);
      r.steps(2000);
      r.bad = 1;
      r.steps(3 * (away + 300) + 200);
      TEST_ASSERT_EQUAL(1, r.dew.latched());
      TEST_ASSERT_EQUAL(3, r.losses);
      TEST_ASSERT_GREATER_OR_EQUAL(200 + away, r.closest);
      TEST_ASSERT_EQUAL(600, r.on_ms(2, 1000));
    }
  }
}

void test_time_without_12_v_does_not_count_for_the_trip() {
  Rig r;
  r.port.load(1, 1660);  // 1.107 times the rating: 2 s of on-time
  r.on(1, 100);
  r.run(1500);
  r.powered = false;
  r.run(420);
  r.powered = true;
  TEST_ASSERT_INT_WITHIN(1, 200 + 502, r.ms_until_latched(1, 5000));
}

void test_two_such_straps_are_both_found() {
  Short r(0);
  r.on(1, 100), r.on(2, 100);
  r.steps(2000);
  r.bad = 3;
  r.steps(3000);
  TEST_ASSERT_EQUAL(3, r.dew.latched());
  TEST_ASSERT_EQUAL(5, r.losses);  // the first one counts for both
  TEST_ASSERT_GREATER_OR_EQUAL(200, r.closest);
}

void test_losses_from_elsewhere_latch_no_channel() {
  // A short on a Power Output: many losses, until its own rule has found it.
  Short r(0);
  r.on(1, 100), r.on(2, 30);
  r.steps(2000);
  for (int round = 0; round < 10; ++round) {
    for (int i = 0; i < 20; ++i) {
      r.powered = false;
      r.tick();
      r.powered = true;
      r.run(4);
    }
    TEST_ASSERT_EQUAL(0, r.port.on);
    r.run(500);
    TEST_ASSERT_EQUAL(1000, r.on_ms(1, 1000));
  }
  TEST_ASSERT_EQUAL(0, r.dew.latched());
}

void test_12_v_that_was_not_steady_counts_nothing() {
  Rig r(nullptr, false);
  r.on(1, 100);
  for (int i = 0; i < 20; ++i) {
    TEST_ASSERT_EQUAL(0, r.on_ms(1, 900));
    r.check(1, State::kOn, Mode::kManual, 0);
    r.powered = false;
    r.run(10);
    r.powered = true;
  }
  TEST_ASSERT_EQUAL(0, r.on_ms(1, 1000));
  TEST_ASSERT_EQUAL(0, r.dew.latched());
  TEST_ASSERT_EQUAL(100, r.on_ms(1, 100));
}

// `dew.n.boot` = 1, and the strap is shorted already.
void test_a_strap_shorted_at_the_start_is_found() {
  for (const int away : {1, 4, 420}) {
    for (const int duty : {1, 10, 50, 100}) {
      const auto boot = [duty](Settings& s) {
        s.set_value(Key::dew_1_boot, 1), s.set_value(Key::dew_1_manual, duty);
        s.set_value(Key::dew_2_boot, 1), s.set_value(Key::dew_2_manual, 60);
      };
      Short r(1, boot, false);
      r.away = away;
      r.steps(1000);
      TEST_ASSERT_EQUAL(0, r.losses);
      r.steps(3 * (away + 300) + 300);
      TEST_ASSERT_EQUAL(1, r.dew.latched());
      TEST_ASSERT_EQUAL(3, r.losses);
      TEST_ASSERT_EQUAL(600, r.on_ms(2, 1000));
    }
  }
}

// Safe mode does not know whether 12 V is there, so it does not wait for it.
void test_safe_mode_does_not_wait_for_12_v() {
  FakeDew port;
  { Rig r(port); r.on(1, 100); }
  Rig r(port, nullptr, true, false);
  TEST_ASSERT_EQUAL(100, r.on_ms(1, 100));
}

void test_a_loss_right_after_the_on_time_counts() {
  Rig r;
  r.on(1, 1);
  r.run(2000);
  for (int losses = 0; losses < 3; ++losses) {
    TEST_ASSERT_FALSE(r.latched(1));
    while (r.port.on == 0) r.tick();
    r.tick();  // on for 1 ms, and off again
    TEST_ASSERT_EQUAL(0, r.port.on);
    r.powered = false;
    r.tick();
    r.powered = true;
  }
  TEST_ASSERT_TRUE(r.latched(1));
}

void test_a_suspect_that_is_switched_off_does_not_hold_the_other() {
  for (const bool in_pause : {true, false}) {
    Rig r;
    r.on(1, 100), r.on(2, 100);
    r.run(2000);
    r.powered = false;
    r.tick();
    r.powered = true;
    r.run(in_pause ? 50 : 210);
    r.dew.set(1, Mode::kOff, DewChannels::kSameDuty, true);
    r.run(500);
    TEST_ASSERT_EQUAL(1000, r.on_ms(2, 1000));
    r.on(1, 100);
    r.run(200);
    TEST_ASSERT_EQUAL(1000, r.on_ms(1, 1000));
  }
}

// Whatever happens in whatever order: a channel comes on only by command, and never while latched or cleared.
void test_a_channel_never_comes_on_by_itself() {
  std::uint32_t seed = 1;
  const auto random = [&seed](std::uint32_t below) {  // the same everywhere
    seed = seed * 1664525 + 1013904223;
    return static_cast<int>((seed >> 8) % below);
  };
  int latches = 0, heated = 0;
  for (int round = 0; round < 200; ++round) {
    FakeDew port;
    auto r = std::make_unique<Rig>(port);
    bool wanted[2] = {false, false};
    std::uint32_t cleared[2] = {r->now - 1000, r->now - 1000};
    for (int step = 0; step < 150; ++step) {
      const int i = random(2), channel = i + 1;
      switch (random(12)) {
        case 0: case 1: case 2: {
          const int duty = random(3) == 0 ? 100 : random(101);
          if (r->dew.set(channel, Mode::kManual, duty, r->powered) == Error::kNone) wanted[i] = duty > 0;
          break;
        }
        case 9:
          if (r->dew.set(channel, Mode::kAutomatic, DewChannels::kSameDuty, r->powered) == Error::kNone) wanted[i] = true;
          break;
        case 10:  // from the automatic control, in any mode
          r->dew.set_automatic(channel, random(101));
          break;
        case 11:  // from the control that protects the input
          r->dew.limit_total(1 + random(200));
          break;
        case 3:
          r->dew.set(channel, Mode::kOff, DewChannels::kSameDuty, r->powered);
          wanted[i] = false;
          break;
        case 4:
          if (r->latched(channel)) cleared[i] = r->now;
          r->dew.clear(channel);
          break;
        case 5: port.load(channel, random(3000)); break;
        case 6: port.uv[i] = random(2) == 0 ? 3000000 : -1; break;
        case 7: r->powered = !r->powered; break;
        case 8:
          if (random(4) == 0) {
            const std::uint32_t now = r->now;
            const bool powered = r->powered;
            r.reset();
            r = std::make_unique<Rig>(port);
            r->now = now, r->powered = powered;
            for (int k = 0; k < 2; ++k) wanted[k] = wanted[k] && r->dew.mode(k + 1) != Mode::kOff;
          } else {
            r->settings.set_value(Key::dew_pwm_hz, 1 + random(100));
          }
          break;
      }
      for (int ms = random(400); ms > 0; --ms) {
        const std::uint8_t latched = r->dew.latched();
        r->tick();
        for (int k = 0; k < 2; ++k) {
          if ((r->dew.latched() & ~latched) >> k & 1) wanted[k] = false, ++latches;
          if ((port.on >> k & 1) == 0) continue;
          ++heated;
          TEST_ASSERT_TRUE_MESSAGE(wanted[k], "it came on by itself");
          TEST_ASSERT_TRUE(r->powered);
          TEST_ASSERT_GREATER_OR_EQUAL(100, r->now - 1 - cleared[k]);
        }
      }
    }
  }
  TEST_ASSERT_GREATER_THAN(200, latches);
  TEST_ASSERT_GREATER_THAN(100000, heated);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_every_duty_is_exact_at_10_hz);
  RUN_TEST(test_the_mean_duty_is_right_at_every_frequency);
  RUN_TEST(test_two_channels_at_50_do_not_overlap);
  RUN_TEST(test_max_limits_the_duty_at_once);
  RUN_TEST(test_the_current_is_that_of_the_on_time);
  RUN_TEST(test_a_shorted_strap_latches_only_its_channel);
  RUN_TEST(test_a_fault_signal_in_the_first_3_ms_is_not_judged);
  RUN_TEST(test_both_stages_count_the_on_time);
  RUN_TEST(test_a_pulse_below_10_ms_does_not_trip);
  RUN_TEST(test_the_whole_range_of_the_current_fits);
  RUN_TEST(test_a_latched_channel_waits_for_a_clear);
  RUN_TEST(test_clear_without_a_fault_changes_nothing);
  RUN_TEST(test_errors);
  RUN_TEST(test_boot_settings_apply_after_a_power_on);
  RUN_TEST(test_an_overload_in_automatic_mode_trips);
  RUN_TEST(test_a_reset_returns_to_the_last_mode_and_duty);
  RUN_TEST(test_channels_return_with_12_v);
  RUN_TEST(test_duty_and_current_while_a_channel_waits);
  RUN_TEST(test_a_strap_that_takes_12_v_down_is_found);
  RUN_TEST(test_a_strap_is_found_when_12_v_stays_away_for_long);
  RUN_TEST(test_time_without_12_v_does_not_count_for_the_trip);
  RUN_TEST(test_two_such_straps_are_both_found);
  RUN_TEST(test_losses_from_elsewhere_latch_no_channel);
  RUN_TEST(test_12_v_that_was_not_steady_counts_nothing);
  RUN_TEST(test_a_strap_shorted_at_the_start_is_found);
  RUN_TEST(test_safe_mode_does_not_wait_for_12_v);
  RUN_TEST(test_a_loss_right_after_the_on_time_counts);
  RUN_TEST(test_a_suspect_that_is_switched_off_does_not_hold_the_other);
  RUN_TEST(test_a_channel_never_comes_on_by_itself);
  return UNITY_END();
}
