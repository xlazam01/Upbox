// SPDX-License-Identifier: GPL-3.0-or-later
// The Fan Output (FW-44, REQ-FN FN-08).
#include <unity.h>

#include <algorithm>

#include "../support/fake_fan.h"
#include "../support/fake_mcu.h"

using namespace upbox;
using State = FanOutput::State;

void setUp() {}
void tearDown() {}

struct Rig {
  Settings settings;
  FakeFan port;
  FakeMcu mcu;
  FanOutput fan{port, settings, mcu};
  bool powered = true, saving = false;
  std::uint32_t now = 0xFFFFF000;  // the clock wraps in every test

  explicit Rig(std::int32_t tenths = 440, bool safe = false) {
    mcu.tenths = tenths;
    settings.set_value(Key::fan_fitted, 1);
    fan.start(safe);
  }
  void run(std::uint32_t ms) {
    for (; ms > 0; --ms) {
      port.step(powered);
      fan.tick(powered);
      for (int i = 0; i < 3 && fan.poll(now, !saving, powered); ++i) {
      }
      ++now;
    }
  }
  std::uint32_t until(State state, std::uint32_t limit = 100000) {
    std::uint32_t ms = 0;
    for (; ms < limit && fan.read().state != state; ++ms) run(1);
    return ms;
  }
  void is(State state, std::int32_t duty) {
    TEST_ASSERT_EQUAL_INT(static_cast<int>(state), static_cast<int>(fan.read().state));
    TEST_ASSERT_EQUAL_INT32(duty, fan.read().duty);
  }
};

void test_the_ramp() {
  TEST_ASSERT_EQUAL_INT32(20, fan_duty(-400, 400, 480, 20));
  TEST_ASSERT_EQUAL_INT32(20, fan_duty(400, 400, 480, 20));
  TEST_ASSERT_EQUAL_INT32(21, fan_duty(401, 400, 480, 20));
  TEST_ASSERT_EQUAL_INT32(60, fan_duty(440, 400, 480, 20));
  TEST_ASSERT_EQUAL_INT32(99, fan_duty(479, 400, 480, 20));
  TEST_ASSERT_EQUAL_INT32(100, fan_duty(480, 400, 480, 20));
  TEST_ASSERT_EQUAL_INT32(100, fan_duty(1250, 400, 480, 20));
  TEST_ASSERT_EQUAL_INT32(50, fan_duty(500, 200, 800, 0));  // the widest
  TEST_ASSERT_EQUAL_INT32(0, fan_duty(200, 200, 201, 0));   // the narrowest
  TEST_ASSERT_EQUAL_INT32(100, fan_duty(201, 200, 201, 0));
  TEST_ASSERT_EQUAL_INT32(100, fan_duty(420, 400, 480, 100));
}

void test_the_speed() {
  TEST_ASSERT_EQUAL_INT32(0, fan_rpm(0, 1000));
  TEST_ASSERT_EQUAL_INT32(0, fan_rpm(5, 0));
  TEST_ASSERT_EQUAL_INT32(3000, fan_rpm(100, 1000));
  TEST_ASSERT_EQUAL_INT32(12000, fan_rpm(400, 1000));
  TEST_ASSERT_EQUAL_INT32(1966050, fan_rpm(0xFFFFFFFF, 1000));
}

void test_a_fan_that_is_not_fitted_never_gets_a_supply() {
  Rig r(1250);
  r.settings.set_value(Key::fan_fitted, 0);
  r.run(20000);
  r.is(State::kNotFitted, 0);
  TEST_ASSERT_EQUAL_INT(0, r.port.starts);
  r.settings.set_value(Key::fan_fitted, 1);
  r.run(10);
  TEST_ASSERT_TRUE(r.port.on);
  r.settings.set_value(Key::fan_fitted, 0);
  r.is(State::kNotFitted, 0);
  r.run(2);
  TEST_ASSERT_FALSE(r.port.on);
}

void test_it_follows_the_temperature() {
  Rig r(399);
  r.run(5000);
  r.is(State::kIdle, 0);
  TEST_ASSERT_EQUAL_INT32(0, r.fan.read().rpm);
  TEST_ASSERT_EQUAL_INT(0, r.port.starts);
  r.mcu.tenths = 440;
  r.run(500);
  r.is(State::kRunning, 100);  // to get it going
  TEST_ASSERT_FALSE(r.fan.read().measured);
  r.run(1000);
  TEST_ASSERT_TRUE(r.fan.read().measured);
  TEST_ASSERT_INT32_WITHIN(30, 3000, r.fan.read().rpm);
  r.run(4000);
  r.is(State::kRunning, 60);
  TEST_ASSERT_EQUAL_INT32(60, r.port.duty);
  TEST_ASSERT_INT32_WITHIN(30, 1800, r.fan.read().rpm);
  r.mcu.tenths = 600;
  r.run(1000);
  r.is(State::kRunning, 100);
  r.mcu.tenths = 381;
  r.run(1000);
  r.is(State::kRunning, 20);
  r.mcu.tenths = 380;
  r.run(1010);
  r.is(State::kIdle, 0);
  TEST_ASSERT_FALSE(r.port.on);
  r.mcu.tenths = 399;
  r.run(5000);
  r.is(State::kIdle, 0);
  TEST_ASSERT_EQUAL_INT(1, r.port.starts);
}

void test_without_a_temperature_it_runs_at_full_speed() {
  Rig r(440);
  r.mcu.temperature_known = false;
  r.run(9900);
  r.is(State::kIdle, 0);
  r.run(1200);
  r.is(State::kRunning, 100);
  r.run(20000);
  r.is(State::kRunning, 100);
  r.mcu.temperature_known = true;
  r.run(1100);
  r.is(State::kRunning, 60);
  r.mcu.temperature_known = false;
  r.run(8000);
  r.is(State::kRunning, 60);  // the last one counts meanwhile
  r.run(3100);
  r.is(State::kRunning, 100);
}

void test_a_fan_that_stops_is_restarted_three_times() {
  Rig r;
  r.run(20000);
  r.port.blocked = true;
  TEST_ASSERT_UINT32_WITHIN(150, 2950, r.until(State::kStalled));  // 2 s, and up to 1 s of the mean
  TEST_ASSERT_TRUE(r.fan.faulty());
  r.run(5);
  TEST_ASSERT_FALSE(r.port.on);
  r.run(9900);
  TEST_ASSERT_EQUAL_INT(1, r.port.starts);
  r.run(200);
  TEST_ASSERT_EQUAL_INT(2, r.port.starts);
  r.is(State::kStalled, 100);
  r.until(State::kFailed);
  TEST_ASSERT_EQUAL_INT(4, r.port.starts);
  TEST_ASSERT_TRUE(r.fan.faulty());
  r.run(100000);
  TEST_ASSERT_EQUAL_INT(4, r.port.starts);
  r.is(State::kFailed, 60);  // it keeps its supply: a fan without a tach wire cools
  TEST_ASSERT_TRUE(r.port.on);
  r.port.blocked = false;
  r.run(20000);
  r.is(State::kFailed, 60);  // until the clear
  r.fan.clear();
  r.is(State::kRunning, 60);
  TEST_ASSERT_FALSE(r.fan.faulty());
  r.run(20000);
  r.is(State::kRunning, 60);
  TEST_ASSERT_EQUAL_INT(4, r.port.starts);
}

void test_a_fan_that_never_turns() {
  Rig r;
  r.port.blocked = true;
  TEST_ASSERT_UINT32_WITHIN(60, 10060, r.until(State::kStalled));
  TEST_ASSERT_UINT32_WITHIN(300, 60200, r.until(State::kFailed));  // 70 s together
  TEST_ASSERT_EQUAL_INT(4, r.port.starts);
}

// At `fan.min` nothing else would tell, so the start is judged before the duty goes down.
void test_a_fan_that_never_turns_at_the_lowest_duty() {
  Rig r(400);
  r.port.blocked = true;
  r.run(9990);
  r.is(State::kRunning, 100);
  TEST_ASSERT_UINT32_WITHIN(60, 70, r.until(State::kStalled));
  r.until(State::kFailed);
  TEST_ASSERT_EQUAL_INT(4, r.port.starts);
}

// A failed fan that stood still has its supply. The clear begins a start all the same, or `fan.min` would hide it.
void test_a_clear_begins_a_new_start() {
  for (const bool released : {false, true}) {
    Rig r(400);
    r.port.blocked = true;
    r.until(State::kFailed);
    r.run(20000);
    r.is(State::kFailed, 20);
    TEST_ASSERT_TRUE(r.port.on);
    r.port.blocked = !released;
    r.fan.clear();
    r.run(5);
    r.is(State::kRunning, 100);
    TEST_ASSERT_EQUAL_INT(4, r.port.starts);  // the supply stayed on
    TEST_ASSERT_FALSE(r.fan.faulty());
    r.run(3900);
    r.is(State::kRunning, 100);
    if (released) {
      r.run(60000);
      r.is(State::kRunning, 20);
      TEST_ASSERT_INT32_WITHIN(30, 600, r.fan.read().rpm);
      TEST_ASSERT_EQUAL_INT(4, r.port.starts);
    } else {
      TEST_ASSERT_UINT32_WITHIN(100, 6150, r.until(State::kStalled));
      TEST_ASSERT_UINT32_WITHIN(300, 60200, r.until(State::kFailed));
      TEST_ASSERT_EQUAL_INT(4 + 3, r.port.starts);  // three new restarts
    }
  }
  Rig r(400);  // a fan without a fault goes on as it is
  r.run(20000);
  r.fan.clear();
  r.run(100);
  r.is(State::kRunning, 20);
}

// Full speed until it has turned for 2 s, but for at least 4 s and at most 10 s.
void test_a_start_waits_until_the_fan_turns() {
  // From the supply to the end of the start: the fan, up to 1 s of the mean until it counts as turning, and 2 s.
  struct {
    std::uint32_t start_ms, end_ms;
  } const cases[] = {{0, 4050}, {1500, 4100}, {4400, 6650}, {7000, 9250}, {9000, 10050}};
  for (const std::int32_t tenths : {400, 440, 480}) {
    for (const auto& c : cases) {
      Rig r(tenths);
      r.port.start_ms = c.start_ms;
      std::uint32_t full = 0;
      for (int ms = 0; ms < 30000; ++ms) {
        r.run(1);
        TEST_ASSERT_EQUAL_INT(static_cast<int>(State::kRunning), static_cast<int>(r.fan.read().state));
        if (r.port.duty == 100) ++full;
      }
      if (tenths < 480) TEST_ASSERT_UINT32_WITHIN(150, c.end_ms, full);
      TEST_ASSERT_TRUE(r.port.turning);
      TEST_ASSERT_GREATER_THAN_INT32(500, r.fan.read().rpm);
      TEST_ASSERT_EQUAL_INT(1, r.port.starts);
    }
  }
  Rig r(400);  // it does not make it
  r.port.start_ms = 10500;
  TEST_ASSERT_UINT32_WITHIN(60, 10060, r.until(State::kStalled));
}

// After a gap of 1 s the fan of the bench gives some pulses because it still turns, then none, and then starts.
void test_pulses_from_coasting_do_not_end_a_start() {
  Rig r(400);
  r.port.start_ms = 4500;
  r.port.coast_from = 1500;
  r.port.coast_to = 2600;
  r.run(6000);
  r.is(State::kRunning, 100);
  r.run(4000);
  r.is(State::kRunning, 20);
  TEST_ASSERT_TRUE(r.port.turning);

  Rig s(400);  // almost 2 s, then it stands still for good
  s.port.start_ms = 60000;
  s.port.coast_from = 3000;
  s.port.coast_to = 4000;
  TEST_ASSERT_UINT32_WITHIN(60, 10060, s.until(State::kStalled));
}

// The bench, 2026-12-25: each of these gave a false stall and used a restart.
void test_dropouts_of_12_v_are_no_stall() {
  for (const std::int32_t tenths : {400, 480}) {
    Rig r(tenths);
    r.port.start_ms = 1500;
    r.run(20000);
    r.port.start_ms = 4400;
    for (const std::uint32_t gap : {5, 20, 50, 100, 300, 5, 20, 1000, 2000, 300}) {
      r.port.coast_from = gap < 1000 ? 0 : 1500;
      r.port.coast_to = gap < 1000 ? 0 : 2200;
      r.powered = false;
      r.run(gap);
      r.powered = true;
      for (int ms = 0; ms < 12000; ++ms) {
        r.run(1);
        TEST_ASSERT_FALSE(r.fan.faulty());
      }
      r.is(State::kRunning, tenths == 400 ? 20 : 100);
      TEST_ASSERT_TRUE(r.port.turning);
    }
    if (tenths == 400) continue;  // at the lowest duty no alarm
    const int before = r.port.starts;
    r.port.blocked = true;
    r.until(State::kFailed);
    TEST_ASSERT_EQUAL_INT(before + 3, r.port.starts);  // all three are left
  }
}

// A save keeps the bus, so the supply stays switched on while 12 V goes and comes back: that is a new start too.
void test_12_v_comes_back_during_a_save() {
  Rig r(400);
  r.run(10000);
  r.saving = true;
  r.run(100);
  r.powered = false;
  r.run(50);
  r.is(State::kIdle, 0);
  r.powered = true;
  r.port.blocked = true;  // it does not start at the lowest duty
  r.run(500);
  r.is(State::kRunning, 100);
  TEST_ASSERT_EQUAL_INT32(100, r.port.duty);
  TEST_ASSERT_EQUAL_INT(1, r.port.starts);
  r.saving = false;
  TEST_ASSERT_UINT32_WITHIN(60, 9550, r.until(State::kStalled));
  r.until(State::kFailed);
  TEST_ASSERT_EQUAL_INT(4, r.port.starts);  // three restarts

  Rig s(400);  // the same in a restart, which then counts once
  s.port.blocked = true;
  s.until(State::kStalled);
  s.run(10100);
  s.saving = true;
  s.powered = false;
  s.run(50);
  s.powered = true;
  s.run(500);
  s.is(State::kStalled, 100);
  s.saving = false;
  s.until(State::kFailed);
  TEST_ASSERT_EQUAL_INT(4, s.port.starts);
}

// The main loop can miss a short loss, the tick does not.
void test_a_loss_of_12_v_between_two_polls() {
  for (const bool saving : {false, true}) {
    for (const bool busy : {false, true}) {  // and while a transfer runs
      Rig r(400);
      r.run(10000);
      r.is(State::kRunning, 20);
      if (busy) {
        r.port.busy = 5;
        while (!r.fan.on_bus()) r.run(1);
      }
      r.saving = saving;
      r.fan.tick(false);
      r.fan.poll(r.now, !saving, true);
      if (busy) TEST_ASSERT_TRUE(r.fan.on_bus());
      r.fan.tick(true);
      r.run(20);
      r.is(State::kRunning, 100);
      TEST_ASSERT_EQUAL_INT(saving ? 1 : 2, r.port.starts);
      TEST_ASSERT_FALSE(r.fan.faulty());
    }
  }
}

void test_a_restart_that_helps_is_still_used() {
  Rig r;
  r.run(20000);
  for (int i = 0; i < 3; ++i) {
    r.port.blocked = true;
    r.until(State::kStalled);
    r.port.blocked = false;
    r.run(9000);
    r.is(State::kStalled, 0);
    TEST_ASSERT_UINT32_WITHIN(150, 2050, r.until(State::kRunning));
    TEST_ASSERT_FALSE(r.fan.faulty());
    r.run(3600000);
  }
  r.port.blocked = true;
  r.run(3200);
  TEST_ASSERT_EQUAL_INT(4, static_cast<int>(r.fan.read().state));
  r.fan.clear();
  r.port.blocked = false;
  r.run(5000);
  r.port.blocked = true;
  r.run(3200);
  r.is(State::kStalled, 0);  // three new ones
}

void test_no_alarm_at_the_lowest_duty() {  // FN-08
  Rig r(400);
  r.run(10000);
  r.is(State::kRunning, 20);
  r.port.blocked = true;
  r.run(20000);
  r.is(State::kRunning, 20);
  TEST_ASSERT_EQUAL_INT32(0, r.fan.read().rpm);
  r.mcu.tenths = 401;
  r.run(3200);
  r.is(State::kStalled, 0);

  Rig s(400);  // but where the lowest is full speed
  s.settings.set_value(Key::fan_min, 100);
  s.run(10000);
  s.port.blocked = true;
  s.run(3200);
  s.is(State::kStalled, 0);
}

void test_the_threshold_is_a_tenth_of_the_nominal_speed() {
  for (const std::int32_t nominal : {100, 3000, 12000}) {
    Rig r(480);
    r.settings.set_value(Key::fan_rpm, nominal);
    r.port.full_rpm = std::max<std::int32_t>(nominal / 10 + 30, 60);  // one edge a second is 30 rpm
    r.run(20000);
    r.is(State::kRunning, 100);
    r.port.full_rpm = nominal / 10 - 40;
    if (nominal == 100) r.port.full_rpm = 0;
    r.run(4100);
    TEST_ASSERT_EQUAL_INT(3, static_cast<int>(r.fan.read().state));
  }
}

void test_an_efuse_that_trips_is_switched_off() {
  Rig r;
  r.run(20000);
  r.port.tripping = true;
  std::uint32_t ms = 0;
  for (; r.port.on && ms < 1000; ++ms) r.run(1);
  TEST_ASSERT_LESS_THAN_UINT32(45, ms);
  r.run(260);
  r.is(State::kStalled, 0);
  TEST_ASSERT_UINT32_WITHIN(100, 30110, r.until(State::kFailed));
  TEST_ASSERT_EQUAL_INT(4, r.port.starts);
  r.run(100000);
  TEST_ASSERT_EQUAL_INT(4, r.port.starts);
  r.is(State::kFailed, 0);
  TEST_ASSERT_FALSE(r.port.on);
  r.port.tripping = false;
  r.fan.clear();
  r.is(State::kIdle, 0);
  r.run(10);
  r.is(State::kRunning, 100);  // more than 10 s off already
}

void test_a_clear_does_not_shorten_the_pause() {
  Rig r;
  r.port.tripping = true;
  r.until(State::kStalled);
  for (int i = 0; i < 90; ++i) {
    r.fan.clear();
    r.settings.set_value(Key::fan_fitted, i % 2);
    r.run(100);
    TEST_ASSERT_EQUAL_INT(1, r.port.starts);
  }
}

void test_one_signal_is_no_fault() {
  Rig r;
  r.run(20000);
  const int reads = r.port.reads;
  r.port.tripping = true;
  while (r.port.reads == reads) r.run(1);
  r.port.tripping = false;
  r.run(20000);
  TEST_ASSERT_EQUAL_INT(1, r.port.starts);
  r.is(State::kRunning, 60);
}

// The eFuse signals reverse current while 12 V goes down, up to 100 ms before the box sees that.
void test_a_loss_of_12_v_is_no_fault() {
  for (std::uint32_t late = 0; late <= 100; late += 5) {
    Rig r;
    r.run(20000);
    r.port.tripping = true;
    r.run(late);
    r.powered = false;
    r.run(1);
    r.is(State::kIdle, 0);
    r.port.tripping = false;
    r.run(5000);
    TEST_ASSERT_FALSE(r.port.on);
    TEST_ASSERT_FALSE(r.fan.faulty());
    r.powered = true;
    r.run(5);
    r.is(State::kRunning, 100);
    r.run(20000);
    r.is(State::kRunning, 60);
    TEST_ASSERT_FALSE(r.fan.faulty());
  }
}

// A restart that 12 V or the temperature ends before it shows anything does not count, and the alarm stays.
void test_a_restart_without_a_verdict_does_not_count() {
  Rig r;
  r.port.blocked = true;
  r.until(State::kStalled);
  r.run(10100);
  for (int i = 0; i < 10; ++i) {
    TEST_ASSERT_TRUE(r.port.on);
    r.run(1500);
    if (i % 2 != 0) {
      r.powered = false;
      r.run(10);
      r.powered = true;
    } else {
      r.mcu.tenths = 300;
      r.run(1100);
      r.mcu.tenths = 440;
    }
    r.is(State::kStalled, 0);
    r.run(i % 2 != 0 ? 100 : 1100);
  }
  r.until(State::kFailed);
  TEST_ASSERT_EQUAL_INT(1 + 10 + 3, r.port.starts);
}

void test_an_expander_that_does_not_answer() {
  Rig r;
  r.port.answers = false;
  r.run(5000);
  r.is(State::kIdle, 0);
  r.port.answers = true;
  r.run(110);
  r.is(State::kRunning, 100);
  r.run(10000);
  r.port.answers = false;
  r.run(1000);
  r.is(State::kRunning, 60);  // a fault that cannot be read is none
  r.settings.set_value(Key::fan_fitted, 0);
  r.run(1000);
  TEST_ASSERT_TRUE(r.port.on);
  r.port.answers = true;
  r.run(110);
  TEST_ASSERT_FALSE(r.port.on);
}

void test_the_bus() {
  Rig r;
  r.saving = true;
  r.run(1000);
  TEST_ASSERT_EQUAL_INT(0, r.port.starts);
  r.saving = false;
  r.port.busy = 1;
  TEST_ASSERT_TRUE(r.fan.poll(r.now, true, true));
  TEST_ASSERT_TRUE(r.fan.on_bus());
  TEST_ASSERT_TRUE(r.fan.poll(r.now, false, true));
  TEST_ASSERT_FALSE(r.fan.poll(r.now, false, true));
  TEST_ASSERT_FALSE(r.fan.on_bus());
  TEST_ASSERT_TRUE(r.port.on);
  r.run(10000);
  r.saving = true;  // it still sees a stall, but switches later
  r.port.blocked = true;
  r.run(3200);
  r.is(State::kStalled, 60);
  TEST_ASSERT_TRUE(r.port.on);
  r.saving = false;
  r.run(5);
  TEST_ASSERT_FALSE(r.port.on);
}

void test_safe_mode() {
  Rig r(1250, true);
  r.run(20000);
  r.is(State::kNotFitted, 0);
  TEST_ASSERT_EQUAL_INT(0, r.port.starts);
}

// Whatever happens: no supply unless fitted, warm and with 12 V, and never more than three restarts in a row.
void test_it_never_comes_on_by_itself() {
  std::uint32_t seed = 1;
  const auto random = [&seed](std::uint32_t below) {
    seed = seed * 1664525 + 1013904223;
    return (seed >> 8) % below;
  };
  for (int round = 0; round < 40; ++round) {
    Rig r(300);
    int failures = 0;  // since a clear
    bool was_on = false, was_faulty = false;
    std::uint32_t cold_since = r.now;
    for (int step = 0; step < 200; ++step) {
      switch (random(9)) {
        case 0: r.mcu.tenths = 300; break;
        case 1: case 2: r.mcu.tenths = 440; break;
        case 3: r.port.blocked = !r.port.blocked; break;
        case 4: r.port.tripping = random(2) != 0; break;
        case 5: r.powered = random(3) != 0; break;
        case 6:
          if (random(4) == 0) r.fan.clear(), failures = 0, was_faulty = false;
          break;
        case 7:
          if (random(4) == 0) r.settings.set_value(Key::fan_fitted, static_cast<int>(random(2)));
          break;
        default: break;
      }
      for (std::uint32_t ms = random(8000); ms > 0; --ms) {
        if (r.mcu.tenths == 440) cold_since = r.now;
        r.run(1);
        if (r.settings.value(Key::fan_fitted) == 0) failures = 0;
        if (r.port.on && !was_on) {
          TEST_ASSERT_TRUE(r.settings.value(Key::fan_fitted) != 0 && r.powered);
          TEST_ASSERT_LESS_OR_EQUAL_UINT32(1001, r.now - cold_since);
        }
        if (r.port.on) {
          TEST_ASSERT_TRUE(r.settings.value(Key::fan_fitted) != 0 && r.powered);
        }
        was_on = r.port.on;
        const FanOutput::State s = r.fan.read().state;
        const bool faulty = s == State::kStalled || s == State::kFailed;
        if (faulty && !was_faulty) TEST_ASSERT_LESS_OR_EQUAL_INT(4, ++failures);
        was_faulty = faulty;
      }
    }
  }
}

int main(int, char**) {
  UNITY_BEGIN();
  RUN_TEST(test_the_ramp);
  RUN_TEST(test_the_speed);
  RUN_TEST(test_a_fan_that_is_not_fitted_never_gets_a_supply);
  RUN_TEST(test_it_follows_the_temperature);
  RUN_TEST(test_without_a_temperature_it_runs_at_full_speed);
  RUN_TEST(test_a_fan_that_stops_is_restarted_three_times);
  RUN_TEST(test_a_fan_that_never_turns);
  RUN_TEST(test_a_fan_that_never_turns_at_the_lowest_duty);
  RUN_TEST(test_a_clear_begins_a_new_start);
  RUN_TEST(test_a_start_waits_until_the_fan_turns);
  RUN_TEST(test_pulses_from_coasting_do_not_end_a_start);
  RUN_TEST(test_dropouts_of_12_v_are_no_stall);
  RUN_TEST(test_12_v_comes_back_during_a_save);
  RUN_TEST(test_a_loss_of_12_v_between_two_polls);
  RUN_TEST(test_a_restart_that_helps_is_still_used);
  RUN_TEST(test_no_alarm_at_the_lowest_duty);
  RUN_TEST(test_the_threshold_is_a_tenth_of_the_nominal_speed);
  RUN_TEST(test_an_efuse_that_trips_is_switched_off);
  RUN_TEST(test_a_clear_does_not_shorten_the_pause);
  RUN_TEST(test_one_signal_is_no_fault);
  RUN_TEST(test_a_loss_of_12_v_is_no_fault);
  RUN_TEST(test_a_restart_without_a_verdict_does_not_count);
  RUN_TEST(test_an_expander_that_does_not_answer);
  RUN_TEST(test_the_bus);
  RUN_TEST(test_safe_mode);
  RUN_TEST(test_it_never_comes_on_by_itself);
  return UNITY_END();
}
