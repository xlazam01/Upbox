// SPDX-License-Identifier: GPL-3.0-or-later
// Losses of 12 V with the real SupplyReader, PowerOutputs and DewChannels: a short that takes 12 V down latches its output
// whatever the input voltage is during the losses, at every phase of the measurement of the input every 100 ms (#504).
#include <unity.h>

#include <cstdio>
#include <initializer_list>

#include "../support/fake_dew.h"
#include "../support/fake_outputs.h"
#include "upbox/dew_channels.h"
#include "upbox/power_outputs.h"
#include "upbox/supply_reader.h"

using namespace upbox;

void setUp() {}
void tearDown() {}

constexpr std::int32_t uv_of(std::int32_t ma) { return static_cast<std::int32_t>(std::int64_t{ma} * 15000 / 148) + 1; }

struct FakeIna : Ina226Port {
  int mv = 12000;
  bool answers = true;
  void start_read(std::uint8_t reg, std::uint8_t data[2]) override {
    const int value = reg == 2 ? mv * 4 / 5 : 0;
    data[0] = static_cast<std::uint8_t>(value >> 8), data[1] = static_cast<std::uint8_t>(value);
  }
  void start_write(std::uint8_t, const std::uint8_t[2]) override {}
  State state() override { return answers ? State::kDone : State::kFailed; }
};

// The box as src/main.cpp connects it, one step per millisecond. At the start 12 V is off.
struct Box {
  static constexpr int kPgdMv = 5000;  // LM5069, 8.3.6: when VIN rises, PGD is high up to about 5 V

  Settings settings;
  FakeOutputs port;
  FakeDew dew_port;
  FakeIna ina;
  SupplyReader reader{ina};
  PowerOutputs outputs{port, settings};
  DewChannels dew{dew_port, settings};
  std::uint32_t now = 0xFFFFF000;  // the clock wraps in every test
  bool good = false;               // what the box knows of 12 V
  int late = 0;                    // the INA226 converts for 0.52 ms: its value can be one step old
  int before = 0;
  bool was_through = true;

  Box() {
    port.uv[0] = port.uv[1] = port.uv[2] = 0;
    outputs.start();
    dew.start(false);
  }
  // `through`: the hot-swap switch is on. `mv`: the input.
  void step(bool through, int mv) {
    const bool pgd = through || mv < kPgdMv;
    good = reader.input_seen() && pgd;
    outputs.tick(now, good, pgd);
    dew.tick(now, good);
    ina.mv = late != 0 ? before : mv;
    before = mv;
    reader.poll(now, true);
    ++now;
  }
  void run(int ms, bool through = true, int mv = 12000) {
    for (; ms > 0; --ms) step(through, mv);
  }
  void sample(int output, std::int32_t ma) { port.peak_uv[output - 1] = (port.on >> (output - 1) & 1) != 0 ? uv_of(ma) : 0; }
  void all_on() {
    run(200);
    outputs.set(2, true, false, true);
    outputs.set(3, true, false, true);
    run(1300);
  }
};

struct Pattern {
  int low, high;  // ms without 12 V and with it
  int mv;         // the input during a loss
};
constexpr Pattern kPatterns[] = {
    {1, 1, 12000}, {1, 1, 7000}, {4, 1, 7000}, {2, 3, 7000}, {3, 2, 8990}, {9, 1, 7000}, {5, 5, 7000},
    {2, 8, 9010},  {23, 1, 7000}, {1, 19, 7000}, {2, 18, 5100}, {2, 20, 7000}, {1, 24, 7000}};

// Milliseconds from the first loss to the latch of output 2, or `limit`. `losses`: so many, 0 goes on. The high sample
// comes with each loss.
int short_on_two(int phase, const Pattern& p, int losses, int late, int limit) {
  Box b;
  b.late = late;
  b.all_on();
  b.run(phase);
  const int period = p.low + p.high;
  for (int ms = 0; ms < limit; ++ms) {
    const int at = ms % period;
    const bool lost = at < p.low && (losses == 0 || ms / period < losses);
    b.sample(2, lost && at == 0 ? 15000 : 0);
    b.step(!lost, lost ? p.mv : 12000);
    if ((b.port.on & 5) != 5) return -1;
    if ((b.port.on & 2) == 0) return ms;
  }
  return limit;
}

void test_five_losses_latch_at_every_phase() {
  int missed = 0, late_ones = 0, runs = 0;
  for (const Pattern& p : kPatterns) {
    int bad = 0, worst = 0;
    const int fifth = 4 * (p.low + p.high);
    for (int phase = 0; phase < 100; ++phase) {
      for (const int late : {0, 1}) {
        ++runs;
        const int ms = short_on_two(phase, p, 5, late, 400);
        TEST_ASSERT_TRUE_MESSAGE(ms >= 0, "another output latched");
        if (ms == 400) ++bad;
        else if (ms > worst) worst = ms;
        late_ones += ms != 400 && ms > fifth + 2;
      }
    }
    if (bad != 0) std::printf("lost %d ms, back %d ms, input %d mV: no latch at %d of 200\n", p.low, p.high, p.mv, bad);
    missed += bad;
  }
  std::printf("%d runs, %d without a latch, %d later than 2 ms after the fifth loss\n", runs, missed, late_ones);
  TEST_ASSERT_EQUAL_INT(0, missed);
  TEST_ASSERT_EQUAL_INT(0, late_ones);
}

// A measurement below 9 V shows a loss that HSWAP_PGD has shown already. It is no loss of its own.
void test_four_losses_never_latch() {
  for (const Pattern& p : kPatterns) {
    for (int phase = 0; phase < 100; ++phase) {
      for (const int late : {0, 1}) {
        Box b;
        b.late = late;
        b.all_on();
        b.run(phase);
        for (int ms = 0; ms < 300; ++ms) {
          const int period = p.low + p.high;
          const bool lost = ms % period < p.low && ms / period < 4;
          b.sample(2, ms / period < 4 ? 15000 : 0);  // also in the milliseconds with 12 V
          b.step(!lost, lost ? p.mv : 12000);
        }
        TEST_ASSERT_EQUAL_HEX8(7, b.port.on);
      }
    }
  }
}

// The input falls slowly, so its measurement can show a loss up to 3 ms before HSWAP_PGD does. That is still one loss.
void test_a_loss_that_the_measurement_shows_first() {
  for (const int period : {8, 10, 20}) {
    for (int phase = 0; phase < 100; ++phase) {
      for (const int late : {0, 1}) {
        Box b;
        b.late = late;
        b.all_on();
        b.run(phase);
        for (int ms = 0; ms < 300; ++ms) {
          const int at = ms / period < 4 ? ms % period : period;
          b.sample(2, at <= 3 ? 15000 : 0);  // from the dip to the fall of HSWAP_PGD
          b.step(at < 3 || at > 4, at <= 4 ? 7000 : 12000);
        }
        TEST_ASSERT_EQUAL_HEX8(7, b.port.on);
      }
    }
  }
}

// #469: the first loss can last 0.42 s, and the input is back at 12 V while the hot-swap controller starts again.
void test_a_short_after_a_long_loss() {
  for (int phase = 0; phase < 100; ++phase) {
    for (const int back : {1, 5, 422}) {  // ms after which the input is back
      Box b;
      b.all_on();
      b.run(phase);
      b.sample(2, 15000);
      b.step(false, 7000);
      b.sample(2, 0);
      for (int ms = 1; ms < 422; ++ms) b.step(false, ms < back ? 7000 : 12000);
      b.run(4);
      int ms = 0;
      for (; ms < 100 && (b.port.on & 2) != 0; ++ms) {
        const bool lost = ms % 5 < 1;
        b.sample(2, lost ? 15000 : 0);
        b.step(!lost, lost ? 7000 : 12000);
      }
      TEST_ASSERT_EQUAL_HEX8(5, b.port.on);
      TEST_ASSERT_LESS_OR_EQUAL_INT(23, ms);  // the five short ones
    }
  }
}

// Below about 5 V the hot-swap controller does not pull HSWAP_PGD down, so it is high and only the measurement shows the loss.
// Such a loss counts once, as before.
void test_a_loss_that_only_the_measurement_shows() {
  Box b;
  b.all_on();
  for (int i = 0; i < 20; ++i) {
    b.sample(2, 15000);
    b.run(150, true, 2000);
    TEST_ASSERT_FALSE(b.good);
    b.run(150);
    TEST_ASSERT_TRUE(b.good);
  }
  TEST_ASSERT_EQUAL_HEX8(7, b.port.on);  // never five in 100 ms
}

// The INA226 stops answering while the box runs. The box then reports no 12 V, but a short still latches after five
// losses, and four latch nothing.
void test_the_count_without_the_measurement() {
  for (int phase = 0; phase < 100; ++phase) {
    for (const int losses : {4, 5}) {
      Box b;
      b.all_on();
      b.ina.answers = false;
      b.run(300 + phase);
      TEST_ASSERT_FALSE(b.good);
      TEST_ASSERT_EQUAL_HEX8(7, b.port.on);
      int ms = 0;
      for (; ms < 200 && (b.port.on & 2) != 0; ++ms) {
        const bool lost = ms % 5 == 0 && ms / 5 < losses;
        b.sample(2, lost ? 15000 : 0);
        b.step(!lost, lost ? 7000 : 12000);
      }
      TEST_ASSERT_EQUAL_HEX8(losses == 5 ? 5 : 7, b.port.on);
      if (losses == 5) TEST_ASSERT_LESS_OR_EQUAL_INT(23, ms);
    }
  }
}

// Healthy devices that charge their capacitors whenever 12 V comes, with the current of a short.
void charge(Box& b, bool through) {
  for (int n = 1; n <= 3; ++n) b.sample(n, through && !b.was_through ? 20000 : 0);
  b.was_through = through;
}

void test_one_loss_of_any_length_latches_nothing() {
  for (int ms = 1; ms <= 2000; ms += ms < 130 ? 1 : 37) {
    for (const int mv : {0, 7000, 12000}) {
      Box b;
      b.all_on();
      b.run(ms * 7 % 100);
      for (int i = 0; i < ms + 300; ++i) {
        const bool through = i >= ms;
        charge(b, through);
        b.step(through, through ? 12000 : mv);
        if (!through) TEST_ASSERT_TRUE(!b.good || mv < Box::kPgdMv);
      }
      TEST_ASSERT_TRUE(b.good);
      TEST_ASSERT_EQUAL_HEX8(7, b.port.on);
      TEST_ASSERT_EQUAL_HEX8(0, b.outputs.latched());
    }
  }
}

// The input falls slowly, or the plug is pulled, with rated loads. The hot-swap switch opens at 9.85 V. Then 12 V comes
// back. Nothing latches, and the box reports that 12 V is gone.
void test_a_falling_input_and_a_pulled_plug() {
  for (const int step_mv : {1, 7, 60, 1000, 12000}) {
    for (int phase = 0; phase < 100; phase += 3) {
      Box b;
      b.all_on();
      b.port.uv[0] = uv_of(5000), b.port.uv[1] = b.port.uv[2] = uv_of(3000);
      b.run(phase);
      int mv = 12000;
      for (; mv > 0; mv -= step_mv) {
        if (mv < 9850) b.port.uv[0] = b.port.uv[1] = b.port.uv[2] = 0;
        charge(b, mv >= 9850);
        b.step(mv >= 9850, mv);
      }
      b.run(3000, false, 0);  // HSWAP_PGD is high again
      TEST_ASSERT_FALSE(b.good);
      TEST_ASSERT_EQUAL_INT(static_cast<int>(PowerOutputs::State::kNotAvailable), static_cast<int>(b.outputs.state(2, b.good)));
      for (; mv < 12000; mv += step_mv) charge(b, mv >= 10200), b.step(mv >= 10200, mv);
      b.run(300);
      TEST_ASSERT_TRUE(b.good);
      TEST_ASSERT_EQUAL_HEX8(7, b.port.on);
      TEST_ASSERT_EQUAL_HEX8(0, b.outputs.latched());
    }
  }
}

// At a power-on the contact bounces, or a weak supply starts again and again, into the capacitors of the Host.
void test_a_power_on_latches_nothing() {
  for (const int mv : {0, 7000, 12000}) {
    for (int low = 1; low <= 9; ++low) {
      Box b;
      b.port.on = 7;
      for (int i = 0; i < 3000; ++i) {
        const bool through = i % (low + 3) >= low;
        charge(b, through);
        b.step(through, through ? 12000 : mv);
      }
      TEST_ASSERT_EQUAL_HEX8(0, b.outputs.latched());
    }
  }
}

// A strap that is shorted latches after three losses at every phase, and never the Host Output, which recharges a device
// with the current of a short.
void test_a_shorted_strap_at_every_phase() {
  for (int phase = 0; phase < 100; ++phase) {
    for (const int mv : {7000, 12000}) {
      Box b;
      b.run(1300);
      b.dew_port.load(1, 1000), b.dew_port.load(2, 1000);
      b.dew.set(1, DewChannels::Mode::kManual, 100, true);
      b.run(phase);
      int losses = 0;
      bool through = true;
      for (int ms = 0; ms < 2000; ++ms) {
        const bool lost = through && (b.dew_port.on & 1) != 0;
        losses += lost;
        through = !lost;
        b.sample(1, 20000);
        b.step(through, through ? 12000 : mv);
      }
      TEST_ASSERT_EQUAL_INT(3, losses);
      TEST_ASSERT_EQUAL_HEX8(1, b.dew.latched());
      TEST_ASSERT_EQUAL_HEX8(0, b.outputs.latched());
    }
  }
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_five_losses_latch_at_every_phase);
  RUN_TEST(test_four_losses_never_latch);
  RUN_TEST(test_a_loss_that_the_measurement_shows_first);
  RUN_TEST(test_a_short_after_a_long_loss);
  RUN_TEST(test_a_loss_that_only_the_measurement_shows);
  RUN_TEST(test_the_count_without_the_measurement);
  RUN_TEST(test_one_loss_of_any_length_latches_nothing);
  RUN_TEST(test_a_falling_input_and_a_pulled_plug);
  RUN_TEST(test_a_power_on_latches_nothing);
  RUN_TEST(test_a_shorted_strap_at_every_phase);
  return UNITY_END();
}
