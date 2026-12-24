// SPDX-License-Identifier: GPL-3.0-or-later
// The automatic mode of the Dew Channels (FW-21 to FW-24), also on the optics of the simulator.
#include <unity.h>

#include <algorithm>
#include <cmath>
#include <functional>
#include <optional>
#include <string>

#include "../../sim/optic.h"
#include "../support/fake_ambient.h"
#include "../support/fake_dew.h"
#include "../support/fake_probes.h"
#include "upbox/dew_control.h"

using namespace upbox;
using Mode = DewChannels::Mode;
using protocol::Error;

void setUp() {}
void tearDown() {}

// The time goes in steps of 0.1 s.
struct Rig {
  FakeDew own;
  FakeDew& port;
  Settings settings;
  DewChannels dew{port, settings};
  FakeAmbient sensor;
  AmbientReader ambient{sensor};
  FakeProbes probes;
  DewControl control{dew, settings, ambient, probes};
  std::uint32_t now = 0xFFFFF000;  // the counter wraps 4 s later
  bool powered = true;
  std::optional<sim::Optic> optic;  // on Dew Channel 1
  double air = 8;

  using Change = std::function<void(Settings&)>;
  explicit Rig(const Change& change = nullptr) : Rig(own, change) {}
  explicit Rig(FakeDew& p, const Change& change = nullptr, bool safe = false) : port(p) {
    if (change) change(settings);
    sensor.set(80, 933);  // dew point 7.0 °C
    dew.start(safe);
  }
  void run(double seconds) {
    for (int i = static_cast<int>(seconds * 10 + 0.5); i > 0; --i) {
      ambient.poll(now, true);
      control.poll(now, powered);
      dew.tick(now, powered);
      if (optic) {
        optic->step(0.1, dew.duty(1, powered) / 100.0 * optic->kind().strap_ma / 1000 * 12, air);
        probe(1, optic->probe());
      }
      now += 100;
    }
  }
  void probe(int n, double celsius) {
    const double r = std::exp(3950 * (1 / (celsius + 273.15) - 1 / 298.15));  // the inverse of probe_temperature()
    probes.set(n, static_cast<std::uint16_t>(ProbeSample::kFullScale * r / (r + 1) + 0.5));
  }
  void no_probe(int n) { probes.samples[n - 1] = FakeProbes::kOpen; }
  void automatic(int channel) {
    TEST_ASSERT_EQUAL(Error::kNone, dew.set(channel, Mode::kAutomatic, DewChannels::kSameDuty, powered));
  }
  int duty(int channel) { return dew.duty(channel, powered); }
  std::int32_t dew_point() {
    AirReading a = {};
    TEST_ASSERT_TRUE(ambient.read(a));
    return a.dew_point;
  }
};

void test_the_rule_without_a_probe() {
  // 0 % at 5 °C above the offset, `max` at 5 °C below it
  for (const int offset : {0, 30, 50, 200}) {
    for (const int max : {1, 40, 100}) {
      TEST_ASSERT_EQUAL(0, duty_without_probe(offset + 50, offset, max));
      TEST_ASSERT_EQUAL(0, duty_without_probe(offset + 51, offset, max));
      TEST_ASSERT_EQUAL(0, duty_without_probe(1650, offset, max));
      TEST_ASSERT_EQUAL(max, duty_without_probe(offset - 50, offset, max));
      TEST_ASSERT_EQUAL(max, duty_without_probe(offset - 51, offset, max));
      TEST_ASSERT_EQUAL(max, duty_without_probe(-1650, offset, max));
      TEST_ASSERT_EQUAL((max + 1) / 2, duty_without_probe(offset, offset, max));
      int before = max;
      for (int spread = offset - 50; spread <= offset + 50; ++spread) {
        const int d = duty_without_probe(spread, offset, max);
        TEST_ASSERT_TRUE(d <= before && before - d <= 1);
        before = d;
      }
    }
  }
}

void test_the_loop_has_both_parts() {
  ProbeLoop loop;
  loop.start(0, 10, 100);
  TEST_ASSERT_EQUAL(20, loop.step(10, 100, true));  // 1 °C
  for (int s = 1; s < 600; ++s) loop.step(10, 100, true);
  TEST_ASSERT_EQUAL(40, loop.step(10, 100, true));  // as much again after 10 minutes
  TEST_ASSERT_EQUAL(20, loop.step(0, 100, true));
  TEST_ASSERT_EQUAL(0, loop.step(-10, 100, true));
}

void test_the_loop_goes_on_from_the_duty_before() {
  for (const int duty : {0, 1, 40, 100}) {
    for (const int error : {-5, 0, 5}) {
      ProbeLoop loop;
      loop.start(duty, error, 100);
      const int expected = duty == 0 ? std::max(0, 2 * error) : duty == 100 ? std::min(100, 100 + 2 * error) : duty;
      TEST_ASSERT_INT_WITHIN(duty == 1 ? 9 : 1, expected, loop.step(error, 100, true));
    }
  }
}

void test_the_loop_does_not_wind_up() {
  ProbeLoop loop;
  loop.start(0, 100, 100);
  for (int s = 0; s < 100000; ++s) TEST_ASSERT_EQUAL(100, loop.step(100, 100, true));
  TEST_ASSERT_EQUAL(0, loop.step(0, 100, true));
  for (int s = 0; s < 100000; ++s) TEST_ASSERT_EQUAL(0, loop.step(-100, 100, true));
  TEST_ASSERT_EQUAL(20, loop.step(10, 100, true));
  // while no heat comes, it learns nothing
  for (int s = 0; s < 100000; ++s) loop.step(10, 100, false);
  TEST_ASSERT_EQUAL(20, loop.step(10, 100, false));
}

void test_the_loop_over_its_whole_range() {
  for (const int error : {-3300, -1, 1, 3300}) {
    for (const int max : {1, 100}) {
      ProbeLoop loop;
      loop.start(100, error, max);
      for (int s = 0; s < 100000; ++s) {
        const int d = loop.step(error, max, true);
        TEST_ASSERT_TRUE(d >= 0 && d <= max);
      }
      TEST_ASSERT_EQUAL(error > 0 ? max : 0, loop.step(error, max, true));
    }
  }
  ProbeLoop loop;
  loop.start(100, 0, 100);
  TEST_ASSERT_EQUAL(30, loop.step(0, 30, true));  // `max` was lowered
  TEST_ASSERT_EQUAL(30, loop.step(0, 100, true));
}

// Minutes until the probe stays within 1 °C of the target for the rest of `hours`.
struct Result {
  double minutes, overshoot;
};
Result settle(Rig& r, double hours) {
  int last = -1;
  double highest = -100;
  const double target = (r.dew_point() + r.settings.value(Key::dew_1_offset)) / 10.0;
  const int seconds = static_cast<int>(hours * 3600);
  for (int s = 0; s < seconds; ++s) {
    r.run(1);
    const double over = r.optic->probe() - target;
    if (std::fabs(over) > 1) last = s;
    highest = std::max(highest, over);
  }
  return {(last + 1) / 60.0, highest};
}

// FW-21 on every optic of the simulator, and with the bare strap twice as fast and the plate three times as slow.
void test_it_settles_on_every_optic() {
  struct Case {
    std::string name;
    double faster;
    double minutes, overshoot;  // at most
  };
  for (const Case& c : {Case{"bare", 1, 2, 1}, Case{"bare", 2, 2, 1.5}, Case{"strap", 1, 5, 1}, Case{"lens", 1, 15, 1},
                        Case{"plate", 1, 40, 1}, Case{"plate", 1.0 / 3, 120, 1}}) {
    sim::OpticKind kind = *std::find_if(std::begin(sim::kOptics), std::end(sim::kOptics),
                                        [&c](const sim::OpticKind& k) { return c.name == k.name; });
    kind.strap_capacity /= c.faster, kind.optic_capacity /= c.faster;
    Rig r;
    r.optic.emplace(kind, r.air);
    r.run(5);
    r.automatic(1);
    const Result result = settle(r, 5);
    const std::string what = c.name + " x" + std::to_string(c.faster) + ": " + std::to_string(result.minutes) +
                             " min, overshoot " + std::to_string(result.overshoot);
    TEST_MESSAGE(what.c_str());
    TEST_ASSERT_TRUE_MESSAGE(result.minutes <= c.minutes && result.overshoot <= c.overshoot, what.c_str());
  }
}

// The night: the air cools by 1.5 °C an hour and gets damper.
void test_it_follows_a_night() {
  for (const char* name : {"bare", "strap", "lens", "plate"}) {
    Rig r;
    r.optic.emplace(*std::find_if(std::begin(sim::kOptics), std::end(sim::kOptics),
                                  [name](const sim::OpticKind& k) { return std::string(name) == k.name; }), 8);
    r.run(5);
    r.automatic(1);
    for (int s = 0; s < 6 * 3600; ++s) {
      if (s % 60 == 0) {
        r.air = 8 - 1.5 * s / 3600;
        r.sensor.set(static_cast<int>(std::lround(r.air * 10)), 933 + s / 600);
      }
      r.run(1);
      const double over = r.optic->probe() - (r.dew_point() + 30) / 10.0;
      TEST_ASSERT_TRUE_MESSAGE(s < 3600 || std::fabs(over) <= 1, name);
    }
  }
}

// What the loop learned must not grow while no heat comes.
void test_it_settles_again_after_a_pause_of_12_v() {
  Rig r;
  r.optic.emplace(sim::kOptics[2], r.air);
  r.run(5);
  r.automatic(1);
  settle(r, 1);
  r.powered = false;
  r.run(3600);
  TEST_ASSERT_EQUAL(0, r.duty(1));
  r.powered = true;
  const Result result = settle(r, 2);
  TEST_ASSERT_TRUE(result.minutes < 20 && result.overshoot < 1);
}

void test_a_strap_without_the_power_stays_at_max() {
  Rig r([](Settings& s) { s.set_value(Key::dew_1_max, 25), s.set_value(Key::dew_1_offset, 200); });
  r.probe(1, 8);
  r.run(5);
  r.automatic(1);
  r.run(1000);
  TEST_ASSERT_EQUAL(25, r.duty(1));
  r.settings.set_value(Key::dew_1_max, 60);
  r.run(2);
  TEST_ASSERT_EQUAL(60, r.duty(1));
}

void test_a_warm_optic_is_not_heated() {
  Rig r;
  r.probe(1, 15);
  r.run(5);
  r.automatic(1);
  r.run(100);
  TEST_ASSERT_EQUAL(0, r.duty(1));
  TEST_ASSERT_EQUAL(DewChannels::State::kOn, r.dew.state(1, true));
  TEST_ASSERT_EQUAL(Mode::kAutomatic, r.dew.mode(1));
  std::int32_t ma = -1;
  TEST_ASSERT_TRUE(r.dew.current_ma(1, true, ma));
  TEST_ASSERT_EQUAL(0, ma);
}

// The two channels have their own probe and settings.
void test_the_channels_are_independent() {
  Rig r([](Settings& s) { s.set_value(Key::dew_2_offset, 100); });
  r.probe(1, 9.5);
  r.run(5);
  r.automatic(1), r.automatic(2);
  r.run(8);
  TEST_ASSERT_INT_WITHIN(1, 10, r.duty(1));  // 0.5 °C too cold
  TEST_ASSERT_EQUAL(100, r.duty(2));         // no probe: the air is 1 °C above the dew point, 5 °C below the offset is 5
  r.dew.set(1, Mode::kOff, DewChannels::kSameDuty, true);
  r.run(5);
  TEST_ASSERT_EQUAL(0, r.duty(1));
  TEST_ASSERT_EQUAL(100, r.duty(2));
}

// FW-23: 60 s after the last reading, with and without a probe.
void test_the_ambient_sensor_is_lost() {
  for (const bool with_probe : {true, false}) {
    Rig r([](Settings& s) { s.set_value(Key::dew_1_fallback, 37); });
    if (with_probe) r.probe(1, 9.5);
    r.run(10);
    r.automatic(1);
    r.run(20);
    const int before = r.duty(1);
    TEST_ASSERT_TRUE(with_probe ? before >= 10 && before <= 11 : before == 70);
    r.sensor.plugged = false;
    int s = 0;
    for (; s < 100 && r.duty(1) != 37; ++s) {
      TEST_ASSERT_INT_WITHIN(2, before, r.duty(1));
      r.run(1);
    }
    TEST_ASSERT_TRUE(s >= 55 && s <= 61);  // the last reading was up to 5 s old
    r.run(3600);
    TEST_ASSERT_EQUAL(37, r.duty(1));
    r.settings.set_value(Key::dew_1_max, 20);
    r.run(1);
    TEST_ASSERT_EQUAL(20, r.duty(1));
    r.settings.set_value(Key::dew_1_max, 100);
    r.sensor.plugged = true;
    r.run(7);
    TEST_ASSERT_INT_WITHIN(2, with_probe ? 37 : 70, r.duty(1));  // it goes on from the duty it had
  }
}

void test_a_probe_is_lost() {
  for (const bool shorted : {false, true}) {
    Rig r;
    r.probe(1, 9.5);
    r.run(5);
    r.automatic(1);
    r.run(10);
    const int before = r.duty(1);
    TEST_ASSERT_INT_WITHIN(1, 10, before);
    const auto lose = [&] { shorted ? r.probes.set(1, 0) : r.no_probe(1); };
    lose();
    r.run(4);
    TEST_ASSERT_EQUAL(before, r.duty(1));
    r.probe(1, 9.5);  // only a loose contact: nothing happens
    r.run(3);
    TEST_ASSERT_INT_WITHIN(1, before, r.duty(1));
    lose();
    r.run(4);
    TEST_ASSERT_INT_WITHIN(1, before, r.duty(1));
    r.run(3);
    TEST_ASSERT_EQUAL(70, r.duty(1));  // 1.0 °C between air and dew point
    r.probe(1, 9.5);
    r.run(2);
    TEST_ASSERT_INT_WITHIN(1, 70, r.duty(1));  // from here it corrects
    r.probe(1, 13);
    r.run(2);
    TEST_ASSERT_LESS_THAN(20, r.duty(1));
  }
}

void test_a_jump_of_the_dew_point_acts_at_once() {
  Rig r;
  r.probe(1, 10);
  r.run(5);
  r.automatic(1);
  r.run(10);
  TEST_ASSERT_INT_WITHIN(1, 0, r.duty(1));
  r.sensor.set(120, 933);  // 3.9 °C more
  r.run(6);
  TEST_ASSERT_INT_WITHIN(3, 78, r.duty(1));
  r.sensor.set(80, 933);
  r.run(6);
  TEST_ASSERT_INT_WITHIN(2, 0, r.duty(1));
}

const Rig::Change kBootAutomatic = [](Settings& s) {
  s.set_value(Key::dew_1_boot, 2), s.set_value(Key::dew_1_manual, 55), s.set_value(Key::dew_1_fallback, 33);
};

void test_a_power_on_starts_at_0() {
  Rig r(kBootAutomatic);
  r.sensor.plugged = false;
  r.run(58);
  TEST_ASSERT_EQUAL(Mode::kAutomatic, r.dew.mode(1));
  TEST_ASSERT_EQUAL(0, r.duty(1));
  r.run(4);
  TEST_ASSERT_EQUAL(33, r.duty(1));

  Rig with(kBootAutomatic);
  with.run(4);
  TEST_ASSERT_EQUAL(0, with.duty(1));  // a probe may still come
  with.run(3);
  TEST_ASSERT_EQUAL(70, with.duty(1));
}

void test_a_reset_goes_on_with_the_duty_before() {
  FakeDew port;
  {
    Rig r(port, kBootAutomatic);
    r.run(10);
    TEST_ASSERT_EQUAL(70, r.duty(1));
  }
  Rig r(port, kBootAutomatic);
  r.sensor.plugged = false;
  r.run(55);
  TEST_ASSERT_EQUAL(Mode::kAutomatic, r.dew.mode(1));
  TEST_ASSERT_EQUAL(70, r.duty(1));
  r.run(7);
  TEST_ASSERT_EQUAL(33, r.duty(1));
  r.dew.set(1, Mode::kManual, DewChannels::kSameDuty, true);
  TEST_ASSERT_EQUAL(55, r.duty(1));
}

// Without the settings and the Ambient Sensor: the default `fallback`, never above the duty before.
void test_safe_mode() {
  for (const int max : {100, 20, 1}) {
    FakeDew port;
    {
      Rig r(port, [max](Settings& s) { s.set_value(Key::dew_1_max, max); });
      r.probe(1, 0);
      r.run(5);
      r.automatic(1);
      r.run(5);
      TEST_ASSERT_EQUAL(max, r.duty(1));
    }
    for (int resets = 0; resets < 2; ++resets) {
      Rig r(port, nullptr, true);
      r.sensor.plugged = false;  // nobody reads it
      r.probe(1, 0);
      r.run(55);
      TEST_ASSERT_EQUAL(resets == 0 ? max : std::min(max, 30), r.duty(1));
      r.run(10);
      TEST_ASSERT_EQUAL(std::min(max, 30), r.duty(1));
      TEST_ASSERT_EQUAL(Mode::kAutomatic, r.dew.mode(1));
    }
  }
  FakeDew port;  // one that was off can only get what it had: nothing
  { Rig r(port); r.run(1); }
  Rig r(port, nullptr, true);
  r.sensor.plugged = false;
  r.automatic(1);
  r.run(100);
  TEST_ASSERT_EQUAL(0, r.duty(1));
}

void test_the_manual_duty_stays() {
  Rig r;
  r.run(10);
  r.dew.set(1, Mode::kManual, 40, true);
  r.automatic(1);
  TEST_ASSERT_EQUAL(40, r.duty(1));  // it goes on from there
  r.run(2);
  TEST_ASSERT_EQUAL(70, r.duty(1));
  r.automatic(1);  // again: nothing changes
  TEST_ASSERT_EQUAL(70, r.duty(1));
  r.dew.set(1, Mode::kManual, DewChannels::kSameDuty, true);
  TEST_ASSERT_EQUAL(40, r.duty(1));
  r.run(10);
  TEST_ASSERT_EQUAL(40, r.duty(1));
  r.dew.set(1, Mode::kAutomatic, 25, true);
  r.run(2);
  TEST_ASSERT_EQUAL(70, r.duty(1));
  r.dew.set(1, Mode::kManual, DewChannels::kSameDuty, true);
  TEST_ASSERT_EQUAL(25, r.duty(1));
  r.dew.set(1, Mode::kOff, DewChannels::kSameDuty, true);
  r.automatic(1);
  TEST_ASSERT_EQUAL(0, r.duty(1));
}

// What the loop learned before does not count in the next automatic mode.
void test_an_old_integral_part_is_gone() {
  Rig r;
  r.probe(1, 9.5);
  r.run(5);
  r.automatic(1);
  r.run(1200);
  TEST_ASSERT_GREATER_THAN(25, r.duty(1));
  r.dew.set(1, Mode::kOff, DewChannels::kSameDuty, true);
  r.run(2);
  r.automatic(1);
  r.run(2);
  TEST_ASSERT_INT_WITHIN(1, 10, r.duty(1));
}

// A loop that holds the probe on its target with `duty`, so its integral part is `duty` too.
struct Learned : Rig {
  explicit Learned(int duty, const Change& change = nullptr) : Rig(change) {
    probe(1, 10);
    run(5);
    dew.set(1, Mode::kManual, duty, true);
    automatic(1);
    run(5);
    check(duty, "learned");
  }
  void check(int expected, const char* what) { TEST_ASSERT_INT_WITHIN_MESSAGE(1, expected, duty(1), what); }
  // Follows the probe again from `duty`. The probe is 1 °C too warm, so an integral part from before would show.
  void check_goes_on(int duty, const char* what) {
    probe(1, 11);
    run(1.1);
    check(duty, what);
    run(1);
    check(duty, what);
  }
};

// Every start of the automatic mode begins with the duty applied then, also if that is the duty the loop had before.
void test_every_start_forgets_the_loop_before() {
  for (const double off : {0.0, 0.3, 1.5, 3600.0}) {
    for (const bool without_12_v : {false, true}) {
      Learned r(50);
      r.probe(1, 13);
      r.run(3);
      r.check(0, "warm");
      r.powered = !without_12_v;
      r.dew.set(1, Mode::kOff, DewChannels::kSameDuty, r.powered);
      r.run(off);
      r.powered = true;
      r.probe(1, 10);
      r.automatic(1);
      r.run(1.1);
      r.check(0, "after off");
    }
    Learned r(50);
    r.dew.set(1, Mode::kManual, 50, true);
    r.probe(1, 11);
    r.run(off);
    r.automatic(1);
    r.check_goes_on(50, "after the same manual duty");
  }
}

void test_a_start_after_a_trip_forgets_the_loop_before() {
  for (const double off : {0.0, 1.5}) {
    Learned r(50);
    r.port.uv[0] = 2500000;
    for (int i = 0; i < 100 && r.dew.latched() == 0; ++i) r.run(0.1);
    TEST_ASSERT_EQUAL(1, r.dew.latched());
    r.port.load(1, 1000);
    r.dew.clear(1);
    r.dew.set(1, Mode::kManual, 50, true);
    r.run(off);
    r.automatic(1);
    r.check_goes_on(50, "after a trip");
  }
}

void test_the_loop_starts_again_after_the_other_rules() {
  Learned lost(50, [](Settings& s) { s.set_value(Key::dew_1_fallback, 50); });
  lost.sensor.plugged = false;
  lost.run(70);
  lost.check(50, "fallback");
  lost.probe(1, 11);
  lost.sensor.plugged = true;
  lost.run(7);
  lost.check(50, "after fallback");

  Learned r(70);
  r.no_probe(1);
  r.run(8);
  r.check(70, "without a probe");
  r.check_goes_on(70, "after the rule without a probe");
}

// Neither is a new start: the channel was automatic all the time.
void test_the_loop_goes_on_after_the_same_command_and_without_12_v() {
  Learned r(50);
  r.probe(1, 13);
  r.run(3);
  r.check(0, "warm");
  r.automatic(1);
  r.run(1.1);
  r.probe(1, 10);
  r.run(1.1);
  r.check(50, "after the same command");

  r.powered = false;
  r.probe(1, 9);
  r.run(600);
  r.powered = true;
  r.probe(1, 10);
  r.run(3);
  r.check(50, "after a loss of 12 V");
}

// FW-23: 5 s for the probe and 60 s for the Ambient Sensor are never shorter, whenever in the period of 1 s they are lost.
void test_the_times_at_every_phase() {
  for (int phase = 0; phase < 10; ++phase) {
    Rig r;
    r.probe(1, 9.5);
    r.run(10 + phase / 10.0);
    r.automatic(1);
    r.run(5);
    r.no_probe(1);
    int tenths = 0;
    while (tenths < 100 && r.duty(1) < 60) r.run(0.1), ++tenths;
    TEST_ASSERT_TRUE_MESSAGE(tenths > 50 && tenths <= 61, std::to_string(tenths).c_str());
  }
  for (int phase = 0; phase < 60; ++phase) {
    Rig r([](Settings& s) { s.set_value(Key::dew_1_fallback, 37); });
    r.run(10 + phase / 10.0);
    r.automatic(1);
    r.run(10);
    r.sensor.plugged = false;
    r.run(1);  // a measurement that was on its way
    std::uint32_t age = 0;
    AirReading a;
    TEST_ASSERT_TRUE(r.ambient.read(a, r.now, age));
    while (age < 70000 && r.duty(1) != 37) r.run(0.1), age += 100;
    TEST_ASSERT_TRUE_MESSAGE(age >= 60000 && age <= 61200, std::to_string(age).c_str());
  }
}

void test_a_latched_channel_stays_off() {
  Rig r;
  r.run(10);
  r.automatic(1);
  r.port.load(1, 1000);
  r.run(5);
  r.port.uv[0] = 2500000;
  r.run(5);
  TEST_ASSERT_EQUAL(1, r.dew.latched());
  TEST_ASSERT_EQUAL(Mode::kOff, r.dew.mode(1));
  TEST_ASSERT_EQUAL(Error::kLatchedFault, r.dew.set(1, Mode::kAutomatic, DewChannels::kSameDuty, true));
  r.port.load(1, 1000);
  r.dew.clear(1);
  r.run(100);
  TEST_ASSERT_EQUAL(0, r.duty(1));
  TEST_ASSERT_EQUAL(0, r.port.on);
  r.automatic(1);
  r.run(5);
  TEST_ASSERT_EQUAL(70, r.duty(1));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_the_rule_without_a_probe);
  RUN_TEST(test_the_loop_has_both_parts);
  RUN_TEST(test_the_loop_goes_on_from_the_duty_before);
  RUN_TEST(test_the_loop_does_not_wind_up);
  RUN_TEST(test_the_loop_over_its_whole_range);
  RUN_TEST(test_it_settles_on_every_optic);
  RUN_TEST(test_it_follows_a_night);
  RUN_TEST(test_it_settles_again_after_a_pause_of_12_v);
  RUN_TEST(test_a_strap_without_the_power_stays_at_max);
  RUN_TEST(test_a_warm_optic_is_not_heated);
  RUN_TEST(test_the_channels_are_independent);
  RUN_TEST(test_the_ambient_sensor_is_lost);
  RUN_TEST(test_a_probe_is_lost);
  RUN_TEST(test_a_jump_of_the_dew_point_acts_at_once);
  RUN_TEST(test_a_power_on_starts_at_0);
  RUN_TEST(test_a_reset_goes_on_with_the_duty_before);
  RUN_TEST(test_safe_mode);
  RUN_TEST(test_the_manual_duty_stays);
  RUN_TEST(test_an_old_integral_part_is_gone);
  RUN_TEST(test_every_start_forgets_the_loop_before);
  RUN_TEST(test_a_start_after_a_trip_forgets_the_loop_before);
  RUN_TEST(test_the_loop_starts_again_after_the_other_rules);
  RUN_TEST(test_the_loop_goes_on_after_the_same_command_and_without_12_v);
  RUN_TEST(test_the_times_at_every_phase);
  RUN_TEST(test_a_latched_channel_stays_off);
  return UNITY_END();
}
