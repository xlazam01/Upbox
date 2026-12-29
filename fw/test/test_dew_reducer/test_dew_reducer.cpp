// SPDX-License-Identifier: GPL-3.0-or-later
// The dew heating gives way before the input latches (FW-14): DewReducer with the real InputGuard, DewChannels and
// DewControl, and the register that keeps a reduction through a reset.
#include <unity.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <functional>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "../../sim/optic.h"
#include "../support/fake_ambient.h"
#include "../support/fake_dew.h"
#include "../support/fake_eeprom.h"
#include "../support/fake_input_switch.h"
#include "../support/fake_probes.h"
#include "upbox/dew_control.h"
#include "upbox/dew_reducer.h"
#include "upbox/latch_register.h"

using namespace upbox;
using Mode = DewChannels::Mode;
using protocol::Error;

void setUp() {}
void tearDown() {}

// What a reset keeps. The order of the writes is recorded, so that a test can cut them off at any point.
struct Memory : FakeDew {
  int writes = 0, allowed = 1 << 30;  // of remember(), before the reset
  void remember(std::uint32_t s) override {
    if (writes++ < allowed) FakeDew::remember(s);
  }
  void remember_cut(std::uint8_t c) override {
    if (writes++ < allowed) FakeDew::remember_cut(c);
  }
};

struct Rig : InputPort {
  Memory own;
  Memory& port;
  FakeInputSwitch own_pin;
  FakeInputSwitch& pin;
  FakeEeprom eeprom;
  Settings settings;
  DewChannels dew{port, settings};
  InputMeter meter{*this, settings};
  InputGuard guard{pin, *this, meter, settings, eeprom};
  DewReducer reducer{dew, guard, settings};
  FakeAmbient sensor;
  AmbientReader ambient{sensor};
  FakeProbes probes;
  DewControl control{dew, settings, ambient, probes};

  bool safe;
  bool with_reducer = true;
  std::uint32_t now = 0xFFFFF000;  // the counter wraps 4 s later
  bool supply = true;              // 12 V
  bool silent = false;             // no measurement
  std::int32_t others = 1000;      // the load beside the heating, mA
  std::int32_t strap[2] = {1500, 1500};
  ShuntReading reading = {0, 0};
  bool known = false;

  using Change = std::function<void(Settings&)>;
  explicit Rig(const Change& change = nullptr) : Rig(own, own_pin, change) {}
  Rig(Memory& p, FakeInputSwitch& s, const Change& change = nullptr, bool safe_mode = false)
      : port(p), pin(s), safe(safe_mode) {
    if (change) change(settings);
    port.on = 0;
    straps(1500, 1500);
    guard.start(safe);
    dew.start(safe);
  }
  bool input(InputSample& s) const override {
    if (silent || safe) return false;
    s = {reading.value, static_cast<std::uint16_t>(supply ? 9600 : 0), now};
    return true;
  }
  bool shunt(ShuntReading& r) const override {
    if (known) r = reading;
    return known;
  }
  bool inside_air(std::int32_t&) const override { return false; }

  void straps(std::int32_t one, std::int32_t two) {
    strap[0] = one, strap[1] = two;
    port.load(1, one), port.load(2, two);
  }
  bool powered() const { return supply && !pin.off; }
  bool heatable() const { return powered() || safe; }
  std::int32_t heat_ma() const { return (port.on & 1) * strap[0] + (port.on >> 1 & 1) * strap[1]; }
  void step() {
    dew.tick(now, heatable());
    if (!silent && !safe) {
      const std::int32_t ma = powered() ? others + heat_ma() : 0;
      reading = {static_cast<std::int16_t>(ma * 121 / 125), now};
      known = true;
    }
    guard.poll(now, powered());
    if (with_reducer) reducer.poll();
    ++now;
  }
  void run(std::uint32_t ms) {
    for (; ms > 0; --ms) step();
  }
  void on(int channel, int duty) {
    TEST_ASSERT_EQUAL(Error::kNone, dew.set(channel, Mode::kManual, duty, heatable()));
  }
  int duty(int channel) const { return dew.duty(channel, heatable()); }
  int total() const { return duty(1) + duty(2); }
  bool reduced() const { return dew.reduced(1) || dew.reduced(2); }
  // Milliseconds until `what`, or `limit`.
  std::uint32_t until(const std::function<bool()>& what, std::uint32_t limit) {
    std::uint32_t ms = 0;
    for (; ms < limit && !what(); ++ms) step();
    return ms;
  }
  std::int32_t warn() const { return settings.value(Key::in_warn_ma); }
  void lock_check() const { TEST_ASSERT_EQUAL(0, port.locks); }
};

Rig::Change at_hz(int hz) {
  return [hz](Settings& s) { s.set_value(Key::dew_pwm_hz, hz); };
}

// ---- 1: a load step at every frequency, at every phase

void test_a_load_step_never_latches() {
  int latched_without = 0;
  for (const int hz : {1, 2, 3, 5, 7, 10, 33, 100}) {
    const int period = 1000 / hz;
    for (const int straps : {1, 2}) {
      for (const int above : {60, 700}) {  // above the warning, or above the trip level
        const int heat = 1500 * straps;
        const int others = above == 60 ? 11000 + above - heat : std::min(11500 + above - heat, 11300);
        for (int phase = 0; phase < period; phase += std::max(1, period / 12)) {
          for (const bool reducer : {true, false}) {
            Rig r(at_hz(hz));
            r.with_reducer = reducer;
            for (int c = 1; c <= straps; ++c) r.on(c, 100);
            r.run(3200 + static_cast<std::uint32_t>(phase));
            r.others = others;
            r.run(5000);
            const std::string what = std::to_string(hz) + " Hz, " + std::to_string(straps) + " straps, others " +
                                     std::to_string(others) + ", phase " + std::to_string(phase);
            if (!reducer) {
              latched_without += r.guard.latched();
              continue;
            }
            TEST_ASSERT_FALSE_MESSAGE(r.guard.latched(), what.c_str());
            TEST_ASSERT_TRUE_MESSAGE(r.reduced(), what.c_str());
            TEST_ASSERT_FALSE_MESSAGE(r.guard.warning(), what.c_str());
          }
        }
      }
    }
  }
  TEST_ASSERT_GREATER_THAN(100, latched_without);
}

// The time above the trip level stays below the 2 s, in 1 ms steps of the phase near the worst ones.
void test_the_time_above_the_trip_level() {
  for (const int hz : {1, 2, 10}) {
    std::uint32_t longest = 0;
    for (int phase = 0; phase < 1000 / hz; phase += phase < 60 ? 1 : 20) {
      Rig r(at_hz(hz));
      r.on(1, 80), r.on(2, 100);
      r.run(3200 + static_cast<std::uint32_t>(phase));
      r.others = 11300;
      for (int ms = 0; ms < 3000; ++ms) {
        r.step();
        InputGuard::Mean m;
        if (r.guard.mean(m)) longest = std::max(longest, m.over_ms);
      }
      TEST_ASSERT_FALSE(r.guard.latched());
    }
    std::printf("%d Hz: longest time above the trip level %u ms\n", hz, static_cast<unsigned>(longest));
    TEST_ASSERT_LESS_THAN_UINT32(hz == 10 ? 450 : 1700, longest);
  }
}

// ---- 2: a second step

void test_a_second_load_step() {
  for (const int hz : {1, 2, 10}) {
    for (int gap = 100; gap <= 3000; gap += gap < 1500 ? 100 : 500) {
      for (int phase = 0; phase < 1000; phase += 110) {
        Rig r(at_hz(hz));
        r.on(1, 100), r.on(2, 60);
        r.run(3200 + static_cast<std::uint32_t>(phase));
        r.others = 10000;
        r.run(static_cast<std::uint32_t>(gap));
        r.others = 11300;
        r.run(5000);
        TEST_ASSERT_FALSE_MESSAGE(r.guard.latched(), (std::to_string(hz) + " Hz, gap " + std::to_string(gap)).c_str());
        TEST_ASSERT_FALSE(r.guard.warning() && r.total() > 2);
      }
    }
  }
}

// ---- 3: the settings at their limits

void test_equal_levels_and_the_lowest_warning() {
  struct Case { int warn, trip, others; };
  for (const Case c : {Case{11000, 11000, 10700}, Case{1000, 1000, 700}, Case{1000, 1500, 700}, Case{1000, 11500, 700}}) {
    for (const int hz : {1, 2, 4, 5, 10, 100}) {
      Rig r([&](Settings& s) {
        s.set_value(Key::in_warn_ma, c.warn), s.set_value(Key::in_trip_ma, c.trip), s.set_value(Key::dew_pwm_hz, hz);
      });
      r.others = c.others;
      r.on(1, 100), r.on(2, 100);
      r.run(60000);
      const std::string what = std::to_string(c.warn) + ", " + std::to_string(c.trip) + ", " + std::to_string(hz) + " Hz";
      TEST_ASSERT_FALSE_MESSAGE(r.guard.latched(), what.c_str());
      TEST_ASSERT_FALSE_MESSAGE(r.guard.warning(), what.c_str());
      TEST_ASSERT_TRUE_MESSAGE(r.total() >= 2 && r.total() <= 8, (what + ": " + std::to_string(r.total())).c_str());
    }
  }
}

// ---- 4: no swinging

void test_a_constant_load_is_cut_once() {
  for (const int hz : {1, 2, 7, 10, 100}) {
    for (const int straps : {1, 2}) {
      for (const int warn : {1000, 11000}) {
        for (const int ripple : {0, 100}) {
          Rig r([&](Settings& s) { s.set_value(Key::in_warn_ma, warn), s.set_value(Key::dew_pwm_hz, hz); });
          const int others = warn - 600;
          r.others = others;
          for (int c = 1; c <= straps; ++c) r.on(c, 100);
          int cuts = 0, before = 200;
          for (int ms = 0; ms < 180000; ++ms) {
            if (ripple != 0) r.others = others + (ms / 700 % 2 != 0 ? ripple / 2 : -ripple / 2);
            r.step();
            const int now = r.dew.total_limit();
            cuts += now < before && ms > 60000;
            before = now;
          }
          const std::string what = std::to_string(hz) + " Hz, " + std::to_string(straps) + " straps, warning " +
                                   std::to_string(warn) + ", ripple " + std::to_string(ripple);
          TEST_ASSERT_EQUAL_MESSAGE(0, cuts, what.c_str());
          TEST_ASSERT_FALSE_MESSAGE(r.guard.warning(), what.c_str());
          TEST_ASSERT_TRUE_MESSAGE(r.total() >= 17 && r.total() <= 28, (what + ": " + std::to_string(r.total())).c_str());
        }
      }
    }
  }
}

void test_the_return() {
  Rig r;
  r.on(1, 100);
  r.run(3000);
  r.others = 11300;
  r.run(10000);
  TEST_ASSERT_EQUAL(1, r.duty(1));
  TEST_ASSERT_TRUE(r.reduced());
  r.others = 1000;
  const std::uint32_t first = r.until([&] { return r.duty(1) > 1; }, 60000);
  TEST_ASSERT_LESS_THAN_UINT32(1300, first);  // the 10 s after the cut are over
  int before = r.duty(1);
  for (int s = 0; s < 98; ++s) {
    r.run(1000);
    TEST_ASSERT_EQUAL(before + 1, r.duty(1));
    before = r.duty(1);
  }
  TEST_ASSERT_EQUAL(100, r.duty(1));
  TEST_ASSERT_FALSE(r.reduced());
  // two straps at 100 %
  Rig two;
  two.on(1, 100), two.on(2, 100);
  two.run(3000);
  two.others = 11300;
  two.until([&] { return two.total() == 2; }, 5000);
  two.others = 1000;
  TEST_ASSERT_UINT32_WITHIN(1500, 10000, two.until([&] { return two.total() > 2; }, 60000));
  TEST_ASSERT_UINT32_WITHIN(2500, 197000, two.until([&] { return !two.reduced(); }, 400000));
}

void test_both_give_the_same_share() {
  struct Case { int one, two, others; };
  for (const Case c : {Case{80, 80, 9800}, Case{100, 50, 10000}, Case{100, 3, 10000}, Case{7, 100, 10200}}) {
    for (const bool automatic : {false, true}) {
      Rig r;
      r.on(1, c.one), r.on(2, c.two);
      if (automatic) r.dew.set(2, Mode::kAutomatic, DewChannels::kSameDuty, true);
      r.run(3000);
      r.others = c.others;
      r.run(3000);
      TEST_ASSERT_TRUE(r.reduced());
      const int all = r.total();
      TEST_ASSERT_INT_WITHIN(2, all * c.one / (c.one + c.two), r.duty(1));
      TEST_ASSERT_INT_WITHIN(2, all * c.two / (c.one + c.two), r.duty(2));
      TEST_ASSERT_TRUE(r.duty(1) >= 1 && r.duty(2) >= 1);
      TEST_ASSERT_EQUAL(c.one, r.dew.manual(1));
      TEST_ASSERT_EQUAL(c.two, r.dew.manual(2));
    }
  }
  Rig r;  // room for 1 A and two straps of 1.5 A at 80 %: both about 33 %, as MartinLaza was told
  r.on(1, 80), r.on(2, 80);
  r.run(3000);
  r.others = 9800;
  r.run(300000);
  TEST_ASSERT_INT_WITHIN(1, 33, r.duty(1));
  TEST_ASSERT_INT_WITHIN(1, 33, r.duty(2));
}

// ---- 5: the currents of the straps

void test_strap_currents_unknown_missing_or_wrong() {
  for (int kind = 0; kind < 6; ++kind) {
    for (const int hz : {1, 10}) {
      Rig r(at_hz(hz));
      if (kind == 1) r.straps(600, 1500);
      r.on(1, 100), r.on(2, 80);
      r.run(3000);
      if (kind == 2) r.port.uv[0] = r.port.uv[1] = -1;                 // not measured any more
      if (kind == 3) r.port.uv[0] = r.port.uv[1] = 0;                  // measured as nothing
      if (kind == 4) r.port.load(1, 1625), r.port.load(2, 1625), r.strap[0] = r.strap[1] = 700;  // far too high
      if (kind == 5) r.port.load(1, 300), r.port.load(2, 300);         // far too low
      r.run(500);
      r.others = 10900 - (r.strap[0] * 100 + r.strap[1] * 80) / 100 * 8 / 10;
      r.run(8000);
      const std::string what = "kind " + std::to_string(kind) + ", " + std::to_string(hz) + " Hz";
      TEST_ASSERT_FALSE_MESSAGE(r.guard.latched(), what.c_str());
      TEST_ASSERT_FALSE_MESSAGE(r.guard.warning(), what.c_str());
      TEST_ASSERT_TRUE_MESSAGE(r.reduced(), what.c_str());
      r.others = 11300;
      r.run(8000);
      TEST_ASSERT_FALSE_MESSAGE(r.guard.latched(), what.c_str());
      TEST_ASSERT_EQUAL_MESSAGE(2, r.total(), what.c_str());
    }
  }
}

// A strap that comes on while the input is full, so that its current is not known when the mean rises.
void test_a_strap_switched_on_without_room() {
  for (const int hz : {1, 2, 10, 100}) {
    for (int phase = 0; phase < 1000; phase += 37) {
      Rig r(at_hz(hz));
      r.others = 10900;
      r.run(2000 + static_cast<std::uint32_t>(phase));
      r.on(1, 100), r.on(2, 100);
      r.run(6000);
      TEST_ASSERT_FALSE(r.guard.latched());
      TEST_ASSERT_TRUE(r.total() <= 3);
    }
  }
}

// The largest values the parts can report do not overflow.
void test_the_largest_values() {
  Rig r([](Settings& s) {
    s.set_value(Key::in_warn_ma, 1000), s.set_value(Key::in_trip_ma, 1000), s.set_value(Key::cal_dew_1, 1200),
        s.set_value(Key::cal_dew_2, 1200), s.set_value(Key::cal_in_gain, 11000);
  });
  r.port.uv[0] = r.port.uv[1] = 0;
  r.on(1, 100), r.on(2, 100);
  r.run(1500);
  r.port.uv[0] = r.port.uv[1] = 1999999;  // 23.7 A each, before the trip
  r.others = 30000;
  r.strap[0] = r.strap[1] = 0;
  for (int ms = 0; ms < 9; ++ms) {
    r.step();
    const DewChannels::Heat h = r.dew.heat();
    TEST_ASSERT_TRUE(h.ma_percent >= 0 && h.ma_percent <= 7900000);
    TEST_ASSERT_TRUE(static_cast<std::int64_t>(h.duty) * h.ma_percent <= 2147483647);
  }
  r.dew.limit_total(-5);
  TEST_ASSERT_EQUAL(1, r.dew.total_limit());
  r.dew.limit_total(100000);
  TEST_ASSERT_EQUAL(200, r.dew.total_limit());
}

// ---- 6: 12 V and the measurement go away

struct Reduced : Rig {
  int low;
  explicit Reduced(const Change& change = nullptr) : Rig(change) { begin(); }
  Reduced(Memory& p, FakeInputSwitch& s, const Change& change = nullptr) : Rig(p, s, change) { begin(); }
  void begin() {
    on(1, 80), on(2, 60);
    run(3000);
    others = 10000;
    run(4000);
    TEST_ASSERT_TRUE(reduced());
    low = total();
    TEST_ASSERT_TRUE(low > 20 && low < 70);
  }
  void expect_not_above(int most, const std::string& what) {
    TEST_ASSERT_TRUE_MESSAGE(total() <= most, (what + ": " + std::to_string(total()) + " > " + std::to_string(most)).c_str());
  }
};

void test_12_v_goes_away_during_a_reduction() {
  std::vector<int> times;
  for (int ms = 1; ms <= 40; ++ms) times.push_back(ms);
  for (const int ms : {99, 100, 101, 199, 200, 201, 499, 500, 501, 999, 1000, 1001, 1999, 2000, 2001}) times.push_back(ms);
  for (const int away : times) {
    for (int phase = 0; phase < 100; phase += 33) {
      Reduced r;
      r.run(static_cast<std::uint32_t>(phase));
      r.supply = false;
      r.run(static_cast<std::uint32_t>(away));
      r.supply = true;
      const std::string what = "away " + std::to_string(away);
      for (int ms = 0; ms < 3000; ++ms) {
        r.step();
        r.expect_not_above(r.low + 1, what);
      }
      TEST_ASSERT_TRUE_MESSAGE(r.reduced(), what.c_str());
      TEST_ASSERT_EQUAL_MESSAGE(0, r.dew.latched(), what.c_str());
      TEST_ASSERT_TRUE_MESSAGE(r.total() >= r.low, what.c_str());
      TEST_ASSERT_FALSE_MESSAGE(r.guard.latched(), what.c_str());
    }
  }
}

void test_no_measurement_during_a_reduction() {
  for (const std::uint32_t gap : {5U, 300U, 999U, 1000U, 1001U, 60000U}) {
    Reduced r;
    r.others = 1000;  // there would be room
    r.silent = true;
    for (std::uint32_t ms = 0; ms < gap; ++ms) {
      r.step();
      TEST_ASSERT_EQUAL(r.low, r.total());
    }
    r.silent = false;
    r.run(1000);
    r.expect_not_above(r.low + 1, std::to_string(gap));
    TEST_ASSERT_TRUE(r.reduced());
  }
  // One that stops before anything was reduced changes nothing, however large the load is.
  Rig r;
  r.on(1, 100);
  r.run(3000);
  r.silent = true;
  r.others = 12000;
  r.run(20000);
  TEST_ASSERT_EQUAL(100, r.duty(1));
  TEST_ASSERT_FALSE(r.guard.latched());
}

// While the channels wait for 12 V to be steady, their current is not in the mean: no room is taken for real.
void test_the_wait_after_a_loss_is_no_room() {
  Reduced r;
  r.run(8000);
  const int limit = r.dew.total_limit();
  for (int i = 0; i < 100; ++i) {  // a loss every 0.3 s, in the off-time of both, so that nothing latches
    r.supply = false;
    r.run(5);
    r.supply = true;
    r.run(195);
  }
  TEST_ASSERT_EQUAL(limit, r.dew.total_limit());
}

// ---- 7: resets, commands and faults

void test_a_reset_keeps_the_level_and_the_reduction() {
  for (int phase = 0; phase < 110; phase += 5) {
    Memory memory;
    FakeInputSwitch pin;
    int low;
    {
      Reduced r(memory, pin);
      r.run(static_cast<std::uint32_t>(phase));
      low = r.total();
    }
    Rig r(memory, pin);  // `:22#`
    r.others = 10000;
    TEST_ASSERT_EQUAL(80, r.dew.manual(1));
    TEST_ASSERT_EQUAL(60, r.dew.manual(2));
    TEST_ASSERT_TRUE(r.reduced());
    for (int ms = 0; ms < 5000; ++ms) {
      r.step();
      TEST_ASSERT_TRUE(r.total() <= low);
    }
    TEST_ASSERT_EQUAL(low, r.total());
    r.others = 1000;
    r.run(180000);
    TEST_ASSERT_EQUAL(80, r.duty(1));
    TEST_ASSERT_EQUAL(60, r.duty(2));
    TEST_ASSERT_FALSE(r.reduced());
  }
  Memory memory;
  FakeInputSwitch pin;
  { Reduced r(memory, pin); }
  memory.power_on();
  Rig r(memory, pin, [](Settings& s) { s.set_value(Key::dew_1_boot, 1), s.set_value(Key::dew_1_manual, 90); });
  r.run(1500);
  TEST_ASSERT_EQUAL(90, r.duty(1));
  TEST_ASSERT_FALSE(r.reduced());
  TEST_ASSERT_EQUAL(0, memory.cut);
}

// Safe mode measures nothing, so it heats no more than before the reset, whatever is commanded.
void test_safe_mode_stays_at_the_reduced_level() {
  Memory memory;
  FakeInputSwitch pin;
  int one, two;
  {
    Reduced r(memory, pin);
    one = r.duty(1), two = r.duty(2);
  }
  for (int resets = 0; resets < 3; ++resets) {
    Rig r(memory, pin, nullptr, true);
    r.run(60000);
    TEST_ASSERT_EQUAL(one, r.duty(1));
    TEST_ASSERT_EQUAL(two, r.duty(2));
    TEST_ASSERT_TRUE(r.reduced());
    TEST_ASSERT_EQUAL(80, r.dew.manual(1));
    r.on(1, 100), r.on(2, 100);
    r.run(100);
    TEST_ASSERT_TRUE(r.duty(1) <= one && r.duty(2) <= two);
    r.on(1, 80), r.on(2, 60);
  }
  {  // one is switched off: the other gets no more, in this run and after the next reset
    Rig r(memory, pin, nullptr, true);
    r.dew.set(1, Mode::kOff, DewChannels::kSameDuty, true);
    r.run(100);
    TEST_ASSERT_EQUAL(two, r.duty(2));
  }
  {
    Rig r(memory, pin, nullptr, true);
    r.run(100);
    TEST_ASSERT_EQUAL(two, r.duty(2));
    TEST_ASSERT_EQUAL(0, r.duty(1));
    r.on(1, 80);
    r.run(100);
    TEST_ASSERT_TRUE(r.total() <= one + two);
  }
  Rig r(memory, pin);  // `:22#`: the level comes back slowly
  r.run(3000);
  TEST_ASSERT_TRUE(r.total() <= one + two);
  r.run(200000);
  TEST_ASSERT_EQUAL(80, r.duty(1));
  TEST_ASSERT_EQUAL(60, r.duty(2));
}

// In safe mode the other heater was off at the reset: it gets the part it would have had, and what it leaves again does
// not go to the first one (review of #527: 33 % for it at the last step).
void test_safe_mode_with_one_off_at_the_reset() {
  Memory memory;
  FakeInputSwitch pin;
  memory.remember(80U | 1U << 7 | 60U << 11);
  memory.remember_cut(200 - 33);
  Rig r(memory, pin, nullptr, true);
  const auto expect = [&r](int one, int two) {
    r.run(5);
    TEST_ASSERT_EQUAL(one, r.duty(1));
    TEST_ASSERT_EQUAL(two, r.duty(2));
  };
  expect(33, 0);
  r.dew.set(2, Mode::kManual, DewChannels::kSameDuty, true);
  expect(18, 15);
  r.dew.set(1, Mode::kOff, DewChannels::kSameDuty, true);
  expect(0, 15);
  r.dew.set(1, Mode::kManual, DewChannels::kSameDuty, true);
  expect(18, 15);
  r.dew.set(2, Mode::kOff, DewChannels::kSameDuty, true);
  expect(18, 0);  // not 33 by itself
  r.dew.set(1, Mode::kManual, DewChannels::kSameDuty, true);
  expect(33, 0);  // but by a command, as before the reset
}

// While a channel is being cleared, a reset finds it off. The other one must not get its part then (review of #527).
void test_a_reset_while_a_channel_is_cleared() {
  for (const bool safe : {false, true}) {
    for (const int cleared : {1, 2}) {
      for (const int ms : {0, 5, 60, 95, 150}) {
        const std::string what = std::to_string(safe) + ", channel " + std::to_string(cleared) + ", " + std::to_string(ms) + " ms";
        const int other = 3 - cleared;
        Memory memory;
        FakeInputSwitch pin;
        memory.remember(80U | 1U << 7 | 60U << 11 | 1U << 18);
        memory.remember_cut(200 - 33);
        const int parts[3] = {0, 18, 15};
        {
          Rig r(memory, pin, nullptr, safe);
          r.with_reducer = false;
          r.run(1500);
          TEST_ASSERT_EQUAL(parts[1], r.duty(1));
          TEST_ASSERT_EQUAL(parts[2], r.duty(2));
          memory.uv[cleared - 1] = 3000000;
          TEST_ASSERT_LESS_THAN_UINT32(1000, r.until([&] { return r.dew.latched() != 0; }, 1000));
          r.straps(1500, 1500);
          r.dew.clear(cleared);
          r.dew.set(cleared, Mode::kManual, DewChannels::kSameDuty, true);
          r.run(static_cast<std::uint32_t>(ms));
          TEST_ASSERT_EQUAL_MESSAGE(parts[other], r.duty(other), what.c_str());
          TEST_ASSERT_EQUAL_MESSAGE(ms < 100 ? 0 : parts[cleared], r.duty(cleared), what.c_str());
        }
        Rig r(memory, pin, nullptr, true);
        r.run(200);
        TEST_ASSERT_EQUAL_MESSAGE(parts[other], r.duty(other), what.c_str());
        TEST_ASSERT_EQUAL_MESSAGE(ms < 100 ? 0 : parts[cleared], r.duty(cleared), what.c_str());
      }
    }
  }
  // Without a reset, the limit that is kept is the whole one again after the clear.
  Memory memory;
  FakeInputSwitch pin;
  memory.remember(80U | 1U << 7 | 60U << 11 | 1U << 18 | 1U << 21);
  memory.remember_cut(200 - 33);
  Rig r(memory, pin);
  r.with_reducer = false;
  r.run(1500);
  r.dew.clear(2);
  TEST_ASSERT_EQUAL(200 - 33, memory.cut);
  r.on(2, 60);
  TEST_ASSERT_EQUAL(200 - 18, memory.cut);
  r.run(200);
  TEST_ASSERT_EQUAL(200 - 33, memory.cut);
  TEST_ASSERT_EQUAL(33, r.total());
}

// Every order of three commands, faults, waits or resets in safe mode, and long random ones: no channel goes up except by
// a command for itself, and then not above its share, which is what it had at the reset or, if it was off, would have got.
void test_no_order_of_commands_raises_a_channel_in_safe_mode() {
  constexpr int kActs = 20;
  std::uint32_t seed = 7;
  long checked = 0;
  const auto play = [&checked](std::uint32_t state, std::uint8_t cut, const std::vector<int>& acts) {
    Memory memory;
    FakeInputSwitch pin;
    memory.remember(state), memory.remember_cut(cut);
    int share[2];
    const auto shares = [&](int (&s)[2]) {
      for (int i = 0; i < 2; ++i) {
        Memory copy = memory;
        Rig r(copy, pin, nullptr, true);
        if (r.duty(i + 1) == 0) {
          const bool latched = (r.dew.latched() >> i & 1) != 0;
          r.dew.clear(i + 1);
          r.dew.set(i + 1, Mode::kManual, DewChannels::kSameDuty, true);
          if (latched) r.run(110);
        }
        s[i] = r.duty(i + 1);
      }
    };
    shares(share);
    auto r = std::make_unique<Rig>(memory, pin, nullptr, true);
    const int total = r->total();
    std::string what = std::to_string(state) + ", cut " + std::to_string(cut) + ":";
    int most[2] = {r->duty(1), r->duty(2)};  // since the last command for it. A clear hides the duty for 0.1 s
    const auto check = [&] {
      for (int k = 0; k < 2; ++k) {
        const int now = r->duty(k + 1);
        TEST_ASSERT_TRUE_MESSAGE(now <= most[k], (what + " went up, or above its share").c_str());
        if (r->dew.can_heat(k + 1)) most[k] = now;
      }
    };
    for (const int act : acts) {
      what += " " + std::to_string(act);
      const int i = act % 2, channel = i + 1;
      int own = i;
      switch (act / 2) {
        case 0: r->dew.set(channel, Mode::kOff, DewChannels::kSameDuty, true); break;
        case 1: r->dew.set(channel, Mode::kManual, DewChannels::kSameDuty, true); break;
        case 2: r->dew.set(channel, Mode::kManual, 100, true); break;
        case 3: r->dew.set(channel, Mode::kManual, 3, true); break;
        case 4: r->dew.set(channel, Mode::kManual, 25, true); break;
        case 5: r->dew.set(channel, Mode::kAutomatic, DewChannels::kSameDuty, true); break;
        case 6: r->dew.set_automatic(channel, r->dew.automatic(channel) == 30 ? 4 : 30); break;
        case 7:  // a fault, if it heats
          own = -1;
          memory.uv[i] = 3000000;
          for (int ms = 0; ms < 400 && r->duty(channel) != 0; ++ms) r->step(), check();
          r->straps(1500, 1500);
          break;
        case 8:
          own = -1;
          r->dew.clear(channel);
          break;
        case 9:
          own = -1;
          if (i == 0) {
            for (int ms = 0; ms < 110; ++ms) r->step(), check();
            break;
          }
          [[fallthrough]];
        default: {  // another watchdog reset
          own = -1;
          r = std::make_unique<Rig>(memory, pin, nullptr, true);
          int next[2];
          shares(next);
          for (int k = 0; k < 2; ++k) {
            TEST_ASSERT_TRUE_MESSAGE(next[k] <= share[k], (what + " share").c_str());
            share[k] = next[k];
          }
        }
      }
      if (own >= 0) most[own] = share[own];
      for (int ms = 0; ms < 2; ++ms) check(), r->step();
      TEST_ASSERT_TRUE_MESSAGE(r->total() <= std::max(200 - cut, total) + 1, what.c_str());
      ++checked;
    }
  };
  // Mode 8 is off, latched by the switch.
  const std::uint32_t modes[][2] = {{0, 0}, {0, 1}, {1, 0}, {1, 1}, {2, 1}, {2, 0}, {8, 1}, {1, 8}};
  const std::uint32_t levels[][2] = {{80, 60}, {100, 100}, {100, 3}, {7, 90}, {50, 0}};
  const auto state = [](const std::uint32_t (&mode)[2], const std::uint32_t (&level)[2]) {
    return level[0] | mode[0] << 7 | level[1] << 11 | mode[1] << 18;
  };
  for (const auto& mode : modes) {
    for (const auto& level : levels) {
      for (const int cut : {1, 100, 132, 167, 199}) {
        for (int n = 0; n < kActs * kActs * kActs; ++n) {
          if (n % 7 != cut % 7 && cut != 167) continue;  // every order at one total, a part of them at the others
          play(state(mode, level), static_cast<std::uint8_t>(cut), {n % kActs, n / kActs % kActs, n / kActs / kActs});
        }
      }
    }
  }
  for (int round = 0; round < 20000; ++round) {
    const auto random = [&seed](std::uint32_t below) {
      seed = seed * 1664525 + 1013904223;
      return (seed >> 8) % below;
    };
    const std::uint32_t mode[2] = {random(3), random(3)}, level[2] = {random(101), random(101)};
    std::vector<int> acts(25);
    for (int& act : acts) act = static_cast<int>(random(kActs));
    play(state(mode, level), static_cast<std::uint8_t>(random(200)), acts);
  }
  std::printf("%ld commands, faults, waits and resets in safe mode\n", checked);
}

// The same for the reset itself, at any time in normal running: safe mode gives no channel more than it had just before.
void test_no_reset_into_safe_mode_raises_a_channel() {
  std::uint32_t seed = 11;
  const auto random = [&seed](std::uint32_t below) {
    seed = seed * 1664525 + 1013904223;
    return static_cast<int>((seed >> 8) % below);
  };
  int reduced = 0, cleared = 0;
  for (int round = 0; round < 3000; ++round) {
    Memory memory;
    FakeInputSwitch pin;
    int most[2];
    std::string what = std::to_string(round) + ":";
    {
      Rig r(memory, pin);
      r.with_reducer = false;
      r.run(1100);
      for (int act = 0; act < 12; ++act) {
        const int channel = 1 + random(2), kind = random(8), value = random(101);
        what += " " + std::to_string(kind) + "/" + std::to_string(channel) + "/" + std::to_string(value);
        switch (kind) {
          case 0: r.dew.set(channel, Mode::kOff, DewChannels::kSameDuty, true); break;
          case 1: case 2: r.dew.set(channel, Mode::kManual, value, true); break;
          case 3: r.dew.set(channel, Mode::kAutomatic, DewChannels::kSameDuty, true), r.dew.set_automatic(channel, value); break;
          case 4: r.dew.limit_total(1 + value * 3 / 2); break;
          case 5:
            memory.uv[channel - 1] = 3000000;
            r.run(150);
            r.straps(1500, 1500);
            [[fallthrough]];
          case 6: r.dew.clear(channel), r.dew.set(channel, Mode::kManual, DewChannels::kSameDuty, true); break;
          default: r.run(static_cast<std::uint32_t>(random(120)));
        }
        r.step();
      }
      reduced += r.reduced();
      for (int i = 0; i < 2; ++i) most[i] = r.duty(i + 1), cleared += !r.dew.can_heat(i + 1);
    }
    Rig r(memory, pin, nullptr, true);
    for (int ms = 0; ms < 200; ++ms, r.step()) {
      for (int i = 0; i < 2; ++i) TEST_ASSERT_TRUE_MESSAGE(r.duty(i + 1) <= most[i], what.c_str());
    }
  }
  TEST_ASSERT_GREATER_THAN(500, reduced);
  TEST_ASSERT_GREATER_THAN(500, cleared);
}

// A reset between any two writes of the memory: never more heat than before or after the change.
void test_a_reset_between_two_writes() {
  using Act = std::function<void(Rig&)>;
  const Act acts[] = {
      [](Rig& r) { r.dew.set(1, Mode::kOff, DewChannels::kSameDuty, true); },
      [](Rig& r) { r.on(1, 20); },
      [](Rig& r) { r.on(2, 100); },
      [](Rig& r) { r.dew.limit_total(5); },
      [](Rig& r) { r.dew.limit_total(r.dew.total_limit() + 1); },
      [](Rig& r) { r.settings.set_value(Key::dew_1_max, 10), r.run(1); },
      [](Rig& r) { r.dew.set(1, Mode::kOff, DewChannels::kSameDuty, true), r.on(1, 80); },
  };
  for (const bool safe : {false, true}) {
    for (const Act& act : acts) {
      for (int writes = 0; writes <= 6; ++writes) {
        Memory memory;
        FakeInputSwitch pin;
        { Reduced r(memory, pin); }
        int before, after;
        {
          Rig r(memory, pin, nullptr, safe);
          r.run(1100);
          before = r.total();
          memory.writes = 0, memory.allowed = writes;
          act(r);
          r.run(100);
          after = r.total();
          memory.allowed = 1 << 30;
        }
        Rig r(memory, pin, nullptr, safe);
        r.run(1100);
        TEST_ASSERT_TRUE_MESSAGE(r.total() <= std::max(before, after), (std::to_string(&act - acts) + ", " + std::to_string(writes) + " writes: " + std::to_string(r.total()) + " > " + std::to_string(before) + ", " + std::to_string(after)).c_str());
      }
    }
  }
}

void test_commands_and_faults_during_a_reduction() {
  Reduced r;
  r.on(1, 100);
  r.run(200);
  r.expect_not_above(r.low, "a higher level");
  TEST_ASSERT_EQUAL(100, r.dew.manual(1));
  r.on(1, 10);
  r.run(200);
  r.expect_not_above(r.low, "a lower level");
  r.dew.set(2, Mode::kOff, DewChannels::kSameDuty, true);
  r.run(200);
  TEST_ASSERT_EQUAL(10, r.duty(1));  // less than the limit: all of it
  TEST_ASSERT_EQUAL(0, r.duty(2));
  TEST_ASSERT_FALSE(r.reduced());
  r.dew.set(2, Mode::kManual, DewChannels::kSameDuty, true);
  r.run(200);
  r.expect_not_above(r.low, "on again");
  TEST_ASSERT_TRUE(r.reduced());

  // A fault and its clear leave the channel off. The other may have the whole limit.
  Reduced f;
  f.port.uv[0] = 3000000;
  f.run(200);
  TEST_ASSERT_EQUAL(1, f.dew.latched());
  TEST_ASSERT_EQUAL(std::min(60, f.low), f.duty(2));
  f.straps(1500, 1500);
  f.dew.clear(1);
  f.run(5000);
  TEST_ASSERT_EQUAL(0, f.duty(1));
  f.expect_not_above(f.low, "after the clear");

  // The latch of the input and its release
  Reduced l;
  l.others = 12000;
  TEST_ASSERT_LESS_THAN_UINT32(3000, l.until([&] { return l.guard.latched(); }, 5000));
  l.others = 1000;
  l.run(30000);
  TEST_ASSERT_EQUAL(0, l.total());
  TEST_ASSERT_EQUAL(Error::kNone, l.guard.release());
  TEST_ASSERT_TRUE(l.reduced());
  int most = 0;
  for (int ms = 0; ms < 2000; ++ms) l.step(), most = std::max(most, l.total());
  TEST_ASSERT_TRUE(most <= 4);
  l.run(250000);
  TEST_ASSERT_EQUAL(140, l.total());
}

// Whatever happens: a channel comes on only by command, and the duties together grow only by 1 % a second, by a command,
// or when a loss of 12 V or a clear is over, and then to no more than the limit.
void test_nothing_goes_up_by_itself() {
  std::uint32_t seed = 1;
  const auto random = [&seed](std::uint32_t below) {
    seed = seed * 1664525 + 1013904223;
    return static_cast<int>((seed >> 8) % below);
  };
  int cuts = 0, raises = 0, safe_runs = 0, latches = 0;
  for (int round = 0; round < 150; ++round) {
    Memory memory;
    FakeInputSwitch pin;
    auto r = std::make_unique<Rig>(memory, pin);
    r->run(1200);
    bool wanted[2] = {false, false};
    int limit = 200;
    std::uint32_t raised = r->now - 5000;
    for (int step = 0; step < 60; ++step) {
      const int i = random(2), channel = i + 1;
      switch (random(12)) {
        case 0: case 1: case 2: {
          const int duty = random(101);
          if (r->dew.set(channel, Mode::kManual, duty, r->heatable()) == Error::kNone) wanted[i] = duty > 0;
          break;
        }
        case 3:
          r->dew.set(channel, Mode::kOff, DewChannels::kSameDuty, r->heatable());
          wanted[i] = false;
          break;
        case 4: r->supply = !r->supply; break;
        case 5: case 6: r->others = random(4) == 0 ? 12500 : 8000 + random(3300); break;
        case 7: r->others = 1000; break;
        case 8: r->silent = random(3) == 0; break;
        case 9: r->guard.release(); break;
        case 10: if (random(3) == 0) memory.uv[i] = 3000000; else r->straps(1500, 700), r->dew.clear(channel); break;
        default: {
          if (random(3) != 0) break;
          const bool safe = random(3) == 0;
          Rig& old = *r;
          const std::uint32_t now = old.now;
          const std::int32_t others = old.others;
          const bool supply = old.supply;
          const int before = old.dew.duty(1, true) + old.dew.duty(2, true);
          const bool was_reduced = old.reduced();
          r = std::make_unique<Rig>(memory, pin, nullptr, safe);
          r->now = now, r->others = others, r->supply = supply;
          TEST_ASSERT_TRUE_MESSAGE(r->dew.total_limit() <= limit, "a reset raised the limit");
          if (safe && was_reduced && before > 0) {
            TEST_ASSERT_TRUE(r->total() <= before);
          }
          limit = r->dew.total_limit();
          safe_runs += safe;
          for (int k = 0; k < 2; ++k) wanted[k] = wanted[k] && r->dew.mode(k + 1) != Mode::kOff;
        }
      }
      for (int ms = random(4000); ms > 0; --ms) {
        const std::uint8_t latched = r->dew.latched();
        r->step();
        const int now = r->dew.total_limit();
        if (now > limit) {
          ++raises;
          TEST_ASSERT_EQUAL(limit + 1, now);
          TEST_ASSERT_TRUE_MESSAGE(r->now - raised >= 1000 && !r->safe && r->powered() && !r->silent, "a raise");
          raised = r->now;
        }
        cuts += now < limit;
        limit = now;
        TEST_ASSERT_TRUE(r->total() <= limit + 1);  // the one that is raised to 1 %
        for (int k = 0; k < 2; ++k) {
          if ((r->dew.latched() & ~latched) >> k & 1) wanted[k] = false, ++latches;
          TEST_ASSERT_TRUE_MESSAGE(wanted[k] || (memory.on >> k & 1) == 0, "it came on by itself");
        }
      }
    }
    r->lock_check();
  }
  std::printf("%d cuts, %d raises, %d runs in safe mode, %d latches\n", cuts, raises, safe_runs, latches);
  TEST_ASSERT_GREATER_THAN(100, cuts);
  TEST_ASSERT_GREATER_THAN(500, raises);
  TEST_ASSERT_GREATER_THAN(20, safe_runs);
  TEST_ASSERT_GREATER_THAN(20, latches);
}

// ---- 8: automatic mode

void test_automatic_mode_does_not_learn_from_a_reduction() {
  for (const sim::OpticKind& kind : sim::kOptics) {
    for (const int room : {0, 700}) {
      Rig r;
      sim::Optic optic(kind, 8);
      r.straps(kind.strap_ma, 1500);
      r.sensor.set(80, 933);  // dew point 7.0 °C, so the target is 10 °C
      // In steps of 0.1 s while nothing is reduced and the input is far from its warning.
      const auto minutes = [&](double n, double& low, double& high) {
        low = 100, high = -100;
        for (int ms = 0; ms < static_cast<int>(n * 60000);) {
          r.ambient.poll(r.now, true);
          r.control.poll(r.now, r.powered());
          if (ms % 100 == 0 && r.others == 1000 && r.dew.total_limit() == 200) {
            r.dew.tick(r.now, true);
            r.now += 100, ms += 100;
          } else {
            r.step();
            ++ms;
          }
          if (ms % 100 == 0) {
            optic.step(0.1, r.duty(1) / 100.0 * kind.strap_ma / 1000 * 12, 8);
            const double ohm = std::exp(3950 * (1 / (optic.probe() + 273.15) - 1 / 298.15));
            r.probes.set(1, static_cast<std::uint16_t>(ProbeSample::kFullScale * ohm / (ohm + 1) + 0.5));
          }
          low = std::min(low, optic.probe()), high = std::max(high, optic.probe());
        }
      };
      double low, high;
      minutes(0.2, low, high);
      r.dew.set(1, Mode::kAutomatic, DewChannels::kSameDuty, true);
      minutes(90, low, high);
      TEST_ASSERT_TRUE_MESSAGE(std::abs(optic.probe() - 10) <= 1, kind.name);
      r.others = 11000 - room;
      double cold, warm;
      minutes(20, cold, warm);
      r.others = 1000;
      minutes(90, low, high);
      std::printf("%s, room %d mA: lowest %.1f, highest after it %.1f\n", kind.name, room, cold, high);
      TEST_ASSERT_TRUE_MESSAGE(high <= 11.0, kind.name);
      TEST_ASSERT_TRUE_MESSAGE(std::abs(optic.probe() - 10) <= 1, kind.name);
      TEST_ASSERT_FALSE(r.guard.latched());
    }
  }
}

// ---- 9: the latch does not wait

// With heaters that are reduced already, the mean crosses the level later after a load step, so the latch can come later
// than without the reduction: by less than the time of the mean, and always within the time of the mean and 2 s.
void test_the_latch_comes_within_the_mean_and_2_s() {
  for (const int hz : {1, 2, 5, 10, 33, 100}) {
    const int period = 1000 / hz, step = std::max(1, period / 12);
    int later = 0;
    std::uint32_t longest = 0;
    for (const int others : {11520, 11600, 11800, 12500, 20000}) {
      // The smaller the strap and the closer the input to the trip level before the step, the later (review of #527).
      const int cases[][3] = {{1500, 0, 11300}, {1500, 40, 11300}, {1500, 100, 11300}, {580, 0, 11450}, {580, 100, 11450}};
      for (const auto& [strap, two, sum] : cases) {
        for (int phase = 0; phase < period; phase += step) {
          std::uint32_t at[2], window = 0;
          for (const bool reducer : {false, true}) {
            Rig r(at_hz(hz));
            r.with_reducer = reducer;
            r.straps(strap, strap);
            r.on(1, 100), r.on(2, two);
            r.run(2000);
            r.others = sum - strap - strap * two / 100;  // between the warning and the trip level
            r.run(6000 + static_cast<std::uint32_t>(phase));
            TEST_ASSERT_EQUAL(reducer, r.reduced());
            InputGuard::Mean m;
            r.until([&] { return r.guard.mean(m); }, 10);
            window = m.window_ms;
            r.others = others;
            at[reducer] = r.until([&] { return r.guard.latched(); }, 10000);
          }
          later = std::max(later, static_cast<int>(at[1]) - static_cast<int>(at[0]));
          longest = std::max(longest, at[1]);
          TEST_ASSERT_LESS_OR_EQUAL_UINT32(window + 2000 + 2, at[1]);
          TEST_ASSERT_LESS_THAN(static_cast<int>(window), static_cast<int>(at[1]) - static_cast<int>(at[0]));
        }
      }
    }
    std::printf("%d Hz: the latch up to %d ms later than without the reduction, longest %u ms\n", hz, later,
                static_cast<unsigned>(longest));
  }
}

// A change of `dew.pwm_hz` starts the mean again. Changes faster than the shortest mean time keep the reduction from
// acting, and changes faster than that and 2 s the latch.
void test_changes_of_the_frequency() {
  struct Pair {
    int one, two;
    std::uint32_t mean;  // the shorter one, ms
  };
  for (const Pair& p : {Pair{10, 5, 200}, Pair{33, 100, 200}, Pair{1, 2, 500}, Pair{1, 100, 200}}) {
    const auto acts = [&p](std::uint32_t every, int others, bool latch) {
      Rig r(at_hz(p.one));
      r.on(1, 100), r.on(2, 100);
      r.run(3000);
      r.others = others;
      for (std::uint32_t ms = 0; ms < 60000; ms += every) {
        r.settings.set_value(Key::dew_pwm_hz, r.settings.value(Key::dew_pwm_hz) == p.one ? p.two : p.one);
        r.run(every);
        if (latch ? r.guard.latched() : r.reduced()) return true;
      }
      return false;
    };
    const std::string what = std::to_string(p.one) + "/" + std::to_string(p.two) + " Hz";
    TEST_ASSERT_FALSE_MESSAGE(acts(p.mean - 10, 12000, false), what.c_str());
    TEST_ASSERT_TRUE_MESSAGE(acts(p.mean + 30, 12000, false), what.c_str());
    TEST_ASSERT_FALSE_MESSAGE(acts(p.mean + 1990, 12000, true), what.c_str());
    TEST_ASSERT_TRUE_MESSAGE(acts(p.mean + 2030, 12000, true), what.c_str());
  }
}

// ---- The register

// What the firmware before this change does with it (boot.cpp, #339).
bool old_reads_latched(std::uint32_t value) { return value == 0x1A7C4ED5; }
std::uint32_t old_writes(bool latched) { return latched ? 0x1A7C4ED5 : 0; }

void test_the_register_keeps_both() {
  for (const bool latched : {false, true}) {
    const LatchRegister old = LatchRegister::read(old_writes(latched));  // an update from the older firmware
    TEST_ASSERT_EQUAL(latched, old.latched);
    TEST_ASSERT_EQUAL(0, old.cut);
    TEST_ASSERT_EQUAL_HEX32(old_writes(latched), old.value());
    for (int cut = 0; cut <= 199; ++cut) {
      LatchRegister r;
      r.latched = latched, r.cut = static_cast<std::uint8_t>(cut);
      const LatchRegister back = LatchRegister::read(r.value());
      TEST_ASSERT_EQUAL(latched, back.latched);
      TEST_ASSERT_EQUAL(cut, back.cut);
      // the older firmware: never a latch that is not there, and the latch as long as nothing is reduced
      TEST_ASSERT_EQUAL(latched && cut == 0, old_reads_latched(r.value()));
    }
    for (int cut = 200; cut <= 255; ++cut) {
      LatchRegister r;
      r.latched = latched, r.cut = static_cast<std::uint8_t>(cut);
      TEST_ASSERT_EQUAL_HEX32(old_writes(latched), r.value());
    }
  }
  std::uint32_t seed = 7;
  for (int i = 0; i < 100000; ++i) {  // a register that lost its content
    seed = seed * 1664525 + 1013904223;
    if (seed >> 8 == 0 || seed >> 8 == 0x1A7C4E) continue;
    TEST_ASSERT_EQUAL_HEX32(0, LatchRegister::read(seed).value());
  }
  TEST_ASSERT_EQUAL_HEX32(0, LatchRegister::read(0xFFFFFFFF).value());
}

// `:31#` leaves a latch that any firmware reads. The box can be reset after each of the three writes on the way into the
// bootloader, or lose power, which clears all registers.
void test_an_update_keeps_the_latch_for_any_firmware() {
  constexpr std::uint32_t kRequest = 0xB00710AD;
  for (const bool latched : {false, true}) {
    for (int cut = 0; cut <= 199; ++cut) {
      LatchRegister before;
      before.latched = latched, before.cut = static_cast<std::uint8_t>(cut);
      for (int reset_after = 0; reset_after <= 3; ++reset_after) {
        std::uint32_t reg = before.value(), request = kRequest, check = ~kRequest;
        bool bootloader = false;
        for (int run = 0; run < 2 && !bootloader; ++run) {  // as enter_bootloader_if_requested()
          if (request != kRequest || check != ~kRequest) break;
          int left = run == 0 ? reset_after : 3;
          if (left-- > 0) reg = LatchRegister::for_any_firmware(reg);
          if (left-- > 0) request = 0;
          if (left-- > 0) check = 0;
          bootloader = run == 1 || reset_after == 3;
        }
        TEST_ASSERT_EQUAL(latched, LatchRegister::read(reg).latched);
        TEST_ASSERT_EQUAL(latched ? 0 : cut, LatchRegister::read(reg).cut);  // without a latch the reduction stays
        TEST_ASSERT_EQUAL(latched, old_reads_latched(reg));
        TEST_ASSERT_EQUAL(reset_after != 2, bootloader);  // half a request starts this firmware again
      }
    }
  }
  for (const std::uint32_t lost : {0U, 0xFFFFFFFFU, 0x1A7C4F01U}) {
    TEST_ASSERT_FALSE(LatchRegister::read(LatchRegister::for_any_firmware(lost)).latched);
  }
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_a_load_step_never_latches);
  RUN_TEST(test_the_time_above_the_trip_level);
  RUN_TEST(test_a_second_load_step);
  RUN_TEST(test_equal_levels_and_the_lowest_warning);
  RUN_TEST(test_a_constant_load_is_cut_once);
  RUN_TEST(test_the_return);
  RUN_TEST(test_both_give_the_same_share);
  RUN_TEST(test_strap_currents_unknown_missing_or_wrong);
  RUN_TEST(test_a_strap_switched_on_without_room);
  RUN_TEST(test_the_largest_values);
  RUN_TEST(test_12_v_goes_away_during_a_reduction);
  RUN_TEST(test_no_measurement_during_a_reduction);
  RUN_TEST(test_the_wait_after_a_loss_is_no_room);
  RUN_TEST(test_a_reset_keeps_the_level_and_the_reduction);
  RUN_TEST(test_safe_mode_stays_at_the_reduced_level);
  RUN_TEST(test_safe_mode_with_one_off_at_the_reset);
  RUN_TEST(test_a_reset_while_a_channel_is_cleared);
  RUN_TEST(test_no_order_of_commands_raises_a_channel_in_safe_mode);
  RUN_TEST(test_no_reset_into_safe_mode_raises_a_channel);
  RUN_TEST(test_a_reset_between_two_writes);
  RUN_TEST(test_commands_and_faults_during_a_reduction);
  RUN_TEST(test_nothing_goes_up_by_itself);
  RUN_TEST(test_automatic_mode_does_not_learn_from_a_reduction);
  RUN_TEST(test_the_latch_comes_within_the_mean_and_2_s);
  RUN_TEST(test_changes_of_the_frequency);
  RUN_TEST(test_the_register_keeps_both);
  RUN_TEST(test_an_update_keeps_the_latch_for_any_firmware);
  return UNITY_END();
}
