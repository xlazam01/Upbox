// SPDX-License-Identifier: GPL-3.0-or-later
// Moves on the simulated drivers and step timers (FW-30, FW-31, FW-32, FW-34, FW-37; #347).
#include <unity.h>

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <utility>

#include "../../sim/step_timer.h"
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
  Stepper stepper{timer, drivers, settings};
  bool powered = true, seen = true, notch = false, saving = false, due = false;
  std::uint32_t now = 0xFFFFF000;  // the clock wraps in every test

  explicit Rig(bool one = true, bool two = true) : drivers(motors, motors, settings, input, stepper) {
    settings.set_value(Key::mot_1_fitted, one);
    settings.set_value(Key::mot_2_fitted, two);
    drivers.start(false);
    motors.busy = 1;
    input.sample.at_ms = now - 100;
    run(1000);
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
      input.sample.bus = powered ? 9600 : 0;
      input.sample.at_ms = now;
    }
    motors.step(powered);
    const bool good = seen && !notch;
    notch = false;
    const auto tick = [&] { stepper.tick(good), drivers.tick(good); };
    if (order == Order::kSteps || order == Order::kTick) tick();
    if (order == Order::kInside) timer.inside = steps;
    drivers.poll(now, !saving);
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
  FakeInput input;
  std::uint32_t now = 0, before = 0;
  for (const bool restarted : {false, true}) {
    struct Run {
      MotorDrivers drivers;
      Stepper stepper;
      Run(FakeMotors& m, sim::StepTimer& t, const Settings& s, const InputPort& i) : drivers(m, m, s, i, stepper), stepper(t, drivers, s) {}
    } run(motors, timer, settings, input);
    motors.power_on();
    timer.power_on();
    run.drivers.start(false);
    for (int ms = 0; ms < 3000; ++ms, ++now) {
      input.sample.bus = 9600;
      input.sample.at_ms = now;
      timer.run(sim::StepTimer::kTicksPerMs, [&] { run.stepper.on_timer(); });
      motors.step(true);
      run.stepper.tick(true);
      run.drivers.tick(true);
      run.drivers.poll(now, true);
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
    TEST_ASSERT_TRUE(done || away > 1800);
    TEST_ASSERT_EQUAL(!done, r.stepper.take_timeout());
    TEST_ASSERT_EQUAL_INT32(done ? 100 : 0, r.position());
    r.run(1000);
    expect_end(r, done ? End::kDone : End::kTimeout, true);
    TEST_ASSERT_EQUAL(done, r.motors.enabled);
  }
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
    }
    for (int i = 0; i < 25; ++i) {
      const int c = 1 + static_cast<int>(pick(2));
      switch (pick(9)) {
        case 0:
        case 1:
        case 2:
        case 3: r.stepper.start(c, r.position(c) + static_cast<std::int32_t>(pick(2000)) - 1000); break;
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
    r.finish();
    r.run(1500);
    TEST_ASSERT_EQUAL_UINT32(0, r.timer.without_current);
    for (const int c : {1, 2}) {
      const bool right = r.motors.driver[c - 1].shaft == std::int64_t{r.position(c)} * 16;
      TEST_ASSERT_TRUE(right || !r.trusted(c));
      ++(r.trusted(c) ? done : lost);
    }
  }
  std::printf("%d positions trusted and right, %d not trusted\n", done, lost);
  TEST_ASSERT_TRUE(done > 300 && lost > 300);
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
  RUN_TEST(test_a_move_that_cannot_start);
  RUN_TEST(test_a_move_that_starts_late);
  RUN_TEST(test_the_time_until_the_first_step);
  RUN_TEST(test_the_current_during_and_after_a_move);
  RUN_TEST(test_random_sequences);
  return UNITY_END();
}
