// SPDX-License-Identifier: GPL-3.0-or-later
// Moves on the simulated drivers and step timers (FW-30, FW-31, FW-32, FW-34, FW-37; #347).
#include <unity.h>

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <utility>

#include "../../sim/home_switches.h"
#include "../../sim/step_timer.h"
#include "../support/fake_eeprom.h"
#include "../support/fake_input.h"
#include "../support/fake_motors.h"
#include "upbox/stepper.h"

using namespace upbox;
using Error = protocol::Error;
using Coils = MotorDrivers::Coils;
using State = Stepper::State;
using End = Stepper::End;
using Trouble = sim::Tmc2209::Trouble;

void setUp() {}
void tearDown() {}

#define EXPECT_ERROR(expected, actual) TEST_ASSERT_EQUAL(static_cast<int>(expected), static_cast<int>(actual))

struct Random {
  std::uint32_t seed;
  std::uint32_t operator()(std::uint32_t below) {
    seed = seed * 1664525U + 1013904223U;
    return (seed >> 8) % below;
  }
};

constexpr Key kSpeed[] = {Key::mot_1_speed, Key::mot_2_speed}, kAccel[] = {Key::mot_1_accel, Key::mot_2_accel};

// The main loop, the tick and the step interrupt in any order: `inside` runs when the main loop is about to lock.
struct Timer : sim::StepTimer {
  using sim::StepTimer::StepTimer;
  std::function<void()> inside;
  void lock() override {
    if (!inside) return;
    const std::function<void()> once = std::move(inside);
    inside = nullptr;
    once();
  }
};

// The order in one millisecond. kSteps: steps, tick, main loop. kInside: the main loop sees 12 V before the tick does, and
// the steps come while it stops them. kBetween: the tick comes after the loop of the drivers and before that of the moves.
enum class Order { kSteps, kTick, kInside, kBetween };
constexpr Order kOrders[] = {Order::kSteps, Order::kTick, Order::kInside, Order::kBetween};

// The input as the box sees it: measured every 100 ms, so a loss of 12 V shows that late, but for its return.
struct Rig {
  Settings settings;
  FakeMotors motors;
  Timer timer{motors};
  FakeInput input;
  Order order = Order::kSteps;
  MotorDrivers drivers;
  FakeEeprom eeprom;
  PositionStore store{eeprom, settings};
  sim::HomeSwitches switches;
  Stepper stepper{timer, drivers, settings, store, switches};
  std::uint16_t volts = 9600;
  bool powered = true, seen = true, notch = false, saving = false, due = false;
  std::uint32_t now = 0xFFFFF000;  // the clock wraps in every test

  explicit Rig(bool one = true, bool two = true) : drivers(motors, motors, settings, input, stepper) {
    settings.set_value(Key::mot_1_fitted, one);
    settings.set_value(Key::mot_2_fitted, two);
    drivers.start(false);
    stepper.restore();
    motors.busy = 1;
    input.sample.at_ms = now - 100;
    run(1700);
  }
  void power(bool on) {
    notch = on && !powered;
    powered = on;
  }
  void step() {
    const auto steps = [this] { timer.run(sim::StepTimer::kTicksPerMs, [this] { stepper.on_timer(); }); };
    if (order == Order::kSteps) steps();
    due = due || now % 100 == 0;  // a save only delays it
    if (due && !saving) {
      due = false;
      seen = powered;
      input.sample.bus = powered ? volts : 0;
      input.sample.at_ms = now;
    }
    motors.step(powered);
    const bool good = seen && !notch;
    notch = false;
    const auto tick = [&] { stepper.tick(good), drivers.tick(good); };
    if (order == Order::kSteps || order == Order::kTick) tick();
    if (order == Order::kInside) timer.inside = steps;
    if (!drivers.on_bus()) store.poll(now, !saving);
    if (!store.on_bus()) drivers.poll(now, !saving);
    drivers.regulate(now, good);
    if (order == Order::kBetween) tick();
    stepper.regulate(now, good);
    if (order == Order::kTick || order == Order::kBetween || timer.inside) timer.inside = nullptr, steps();
    if (order == Order::kInside) tick();
    ++now;
  }
  void run(std::uint32_t ms) {
    for (; ms > 0; --ms) step();
  }
  // A single bad measurement of the input.
  void blink() {
    notch = true;
    step();
  }
  void ramp(int channel, std::int32_t speed, std::int32_t accel) {
    settings.set_value(kSpeed[channel - 1], speed);
    settings.set_value(kAccel[channel - 1], accel);
  }
  void go(std::int32_t target, int channel = 1) { EXPECT_ERROR(Error::kNone, stepper.start(channel, target)); }
  // Until it stands. Returns the milliseconds.
  std::uint32_t finish(std::uint32_t limit = 60000) {
    std::uint32_t ms = 0;
    for (; stepper.moving() && ms < limit; ++ms) step();
    TEST_ASSERT_TRUE(ms < limit);
    return ms;
  }
  // Until the first step is out.
  void first_step(int channel = 1) {
    const std::uint32_t before = timer.edges[channel - 1];
    for (int ms = 0; timer.edges[channel - 1] == before; ++ms) {
      TEST_ASSERT_TRUE(ms < 3000);
      step();
    }
  }
  std::int32_t position(int channel = 1) const { return stepper.read(channel).position; }
  bool trusted(int channel = 1) const { return stepper.read(channel).trusted; }
  End end(int channel = 1) const { return stepper.read(channel).end; }
};

void expect_end(const Rig& r, End end, bool trusted, int channel = 1) {
  TEST_ASSERT_EQUAL(static_cast<int>(State::kIdle), static_cast<int>(r.stepper.read(channel).state));
  TEST_ASSERT_EQUAL(static_cast<int>(end), static_cast<int>(r.end(channel)));
  TEST_ASSERT_EQUAL(trusted, r.trusted(channel));
  TEST_ASSERT_EQUAL_UINT32(0, r.timer.without_current);
}

// ---- the count

void test_a_move() {
  Rig r;
  TEST_ASSERT_FALSE(r.trusted());
  EXPECT_ERROR(Error::kNone, r.stepper.set_position(1, 1000));
  r.go(1500);
  TEST_ASSERT_TRUE(r.stepper.moving() && r.stepper.moving(1) && !r.stepper.moving(2));
  TEST_ASSERT_EQUAL(static_cast<int>(State::kMoving), static_cast<int>(r.stepper.read(1).state));
  TEST_ASSERT_EQUAL_INT32(1500, r.stepper.read(1).target);
  const std::uint32_t ms = r.finish();
  std::printf("500 steps with the defaults: %u ms\n", static_cast<unsigned>(ms));
  TEST_ASSERT_EQUAL_INT32(1500, r.position());
  TEST_ASSERT_EQUAL_UINT32(500, r.timer.edges[0]);
  TEST_ASSERT_EQUAL_UINT32(0, r.timer.edges[1]);
  r.run(1000);
  expect_end(r, End::kDone, true);
  r.go(-3);
  r.finish();
  TEST_ASSERT_EQUAL_INT32(-3, r.position());
  TEST_ASSERT_EQUAL_INT64(-1003 * 16, r.motors.driver[0].shaft);  // 16 microsteps
}

void test_the_direction() {
  for (const bool reverse : {false, true}) {
    Rig r;
    r.settings.set_value(Key::mot_2_reverse, reverse);
    r.go(100, 2);
    r.finish();
    TEST_ASSERT_EQUAL_INT64(reverse ? -1600 : 1600, r.motors.driver[1].shaft);
    TEST_ASSERT_EQUAL_INT32(100, r.position(2));
  }
}

// The interrupt comes 0.5 us to `latest` after the edge. Position, edges, shaft and the driver's own counter agree.
std::uint32_t random_moves(std::uint32_t latest_ticks, std::uint32_t seed, int moves) {
  Random pick{seed};
  Rig r;
  r.timer.latency = [&] { return 4 + (latest_ticks > 4 ? pick(latest_ticks - 4) : 0); };
  r.stepper.set_position(1, 0);
  r.stepper.set_position(2, 0);
  std::int64_t edges[2] = {};
  for (int i = 0; i < moves; ++i) {
    const int channel = 1 + static_cast<int>(pick(2));
    const std::int32_t speed = pick(4) == 0 ? 20000 : 1 + static_cast<std::int32_t>(pick(20000));
    r.ramp(channel, speed, 1000 + static_cast<std::int32_t>(pick(99000)));
    const std::int32_t from = r.position(channel);
    const std::int32_t by = static_cast<std::int32_t>(pick(8000)) - 4000;
    r.go(from + by, channel);
    const bool halted = i % 2 != 0;
    if (halted) {
      r.run(pick(500));
      r.stepper.halt(channel);
    }
    r.finish();
    r.run(pick(300));
    const std::int32_t at = r.position(channel);
    edges[channel - 1] += std::abs(at - from);
    if (!halted) TEST_ASSERT_EQUAL_INT32(from + by, at);
    TEST_ASSERT_TRUE(by >= 0 ? at >= from && at <= from + by : at <= from && at >= from + by);
    TEST_ASSERT_EQUAL_INT64(edges[channel - 1], r.timer.edges[channel - 1]);
    TEST_ASSERT_EQUAL_INT64(std::int64_t{at} * 16, r.motors.driver[channel - 1].shaft);
    TEST_ASSERT_EQUAL_UINT32(static_cast<std::uint32_t>(at) * 16 & 1023, r.motors.driver[channel - 1].position);
    TEST_ASSERT_TRUE(r.trusted(channel));
    TEST_ASSERT_EQUAL_UINT32(0, r.timer.without_current);
  }
  TEST_ASSERT_TRUE(r.timer.shortest >= kStepTicksHz / 20000);  // never faster than 20000 steps/s, also after a late one
  return r.stepper.late();
}

void test_100_random_moves_and_halts() { TEST_ASSERT_EQUAL_UINT32(0, random_moves(4, 347, 100)); }

void test_late_interrupts_lose_no_step() {
  for (const std::uint32_t us : {1U, 10U, 40U, 60U, 200U, 2000U}) {
    const std::uint32_t late = random_moves(us * 8, us, 100);
    std::printf("interrupts up to %u us late: %u steps came late, none was lost\n", static_cast<unsigned>(us),
                static_cast<unsigned>(late));
    TEST_ASSERT_EQUAL(us > 45, late > 0);  // 50 us are between two steps
  }
}

void test_20000_steps_per_second() {
  Rig r;
  r.ramp(1, 20000, 100000);
  r.go(200000);
  r.first_step();
  const std::uint32_t ms = r.finish();
  TEST_ASSERT_EQUAL_UINT32(200000, r.timer.edges[0]);
  TEST_ASSERT_EQUAL_INT32(200000, r.position());
  TEST_ASSERT_UINT32_WITHIN(20, 10200, ms);
  TEST_ASSERT_EQUAL_UINT32(400, r.timer.shortest);
  TEST_ASSERT_EQUAL_UINT32(0, r.stepper.late());
}

// A wait of up to 1 s goes in parts of 4 ms.
void test_one_step_per_second() {
  for (const std::uint32_t latency : {4U, 500U}) {
    Rig r;
    r.timer.latency = [=] { return latency; };
    r.ramp(1, 1, 1);
    r.go(5);
    r.first_step();
    const std::uint32_t ms = r.finish();
    TEST_ASSERT_EQUAL_INT32(5, r.position());
    TEST_ASSERT_UINT32_WITHIN(3, 4000, ms);
    TEST_ASSERT_EQUAL_UINT32(0, r.stepper.late());
  }
}

void test_a_halt() {
  for (std::uint32_t at = 0; at < 1500; at += 13) {
    Rig r;
    r.stepper.set_position(1, 0);
    r.go(1000);
    r.run(at);
    const std::int32_t before = r.position();
    r.stepper.halt(2);  // not this motor
    r.stepper.halt(1);
    if (r.stepper.moving()) TEST_ASSERT_EQUAL(static_cast<int>(State::kHalting), static_cast<int>(r.stepper.read(1).state));
    TEST_ASSERT_EQUAL(before == 0, r.timer.edges[0] == 0);
    const std::uint32_t ms = r.finish();
    TEST_ASSERT_TRUE(ms <= 520);
    TEST_ASSERT_TRUE(r.position() - before <= 252);
    TEST_ASSERT_EQUAL_INT32(static_cast<std::int32_t>(r.timer.edges[0]), r.position());
    r.run(500);
    expect_end(r, r.position() == 1000 ? End::kDone : End::kHalted, true);
  }
}

// At any moment between two edges, also with an edge that the interrupt has not counted yet.
void test_halts_and_losses_between_two_edges() {
  Random pick{99};
  for (int i = 0; i < 3000; ++i) {
    Rig r;
    r.settings.set_value(Key::mot_1_mode, 1);
    r.timer.latency = [&] { return 4 + pick(300); };
    r.ramp(1, 20000, 100000);
    r.go(3000);
    r.first_step();
    r.run(pick(60));
    r.timer.run(pick(8000), [&] { r.stepper.on_timer(); });
    const bool halt = i % 2 != 0;
    if (halt) {
      r.stepper.halt(1);
    } else {
      r.stepper.tick(false);
      r.drivers.tick(false);
    }
    r.finish();
    TEST_ASSERT_EQUAL_INT32(static_cast<std::int32_t>(r.timer.edges[0]), r.position());
    TEST_ASSERT_EQUAL_INT64(std::int64_t{r.position()} * 16, r.motors.driver[0].shaft);
    TEST_ASSERT_EQUAL_UINT32(0, r.timer.without_current);
  }
}

void test_a_second_halt_changes_nothing() {
  std::int32_t once = 0;
  for (const bool twice : {false, true}) {
    Rig r;
    r.go(100000);
    r.run(2000);
    r.stepper.halt(1);
    for (int i = 0; r.stepper.moving(); ++i) {
      r.run(7);
      if (twice) r.stepper.halt(1);
    }
    if (twice) TEST_ASSERT_EQUAL_INT32(once, r.position());
    once = r.position();
  }
}

void test_a_halt_before_the_first_step() {
  Rig r;
  r.stepper.set_position(1, 7);
  r.go(1000);
  r.run(50);
  r.stepper.halt(1);
  TEST_ASSERT_FALSE(r.stepper.moving());
  r.run(1000);
  TEST_ASSERT_EQUAL_UINT32(0, r.timer.edges[0]);
  TEST_ASSERT_EQUAL_INT32(7, r.position());
  expect_end(r, End::kHalted, true);
  TEST_ASSERT_FALSE(r.motors.enabled);  // the coils were off before
}

// ---- what start() refuses

void test_one_motor_at_a_time() {
  Rig r;
  const auto refused = [&r] {
    for (const int channel : {1, 2}) EXPECT_ERROR(Error::kBusy, r.stepper.start(channel, 5));
    EXPECT_ERROR(Error::kBusy, r.stepper.set_position(1, 5));
  };
  r.go(5000);
  refused();
  r.first_step();
  refused();
  r.run(1000);
  refused();
  r.stepper.halt(1);
  refused();
  EXPECT_ERROR(Error::kNone, r.stepper.set_position(2, 5));  // it stands
  r.finish();
  r.go(300, 2);
  r.finish();
  TEST_ASSERT_EQUAL_INT32(300, r.position(2));
}

void test_what_start_refuses() {
  Rig r(true, false);
  EXPECT_ERROR(Error::kBadParameter, r.stepper.start(0, 5));
  EXPECT_ERROR(Error::kBadParameter, r.stepper.start(3, 5));
  EXPECT_ERROR(Error::kBadParameter, r.stepper.start(1, 1000000001));
  EXPECT_ERROR(Error::kNotAvailable, r.stepper.start(2, 5));
  r.power(false);
  r.run(150);
  EXPECT_ERROR(Error::kNotAvailable, r.stepper.start(1, 5));
  r.power(true);
  r.run(1000);
  r.motors.shorted = true;
  r.run(1000);
  EXPECT_ERROR(Error::kLatchedFault, r.stepper.start(1, 5));
  TEST_ASSERT_FALSE(r.stepper.moving());
}

void test_safe_mode_moves_nothing() {
  Rig r;
  r.drivers.start(true);
  r.run(1000);
  for (const int channel : {1, 2}) EXPECT_ERROR(Error::kNotAvailable, r.stepper.start(channel, 5));
  r.run(1000);
  TEST_ASSERT_FALSE(r.motors.on || r.motors.enabled || r.stepper.moving());
}

// The watchdog: the timers stop and ENN goes high with the reset, and the new run knows nothing of the move.
void test_a_restart_during_a_move() {
  FakeMotors motors;
  sim::StepTimer timer{motors};
  Settings settings;
  settings.set_value(Key::mot_1_fitted, 1);
  FakeEeprom eeprom;
  FakeInput input;
  const sim::HomeSwitches switches;
  std::uint32_t now = 0, before = 0;
  for (const bool restarted : {false, true}) {
    struct Run {
      MotorDrivers drivers;
      PositionStore store;
      Stepper stepper;
      Run(FakeMotors& m, sim::StepTimer& t, FakeEeprom& e, const Settings& s, const InputPort& i, const HomeSwitchPort& h)
          : drivers(m, m, s, i, stepper), store(e, s), stepper(t, drivers, s, store, h) {}
    } run(motors, timer, eeprom, settings, input, switches);
    motors.power_on();
    timer.power_on();
    run.drivers.start(false);
    run.stepper.restore();
    for (int ms = 0; ms < 3000; ++ms, ++now) {
      input.sample.bus = 9600;
      input.sample.at_ms = now;
      timer.run(sim::StepTimer::kTicksPerMs, [&] { run.stepper.on_timer(); });
      motors.step(true);
      run.stepper.tick(true);
      run.drivers.tick(true);
      run.drivers.poll(now, true);
      run.store.poll(now, true);
      run.drivers.regulate(now, true);
      run.stepper.regulate(now, true);
      if (!restarted && ms == 1000) EXPECT_ERROR(Error::kNone, run.stepper.start(1, 100000));
    }
    if (!restarted) {
      TEST_ASSERT_TRUE(run.stepper.moving());
      before = timer.edges[0];
      TEST_ASSERT_TRUE(before > 100);
    } else {
      TEST_ASSERT_FALSE(run.stepper.moving() || run.stepper.read(1).trusted || motors.enabled);
      TEST_ASSERT_EQUAL_UINT32(before, timer.edges[0]);
    }
  }
}

void test_a_move_to_the_same_place() {
  Rig r;
  r.go(0);
  TEST_ASSERT_FALSE(r.stepper.moving());
  r.run(1000);
  TEST_ASSERT_FALSE(r.motors.enabled);
}

// ---- 12 V goes away: PROTOCOL, "A loss of 12 V ends a move for good"

void test_a_loss_of_12_v_ends_a_move() {
  int waiting = 0, moving = 0, late = 0;
  for (const std::uint32_t length : {1U, 2U, 5U, 50U, 130U, 2000U}) {
    for (std::uint32_t at = 0; at < 1300; at += 17) {
      for (const bool halted : {false, true}) {
        Rig r;
        r.stepper.set_position(1, 0);
        r.go(500);
        r.run(at);
        if (halted) r.stepper.halt(1);
        const bool stood = !r.stepper.moving();
        const std::uint32_t before = r.timer.edges[0];
        r.power(false);
        r.run(length);
        r.power(true);
        r.run(3000);
        const std::uint32_t edges = r.timer.edges[0];
        TEST_ASSERT_FALSE(r.stepper.moving());
        TEST_ASSERT_EQUAL_INT32(static_cast<std::int32_t>(edges), r.position());
        TEST_ASSERT_EQUAL_UINT32(0, r.timer.without_current);
        // What the motor did without 12 V, it did not do.
        const bool right = r.motors.driver[0].shaft == std::int64_t{r.position()} * 16;
        TEST_ASSERT_TRUE(right || !r.trusted());
        if (edges == 0) {
          TEST_ASSERT_TRUE(r.trusted());
          ++waiting;
        } else if (!stood) {
          TEST_ASSERT_FALSE(r.trusted());
          ++moving;
          if (edges != before) ++late;
        }
        TEST_ASSERT_FALSE(r.drivers.supply_faulty() || r.drivers.faulty(1) || r.drivers.faulty(2));
        // It never goes on, and a new move works.
        r.run(1000);
        TEST_ASSERT_EQUAL_UINT32(edges, r.timer.edges[0]);
        r.go(r.position() + 100);
        r.finish();
        TEST_ASSERT_EQUAL_UINT32(edges + 100, r.timer.edges[0]);
      }
    }
  }
  std::printf("losses: %d before the first step, %d in a move, %d of these seen only after more steps\n", waiting, moving, late);
  TEST_ASSERT_TRUE(waiting > 50 && moving > 50 && late > 50);
}

// The box sees a loss up to 0.1 s late. If the move ended in that time, its last steps had no 12 V.
void test_a_loss_that_shows_after_the_end() {
  int distrusted = 0;
  for (std::uint32_t before_end = 0; before_end < 99; ++before_end) {
    for (const bool saving : {false, true}) {
      Rig r;
      r.settings.set_value(Key::mot_1_mode, 1);
      r.stepper.set_position(1, 0);
      r.go(200);
      r.run(1);
      std::uint32_t whole;
      {
        Rig probe;
        probe.settings.set_value(Key::mot_1_mode, 1);
        probe.go(200);
        whole = probe.finish();
      }
      r.run(whole - before_end - 1);
      r.saving = saving;
      r.power(false);
      r.run(300);
      r.saving = false;
      r.run(300);
      r.power(true);
      r.run(2000);
      const bool right = r.motors.driver[0].shaft == std::int64_t{r.position()} * 16;
      TEST_ASSERT_TRUE(right || !r.trusted());
      if (!r.trusted()) ++distrusted;
    }
  }
  std::printf("a loss right before the end: %d of 198 not trusted\n", distrusted);
}

// The moments at which a move changes its state, in milliseconds after the command.
struct Plan {
  std::int32_t steps;
  std::uint32_t halt;  // 0: none
  std::int32_t speed;
};
struct Moments {
  std::uint32_t first = 0, last = 0;  // steps
};
constexpr Plan kPlans[] = {{1, 0, 1000}, {2, 0, 1000}, {3, 0, 1000}, {200, 0, 1000}, {300, 0, 20000}, {5000, 400, 1000}, {5000, 300, 20000}};

void begin(Rig& r, const Plan& plan, Order order) {
  r.settings.set_value(Key::mot_1_mode, 1);
  r.ramp(1, plan.speed, plan.speed == 1000 ? 2000 : 20000);
  r.run(1);
  r.order = order;
  r.stepper.set_position(1, 0);
  r.go(plan.steps);
}
// `event` hears of every millisecond.
template <typename Event>
void play(Rig& r, const Plan& plan, std::uint32_t ms, Event event) {
  for (std::uint32_t t = 0; t < ms; ++t) {
    if (plan.halt != 0 && t == plan.halt) r.stepper.halt(1);
    event(t);
    r.step();
  }
}
Moments moments(const Plan& plan, Order order) {
  Rig r;
  begin(r, plan, order);
  Moments m;
  std::uint32_t edges = 0;
  play(r, plan, 3000, [&](std::uint32_t t) {
    if (t == 0 || r.timer.edges[0] == edges) return;
    if (edges == 0) m.first = t - 1;
    edges = r.timer.edges[0];
    m.last = t - 1;
  });
  TEST_ASSERT_FALSE(r.stepper.moving());
  return m;
}
// Every millisecond from 10 before to 10 after: the first step, the last one, the end of the run current, and the end of the
// doubt about the end of the move.
template <typename Try>
void at_each_change(const Moments& m, Try attempt) {
  for (const std::uint32_t around : {m.first, m.last, m.last + 50, m.last + 200, m.last + 300}) {
    for (std::uint32_t at = around < 10 ? 0 : around - 10; at <= around + 10; ++at) attempt(at);
  }
}
bool right(const Rig& r, int channel = 1) {
  return r.motors.driver[channel - 1].shaft == std::int64_t{r.position(channel)} * 16;
}

void test_a_loss_at_each_change_of_a_move() {
  int runs = 0, wrong = 0, trusted_in_move = 0, other_end = 0;
  for (const Plan& plan : kPlans) {
    for (const Order order : kOrders) {
      const Moments m = moments(plan, order);
      for (std::uint32_t length = 1; length <= 5; ++length) {
        at_each_change(m, [&](std::uint32_t at) {
          Rig r;
          begin(r, plan, order);
          play(r, plan, m.last + 1000, [&](std::uint32_t t) {
            if (t == at) r.power(false);
            if (t == at + length) r.power(true);
          });
          ++runs;
          const std::uint32_t edges = r.timer.edges[0];
          TEST_ASSERT_FALSE(r.stepper.moving());
          TEST_ASSERT_EQUAL_INT32(static_cast<std::int32_t>(edges), r.position());
          TEST_ASSERT_EQUAL_UINT32(0, r.timer.without_current);
          if (!right(r) && r.trusted()) ++wrong;
          TEST_ASSERT_TRUE(edges != 0 || r.trusted());
          if (at > m.first && at < m.last) {
            if (r.trusted()) ++trusted_in_move;
            if (r.end() != End::kLost) ++other_end;
          }
        });
      }
    }
  }
  std::printf("%d losses of 1 to 5 ms: %d trusted and wrong, %d in a move trusted, %d with another end\n", runs, wrong,
              trusted_in_move, other_end);
  TEST_ASSERT_EQUAL(0, wrong);
  TEST_ASSERT_EQUAL(0, trusted_in_move);
  TEST_ASSERT_EQUAL(0, other_end);
}

// A loss of less than 1 ms can come between two ticks, and between the loop of the drivers and that of the moves.
void test_a_loss_that_only_the_drivers_see() {
  for (const Plan& plan : kPlans) {
    const Moments m = moments(plan, Order::kSteps);
    for (std::uint32_t at = m.first + 1; at <= m.last + 10; at += at + 12 < m.last ? 11 : 1) {
      Rig r;
      begin(r, plan, Order::kSteps);
      play(r, plan, at + 1, [](std::uint32_t) {});
      r.drivers.regulate(r.now, false);
      r.run(2000);
      TEST_ASSERT_FALSE(r.stepper.moving());
      TEST_ASSERT_FALSE(r.trusted());
      TEST_ASSERT_EQUAL_UINT32(0, r.timer.without_current);
    }
  }
}

void test_a_loss_at_rest_keeps_the_trust() {
  for (const std::uint32_t length : {1U, 5U, 50U, 130U, 2000U}) {
    for (std::uint32_t at = 0; at < 100; at += 9) {
      Rig r;
      r.stepper.set_position(1, 0);
      r.go(500);
      r.finish();
      r.run(1000 + at);
      r.power(false);
      r.run(length);
      r.power(true);
      r.run(3000);
      TEST_ASSERT_EQUAL_INT32(500, r.position());
      expect_end(r, End::kDone, true);
    }
  }
}

// The driver lost its registers in the loss, and the move comes before the box has looked at it.
void test_a_move_right_after_a_loss() {
  for (std::uint32_t wait = 0; wait < 700; wait += 11) {
    Rig r;
    r.stepper.set_position(1, 0);
    r.go(50);
    r.finish();
    r.run(1000);
    r.power(false);
    r.run(300);
    r.power(true);
    while (r.stepper.start(1, 150) == Error::kNotAvailable) r.step();
    r.stepper.halt(1);
    r.run(wait);
    r.go(150);
    r.finish();
    TEST_ASSERT_EQUAL_INT32(150, r.position());
    r.run(500);
    expect_end(r, End::kDone, true);
    TEST_ASSERT_TRUE(r.motors.coil_ma(1) > 200);
  }
}

// One failed measurement looks like a loss.
void test_one_bad_measurement_ends_a_move() {
  Rig r;
  r.stepper.set_position(1, 0);
  r.go(5000);
  r.run(1000);
  r.blink();
  TEST_ASSERT_FALSE(r.stepper.moving());
  expect_end(r, End::kLost, false);
  TEST_ASSERT_EQUAL_INT32(static_cast<std::int32_t>(r.timer.edges[0]), r.position());
  r.run(1000);
  TEST_ASSERT_TRUE(r.motors.coil_ma(1) > 200);  // the driver kept its settings, so the motor holds
}

// ---- faults

enum class Fault { kSupply, kSilent, kShorted, kHot, kReset };
constexpr Fault kFaults[] = {Fault::kSupply, Fault::kSilent, Fault::kShorted, Fault::kHot, Fault::kReset};

void cause(Rig& r, Fault fault, int channel) {
  sim::Tmc2209& driver = r.motors.driver[channel - 1];
  switch (fault) {
    case Fault::kSupply: r.motors.shorted = true; break;
    case Fault::kSilent: driver.trouble = Trouble::kAbsent; break;
    case Fault::kShorted: driver.shorted = true; break;
    case Fault::kHot: driver.hot = 150; break;
    case Fault::kReset: driver.reset(); break;
  }
}

void test_a_fault_of_the_moving_motor() {
  std::uint32_t longest = 0;
  for (const Fault fault : kFaults) {
    for (std::uint32_t at = 0; at < 1100; at += 13) {
      for (const bool halted : {false, true}) {
        Rig r;
        r.stepper.set_position(1, 0);
        r.go(500);
        r.run(at);
        if (halted) r.stepper.halt(1);
        const bool stood = !r.stepper.moving();
        const std::uint32_t before = r.timer.edges[0];
        cause(r, fault, 1);
        std::uint32_t ms = 0;
        for (; r.stepper.moving() && ms < 5000; ++ms) r.step();
        if (r.end() == End::kFault) longest = std::max(longest, ms);
        r.run(2000);
        TEST_ASSERT_FALSE(r.stepper.moving());
        TEST_ASSERT_EQUAL_UINT32(0, r.timer.without_current);
        TEST_ASSERT_EQUAL_INT32(static_cast<std::int32_t>(r.timer.edges[0]), r.position());
        const bool right = r.motors.driver[0].shaft == std::int64_t{r.position()} * 16;
        TEST_ASSERT_TRUE(right || !r.trusted());
        if (r.timer.edges[0] == 0) {
          TEST_ASSERT_TRUE(r.trusted());
        }
        if (before != 0 && !stood && fault != Fault::kReset) {
          TEST_ASSERT_FALSE(r.trusted());  // also when the move ended before the fault showed
          TEST_ASSERT_FALSE(r.motors.enabled);
        }
        TEST_ASSERT_EQUAL(fault == Fault::kSupply, r.drivers.supply_faulty());
        // A short shows only while the coils are on, so not always if the halt came before the first step.
        if (fault != Fault::kShorted || before != 0 || !halted) {
          TEST_ASSERT_EQUAL(fault != Fault::kSupply && fault != Fault::kReset, r.drivers.faulty(1));
        }
        TEST_ASSERT_FALSE(r.drivers.faulty(2));
      }
    }
  }
  std::printf("a fault stops the move after %u ms at most\n", static_cast<unsigned>(longest));
}

void test_a_fault_at_each_change_of_a_move() {
  int runs = 0, wrong = 0;
  for (const Fault fault : kFaults) {
    for (const Plan& plan : kPlans) {
      for (const Order order : kOrders) {
        const Moments m = moments(plan, order);
        const bool one = plan.steps == 200 || plan.steps == 1;  // the others end the same way for a driver
        if (!one && order != Order::kSteps) continue;
        for (const int then : {0, 1, 2}) {  // a clear 7 ms later, or both drivers not fitted for 40 ms
          at_each_change(m, [&](std::uint32_t at) {
            Rig r;
            begin(r, plan, order);
            r.motors.busy = then == 2 ? 0 : 1;  // the supply is off before the driver answers
            play(r, plan, m.last + 1200, [&](std::uint32_t t) {
              if (t == at) cause(r, fault, 1);
              if (then == 1 && t == at + 7) r.drivers.clear();
              if (then == 2 && !r.stepper.moving() && (t == m.last + 3 || t == m.last + 43)) {
                r.settings.set_value(Key::mot_1_fitted, t != m.last + 3);
                r.settings.set_value(Key::mot_2_fitted, t != m.last + 3);
              }
            });
            ++runs;
            TEST_ASSERT_FALSE(r.stepper.moving());
            TEST_ASSERT_EQUAL_INT32(static_cast<std::int32_t>(r.timer.edges[0]), r.position());
            TEST_ASSERT_EQUAL_UINT32(0, r.timer.without_current);
            if (!right(r) && r.trusted()) ++wrong;
            TEST_ASSERT_TRUE(r.timer.edges[0] != 0 || r.trusted());
          });
        }
      }
    }
  }
  std::printf("%d faults and resets: %d trusted and wrong\n", runs, wrong);
  TEST_ASSERT_EQUAL(0, wrong);
}

// Nothing of this costs a step of this motor, so its position stays right and trusted.
void test_a_command_at_each_change_of_a_move() {
  for (const Plan& plan : kPlans) {
    for (const Order order : {Order::kSteps, Order::kInside}) {
      const Moments m = moments(plan, order);
      for (const int what : {0, 1, 2, 3, 4, 5}) {
        at_each_change(m, [&](std::uint32_t at) {
          Rig r;
          begin(r, plan, order);
          play(r, plan, m.last + 1000, [&](std::uint32_t t) {
            if (t == at + 60) r.saving = false;
            if (t != at) return;
            if (what == 0) r.drivers.clear();
            if (what == 1) r.stepper.halt(1);
            if (what == 2) r.saving = true;
            if (what == 3) cause(r, Fault::kReset, 2);
            if (what == 4) cause(r, Fault::kHot, 2);
            if (what == 5) r.settings.set_value(Key::mot_2_fitted, 0);
          });
          TEST_ASSERT_TRUE(right(r));
          TEST_ASSERT_EQUAL_INT32(static_cast<std::int32_t>(r.timer.edges[0]), r.position());
          TEST_ASSERT_TRUE(r.trusted() && !r.stepper.moving());
          TEST_ASSERT_EQUAL_UINT32(0, r.timer.without_current);
        });
      }
    }
  }
}

// It goes on, unless both motors lose their current: that is when a driver goes silent whose coils are on.
void test_a_fault_of_the_other_motor() {
  for (const Fault fault : {Fault::kSilent, Fault::kShorted, Fault::kHot, Fault::kReset}) {
    for (const bool holding : {false, true}) {
      for (std::uint32_t at = 0; at < 1100; at += 23) {
        Rig r;
        if (holding) {
          r.go(1, 2);
          r.finish();
          r.run(1000);
        }
        r.stepper.set_position(1, 0);
        r.go(3000);
        r.run(at);
        cause(r, fault, 2);
        r.run(1200);
        const bool both = holding && fault == Fault::kSilent;
        TEST_ASSERT_EQUAL(!both, r.stepper.moving());
        r.finish();
        r.run(500);
        if (both) {
          expect_end(r, End::kFault, r.timer.edges[0] == 0);
        } else {
          expect_end(r, End::kDone, true);
          TEST_ASSERT_EQUAL_INT32(3000, r.position());
        }
      }
    }
  }
}

// `:76,1#` at any millisecond around a fault of the other driver, whose coils are still being switched off then.
void test_the_clear_command_during_a_move() {
  for (const Fault fault : {Fault::kReset, Fault::kShorted, Fault::kHot}) {
    for (std::uint32_t at = 0; at < 700; ++at) {
      Rig r;
      r.go(1, 2);
      r.finish();
      r.run(500);
      r.stepper.set_position(1, 0);
      r.go(1500);
      r.first_step();
      cause(r, fault, 2);
      r.run(at);
      r.drivers.clear();
      if (at % 2 == 0) r.motors.driver[1].shorted = false, r.motors.driver[1].hot = 0;
      r.run(300);
      r.drivers.clear();
      r.finish();
      r.run(500);
      expect_end(r, End::kDone, true);
      TEST_ASSERT_EQUAL_INT32(1500, r.position());
    }
  }
  // It neither starts nor resumes one.
  Rig r;
  r.go(1000);
  r.run(700);
  r.motors.shorted = true;
  r.run(500);
  r.motors.shorted = false;
  const std::uint32_t edges = r.timer.edges[0];
  r.drivers.clear();
  r.run(3000);
  TEST_ASSERT_EQUAL_UINT32(edges, r.timer.edges[0]);
  expect_end(r, End::kFault, false);
  TEST_ASSERT_FALSE(r.motors.enabled);
}

void test_the_other_motor_is_fitted_or_not() {
  Rig r;
  r.go(1, 2);
  r.finish();
  r.run(500);
  r.stepper.set_position(1, 0);
  r.go(4000);
  for (int i = 0; i < 40; ++i) {
    r.run(83);
    r.settings.set_value(Key::mot_2_fitted, i % 2);
    if (i % 2 == 0) r.drivers.stop(2);
  }
  r.finish();
  r.run(500);
  expect_end(r, End::kDone, true);
}

void test_a_save_during_a_move() {
  for (std::uint32_t at = 0; at < 600; at += 7) {
    Rig r;
    r.stepper.set_position(1, 0);
    r.go(500);
    r.run(at);
    r.saving = true;
    r.run(400);
    r.saving = false;
    r.finish();
    r.run(500);
    expect_end(r, End::kDone, true);
    TEST_ASSERT_EQUAL_INT32(500, r.position());
  }
}

// ---- a driver that was reset at rest is set back: PROTOCOL, "the box sets the driver back to its place"

constexpr Key kUsteps[] = {Key::mot_1_usteps, Key::mot_2_usteps}, kReverse[] = {Key::mot_1_reverse, Key::mot_2_reverse},
              kHold[] = {Key::mot_1_hold_ma, Key::mot_2_hold_ma};

// The motor stands where its position says, to the microstep, once it has current.
bool in_place(const Rig& r, int channel) {
  const std::int64_t size = 256 / r.settings.value(kUsteps[channel - 1]);
  const std::int64_t sign = r.settings.value(kReverse[channel - 1]) != 0 ? -1 : 1;
  const std::int64_t off = r.motors.driver[channel - 1].shaft - sign * size * r.position(channel);
  return std::abs(off) <= (r.motors.driver[channel - 1].snaps ? size / 2 : 0);
}
void expect_clean(const Rig& r) {
  TEST_ASSERT_EQUAL_UINT32(0, r.timer.without_current);
  TEST_ASSERT_EQUAL_UINT32(0, r.timer.with_current);
  TEST_ASSERT_EQUAL_UINT32(0, r.timer.disturbed);
}
// Moves to `target` and rests there for 1 s, without current if `hold` is 0.
void rest_at(Rig& r, std::int32_t target, std::int32_t hold = 240, int channel = 1) {
  r.motors.driver[channel - 1].relaxes = true;
  r.settings.set_value(kHold[channel - 1], hold);
  r.ramp(channel, 5000, 50000);
  r.stepper.set_position(channel, 0);
  if (target != 0) r.go(target, channel);
  r.finish();
  r.run(1000);
  TEST_ASSERT_TRUE(r.trusted(channel));
}
void lose_power(Rig& r, std::uint32_t ms) {
  r.power(false);
  r.run(ms);
  r.power(true);
}

void test_every_place_and_microstep_setting() {
  int runs = 0;
  std::uint32_t most = 0;
  for (std::int32_t usteps = 1; usteps <= 256; usteps *= 2) {
    const std::int32_t around = 4 * usteps;  // steps in 1024 counts
    for (const bool snaps : {false, true}) {
      for (std::int32_t at = -around; at <= around; at += std::max(1, around / 32)) {
        const int channel = 1 + (runs & 1);
        Rig r;
        r.settings.set_value(kUsteps[channel - 1], usteps);
        r.settings.set_value(kReverse[channel - 1], runs % 3 == 0);
        r.motors.driver[channel - 1].snaps = snaps;
        rest_at(r, at, runs % 5 < 2 ? 0 : 240, channel);
        const int resets = r.motors.driver[channel - 1].resets;
        const std::uint32_t before = r.motors.driver[channel - 1].position;
        lose_power(r, 300);
        TEST_ASSERT_EQUAL_UINT32(0, r.motors.driver[channel - 1].position);
        r.run(700);
        TEST_ASSERT_EQUAL(resets + 1, r.motors.driver[channel - 1].resets);
        TEST_ASSERT_EQUAL_UINT32(before, r.motors.driver[channel - 1].position);
        TEST_ASSERT_FALSE(r.motors.enabled);
        TEST_ASSERT_EQUAL_INT32(at, r.position(channel));
        const std::uint32_t pulses = r.timer.uncounted[channel - 1];
        most = std::max(most, pulses);
        TEST_ASSERT_EQUAL_UINT32(0, r.timer.uncounted[2 - channel]);
        TEST_ASSERT_TRUE(r.trusted(channel));
        r.go(at + 1, channel);
        r.finish();
        r.run(20);
        TEST_ASSERT_TRUE(in_place(r, channel));
        r.run(500);
        expect_end(r, End::kDone, true, channel);
        expect_clean(r);
        ++runs;
      }
    }
  }
  std::printf("%d resets at rest, at most %u pulses\n", runs, static_cast<unsigned>(most));
  TEST_ASSERT_EQUAL_UINT32(512, most);
}

// The setting changes while the motor stands: where it stands does not.
void test_microsteps_changed_at_rest() {
  for (std::int32_t from = 1; from <= 256; from *= 2) {
    for (std::int32_t to = 1; to <= 256; to *= 2) {
      for (const bool late : {false, true}) {  // changed after the reset, before the box has seen it
        Rig r;
        r.settings.set_value(Key::mot_1_usteps, from);
        rest_at(r, from * 3 + from / 2 + from / 4 + 1);
        const std::uint32_t before = r.motors.driver[0].position;
        if (!late) r.settings.set_value(Key::mot_1_usteps, to), r.run(300);
        r.power(false);
        r.run(300);
        if (late) r.settings.set_value(Key::mot_1_usteps, to);
        r.power(true);
        r.run(700);
        TEST_ASSERT_EQUAL_UINT32(before, r.motors.driver[0].position);
        TEST_ASSERT_EQUAL_UINT32(to, 256 >> (r.motors.driver[0].reg.at(0x6C) >> 24 & 15));
        TEST_ASSERT_TRUE(r.trusted());
        expect_clean(r);
      }
    }
  }
}

void repair(Rig& r) {
  for (sim::Tmc2209& d : r.motors.driver) d.trouble = Trouble::kNone, d.shorted = false, d.hot = 0;
  r.motors.shorted = false;
}
// Goes on by one step, and is where it should be.
void expect_next_move(Rig& r, int channel = 1) {
  TEST_ASSERT_TRUE(r.trusted(channel));
  r.go(r.position(channel) + 1, channel);
  r.finish();
  TEST_ASSERT_TRUE(in_place(r, channel));
  r.run(500);
  expect_end(r, End::kDone, true, channel);
  expect_clean(r);
}

void test_whatever_happens_at_rest() {
  int pushed = 0;
  for (const std::int32_t hold : {0, 240}) {
    for (const std::int32_t at : {3, 27, 32, 45, 64, -13}) {
      for (const int what : {0, 1, 2, 3, 4, 5, 6, 7, 8, 9}) {
        Rig r;
        rest_at(r, at, hold);
        if (what < 5) {
          cause(r, kFaults[what], 1);
          if (kFaults[what] == Fault::kShorted) r.drivers.drive(1, Coils::kRest);
          r.run(1500);
          repair(r);
          r.drivers.clear();
        } else if (what < 8) {
          lose_power(r, what == 5 ? 1 : what == 6 ? 20 : 2000);
        } else {
          r.settings.set_value(Key::mot_1_fitted, 0);
          if (what == 9) r.settings.set_value(Key::mot_2_fitted, 0);
          r.run(1000);
          r.settings.set_value(Key::mot_1_fitted, 1);
        }
        r.run(1500);
        TEST_ASSERT_EQUAL_INT32(at, r.position());
        if (r.timer.uncounted[0] != 0) ++pushed;
        expect_next_move(r);
      }
    }
  }
  std::printf("%d of 120 events at rest needed pulses\n", pushed);
  TEST_ASSERT_TRUE(pushed > 40);
}

// A second loss, or a reset, at every millisecond while the box sets the driver back.
void test_a_second_event_while_setting_back() {
  int runs = 0;
  for (const std::int32_t hold : {0, 240}) {
    for (const int what : {0, 1, 2, 3, 4, 5, 6}) {
      for (std::uint32_t at = 0; at < 620; ++at) {
        Rig r;
        r.order = kOrders[at % 4];
        rest_at(r, 45, hold);
        lose_power(r, 300);
        r.run(at);
        if (what < 4) {
          constexpr std::uint32_t kLengths[] = {1, 3, 90, 300};
          lose_power(r, kLengths[what]);
        } else if (what == 4) {
          r.motors.driver[0].reset();
        } else if (what == 5) {
          r.motors.shorted = true;
          r.run(400);
          r.motors.shorted = false;
          r.drivers.clear();
        } else {
          r.settings.set_value(Key::mot_1_fitted, 0);
          r.run(at % 60);
          r.settings.set_value(Key::mot_1_fitted, 1);
        }
        r.run(1500);
        TEST_ASSERT_EQUAL_INT32(45, r.position());
        expect_next_move(r);
        ++runs;
      }
    }
  }
  std::printf("%d second losses, resets and faults while setting back: all in place\n", runs);
}

// Everything that makes the box write or clear registers. All at rest but kStart and kEnd.
enum class Work { kHotCleared, kShortCleared, kSilentCleared, kSupplyCleared, kLoss, kReset, kFitted, kSettings, kOther, kStart, kEnd };
constexpr Work kWorks[] = {Work::kHotCleared, Work::kShortCleared, Work::kSilentCleared, Work::kSupplyCleared,
                           Work::kLoss,       Work::kReset,        Work::kFitted,        Work::kSettings,
                           Work::kOther,      Work::kStart,        Work::kEnd};

void begin(Rig& r, Work work) {
  switch (work) {
    case Work::kHotCleared: cause(r, Fault::kHot, 1); break;
    case Work::kShortCleared:
      cause(r, Fault::kShorted, 1);
      r.drivers.drive(1, Coils::kRest);
      break;
    case Work::kSilentCleared: cause(r, Fault::kSilent, 1); break;
    case Work::kSupplyCleared: cause(r, Fault::kSupply, 1); break;
    case Work::kLoss: lose_power(r, 300); return;
    case Work::kReset: cause(r, Fault::kReset, 1); return;
    case Work::kFitted:
      r.settings.set_value(Key::mot_1_fitted, 0);
      r.run(500);
      r.settings.set_value(Key::mot_1_fitted, 1);
      return;
    case Work::kSettings:
      r.settings.set_value(Key::mot_1_run_ma, 500);
      r.settings.set_value(Key::mot_1_mode, 1);
      return;
    case Work::kOther: r.go(30, 2); return;
    case Work::kStart: r.go(r.position() + 40); return;
    case Work::kEnd:
      r.go(r.position() + 40);
      while (r.stepper.moving()) r.step();
      return;
  }
  r.run(1500);
  TEST_ASSERT_TRUE(r.drivers.supply_faulty() || (work == Work::kShortCleared && r.settings.value(Key::mot_1_hold_ma) == 0) ||
                   r.drivers.faulty(1));
  repair(r);
  r.drivers.clear();
}

// A reset of the driver before each single transfer, and a second one a few transfers later: it is never overlooked.
void test_a_reset_before_each_transfer() {
  int runs = 0, wrong = 0, second_wrong = 0, distrusted = 0;
  for (const Work work : kWorks) {
    int bad = 0;
    for (const std::int32_t hold : {0, 240}) {
      for (const int later : {0, 1, 2, 3, 4, 6, 9, 13, 20}) {  // 0: one reset
        for (int at = 0;; ++at) {
          Rig r;
          rest_at(r, 45, hold);
          begin(r, work);
          int sent = 0;
          r.motors.before_send = [&] {
            if (sent == at || (later != 0 && sent == at + later)) r.motors.driver[0].reset();
            ++sent;
          };
          r.run(700);
          r.motors.before_send = nullptr;
          if (sent <= at || at > 70) break;
          r.finish();
          r.run(1500);
          const bool moved = work == Work::kStart || work == Work::kEnd;
          const bool trusted = r.trusted();
          // A new mode is written while the coils have current, so a reset close to that write costs the trust.
          bool right = moved || trusted || (work == Work::kSettings && hold != 0);
          if (!right || (!moved && !trusted)) ++distrusted;
          if (trusted) {
            r.go(r.position() + 1);
            r.finish();
            right = right && in_place(r, 1) && r.end() == End::kDone;
          }
          expect_clean(r);
          if (!right) ++bad, ++(later != 0 ? second_wrong : wrong);
          ++runs;
        }
      }
    }
    if (bad != 0) std::printf("work %d: %d overlooked\n", static_cast<int>(work), bad);
  }
  std::printf("%d runs with a reset before a transfer: %d wrong with one reset, %d with two\n", runs, wrong, second_wrong);
  TEST_ASSERT_EQUAL_INT(0, wrong);
  TEST_ASSERT_EQUAL_INT(0, second_wrong);
  std::printf("%d not trusted after a new mode\n", distrusted);
  TEST_ASSERT_TRUE(distrusted > 0 && distrusted <= 9 * 2);  // 9 times one or two resets, 2 transfers
}

// The rule of FW-34, looked at after every millisecond and before every transfer: a motor at rest has current only while the
// counter of its driver is at the place of the motor. Where that fails, the box has to notice and drop the trust.
struct Watch {
  Rig& r;
  int wrong[2] = {};     // times that current came on at a wrong place
  int longest = 0;       // ms from there until the position was not trusted
  int since[2] = {-1, -1};
  std::int64_t edges[2] = {-1, -1};  // when it last stood. A move that has not sent a step yet still rests
  bool astray(int channel) const {
    const std::uint32_t place = static_cast<std::uint32_t>(r.position(channel)) * 16 & 1023;  // both began at 0, 16 microsteps
    if (r.stepper.moving(channel) && r.timer.edges[channel - 1] != edges[channel - 1]) return false;
    return r.motors.coil_ma(channel) > 0 && r.motors.driver[channel - 1].position != place;
  }
  void look() {
    for (const int c : {1, 2}) {
      if (!r.stepper.moving(c) || edges[c - 1] < 0) edges[c - 1] = r.timer.edges[c - 1];
      if (since[c - 1] < 0 && r.trusted(c) && astray(c)) since[c - 1] = 0, ++wrong[c - 1];
    }
  }
  void run(std::uint32_t ms) {
    for (; ms > 0; --ms) {
      r.step();
      look();
      for (const int c : {1, 2}) {
        int& t = since[c - 1];
        if (t >= 0 && !r.trusted(c)) longest = std::max(longest, t), t = -1;
        if (t >= 0) ++t;
      }
    }
  }
  bool overlooked() const { return since[0] >= 0 || since[1] >= 0; }
};

enum class Mishap { kReset, kDeaf, kLate, kBroken, kLoss1, kLoss20, kHot, kSupply };
constexpr Mishap kMishaps[] = {Mishap::kReset, Mishap::kDeaf,   Mishap::kLate, Mishap::kBroken,
                               Mishap::kLoss1, Mishap::kLoss20, Mishap::kHot,  Mishap::kSupply};

// What happens to driver 1 before the transfer `at`, and again or something else `later` transfers after it. The other motor
// holds, so ENN is low. A trouble lasts for `length` transfers. The coils of motor 1 get current only from a command, so the
// first works give no current to a driver that is not set back, whatever happens; the last three switch it on.
void test_two_events_while_the_other_motor_holds() {
  enum { kRest, kOff, kTurnOn, kMoveOn, kMode };
  int runs = 0, wrong[5] = {}, longest = 0;
  for (const int work : {kRest, kOff, kTurnOn, kMoveOn, kMode}) {
    for (const Mishap first : {Mishap::kReset, Mishap::kDeaf, Mishap::kLate}) {
      for (const Mishap second : kMishaps) {
        for (const int later : {0, 1, 2, 3, 5, 8, 12, 16, 17, 18, 19, 20, 21, 22, 23, 24, 26, 30, 40}) {
          for (const int length : {1, 4, 11}) {
            if (length != 1 && first == Mishap::kReset && (second == Mishap::kReset || second >= Mishap::kLoss1)) continue;
            if (later == 0 && second != Mishap::kReset) continue;  // one event once
#ifdef UPBOX_FULL_SWEEP
            const int every = 1;
#else  // two resets at each pair of transfers, of the others a part
            const int every = first == Mishap::kReset && second == Mishap::kReset ? 1 : 17;
#endif
            for (int at = every == 1 ? 0 : runs % every; at < 34; at += every) {
              Rig r;
              rest_at(r, 20, 240, 2);
              rest_at(r, 45, work == kOff ? 0 : 240, 1);
              Watch w{r};
              r.motors.driver[0].reset();
              if (work >= kTurnOn) w.run(400);  // set back, without current
              if (work == kTurnOn) r.drivers.drive(1, Coils::kRest);
              if (work == kMoveOn) r.go(46);
              if (work == kMode) {
                r.drivers.drive(1, Coils::kRest);
                w.run(600);
                r.settings.set_value(Key::mot_1_mode, 1);
              }
              int sent = 0, until = -1, dark = 0;
              const auto happen = [&](Mishap m) {
                sim::Tmc2209& d = r.motors.driver[0];
                until = sent + length;
                if (m == Mishap::kReset) d.reset();
                if (m == Mishap::kDeaf) d.trouble = Trouble::kDeaf;
                if (m == Mishap::kLate) d.trouble = Trouble::kAbsent;
                if (m == Mishap::kBroken) d.trouble = Trouble::kBroken;
                if (m == Mishap::kLoss1) dark = 1;
                if (m == Mishap::kLoss20) dark = 20;
                if (m == Mishap::kHot) d.hot = 150;
                if (m == Mishap::kSupply) r.motors.signal_reads = 2;
              };
              r.motors.before_send = [&] {
                if (sent == until) repair(r);
                if (sent == at) happen(first);
                if (sent == at + later && later != 0) happen(second);
                w.look();
                ++sent;
              };
              for (int ms = 0; ms < 700; ++ms) {
                if (dark > 0) r.power(false), --dark;
                else if (!r.powered) r.power(true);
                w.run(1);
              }
              r.motors.before_send = nullptr;
              repair(r);
              r.power(true);
              w.run(1500);
              TEST_ASSERT_FALSE(w.overlooked());
              TEST_ASSERT_EQUAL_INT(0, w.wrong[1]);
              wrong[work] += w.wrong[0];
              longest = std::max(longest, w.longest);
              expect_clean(r);
              TEST_ASSERT_TRUE(r.trusted(2));
              ++runs;
            }
          }
        }
      }
    }
  }
  std::printf("%d runs. Current at a wrong place: %d at rest, %d with hold_ma 0, %d switching on, %d in a move, %d with a new mode;"
              " not trusted %d ms later at most\n", runs, wrong[kRest], wrong[kOff], wrong[kTurnOn], wrong[kMoveOn], wrong[kMode], longest);
  TEST_ASSERT_EQUAL_INT(0, wrong[kRest] + wrong[kOff]);
}

// The table of #530: everything that makes the box write to a driver whose motor has moved, with a reset of that driver before
// each transfer. The write of GCONF that ends the current reference at ground is the only one that lets current into a driver
// that was reset. The first works need it while ENN is low; the others do not, and then nothing may happen.
enum class Write {
  kMove, kHold, kAfterLoss, kAfterFault, kAfterFitted, kAfterMode,         // the coils come on, the other motor holds
  kMode, kModeBack, kRunDown, kRunUp,                                      // GCONF changes while this motor holds
  kOffMode, kOffRunDown, kOffRunUp, kRest, kTune, kOther, kResetThenMove,  // no such write: a reset found ends the move
  kAlone, kAloneHold,                                                      // the coils come on, the other motor is off
  kAloneMode                                                               // as kMode, and the other motor is off
};
constexpr int kWrites = static_cast<int>(Write::kAloneMode) + 1;
constexpr const char* kWriteNames[kWrites] = {
    "move", "hold_ma up", "move after a loss of 12 V", "move after a fault", "move after fitted",
    "move after a new mode", "mode 1", "mode 0", "run_ma 299", "run_ma 300", "coils off, mode", "coils off, run_ma 299",
    "coils off, run_ma 300", "at rest", "12 V up by 7 %", "the other motor moves", "a reset, then a move",
    "alone, move", "alone, hold_ma up", "alone, mode 1"};
// `hold_ma` raised from below 34 is no such command any more: coils that went off at rest stay off.
constexpr bool lets_current_in(Write w) { return (w <= Write::kRunUp && w != Write::kHold) || w == Write::kAloneMode; }

constexpr Key kMode[] = {Key::mot_1_mode, Key::mot_2_mode}, kRun[] = {Key::mot_1_run_ma, Key::mot_2_run_ma},
              kFitted[] = {Key::mot_1_fitted, Key::mot_2_fitted};

void prepare(Rig& r, Write what, int c) {
  const bool alone = what >= Write::kAlone;
  if (!alone) rest_at(r, 20, 240, 3 - c);
  if (what == Write::kModeBack) r.settings.set_value(kMode[c - 1], 1);
  if (what == Write::kRunUp || what == Write::kOffRunUp) r.settings.set_value(kRun[c - 1], 299);
  const bool holds = (what >= Write::kMode && what <= Write::kRunUp) || what == Write::kRest || what == Write::kTune ||
                     what == Write::kOther || what == Write::kAloneMode;
  rest_at(r, 45, holds ? 240 : 0, c);
  sim::Tmc2209& d = r.motors.driver[c - 1];
  // GCONF is as after a reset only if the driver was reset, so all that come on do that first.
  if (what <= Write::kHold || (alone && !holds)) d.reset(), r.run(400);
  if (what == Write::kHold || what == Write::kAloneHold) r.drivers.drive(c, Coils::kRest), r.run(400);
  if (what == Write::kAfterLoss) lose_power(r, 300), r.run(900), r.drivers.drive(3 - c, Coils::kRest), r.run(400);
  if (what == Write::kAfterFault) {
    d.hot = 150;
    r.run(600);
    TEST_ASSERT_TRUE(r.drivers.faulty(c));
    d.hot = 0, d.reset();
    r.drivers.clear();
    r.run(400);
  }
  if (what == Write::kAfterFitted) {
    r.settings.set_value(kFitted[c - 1], 0);
    r.run(300);
    d.reset();
    r.settings.set_value(kFitted[c - 1], 1);
    r.run(300);
  }
  if (what == Write::kAfterMode) r.settings.set_value(kMode[c - 1], 1), r.run(300);
  TEST_ASSERT_TRUE(r.trusted(c) && (alone || (r.trusted(3 - c) && r.motors.coil_ma(3 - c) > 0)));
  TEST_ASSERT_EQUAL(holds, r.motors.coil_ma(c) > 0);
}

void begin(Rig& r, Write what, int c) {
  switch (what) {
    case Write::kHold:
    case Write::kAloneHold: r.settings.set_value(kHold[c - 1], 240); return;
    case Write::kMode:
    case Write::kAloneMode:
    case Write::kOffMode: r.settings.set_value(kMode[c - 1], 1); return;
    case Write::kModeBack: r.settings.set_value(kMode[c - 1], 0); return;
    case Write::kRunDown:
    case Write::kOffRunDown: r.settings.set_value(kRun[c - 1], 299); return;
    case Write::kRunUp:
    case Write::kOffRunUp: r.settings.set_value(kRun[c - 1], 300); return;
    case Write::kRest: return;
    case Write::kTune: r.volts = 10272; return;
    case Write::kOther: r.go(30, 3 - c); return;
    case Write::kResetThenMove: r.motors.driver[c - 1].reset(), r.go(46, c); return;
    default: r.go(46, c);
  }
}

// `length` transfers without an answer, without effect or with late answers, and one or two resets in, before or after that.
struct Pattern {
  Trouble trouble;
  int length, late, first, second;  // the first reset so many transfers after the trouble begins, the second after the first
};
constexpr int kLater[] = {0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 14, 15, 16, 17, 18, 19, 20, 22, 25, 30};

void test_a_reset_at_every_write_that_lets_current_in() {
  Pattern patterns[300];
  int count = 0;
  for (const int late : {0, 1, 2, 3}) {
    for (const int second : kLater) patterns[count++] = {Trouble::kNone, 0, late, 0, second};
  }
  for (const Trouble trouble : {Trouble::kDeaf, Trouble::kAbsent, Trouble::kBroken}) {
    for (const int length : {1, 3}) {
      for (const int first : {0, 1, 2, 4, 8, 14, 18, 20}) {
        for (const int second : {0, 2}) {
          if (length != 1 || second != 0) patterns[count++] = {trouble, length, 0, first, second};
        }
      }
    }
    // After a failure the box writes everything again, and the coils come on in a second look: 40 transfers.
    for (int first = 0; first < 45; ++first) patterns[count++] = {trouble, 1, 0, first, 0};
  }
#ifdef UPBOX_FULL_SWEEP
  constexpr int kEvery = 1;
#else
  constexpr int kEvery = 23;
#endif
  int runs = 0;
#ifndef UPBOX_ROWS  // the full sweep in parts
#define UPBOX_ROWS 0, kWrites
#endif
  constexpr int kRows[] = {UPBOX_ROWS};
  for (int w = kRows[0]; w < kRows[1]; ++w) {
    const auto what = static_cast<Write>(w);
    int here = 0, wrong = 0, longest = 0;
    std::int64_t jump = 0;
    for (const int c : {1, 2}) {
      for (int p = 0; p < count; ++p) {
        const Pattern& pattern = patterns[p];
        // Always complete: one reset, and a reset after a single lost answer while the box writes for a new voltage.
        const bool lost = what == Write::kTune && pattern.trouble == Trouble::kAbsent && pattern.length == 1 && pattern.second == 0;
        const int every = p == 0 || lost ? 1 : kEvery;
        for (int at = every == 1 ? 0 : runs % every;; at += every) {
          Rig r;
          prepare(r, what, c);
          Watch watch{r};
          sim::Tmc2209& d = r.motors.driver[c - 1];
          int sent = 0, reset = -100, last = -1;
          std::int64_t stood = 0;
          r.motors.late = pattern.late;
          r.motors.before_send = [&] {
            watch.look();
            if (sent == at) d.trouble = pattern.trouble;
            if (sent == at + pattern.length) d.trouble = Trouble::kNone;
            const int first = at + pattern.first;
            if (sent == first || (pattern.second != 0 && sent == first + pattern.second)) d.reset(), reset = sent;
            ++sent;
          };
          begin(r, what, c);
          for (int ms = 0; ms < 900; ++ms) {
            const int before = watch.wrong[c - 1];
            const std::int64_t shaft = d.shaft;
            watch.run(1);
            if (last >= 0 && ms <= last + 5) jump = std::max(jump, std::abs(d.shaft - stood));  // it follows in the next ms
            if (watch.wrong[c - 1] == before) continue;
            // Only the reset right before that one write: the transfer before it still found none.
            TEST_ASSERT_EQUAL_INT(1, sent - reset);
            last = ms;
            stood = shaft;
          }
          r.motors.before_send = nullptr;
          repair(r);
          r.motors.late = 0;
          if (sent <= at) break;
          r.finish();
          watch.run(1500);
          TEST_ASSERT_FALSE(watch.overlooked());
          TEST_ASSERT_EQUAL_INT(0, watch.wrong[2 - c]);
          TEST_ASSERT_EQUAL_UINT32(0, r.timer.without_current);
          wrong += watch.wrong[c - 1];
          longest = std::max(longest, watch.longest);
          for (const int m : {c, 3 - c}) {  // no motor hangs, and a position that is trusted is right
            if (what >= Write::kAlone && m != c) continue;
            r.drivers.clear();
            r.run(400);
            const bool trusted = r.trusted(m);
            r.go(r.position(m) + 1, m);
            r.finish();
            TEST_ASSERT_EQUAL(static_cast<int>(End::kDone), static_cast<int>(r.end(m)));
            if (trusted) TEST_ASSERT_TRUE(in_place(r, m));
          }
          ++here, ++runs;
        }
      }
    }
    std::printf("%-26s %6d runs, current at a wrong place %5d times, jump up to %3d/256, not trusted %d ms later at most\n",
                kWriteNames[w], here, wrong, static_cast<int>(jump), longest);
    TEST_ASSERT_EQUAL(lets_current_in(what), wrong > 0);
    TEST_ASSERT_TRUE(jump <= 512);
  }
}

// IFCNT counts to 255 and begins at 0 again, also at a reset. With the other motor off, a reset right after the write that
// lets current in is found even if the two agree.
void test_a_reset_that_the_write_counter_hides() {
  int runs = 0;
  for (const int c : {1, 2}) {
    for (std::uint32_t begin_at = 0; begin_at < 256; ++begin_at) {
      for (const int at : {0, 1, 2, 3, 4, 5, 6, 7}) {
        Rig r;
        rest_at(r, 45, 0, c);
        sim::Tmc2209& d = r.motors.driver[c - 1];
        d.reset();
        r.run(400);
        d.reg[0x02] = begin_at;
        Watch watch{r};
        int sent = 0;
        r.motors.before_send = [&] { if (sent++ == at) d.reset(); };
        r.go(46, c);
        watch.run(400);
        r.motors.before_send = nullptr;
        TEST_ASSERT_EQUAL_INT(0, watch.wrong[c - 1]);
        r.finish();
        r.run(400);
        const bool trusted = r.trusted(c);
        r.go(r.position(c) + 1, c);
        r.finish();
        TEST_ASSERT_TRUE(!trusted || in_place(r, c));
        ++runs;
      }
    }
  }
  std::printf("%d runs with every value of IFCNT\n", runs);
}

// One to four events in any order and at any time, on either driver, with commands between them.
void test_random_events_while_both_motors_hold() {
#ifdef UPBOX_FULL_SWEEP
  constexpr int kRuns = 150000;
#else
  constexpr int kRuns = 4000;
#endif
  Random pick{530};
  int wrong = 0, longest = 0, trusted = 0, distrusted = 0;
  for (int run = 0; run < kRuns; ++run) {
    Rig r;
    r.order = kOrders[pick(4)];
    rest_at(r, static_cast<std::int32_t>(pick(65)), pick(4) == 0 ? 0 : 240, 1);
    rest_at(r, static_cast<std::int32_t>(pick(65)), pick(4) == 0 ? 0 : 240, 2);
    Watch w{r};
    std::uint32_t back = 0, heal = 0;
    const auto wait = [&](std::uint32_t ms) {
      for (; ms > 0; --ms) {
        if (back != 0 && --back == 0) r.power(true);
        if (heal != 0 && --heal == 0) repair(r), r.drivers.clear();
        w.run(1);
      }
    };
    for (int i = 1 + static_cast<int>(pick(4)); i > 0; --i) {
      const int c = 1 + static_cast<int>(pick(2));
      sim::Tmc2209& d = r.motors.driver[c - 1];
      switch (pick(9)) {
        case 0:
        case 1:
        case 2: d.reset(); break;
        case 3: r.power(false), back = 1 + pick(pick(2) == 0 ? 5 : 200); break;
        case 4: d.trouble = pick(2) == 0 ? Trouble::kDeaf : Trouble::kAbsent, heal = 1 + pick(120); break;
        case 5: cause(r, kFaults[pick(4)], c), heal = 1 + pick(600); break;
        case 6: r.stepper.start(c, r.position(c) + static_cast<std::int32_t>(pick(40)) - 20); break;
        case 7:
          if (pick(2) == 0) {
            r.settings.set_value(kMode[c - 1], static_cast<std::int32_t>(pick(2)));
          } else {
            r.settings.set_value(kRun[c - 1], pick(2) == 0 ? 299 : 300);
          }
          break;
        default: r.stepper.halt(c);
      }
      wait(1 + pick(pick(2) == 0 ? 60 : 400));
    }
    wait(1500);
    repair(r);
    r.drivers.clear();
    w.run(2200);
    TEST_ASSERT_FALSE(w.overlooked());
    wrong += w.wrong[0] + w.wrong[1];
    longest = std::max(longest, w.longest);
    expect_clean(r);
    for (const int c : {1, 2}) {
      ++(r.trusted(c) ? trusted : distrusted);
      if (r.trusted(c)) expect_next_move(r, c);
    }
  }
  std::printf("%d random runs: %d positions trusted and right, %d not trusted. Current at a wrong place: %d times, not trusted %d ms "
              "later at most\n", kRuns, trusted, distrusted, wrong, longest);
  TEST_ASSERT_TRUE(trusted > kRuns && distrusted > 0);
}

// The other motor holds, so ENN is low, and only TOFF keeps the coils off.
void test_setting_back_while_the_other_motor_holds_or_moves() {
  for (const bool moves : {false, true}) {
    for (std::uint32_t at = 0; at < 400; at += 3) {
      Rig r;
      rest_at(r, 45, 240, 2);
      rest_at(r, 45, 240, 1);
      if (moves) r.ramp(2, 1000, 5000), r.go(945, 2);
      r.run(at);
      r.motors.driver[0].reset();
      r.run(600);
      if (moves) TEST_ASSERT_EQUAL_UINT32(0, r.timer.uncounted[0]);
      r.finish();
      r.run(600);
      TEST_ASSERT_TRUE(r.motors.enabled);
      TEST_ASSERT_EQUAL_UINT32(19 * 16, r.timer.uncounted[0]);  // 45 is 19 back from 64
      TEST_ASSERT_TRUE(in_place(r, 2) && r.trusted(2));
      expect_next_move(r, 1);
      expect_next_move(r, 2);
    }
  }
}

// It waits, and starts from the right place.
void test_a_move_while_setting_back() {
  std::uint32_t longest = 0;
  for (const int channel : {1, 2}) {
    for (std::uint32_t at = 0; at < 620; ++at) {
      Rig r;
      rest_at(r, 45, at % 2 != 0 ? 240 : 0, 1);
      rest_at(r, 20, 240, 2);
      lose_power(r, 300);
      while (!r.seen) r.step();
      r.run(at);
      const std::uint32_t since = r.now;
      r.go(r.position(channel) + 7, channel);
      TEST_ASSERT_TRUE(r.stepper.moving());
      r.first_step(channel);
      longest = std::max(longest, r.now - since);
      r.finish();
      TEST_ASSERT_TRUE(in_place(r, channel));
      r.run(700);
      expect_end(r, End::kDone, true, channel);
      TEST_ASSERT_EQUAL_INT32(channel == 1 ? 52 : 27, r.position(channel));
      expect_next_move(r, 3 - channel);
    }
  }
  std::printf("the first step comes %u ms after the command at most, right after 12 V came back\n", static_cast<unsigned>(longest));
  TEST_ASSERT_TRUE(longest < 800);
}

void test_error_2_while_setting_back() {
  Rig r;
  rest_at(r, 45);
  lose_power(r, 300);
  r.run(260);
  r.motors.driver[0].trouble = Trouble::kDeaf;  // it answers, but takes no setting
  r.go(100);
  const std::uint32_t ms = r.finish();
  TEST_ASSERT_TRUE(ms <= 3001);
  TEST_ASSERT_EQUAL_INT32(45, r.position());
  TEST_ASSERT_TRUE(r.trusted());
  Rig q(true, false);
  rest_at(q, 45);
  q.power(false);
  q.run(300);
  q.motors.answers = false;
  q.settings.set_value(Key::mot_1_fitted, 0);
  q.run(200);
  q.settings.set_value(Key::mot_1_fitted, 1);
  q.power(true);
  while (q.stepper.start(1, 100) != Error::kNone) q.step();
  TEST_ASSERT_UINT32_WITHIN(2, 3000, q.finish());
  TEST_ASSERT_TRUE(q.stepper.take_timeout());
  expect_end(q, End::kTimeout, true);
  q.motors.answers = true;
  q.run(2000);
  TEST_ASSERT_EQUAL_INT32(45, q.position());
  expect_next_move(q);
}

// The driver does not count with its coils off: the position is not trusted, and no move goes to a wrong place.
void test_a_driver_that_cannot_be_set_back() {
  for (const bool trusted : {false, true}) {
    for (std::uint32_t at = 0; at < 620; at += 7) {
      Rig r;
      rest_at(r, 45);
      r.motors.driver[0].counts_off = false;
      if (!trusted) r.stepper.distrust_position(1);
      lose_power(r, 300);
      while (r.stepper.start(1, 100) != Error::kNone) r.step();
      r.stepper.halt(1);
      r.run(at);
      const bool still = r.trusted();
      if (r.stepper.start(1, 100) == Error::kNone) r.finish();
      r.run(1000);
      TEST_ASSERT_FALSE(r.trusted());
      TEST_ASSERT_EQUAL_UINT32(still ? 0 : 55, r.timer.edges[0] - 45);
      TEST_ASSERT_EQUAL(static_cast<int>(still ? End::kFault : End::kDone), static_cast<int>(r.end()));
      TEST_ASSERT_EQUAL_UINT32(19 * 16, r.timer.uncounted[0]);
      expect_clean(r);
      TEST_ASSERT_FALSE(r.drivers.faulty(1));
      // The driver is as it is now the new place, so the next move and a sync work.
      r.go(120);
      r.finish();
      r.stepper.set_position(1, 0);
      r.run(1000);
      TEST_ASSERT_TRUE(r.trusted());
    }
  }
}

// Nobody has read where the driver stood after the move, so a sync before the reset shows does not hold either.
void test_a_sync_before_the_box_finds_the_reset() {
  Rig r;
  r.stepper.set_position(1, 0);
  r.go(5000);
  r.first_step();
  r.run(200);
  lose_power(r, 300);
  while (r.stepper.moving()) r.step();
  TEST_ASSERT_FALSE(r.trusted());
  r.stepper.set_position(1, 0);
  TEST_ASSERT_TRUE(r.trusted());
  r.run(1000);
  TEST_ASSERT_FALSE(r.trusted());
  TEST_ASSERT_EQUAL_UINT32(0, r.timer.uncounted[0]);
  r.stepper.set_position(1, 0);
  r.run(1000);
  TEST_ASSERT_TRUE(r.trusted());
}

// At every millisecond after the event that cut the move: a sync holds from the time in PROTOCOL on.
void test_when_a_sync_holds_after_a_cut_move() {
  enum { kLoss, kReset, kBlink, kSupply };
  for (const int event : {kLoss, kReset, kBlink, kSupply}) {
    int last = -1;
    for (int at = 0; at < 1900; ++at) {
      Rig r;
      r.run(at * 7 % 200);
      r.stepper.set_position(1, 0);
      r.go(5000);
      r.first_step();
      r.run(200);
      if (event == kLoss) lose_power(r, 300);
      if (event == kReset) r.motors.driver[0].reset();
      if (event == kBlink) r.blink();
      if (event == kSupply) {
        r.motors.shorted = true;
        r.run(1000);
        repair(r);
        r.drivers.clear();
      }
      r.run(at);
      if (r.stepper.moving()) continue;
      r.stepper.set_position(1, 0);
      r.run(1900);
      if (!r.trusted()) last = at;
      expect_clean(r);
    }
    std::printf("event %d: a sync up to %d ms after it does not hold\n", event, last);
    constexpr int kUntil[] = {500, 200, -1, 1000};
    TEST_ASSERT_TRUE(last <= kUntil[event]);
    TEST_ASSERT_EQUAL(event != kBlink, last >= 0);
  }
}

// The supply stays off for 1 s first.
void test_error_2_waits_long_enough_after_fitted_and_fault_8() {
  std::uint32_t longest = 0;
  for (const bool fault : {false, true}) {
    for (std::uint32_t at = 5; at < 700; ++at) {  // a move within 2 ms after `fitted` 0 ends when the supply goes off
      Rig r;
      rest_at(r, 45);
      if (fault) {
        r.motors.shorted = true;
        r.run(1000 + at);
        repair(r);
        r.drivers.clear();
      } else {
        for (const Key k : {Key::mot_1_fitted, Key::mot_2_fitted}) r.settings.set_value(k, 0);
        r.run(at);
        r.settings.set_value(Key::mot_1_fitted, 1);
      }
      const std::uint32_t since = r.now;
      r.go(100);
      r.first_step();
      longest = std::max(longest, r.now - since);
      r.finish();
      TEST_ASSERT_TRUE(in_place(r, 1));
      expect_clean(r);
    }
  }
  std::printf("the first step comes %u ms after the command at most, after fitted or a clear\n", static_cast<unsigned>(longest));
  TEST_ASSERT_TRUE(longest < 1700);
}

void test_no_pulses_before_the_first_move() {
  Rig r;
  r.stepper.set_position(1, 7);
  for (int i = 0; i < 3; ++i) lose_power(r, 300), r.run(1000);
  TEST_ASSERT_EQUAL_UINT32(0, r.timer.uncounted[0] + r.timer.uncounted[1]);
  TEST_ASSERT_TRUE(r.trusted());
}

// The tick finds the loss while the main loop stops a move for another reason, after it has asked for a loss.
void test_a_loss_while_a_fault_stops_the_move() {
  Rig r;
  r.stepper.set_position(1, 0);
  r.go(5000);
  r.first_step();
  r.run(100);
  r.motors.driver[0].hot = 150;
  r.order = Order::kTick;
  bool called = false;
  while (r.stepper.moving()) {
    r.timer.inside = [&] {
      called = true;
      r.stepper.tick(false);
      r.drivers.tick(false);
    };
    r.step();
  }
  TEST_ASSERT_TRUE(called);
  TEST_ASSERT_EQUAL(static_cast<int>(End::kLost), static_cast<int>(r.end()));
  TEST_ASSERT_FALSE(r.trusted());
  TEST_ASSERT_EQUAL_INT32(static_cast<std::int32_t>(r.timer.edges[0]), r.position());
}

// ---- a move that cannot start

void test_a_move_that_cannot_start() {
  Rig r(false, false);
  r.motors.answers = false;  // the I/O expander
  r.settings.set_value(Key::mot_1_fitted, 1);
  r.settings.set_value(Key::mot_2_fitted, 1);
  r.run(10);
  r.stepper.set_position(1, 42);
  r.go(100);
  TEST_ASSERT_UINT32_WITHIN(2, 3000, r.finish());
  TEST_ASSERT_TRUE(r.stepper.take_timeout());
  TEST_ASSERT_FALSE(r.stepper.take_timeout());
  expect_end(r, End::kTimeout, true);
  TEST_ASSERT_EQUAL_INT32(42, r.position());
  r.motors.answers = true;
  r.run(2000);
  TEST_ASSERT_FALSE(r.motors.enabled);  // nobody asks for it any more
  r.go(300, 2);
  r.finish();
  TEST_ASSERT_EQUAL_INT32(300, r.position(2));
  TEST_ASSERT_FALSE(r.stepper.take_timeout());
}

// The I/O expander is away for a while: the move waits, and goes on if it comes back in time.
void test_a_move_that_starts_late() {
  std::uint32_t late = 100000;
  for (std::uint32_t away = 0; away < 3300; away += 37) {
    Rig r(false, true);
    r.settings.set_value(Key::mot_2_fitted, 0);
    r.run(1000);
    r.motors.answers = false;
    r.settings.set_value(Key::mot_1_fitted, 1);
    r.stepper.set_position(1, 0);
    r.go(100);
    r.run(away);
    r.motors.answers = true;
    r.finish();
    const bool done = r.end() == End::kDone;
    TEST_ASSERT_TRUE(done || away > 1100);  // the supply has to stay off for 1 s after the last transfer that failed
    if (!done) late = std::min(late, away);
    TEST_ASSERT_EQUAL(!done, r.stepper.take_timeout());
    TEST_ASSERT_EQUAL_INT32(done ? 100 : 0, r.position());
    r.run(1000);
    expect_end(r, done ? End::kDone : End::kTimeout, true);
    TEST_ASSERT_EQUAL(done, r.motors.enabled);
  }
  std::printf("error 2 if the I/O expander is away for %u ms or longer\n", static_cast<unsigned>(late));
}

void test_the_time_until_the_first_step() {
  std::uint32_t cold = 0, holding = 0;
  for (std::uint32_t at = 0; at < 200; at += 3) {
    Rig r;
    r.run(at);
    for (std::uint32_t* longest : {&cold, &holding}) {
      const std::uint32_t since = r.now;
      r.go(r.position() + 1);
      r.first_step();
      *longest = std::max(*longest, r.now - since);
      r.run(1000 + at);
    }
  }
  std::printf("the first step comes after %u ms at most, or %u ms if the motor holds\n", static_cast<unsigned>(cold),
              static_cast<unsigned>(holding));
  TEST_ASSERT_TRUE(cold < 350 && holding < 130);
}

// ---- the current

// From the last step on: the run current for 0.2 s at most, and the hold current 0.7 s later (FW-31).
void test_the_current_during_and_after_a_move() {
  for (const std::int32_t mode : {0, 1}) {
    for (const std::int32_t run : {50, 300, 500, 1100}) {
      for (const std::int32_t hold : {0, 50, 240, 330}) {
        if (hold > run) continue;
        for (const std::int32_t speed : {1, 5, 1000}) {
          Rig r;
          r.settings.set_value(Key::mot_1_mode, mode);
          r.settings.set_value(Key::mot_1_run_ma, run);
          r.settings.set_value(Key::mot_1_hold_ma, hold);
          r.ramp(1, speed, 2000);
          if (run == 1100) r.run(30000);  // after a start the box counts as warm (ST-14)
          r.go(speed == 1000 ? 700 : 3);
          r.first_step();
          const double least = std::min(run - 34, 1060);  // the highest step
          while (r.stepper.moving()) {
            r.step();
            const double ma = r.motors.driver[0].current_ma(r.motors.enabled);
            TEST_ASSERT_TRUE(ma <= run && ma >= least);
          }
          for (int ms = 0; ms < 3000; ++ms) {
            const double ma = r.motors.driver[0].current_ma(r.motors.enabled);
            TEST_ASSERT_TRUE(ma <= run);
            TEST_ASSERT_TRUE(ms <= 900 || ma <= hold);
            TEST_ASSERT_TRUE(ms >= 40 || ma >= least);  // the rotor gets to its last step
            r.step();
          }
          TEST_ASSERT_EQUAL(hold >= 34, r.motors.enabled);
        }
      }
    }
  }
}

// ---- a move of two parts, as `mot.n.backlash` makes it: 60 steps one way and 20 back

void test_a_move_of_two_parts() {
  Rig r;
  r.stepper.set_position(1, 0);
  EXPECT_ERROR(Error::kNone, r.stepper.start(1, -40, -60));
  bool there = false;
  while (r.stepper.moving()) {
    TEST_ASSERT_EQUAL(static_cast<int>(State::kMoving), static_cast<int>(r.stepper.read(1).state));
    TEST_ASSERT_EQUAL_INT32(-40, r.stepper.read(1).target);
    there = there || r.position() == -60;
    r.step();
  }
  TEST_ASSERT_TRUE(there);
  r.run(1000);
  expect_end(r, End::kDone, true);
  TEST_ASSERT_EQUAL_INT64(-40 * 16, r.motors.driver[0].shaft);
  TEST_ASSERT_EQUAL_UINT32(80, r.timer.edges[0]);
}

// While the motor stands between the parts: its coils go off, but the other motor keeps ENN low; and a loss that only the
// drivers see. No step follows, and the position is not trusted, although all steps were made.
void test_the_coils_go_off_between_the_parts() {
  int runs = 0;
  for (const int what : {0, 1, 2}) {
    for (int at = 0; at < 19; ++at) {
      Rig r;
      rest_at(r, 20, 240, 2);
      r.stepper.set_position(1, 0);
      r.ramp(1, 4000, 40000);
      EXPECT_ERROR(Error::kNone, r.stepper.start(1, -40, -60));
      while (r.timer.edges[0] < 60) r.step();
      r.run(1 + at);
      if (r.timer.edges[0] != 60) break;
      if (what == 0) r.drivers.stop(1);
      if (what == 1) r.drivers.regulate(r.now, false);
      if (what == 2) r.stepper.halt(1);
      r.run(1000);
      TEST_ASSERT_EQUAL_UINT32(60, r.timer.edges[0]);
      TEST_ASSERT_EQUAL_INT32(-60, r.position());
      expect_end(r, what == 2 ? End::kHalted : End::kFault, what == 2);
      ++runs;
    }
  }
  TEST_ASSERT_TRUE(runs > 45);
}

enum class Event {
  kLoss1, kLoss2, kLoss5, kLoss60, kLoss300, kUnseen, kReset, kSilent, kHot, kShorted, kSupply,  // cost the move
  kHalt, kSave, kClear, kOtherReset, kOtherHot, kOtherOff                                        // do not
};
constexpr int kEvents = static_cast<int>(Event::kOtherOff) + 1;

void happen(Rig& r, Event event) {
  switch (event) {
    case Event::kLoss1: case Event::kLoss2: case Event::kLoss5: case Event::kLoss60: case Event::kLoss300: r.power(false); break;
    case Event::kUnseen: r.blink(); break;
    case Event::kReset: cause(r, Fault::kReset, 1); break;
    case Event::kSilent: cause(r, Fault::kSilent, 1); break;
    case Event::kHot: cause(r, Fault::kHot, 1); break;
    case Event::kShorted: cause(r, Fault::kShorted, 1); break;
    case Event::kSupply: cause(r, Fault::kSupply, 1); break;
    case Event::kHalt: r.stepper.halt(); break;
    case Event::kSave: r.saving = true; break;
    case Event::kClear: r.drivers.clear(); break;
    case Event::kOtherReset: cause(r, Fault::kReset, 2); break;
    case Event::kOtherHot: cause(r, Fault::kHot, 2); break;
    case Event::kOtherOff: r.settings.set_value(Key::mot_2_fitted, 0); break;
  }
}
constexpr std::uint32_t away(Event event) {
  constexpr std::uint32_t kMs[] = {1, 2, 5, 60, 300};
  return event <= Event::kLoss300 ? kMs[static_cast<int>(event)] : 0;
}

// Each event in every millisecond and every order of the interrupts, alone and with a second one: the motor never turns round
// after that, the position is that of the steps, and a position that is trusted is right.
void test_events_in_a_move_of_two_parts() {
  int runs = 0, cut = 0, whole = 0;
#ifdef UPBOX_FULL_SWEEP
  constexpr int kEvery = 1;
#else
  constexpr int kEvery = 97;
#endif
  for (int first = 0; first < kEvents; ++first) {
    for (int second = -1; second < kEvents; ++second) {
      for (const std::uint32_t later : {0U, 1U, 7U, 22U}) {
        if (second < 0 && later != 0) continue;
        for (const Order order : kOrders) {
          const int every = second < 0 ? 1 : kEvery;
          for (std::uint32_t at = every == 1 ? 0 : static_cast<std::uint32_t>(runs * 31 % every); at < 145; at += every) {
            Rig r;
            r.settings.set_value(Key::mot_1_mode, 1);
            r.ramp(1, 4000, 40000);
            r.run(1);
            r.order = order;
            r.stepper.set_position(1, 0);
            EXPECT_ERROR(Error::kNone, r.stepper.start(1, -40, -60));
            const Event events[] = {static_cast<Event>(first), static_cast<Event>(second < 0 ? 0 : second)};
            std::uint32_t back = 0;
            bool halted = false, moving[2] = {}, turned = false;
            for (std::uint32_t t = 0; t < 1100; ++t) {
              for (int i = 0; i < (second < 0 ? 1 : 2); ++i) {
                if (t != at + (i == 0 ? 0 : later)) continue;
                moving[i] = r.stepper.moving() && r.timer.edges[0] > 0;
                turned = r.timer.edges[0] >= 60;
                halted = halted || events[i] == Event::kHalt;
                happen(r, events[i]);
                if (away(events[i]) != 0) back = std::max(back, t + away(events[i]));
              }
              if (t == back && back != 0) r.power(true);
              if (t == at + 60) r.saving = false;
              r.step();
            }
            repair(r);
            r.drivers.clear();
            r.run(1700);
            const auto edges = static_cast<std::int32_t>(r.timer.edges[0]);
            TEST_ASSERT_FALSE(r.stepper.moving());
            TEST_ASSERT_TRUE(edges <= 80);
            TEST_ASSERT_EQUAL_INT32(edges <= 60 ? -edges : edges - 120, r.position());
            TEST_ASSERT_EQUAL_UINT32(0, r.timer.without_current);
            TEST_ASSERT_TRUE(right(r) || !r.trusted());
            TEST_ASSERT_TRUE(edges != 0 || r.trusted());
            for (int i = 0; i < (second < 0 ? 1 : 2); ++i) {
              if (moving[i] && events[i] <= Event::kLoss300) TEST_ASSERT_FALSE(r.trusted());
            }
            if (halted && !turned && moving[events[0] == Event::kHalt ? 0 : 1] && second < 0) TEST_ASSERT_TRUE(edges <= 60);
            if (second < 0 && first >= static_cast<int>(Event::kHalt)) TEST_ASSERT_TRUE(r.trusted());
            if (second < 0 && first > static_cast<int>(Event::kHalt)) TEST_ASSERT_EQUAL_INT32(80, edges);
            ++(edges == 80 ? whole : cut);
            ++runs;
          }
        }
      }
    }
  }
  std::printf("%d runs with one or two events: %d moves ended early, %d reached their target\n", runs, cut, whole);
  TEST_ASSERT_TRUE(cut > 1000 && whole > 1000);
}

// Moves, halts, losses, faults and clears in any order, 0 to 60 ms apart.
void test_random_sequences() {
  Random pick{4711};
  int done = 0, lost = 0;
  for (int sequence = 0; sequence < 1500; ++sequence) {
    Rig r;
    r.stepper.set_position(1, 0);
    r.stepper.set_position(2, 0);
    r.timer.latency = [&] { return 4 + pick(100); };
    for (const int c : {1, 2}) {
      r.ramp(c, 1 + static_cast<std::int32_t>(pick(20000)), 1000 + static_cast<std::int32_t>(pick(50000)));
      r.settings.set_value(c == 1 ? Key::mot_1_mode : Key::mot_2_mode, static_cast<std::int32_t>(pick(2)));
      r.settings.set_value(c == 1 ? Key::mot_1_backlash : Key::mot_2_backlash, static_cast<std::int32_t>(pick(2) * pick(300)));
    }
    for (int i = 0; i < 25; ++i) {
      const int c = 1 + static_cast<int>(pick(2));
      switch (pick(9)) {
        case 0:
        case 1:
        case 2:
        case 3: {
          const std::int32_t target = r.position(c) + static_cast<std::int32_t>(pick(2000)) - 1000;
          r.stepper.start(c, target, r.stepper.past(c, target));
          break;
        }
        case 4: r.stepper.halt(c); break;
        case 5:
          r.power(false);
          r.run(1 + pick(150));
          r.power(true);
          break;
        case 6: cause(r, kFaults[1 + pick(4)], c); break;
        case 7:
          r.motors.driver[c - 1].trouble = Trouble::kNone;
          r.motors.driver[c - 1].shorted = false;
          r.motors.driver[c - 1].hot = 0;
          r.drivers.clear();
          break;
        default: r.saving = !r.saving;
      }
      r.run(pick(10) == 0 ? 600 : pick(60));
    }
    r.saving = false;
    // The longest move here takes 6.6 s. But the numbers drawn depend on the timing of the drivers, so a small change there
    // draws other moves: one took 187 s. The slowest that can be drawn is 1000 steps at 1 step/s.
    r.finish(1100000);
    r.run(2200);
    expect_clean(r);
    for (const int c : {1, 2}) {
      const bool right = r.motors.driver[c - 1].shaft == std::int64_t{r.position(c)} * 16;
      TEST_ASSERT_TRUE(right || !r.trusted(c));
      ++(r.trusted(c) ? done : lost);
    }
  }
  std::printf("%d positions trusted and right, %d not trusted\n", done, lost);
  TEST_ASSERT_TRUE(done > 300 && lost > 300);
}

// Only homings that fail can get there, and then none may start: two positions must fit into 32 bits.
void test_a_homing_beyond_the_largest_position() {
  Rig r;
  r.settings.set_value(Key::mot_1_home, 1);  // no switch is connected
  EXPECT_ERROR(Error::kNone, r.stepper.set_position(1, -Stepper::kFarthest));
  EXPECT_ERROR(Error::kNone, r.stepper.home(1));
  r.finish();
  TEST_ASSERT_EQUAL_INT32(-Stepper::kFarthest - 11000, r.position());
  EXPECT_ERROR(Error::kBadParameter, r.stepper.home(1));
  r.settings.set_value(Key::mot_1_home, 0);
  EXPECT_ERROR(Error::kNotPossible, r.stepper.home(1));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_a_move);
  RUN_TEST(test_the_direction);
  RUN_TEST(test_100_random_moves_and_halts);
  RUN_TEST(test_late_interrupts_lose_no_step);
  RUN_TEST(test_20000_steps_per_second);
  RUN_TEST(test_one_step_per_second);
  RUN_TEST(test_a_halt);
  RUN_TEST(test_halts_and_losses_between_two_edges);
  RUN_TEST(test_a_second_halt_changes_nothing);
  RUN_TEST(test_a_halt_before_the_first_step);
  RUN_TEST(test_one_motor_at_a_time);
  RUN_TEST(test_what_start_refuses);
  RUN_TEST(test_safe_mode_moves_nothing);
  RUN_TEST(test_a_restart_during_a_move);
  RUN_TEST(test_a_move_to_the_same_place);
  RUN_TEST(test_a_loss_of_12_v_ends_a_move);
  RUN_TEST(test_a_loss_that_shows_after_the_end);
  RUN_TEST(test_a_loss_at_each_change_of_a_move);
  RUN_TEST(test_a_loss_that_only_the_drivers_see);
  RUN_TEST(test_a_loss_at_rest_keeps_the_trust);
  RUN_TEST(test_a_move_right_after_a_loss);
  RUN_TEST(test_one_bad_measurement_ends_a_move);
  RUN_TEST(test_a_fault_of_the_moving_motor);
  RUN_TEST(test_a_fault_at_each_change_of_a_move);
  RUN_TEST(test_a_command_at_each_change_of_a_move);
  RUN_TEST(test_a_fault_of_the_other_motor);
  RUN_TEST(test_the_clear_command_during_a_move);
  RUN_TEST(test_the_other_motor_is_fitted_or_not);
  RUN_TEST(test_a_save_during_a_move);
  RUN_TEST(test_every_place_and_microstep_setting);
  RUN_TEST(test_microsteps_changed_at_rest);
  RUN_TEST(test_whatever_happens_at_rest);
  RUN_TEST(test_a_second_event_while_setting_back);
  RUN_TEST(test_a_reset_before_each_transfer);
  RUN_TEST(test_two_events_while_the_other_motor_holds);
  RUN_TEST(test_a_reset_at_every_write_that_lets_current_in);
  RUN_TEST(test_a_reset_that_the_write_counter_hides);
  RUN_TEST(test_random_events_while_both_motors_hold);
  RUN_TEST(test_setting_back_while_the_other_motor_holds_or_moves);
  RUN_TEST(test_a_move_while_setting_back);
  RUN_TEST(test_error_2_while_setting_back);
  RUN_TEST(test_a_driver_that_cannot_be_set_back);
  RUN_TEST(test_a_sync_before_the_box_finds_the_reset);
  RUN_TEST(test_when_a_sync_holds_after_a_cut_move);
  RUN_TEST(test_error_2_waits_long_enough_after_fitted_and_fault_8);
  RUN_TEST(test_no_pulses_before_the_first_move);
  RUN_TEST(test_a_loss_while_a_fault_stops_the_move);
  RUN_TEST(test_a_move_that_cannot_start);
  RUN_TEST(test_a_move_that_starts_late);
  RUN_TEST(test_the_time_until_the_first_step);
  RUN_TEST(test_the_current_during_and_after_a_move);
  RUN_TEST(test_a_move_of_two_parts);
  RUN_TEST(test_the_coils_go_off_between_the_parts);
  RUN_TEST(test_events_in_a_move_of_two_parts);
  RUN_TEST(test_a_homing_beyond_the_largest_position);
  RUN_TEST(test_random_sequences);
  return UNITY_END();
}
