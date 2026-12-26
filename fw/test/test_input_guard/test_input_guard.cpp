// SPDX-License-Identifier: GPL-3.0-or-later
// The latch and the voltage window of the 12 V input (FW-13, FW-16), with the real reader of the INA226 in front of it.
#include <unity.h>

#include <algorithm>
#include <functional>
#include <initializer_list>
#include <string>
#include <vector>

#include "../support/fake_dew.h"
#include "../support/fake_eeprom.h"
#include "../support/fake_input_switch.h"
#include "upbox/input_guard.h"
#include "upbox/supply_reader.h"

using namespace upbox;

void setUp() {}
void tearDown() {}

using State = InputGuard::State;

// The input stage: the INA226 before the hot-swap controller, which has limits of its own.
struct Stage : Ina226Port, InputPort {
  std::int32_t mv = 12000;
  std::function<std::int32_t(std::uint32_t)> load = [](std::uint32_t) { return 1000; };  // mA at a time
  std::int32_t sag_mohm = 0;  // of the cable
  bool silent = false, shunt_fails = false;
  int fail_every = 0;  // of the readings of the current
  bool slow = false;   // a transfer ends in the next millisecond. On the box both usually end in the same one
  bool converts = false;  // the reading is the last conversion of the INA226, with its own clock, 10 % slow
  FakeInputSwitch pin;
  std::uint32_t now = 0;
  SupplyReader reader{*this};
  bool limits_ok = true;

  std::int32_t ma() const { return through() ? load(now) : 0; }
  std::int32_t tap_mv() const { return mv - ma() * sag_mohm / 1000; }
  bool through() const { return limits_ok && !pin.off; }
  bool good() const { return reader.input_seen() && through(); }

  void start_read(std::uint8_t reg, std::uint8_t data[2]) override {
    busy_ = slow;
    failed_ = silent || (reg == 1 && (shunt_fails || (fail_every != 0 && ++reads_ % fail_every == 0)));
    const int value = reg == 1 ? ((converts ? converted_ma() : ma()) * 121 + 62) / 125 : tap_mv() * 4 / 5;
    if (failed_) return;
    data[0] = static_cast<std::uint8_t>(value >> 8);
    data[1] = static_cast<std::uint8_t>(value);
  }
  void start_write(std::uint8_t reg, const std::uint8_t data[2]) override {
    busy_ = slow;
    failed_ = silent;
    fast_ = !failed_ && reg == 0 && data[0] == 0x40 && data[1] == 0x17;  // shunt 332 us, bus 140 us, continuous
  }
  // The load changes with the millisecond, and the reading comes 0.02 to 0.3 ms into it.
  std::int32_t converted_ma() const {
    const std::int64_t shunt_us = fast_ ? 365 : 1210, cycle_us = fast_ ? 519 : 2420;
    const std::int64_t at_us = std::int64_t{now} * 1000 + 20 + now * 37 % 280;
    const std::int64_t begin = (at_us - shunt_us) / cycle_us * cycle_us;
    const auto first = static_cast<std::uint32_t>(begin / 1000);
    const std::int64_t in_first = std::min<std::int64_t>((first + 1) * std::int64_t{1000} - begin, shunt_us);
    std::int64_t sum = load(first) * in_first;
    if (in_first < shunt_us) sum += load(first + 1) * (shunt_us - in_first);
    return through() ? static_cast<std::int32_t>(sum / shunt_us) : 0;
  }
  Ina226Port::State state() override {
    if (busy_) {
      busy_ = false;
      return Ina226Port::State::kBusy;
    }
    return failed_ ? Ina226Port::State::kFailed : Ina226Port::State::kDone;
  }
  bool input(InputSample& s) const override { return reader.sample(s); }
  bool shunt(ShuntReading& r) const override { return reader.shunt(r); }
  bool inside_air(std::int32_t&) const override { return false; }

 private:
  bool busy_ = false, failed_ = false, fast_ = false;
  int reads_ = 0;
};

struct Rig {
  Settings settings;
  Stage stage;
  FakeEeprom own_eeprom;
  FakeEeprom& eeprom;
  InputMeter meter{stage, settings};
  InputGuard guard{stage.pin, stage, meter, settings, eeprom};
  bool save = false;  // keeps the bus

  explicit Rig(std::uint32_t start = 0) : Rig(own_eeprom, start) {}
  Rig(FakeEeprom& e, std::uint32_t start, bool latched = false, bool safe = false) : eeprom(e), safe_(safe) {
    stage.now = start;
    stage.pin.memory = latched;
    guard.start(safe);
  }
  void step() {
    const bool stored = !safe_ && guard.poll_store(stage.now, !save && !stage.reader.on_bus());
    if (!safe_) {
      for (int i = 0; i < 3; ++i) stage.reader.poll(stage.now, !save && !stored);  // the main loop is faster
    }
    guard.poll(stage.now, stage.good());
    ++stage.now;
  }
  void run(std::uint32_t ms) {
    for (; ms > 0; --ms) step();
  }
  // Milliseconds until the input is switched off or on, or `limit`.
  std::uint32_t until(bool off, std::uint32_t limit) {
    std::uint32_t ms = 0;
    for (; ms < limit && stage.pin.off != off; ++ms) step();
    return ms;
  }
  void draw(std::int32_t ma) {
    stage.load = [ma](std::uint32_t) { return ma; };
  }
  State state() const { return guard.state(stage.good()); }
  void expect_on(const std::string& what = "") const {
    TEST_ASSERT_FALSE_MESSAGE(guard.latched(), what.c_str());
    TEST_ASSERT_FALSE_MESSAGE(stage.pin.off, what.c_str());
    TEST_ASSERT_FALSE_MESSAGE(stage.pin.memory, what.c_str());
  }
  std::int32_t trip() const {
    std::int32_t ma = -1;
    guard.last_trip(ma);
    return ma;
  }

 private:
  bool safe_;
};

// ---- The latch

void test_the_level_itself_is_not_above_it() {
  Rig r;
  r.draw(5000);
  r.run(100);
  std::int32_t mv, at;
  TEST_ASSERT_TRUE(r.meter.read(mv, at));  // 5000 mA as the box measures it
  r.settings.set_value(Key::in_warn_ma, at);
  r.settings.set_value(Key::in_trip_ma, at);
  r.run(60000);
  TEST_ASSERT_FALSE(r.guard.warning());
  r.expect_on();
  r.settings.set_value(Key::in_warn_ma, at - 1);
  r.run(2);
  TEST_ASSERT_TRUE(r.guard.warning());
  r.run(60000);
  r.expect_on();
  r.settings.set_value(Key::in_trip_ma, at - 1);
  TEST_ASSERT_UINT32_WITHIN(5, 2000, r.until(true, 5000));
}

// The real PWM of the Dew Channels, which changes in whole milliseconds like the readings, and the INA226 between them.
void test_dew_pulses_count_as_their_mean() {
  constexpr std::uint32_t kMs = 9000;
  for (const int hz : {1, 2, 3, 4, 5, 6, 7, 8, 10, 13, 14, 20, 27, 33, 50, 52, 70, 80, 85, 99, 100}) {
    for (const int duty : {2, 13, 20, 26, 33, 44, 48, 66, 92, 99}) {
      for (const int straps : {1, 2}) {
        Settings settings;
        settings.set_value(Key::dew_pwm_hz, hz);
        FakeDew port;
        DewChannels dew{port, settings};
        dew.start(false);
        std::uint32_t t = 0;
        for (; t < 2000; ++t) dew.tick(t, true);
        for (int c = 1; c <= straps; ++c) {
          port.load(c, 1500);
          dew.set(c, DewChannels::Mode::kManual, duty, true);
        }
        std::vector<std::int32_t> pulses(kMs);
        std::int64_t sum = 0;
        for (std::int32_t& ma : pulses) {
          dew.tick(t++, true);
          ma = 1500 * ((port.on & 1) + (port.on >> 1 & 1));
          sum += ma;
        }
        const auto mean = static_cast<int>(sum / kMs);
        for (const int level : {1000, 1700, 2000, 11500}) {
          for (const int part : {980, 1020}) {
            const int base = level * part / 1000 - mean;  // the other loads
            if (base < 0) continue;
            Rig r;
            r.stage.converts = true;
            r.settings.set_value(Key::dew_pwm_hz, hz);
            r.settings.set_value(Key::in_trip_ma, level);
            const bool above = part > 1000;
            // Their on-time itself varies by 1 ms, so near 1000 mA the latch can need a little more. It never comes early.
            const int more = above ? std::max(0, 45 - level / 50) : 0;
            r.stage.load = [&, base, more](std::uint32_t now) { return base + more + pulses[now % kMs]; };
            const std::string what = std::to_string(hz) + " Hz, " + std::to_string(duty) + " %, " + std::to_string(straps) +
                                     " straps, level " + std::to_string(level);
            r.until(true, kMs);
            TEST_ASSERT_EQUAL_MESSAGE(above, r.guard.latched(), what.c_str());
          }
        }
      }
    }
  }
}

// `dew.pwm_hz` sets the time of the mean, so a new value begins a new one.
void test_a_new_pwm_frequency_starts_the_mean_again() {
  Rig r;
  r.draw(12000);
  r.run(2100);
  r.settings.set_value(Key::dew_pwm_hz, 7);
  r.run(2100);
  r.expect_on();
  TEST_ASSERT_LESS_THAN_UINT32(100, r.until(true, 1000));
}

// Time without a measurement does not count, and one failed reading does not start the 2 s again.
void test_failed_readings_only_pause_the_2_s() {
  for (const int every : {2, 3, 300}) {
    Rig r;
    r.stage.fail_every = every;
    r.draw(11450);
    r.run(60000);
    r.expect_on();
    r.draw(14000);
    TEST_ASSERT_LESS_THAN_UINT32_MESSAGE(2300, r.until(true, 10000), std::to_string(every).c_str());
  }
  for (const std::uint32_t silence : {900, 1100}) {  // it forgets after 1 s
    Rig r;
    r.draw(12000);
    r.run(2000);
    r.stage.shunt_fails = true;
    r.run(silence);
    r.stage.shunt_fails = false;
    r.run(1000);
    TEST_ASSERT_EQUAL(silence < 1000, r.guard.latched());
  }
}

void test_a_slow_bus_changes_nothing() {
  Rig r;
  r.stage.slow = true;
  r.draw(11400);
  r.run(60000);
  r.expect_on();
  r.draw(11600);
  TEST_ASSERT_UINT32_WITHIN(150, 2150, r.until(true, 5000));
}

void test_latches_above_the_level_after_2_s() {
  for (const int level : {1000, 5000, 11500}) {
    Rig r;
    r.settings.set_value(Key::in_trip_ma, level);
    r.draw(level * 995 / 1000);
    r.run(60000);
    r.expect_on(std::to_string(level));
    TEST_ASSERT_EQUAL(-1, r.trip());
    r.draw(level * 1005 / 1000);
    const std::uint32_t ms = r.until(true, 60000);
    TEST_ASSERT_UINT32_WITHIN(125, 2115, ms);  // the 2 s, after the mean has passed the level
    TEST_ASSERT_TRUE(r.guard.latched());
    TEST_ASSERT_TRUE(r.stage.pin.memory);
    TEST_ASSERT_INT32_WITHIN(level / 200, level * 1005 / 1000, r.trip());
    TEST_ASSERT_TRUE(r.state() == State::kOvercurrent);
    r.run(600000);
    TEST_ASSERT_TRUE(r.stage.pin.off);  // it stays off by itself
  }
}

void test_an_overload_shorter_than_2_s_does_not_latch() {
  for (std::uint32_t phase = 0; phase < 100; ++phase) {
    Rig r;
    r.draw(9000);
    r.run(1000 + phase);
    const std::uint32_t from = r.stage.now;
    r.stage.load = [from](std::uint32_t now) { return now - from < 1950 ? 15000 : 9000; };
    r.run(5000);
    r.expect_on(std::to_string(phase));
    r.stage.load = [](std::uint32_t) { return 15000; };
    TEST_ASSERT_LESS_THAN_UINT32(2250, r.until(true, 3000));
  }
}

void test_a_break_starts_the_2_s_again() {
  Rig r;
  r.stage.load = [](std::uint32_t now) { return now % 2000 < 1700 ? 13000 : 3000; };  // a pump
  r.run(60000);
  r.expect_on();
}

// The Dew Channels switch in the rhythm of the measurements, so a single reading can show the pulse every time.
void test_a_pulsed_load_counts_as_its_mean() {
  for (const int hz : {1, 2, 3, 5, 7, 9, 10, 11, 13, 20, 33, 50, 100}) {
    for (const int duty : {10, 30, 50, 80, 95}) {
      Rig r;
      const int pulse = 3000;  // both straps at once, the worst case
      const std::uint32_t period = 1000 / hz;
      const auto load = [=](int mean) {
        return [=](std::uint32_t now) {
          const int base = mean - pulse * duty / 100;
          return now % period < period * duty / 100 ? base + pulse : base;
        };
      };
      const std::string what = std::to_string(hz) + " Hz, " + std::to_string(duty) + " %";
      r.stage.load = load(11300);
      r.run(60000);
      r.expect_on(what);
      // Slower pulses are longer than the mean, so it follows them and starts the 2 s again: the input stays on.
      if (hz < 10) continue;
      r.stage.load = load(hz == 10 ? 11700 : 12000);
      TEST_ASSERT_LESS_THAN_UINT32_MESSAGE(4000, r.until(true, 4000), what.c_str());
    }
  }
}

void test_a_start_under_load() {
  for (std::uint32_t phase = 0; phase < 100; ++phase) {
    Rig r;
    r.stage.mv = 0;
    r.run(phase);
    r.stage.mv = 12000;
    const std::uint32_t from = r.stage.now;
    r.stage.load = [from](std::uint32_t now) {  // the capacitors, then motors and a Host that start
      const std::uint32_t t = now - from;
      return t < 42 ? 25000 : t < 1900 ? 14000 : 11300;
    };
    r.run(20000);
    r.expect_on(std::to_string(phase));
  }
}

// FW-10: 12 V goes for a moment some 200 times a second, or once for 0.42 s (#469).
void test_a_short_on_an_output_does_not_latch() {
  for (const int dip_mv : {0, 6400, 8500, 9500, 11000}) {
    for (std::uint32_t phase = 0; phase < 100; phase += 7) {
      Rig r;
      r.run(1000 + phase);
      const std::uint32_t from = r.stage.now;
      r.draw(25000);
      while (r.stage.now - from < 2700) {
        const std::uint32_t t = r.stage.now - from;
        const bool away = t % 5 < 2 || (t > 700 && t < 1120);
        r.stage.limits_ok = !away;
        r.stage.mv = away && t % 5 == 0 ? dip_mv : 12000;
        r.step();
      }
      r.stage.limits_ok = true;
      r.stage.mv = 12000;
      r.draw(1000);
      r.run(10000);
      r.expect_on(std::to_string(dip_mv) + " mV, phase " + std::to_string(phase));
    }
  }
}

void test_dropouts_near_the_level() {
  for (const std::uint32_t gap : {1, 5, 20, 100, 420, 1000, 2000}) {
    for (std::uint32_t phase = 0; phase < 100; phase += 9) {
      Rig r;
      r.draw(11400);
      r.run(1000 + phase);
      for (int i = 0; i < 10; ++i) {
        r.stage.mv = 0;
        r.stage.limits_ok = false;
        r.run(gap);
        r.stage.mv = 12000;
        r.stage.limits_ok = true;
        r.run(300);
      }
      r.expect_on(std::to_string(gap) + " ms, phase " + std::to_string(phase));
    }
  }
}

// An overload before the dropout does not count after it.
void test_a_dropout_starts_the_2_s_again() {
  Rig r;
  r.draw(12000);
  r.run(2100);
  r.expect_on();
  r.stage.limits_ok = false;
  r.run(2);
  r.stage.limits_ok = true;
  r.run(2000);
  r.expect_on();
  TEST_ASSERT_LESS_THAN_UINT32(300, r.until(true, 1000));
}

void test_usb_alone_does_nothing() {
  Rig r;
  r.stage.mv = 0;
  r.stage.limits_ok = false;
  r.run(60000);
  r.expect_on();
  TEST_ASSERT_TRUE(r.state() == State::kNoPower);
  TEST_ASSERT_FALSE(r.guard.warning());
}

void test_a_silent_ina226_does_nothing() {
  Rig r;
  r.draw(20000);
  r.run(1900);
  TEST_ASSERT_TRUE(r.guard.warning());
  r.stage.silent = true;
  r.run(60000);
  r.expect_on();
  TEST_ASSERT_FALSE(r.guard.warning());
  r.stage.silent = false;
  while (!r.stage.good()) r.step();
  r.run(1900);  // what it saw before does not count
  r.draw(1000);
  r.run(10000);
  r.expect_on();
}

void test_a_current_that_is_not_read_does_nothing() {
  Rig r;
  r.draw(20000);
  r.run(1900);
  r.stage.shunt_fails = true;
  r.run(60000);
  r.expect_on();
  TEST_ASSERT_TRUE(r.state() == State::kOn);
}

// Nothing is measured while a save keeps the bus. The overload may have ended.
void test_a_save_is_no_overload() {
  Rig r;
  r.draw(12000);
  r.run(2050);
  r.expect_on();
  r.save = true;
  r.run(1000);
  r.expect_on();
  r.save = false;
  r.draw(5000);
  r.run(10000);
  r.expect_on();
}

void test_an_overload_with_saves_still_latches() {
  Rig r;
  r.draw(12000);
  for (int i = 0; i < 10 && !r.guard.latched(); ++i) {
    r.save = true;
    r.run(300);
    r.save = false;
    r.run(700);
  }
  TEST_ASSERT_TRUE(r.guard.latched());
}

void test_the_clock_starts_again() {
  for (std::uint32_t before = 0; before < 6000; before += 97) {
    Rig r(0U - before);
    r.draw(11000);
    r.run(3000);
    r.expect_on();
    r.draw(12000);
    TEST_ASSERT_UINT32_WITHIN(150, 2100, r.until(true, 10000));
  }
}

void test_calibration_and_settings_count() {
  Rig r;
  r.draw(11000);
  r.run(5000);
  r.settings.set_value(Key::cal_in_gain, 10500);  // 11.55 A
  TEST_ASSERT_LESS_THAN_UINT32(2250, r.until(true, 3000));
  TEST_ASSERT_INT32_WITHIN(5, 11550, r.trip());
}

void test_warning() {
  Rig r;
  r.draw(10950);
  r.run(5000);
  TEST_ASSERT_FALSE(r.guard.warning());
  r.draw(11050);
  r.run(300);
  TEST_ASSERT_TRUE(r.guard.warning());
  r.run(60000);
  r.expect_on();
  r.draw(10950);
  r.run(300);
  TEST_ASSERT_FALSE(r.guard.warning());
  r.settings.set_value(Key::in_warn_ma, 5000);
  r.run(20);
  TEST_ASSERT_TRUE(r.guard.warning());
  r.stage.mv = 0;
  r.stage.limits_ok = false;
  r.run(1);
  TEST_ASSERT_FALSE(r.guard.warning());
}

// ---- Release

// The hot-swap controller needs a moment to start. That is no loss of 12 V.
void test_state_while_the_input_comes_on() {
  Rig r;
  r.draw(12000);
  r.until(true, 5000);
  r.draw(1000);
  r.run(100);
  r.stage.limits_ok = false;  // it starts
  TEST_ASSERT_EQUAL(0, static_cast<int>(r.guard.release()));
  TEST_ASSERT_TRUE(r.state() == State::kOn);
  for (int i = 0; i < 400; ++i) {
    r.step();
    TEST_ASSERT_TRUE(r.state() == State::kOn);
  }
  r.stage.limits_ok = true;
  r.run(300);
  TEST_ASSERT_TRUE(r.state() == State::kOn);
  r.stage.limits_ok = false;  // off again without the firmware
  r.step();
  TEST_ASSERT_TRUE(r.state() == State::kNoPower);

  Rig stuck;
  stuck.draw(12000);
  stuck.until(true, 5000);
  stuck.stage.limits_ok = false;
  stuck.guard.release();
  stuck.run(600);
  TEST_ASSERT_TRUE(stuck.state() == State::kNoPower);

  Rig held;
  held.stage.mv = 9500;
  held.run(3000);
  held.stage.mv = 12000;
  held.stage.limits_ok = false;
  held.until(false, 6000);
  TEST_ASSERT_TRUE(held.state() == State::kOn);

  Rig unplugged;
  unplugged.draw(12000);
  unplugged.until(true, 5000);
  unplugged.stage.mv = 0;
  TEST_ASSERT_LESS_THAN_UINT32(3000, unplugged.until(false, 3000));
  TEST_ASSERT_TRUE(unplugged.state() == State::kNoPower);
}

void test_release() {
  Rig r;
  r.draw(12000);
  r.until(true, 5000);
  r.run(100);
  TEST_ASSERT_EQUAL(0, static_cast<int>(r.guard.release()));
  r.expect_on();
  r.run(1900);  // the overload is still there
  r.expect_on();
  TEST_ASSERT_LESS_THAN_UINT32(400, r.until(true, 1000));
  r.draw(1000);
  r.guard.release();
  r.run(60000);
  r.expect_on();
  TEST_ASSERT_EQUAL(0, static_cast<int>(r.guard.release()));  // nothing to release
  r.expect_on();
}

void test_release_needs_the_voltage() {
  for (const std::int32_t mv : {0, 5000, 9000, 9999, 10000, 12000, 15500, 15502, 20000}) {
    Rig r;
    r.draw(12000);
    r.until(true, 5000);
    r.stage.mv = mv;
    r.run(120);  // measured
    const bool inside = mv >= 10000 && mv <= 15500;
    TEST_ASSERT_EQUAL_MESSAGE(inside ? 0 : 7, static_cast<int>(r.guard.release()), std::to_string(mv).c_str());
    TEST_ASSERT_EQUAL(!inside, r.stage.pin.off);
    TEST_ASSERT_EQUAL(!inside, r.stage.pin.memory);
  }
  Rig r;
  r.draw(12000);
  r.until(true, 5000);
  r.stage.mv = 9500;
  r.run(3000);  // now held off as well
  r.stage.mv = 10500;
  r.run(1000);
  TEST_ASSERT_EQUAL(7, static_cast<int>(r.guard.release()));
  r.stage.silent = true;
  r.run(200);
  TEST_ASSERT_EQUAL(7, static_cast<int>(r.guard.release()));
  TEST_ASSERT_TRUE(r.guard.latched());
}

void test_without_a_latch_release_changes_nothing() {
  Rig r;
  r.stage.mv = 9500;
  r.run(1000);
  TEST_ASSERT_EQUAL(7, static_cast<int>(r.guard.release()));
  r.run(2000);
  TEST_ASSERT_TRUE(r.stage.pin.off);
  TEST_ASSERT_EQUAL(7, static_cast<int>(r.guard.release()));
  TEST_ASSERT_TRUE(r.stage.pin.off);
}

// The box runs on from USB, and unplugging releases the latch as a power-on does.
void test_unplugging_releases_the_latch() {
  Rig r;
  r.draw(12000);
  r.until(true, 5000);
  r.stage.mv = 0;
  r.run(1900);
  TEST_ASSERT_TRUE(r.guard.latched());
  r.stage.mv = 12000;  // a contact that bounces is not enough
  r.run(5000);
  TEST_ASSERT_TRUE(r.guard.latched());
  r.stage.mv = 0;
  r.run(2300);
  r.expect_on();
  TEST_ASSERT_INT32_WITHIN(10, 12000, r.trip());
}

void test_a_silent_ina226_does_not_release() {
  Rig r;
  r.draw(12000);
  r.until(true, 5000);
  r.stage.silent = true;
  r.run(60000);
  TEST_ASSERT_TRUE(r.guard.latched());
  TEST_ASSERT_TRUE(r.stage.pin.off);
}

// ---- Resets

void test_a_reset_keeps_the_latch() {
  FakeEeprom e;
  {
    Rig r(e, 0);
    r.draw(12000);
    r.until(true, 5000);
    r.run(20);
  }
  Rig r(e, 0, true);
  TEST_ASSERT_TRUE(r.stage.pin.off);  // before the first measurement
  TEST_ASSERT_TRUE(r.state() == State::kOvercurrent);
  TEST_ASSERT_INT32_WITHIN(10, 12000, r.trip());
  r.run(60000);
  TEST_ASSERT_TRUE(r.stage.pin.off);
  TEST_ASSERT_EQUAL(0, static_cast<int>(r.guard.release()));
  r.expect_on();
}

void test_a_start_without_a_latch_leaves_the_input_on() {
  for (const bool safe : {false, true}) {
    FakeEeprom e;
    Rig r(e, 0, false, safe);
    r.expect_on();
    r.run(5000);
    r.expect_on();
  }
}

void test_safe_mode_only_keeps_a_latch() {
  FakeEeprom e;
  Rig r(e, 0, true, true);
  r.run(60000);
  TEST_ASSERT_TRUE(r.stage.pin.off);
  TEST_ASSERT_TRUE(r.state() == State::kOvercurrent);
  TEST_ASSERT_EQUAL(19, static_cast<int>(r.guard.release()));
  TEST_ASSERT_TRUE(r.guard.latched());
  Rig on(e, 0, false, true);
  on.draw(20000);
  on.stage.mv = 9500;
  on.run(60000);
  on.expect_on();
}

// ---- The voltage window

void test_voltage_levels() {
  for (const std::int32_t mv : {9000, 9998, 15502, 17000}) {
    Rig r;
    r.run(1000);
    r.stage.mv = mv;
    TEST_ASSERT_UINT32_WITHIN(110, 2100, r.until(true, 60000));
    TEST_ASSERT_TRUE(r.state() == State::kVoltage);
    TEST_ASSERT_FALSE(r.guard.latched());
    TEST_ASSERT_FALSE(r.stage.pin.memory);
    TEST_ASSERT_EQUAL(-1, r.trip());
  }
  for (const std::int32_t mv : {8998, 10000, 11000, 15000, 15500}) {
    Rig r;
    r.run(1000);
    r.stage.mv = mv;
    r.run(60000);
    r.expect_on(std::to_string(mv));
  }
}

void test_voltage_recovery() {
  for (const std::int32_t outside : {9500, 16000}) {
    for (const std::int32_t mv : {9000, 10000, 10798, 15002, 15500}) {
      Rig r;
      r.stage.mv = outside;
      r.run(3000);
      r.stage.mv = mv;
      r.run(60000);
      TEST_ASSERT_TRUE_MESSAGE(r.stage.pin.off, std::to_string(mv).c_str());
    }
    for (const std::int32_t mv : {10800, 12000, 15000}) {
      Rig r;
      r.stage.mv = outside;
      r.run(3000);
      r.stage.mv = mv;
      const std::uint32_t changed = r.stage.now;
      InputSample first{};
      for (int i = 0; i < 200 && (!r.stage.reader.sample(first) || first.at_ms < changed); ++i) r.step();
      r.until(false, 60000);
      TEST_ASSERT_UINT32_WITHIN(25, 5025, r.stage.now - first.at_ms);  // since the first good measurement
      r.run(60000);
      r.expect_on();
    }
  }
}

void test_a_break_starts_the_recovery_again() {
  Rig r;
  r.stage.mv = 9500;
  r.run(3000);
  r.stage.mv = 12000;
  r.run(4500);
  r.stage.mv = 10500;
  r.run(200);
  r.stage.mv = 12000;
  r.run(4800);
  TEST_ASSERT_TRUE(r.stage.pin.off);
  TEST_ASSERT_LESS_THAN_UINT32(500, r.until(false, 1000));
}

void test_a_short_dip_holds_nothing_off() {
  for (const std::int32_t mv : {9500, 15800}) {
    for (std::uint32_t phase = 0; phase < 100; phase += 3) {
      Rig r;
      r.run(1000 + phase);
      for (int i = 0; i < 5; ++i) {
        r.stage.mv = mv;
        r.run(1950);
        r.stage.mv = 12000;
        r.run(150);
      }
      r.expect_on(std::to_string(phase));
    }
  }
}

// The load pulls the voltage down, and it recovers without the load.
void test_a_weak_supply_goes_on_and_off_slowly() {
  Rig r;
  r.stage.mv = 11000;
  r.stage.sag_mohm = 110;  // the leads of #413
  r.draw(10000);
  int changes = 0;
  bool off = false;
  for (int i = 0; i < 70000; ++i) {
    r.step();
    changes += r.stage.pin.off != off;
    off = r.stage.pin.off;
  }
  TEST_ASSERT_UINT32_WITHIN(2, 20, static_cast<std::uint32_t>(changes));  // 2 s on, 5 s off
  TEST_ASSERT_FALSE(r.guard.latched());
}

void test_no_12_v_holds_nothing_off() {
  Rig r;
  r.stage.mv = 9500;
  r.run(3000);
  TEST_ASSERT_TRUE(r.stage.pin.off);
  r.stage.mv = 0;
  TEST_ASSERT_LESS_THAN_UINT32(110, r.until(false, 1000));
  TEST_ASSERT_TRUE(r.state() == State::kNoPower);
  r.run(1000);
  r.stage.mv = 12000;  // plugged in again: on at once
  r.run(200);
  r.expect_on();
  TEST_ASSERT_TRUE(r.state() == State::kOn);
}

void test_a_silent_ina226_ends_the_hold_off() {
  Rig r;
  r.stage.mv = 16000;
  r.run(3000);
  r.stage.silent = true;
  r.run(9900);
  TEST_ASSERT_TRUE(r.stage.pin.off);  // a disturbed transfer changes nothing
  r.run(300);
  r.expect_on();
}

// The hot-swap controller switches off by its own limits first (REQ-IP).
void test_state_when_the_hot_swap_controller_is_off() {
  struct Case {
    std::int32_t mv;
    State state;
  };
  for (const Case& c : {Case{0, State::kNoPower}, {8998, State::kNoPower}, {9000, State::kVoltage},
                        {10000, State::kVoltage}, {10798, State::kVoltage}, {10800, State::kNoPower},
                        {12000, State::kNoPower}, {14068, State::kNoPower}, {14070, State::kVoltage},
                        {16000, State::kVoltage}}) {
    Rig r;
    r.stage.mv = c.mv;
    r.stage.limits_ok = false;
    r.run(500);
    TEST_ASSERT_TRUE_MESSAGE(r.state() == c.state, std::to_string(c.mv).c_str());
  }
  for (const std::int32_t mv : {14070, 14720, 15000, 15500}) {  // it is on
    Rig r;
    r.stage.mv = mv;
    r.run(500);
    TEST_ASSERT_TRUE_MESSAGE(r.state() == State::kOn, std::to_string(mv).c_str());
  }
}

// ---- The last trip

void test_the_trip_is_stored_at_once() {
  FakeEeprom e;
  Rig r(e, 0);
  r.draw(12000);
  r.until(true, 5000);
  TEST_ASSERT_INT32_WITHIN(10, 12000, r.trip());
  std::uint32_t ms = 0;
  for (; e.writes == 0 && ms < 100; ++ms) r.step();
  TEST_ASSERT_LESS_THAN_UINT32(5, ms);
  while (r.guard.on_bus()) r.step(), ++ms;
  TEST_ASSERT_LESS_THAN_UINT32(20, ms);  // written, waited for and read back
  TEST_ASSERT_EQUAL(1, e.writes);
  TEST_ASSERT_FALSE(r.guard.store_failed());
  Rig next(e, 0);
  TEST_ASSERT_EQUAL(r.trip(), next.trip());
}

void test_the_store_waits_for_the_bus() {
  FakeEeprom e;
  TripStore t(e);
  t.store(11600);
  for (std::uint32_t ms = 0; ms < 300; ++ms) TEST_ASSERT_FALSE(t.poll(ms, false));
  TEST_ASSERT_FALSE(t.on_bus());
  TEST_ASSERT_EQUAL(0, e.writes);
  TEST_ASSERT_TRUE(t.poll(300, true));
  TEST_ASSERT_TRUE(t.on_bus());
  std::uint32_t ms = 301;
  while (t.poll(ms, false)) ++ms;
  TEST_ASSERT_LESS_THAN_UINT32(320, ms);
  TEST_ASSERT_EQUAL(1, e.writes);
}

void test_a_blank_or_damaged_record_is_no_trip() {
  FakeEeprom e;
  std::int32_t ma = 77;
  TripStore t(e);
  t.load();
  TEST_ASSERT_FALSE(t.read(ma));
  t.store(11600);
  for (std::uint32_t ms = 0; ms < 50; ++ms) t.poll(ms, true);
  for (int i = 0; i < TripStore::kSize; ++i) {
    e.memory[TripStore::kAddress + i] ^= 1;
    TripStore next(e);
    next.load();
    TEST_ASSERT_FALSE(next.read(ma));
    e.memory[TripStore::kAddress + i] ^= 1;
  }
  TEST_ASSERT_EQUAL(77, ma);
  e.silent = true;
  t.load();
  TEST_ASSERT_FALSE(t.read(ma));
  e.silent = false;
  t.load();
  TEST_ASSERT_TRUE(t.read(ma));
  TEST_ASSERT_EQUAL(11600, ma);
}

void test_the_record_leaves_the_settings_alone() {
  FakeEeprom e;
  TripStore t(e);
  t.store(38098);  // the largest value of input_ma()
  for (std::uint32_t ms = 0; ms < 50; ++ms) t.poll(ms, true);
  for (std::size_t i = 0; i < e.memory.size(); ++i) {
    if (i < TripStore::kAddress || i >= TripStore::kAddress + TripStore::kSize) TEST_ASSERT_EQUAL(0xFF, e.memory[i]);
  }
  t.load();
  std::int32_t ma = 0;
  TEST_ASSERT_TRUE(t.read(ma));
  TEST_ASSERT_EQUAL(38098, ma);
}

void test_a_write_that_fails() {
  for (const int fails : {1, 2, 3}) {
    FakeEeprom e;
    e.fail_writes = fails;
    TripStore t(e);
    t.store(11600);
    for (std::uint32_t ms = 0; ms < 100; ++ms) t.poll(ms, true);
    TEST_ASSERT_FALSE(t.on_bus());
    TEST_ASSERT_EQUAL(fails == 3, t.failed());
    TEST_ASSERT_FALSE(t.failed());  // once
    std::int32_t ma = 0;
    TEST_ASSERT_TRUE(t.read(ma));
    TEST_ASSERT_EQUAL(11600, ma);
  }
  FakeEeprom e;
  e.protect = true;  // accepts, but stores nothing
  TripStore t(e);
  t.store(11600);
  for (std::uint32_t ms = 0; ms < 100; ++ms) t.poll(ms, true);
  TEST_ASSERT_TRUE(t.failed());
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_the_level_itself_is_not_above_it);
  RUN_TEST(test_dew_pulses_count_as_their_mean);
  RUN_TEST(test_a_new_pwm_frequency_starts_the_mean_again);
  RUN_TEST(test_failed_readings_only_pause_the_2_s);
  RUN_TEST(test_a_slow_bus_changes_nothing);
  RUN_TEST(test_state_while_the_input_comes_on);
  RUN_TEST(test_latches_above_the_level_after_2_s);
  RUN_TEST(test_an_overload_shorter_than_2_s_does_not_latch);
  RUN_TEST(test_a_break_starts_the_2_s_again);
  RUN_TEST(test_a_pulsed_load_counts_as_its_mean);
  RUN_TEST(test_a_start_under_load);
  RUN_TEST(test_a_short_on_an_output_does_not_latch);
  RUN_TEST(test_dropouts_near_the_level);
  RUN_TEST(test_a_dropout_starts_the_2_s_again);
  RUN_TEST(test_usb_alone_does_nothing);
  RUN_TEST(test_a_silent_ina226_does_nothing);
  RUN_TEST(test_a_current_that_is_not_read_does_nothing);
  RUN_TEST(test_a_save_is_no_overload);
  RUN_TEST(test_an_overload_with_saves_still_latches);
  RUN_TEST(test_the_clock_starts_again);
  RUN_TEST(test_calibration_and_settings_count);
  RUN_TEST(test_warning);
  RUN_TEST(test_release);
  RUN_TEST(test_release_needs_the_voltage);
  RUN_TEST(test_without_a_latch_release_changes_nothing);
  RUN_TEST(test_unplugging_releases_the_latch);
  RUN_TEST(test_a_silent_ina226_does_not_release);
  RUN_TEST(test_a_reset_keeps_the_latch);
  RUN_TEST(test_a_start_without_a_latch_leaves_the_input_on);
  RUN_TEST(test_safe_mode_only_keeps_a_latch);
  RUN_TEST(test_voltage_levels);
  RUN_TEST(test_voltage_recovery);
  RUN_TEST(test_a_break_starts_the_recovery_again);
  RUN_TEST(test_a_short_dip_holds_nothing_off);
  RUN_TEST(test_a_weak_supply_goes_on_and_off_slowly);
  RUN_TEST(test_no_12_v_holds_nothing_off);
  RUN_TEST(test_a_silent_ina226_ends_the_hold_off);
  RUN_TEST(test_state_when_the_hot_swap_controller_is_off);
  RUN_TEST(test_the_trip_is_stored_at_once);
  RUN_TEST(test_the_store_waits_for_the_bus);
  RUN_TEST(test_a_blank_or_damaged_record_is_no_trip);
  RUN_TEST(test_the_record_leaves_the_settings_alone);
  RUN_TEST(test_a_write_that_fails);
  return UNITY_END();
}
