// SPDX-License-Identifier: GPL-3.0-or-later
// The home switch, the homing, and the rule for all other moves (FW-36; #288).
#include <unity.h>

#include <cstdlib>
#include <string>

#include "axis_rig.h"

using upbox::HomeAxis;
using upbox::Homing;
using upbox::HomeSwitch;
using End = AxisRig::End;

// UPBOX_WIDE: every value instead of a few, for a run by hand.
#ifdef UPBOX_WIDE
constexpr bool kWide = true;
#else
constexpr bool kWide = false;
#endif

void setUp() {}
void tearDown() {}

// The defaults of the settings, with a travel of 60000 steps.
HomeAxis defaults(bool up = false) { return {up, up ? 60000 : 0, 60000, 0, 16, 1000, 2000}; }

#define SAY(...) (std::snprintf(text, sizeof text, __VA_ARGS__), text)
char text[200];

// ---- the filter

void test_five_equal_reads_are_a_change_and_the_first_one_counts() {
  HomeSwitch s;
  for (int i = 0; i < 4; ++i) s.tick(1, false, 100 + i);
  TEST_ASSERT_FALSE(s.active());
  s.tick(1, false, 104);
  TEST_ASSERT_TRUE(s.active());
  TEST_ASSERT_EQUAL_INT32(100, s.changed_at());
  for (int i = 0; i < 4; ++i) s.tick(1, true, 200 + i);
  s.tick(1, false, 204);  // one read as before: it begins again
  for (int i = 0; i < 4; ++i) s.tick(1, true, 300 + i);
  TEST_ASSERT_TRUE(s.active());
  TEST_ASSERT_EQUAL_INT32(100, s.changed_at());
  s.tick(1, true, 304);
  TEST_ASSERT_FALSE(s.active());
  TEST_ASSERT_EQUAL_INT32(300, s.changed_at());
}

void test_each_kind_of_switch() {
  for (int home = 0; home <= 2; ++home) {
    for (const bool high : {false, true}) {
      HomeSwitch s;
      for (int i = 0; i < 5; ++i) s.tick(home, high, -2000000000);
      TEST_ASSERT_EQUAL(home == 1 ? !high : home == 2 && high, s.active());
    }
  }
}

// ---- a homing

void test_home_from_everywhere() {
  for (const int usteps : {1, 16, 256}) {
    for (const bool up : {false, true}) {
      for (const int kind : {1, 2}) {
        for (const int play : {0, 1, 100, 1000}) {
          for (const int full : {-20, -3, 0, 1, 5, 12, 13, 14, 60, 400}) {
            for (const int side : {0, 1, 2}) {  // the play inward, outward, and outward from the switch
              HomeAxis axis = defaults(up);
              axis.usteps = usteps;
              axis.backlash = play;
              if (usteps == 256) axis.speed = 10000, axis.accel = 30000, axis.travel = 120000;
              if (up) axis.home = axis.travel;
              AxisRig r(axis, kind, play);
              r.tolerance = 1 + usteps / 32;  // one read at the slow speed
              r.put(full * usteps, 12345, side == 0, side == 2);
              r.home();
              const End end = r.finish();
              SAY("usteps %d up %d kind %d play %d from %d side %d: end %d, error %d", usteps, up, kind, play, full, side,
                  static_cast<int>(end), static_cast<int>(r.error()));
              TEST_ASSERT_TRUE_MESSAGE(end == End::kHomed && r.trusted && r.wrong == 0, text);
              TEST_ASSERT_EQUAL_INT32_MESSAGE(axis.home, r.count, text);
              TEST_ASSERT_TRUE_MESSAGE(static_cast<std::uint64_t>(r.took()) <= Homing::longest(axis) + 40, text);
            }
          }
        }
      }
    }
  }
}

void test_how_long_and_how_many_parts() {
  AxisRig far(defaults(), 2);
  far.put(5000);
  far.home();
  TEST_ASSERT_TRUE(far.finish() == End::kHomed);
  AxisRig on(defaults(), 2);
  on.put(0);
  on.home();
  TEST_ASSERT_TRUE(on.finish() == End::kHomed);
  std::printf("from 5000: %d ms, %d parts, %d steps behind; on top: %d ms, %d parts\n", far.took(), far.parts, -far.deepest,
              on.took(), on.parts);
  std::printf("longest: %d ms, after a hit %d ms\n", static_cast<int>(Homing::longest(defaults())),
              static_cast<int>(Homing::longest_after_hit(defaults(), 60000)));
}

// ---- the cable

struct Sweep {
  int runs = 0, wrong = 0, homed = 0, error = 0;
  std::int32_t worst = 0;
};

// The cable comes off at each `step` ms of the run, and comes back after each of `gaps` ms.
template <typename Start>
Sweep cable(const HomeAxis& axis, int kind, int play, int step, int gap_step, Start start) {
  AxisRig first(axis, kind, play);
  start(first);
  first.finish();
  const int length = first.took() + 40;
  Sweep s;
  for (int off = 1; off < length; off += step) {
    for (int gap = 0; gap < 9000; gap += gap < 40 ? 7 : gap_step) {
      AxisRig r(axis, kind, play);
      r.tolerance = axis.spread() + 1;
      start(r);
      r.off_at = r.now + off;
      r.on_at = gap == 0 ? AxisRig::kNever : r.off_at + gap;
      const End end = r.finish();
      for (int i = 0; i < 20; ++i) r.step();
      ++s.runs;
      s.wrong += r.wrong != 0;
      s.homed += end == End::kHomed;
      s.error += end == End::kError1;
      if (r.trusted && r.error() > s.worst) s.worst = r.error();
      TEST_ASSERT_TRUE(end != End::kError1 || !r.trusted);
    }
  }
  std::printf("kind %d play %d: %d runs, %d homed, %d error 1, %d wrong, worst %d steps\n", kind, play, s.runs, s.homed, s.error,
              s.wrong, static_cast<int>(s.worst));
  return s;
}

void test_the_cable_comes_off_and_back_in_a_homing() {
  int wrong = 0;
  for (const int kind : {1, 2}) {
    for (const std::int32_t from : {700, 0, 150}) {  // away, on top, and inside the hysteresis
      wrong += cable(defaults(), kind, 0, kWide ? 1 : 53, kWide ? 20 : 331, [from](AxisRig& r) {
                 r.put(from, 777, true, true);
                 r.home();
               }).wrong;
    }
  }
  TEST_ASSERT_EQUAL_INT(0, wrong);
}

void test_the_cable_comes_off_and_back_in_a_move() {
  int wrong = 0;
  for (const int kind : {1, 2}) {
    HomeAxis axis = defaults();
    wrong += cable(axis, kind, 0, kWide ? 1 : 67, kWide ? 20 : 331, [](AxisRig& r) {  // to home
               r.put(3000), r.trusted = true, r.move(0);
             }).wrong;
    axis.backlash = 100;
    wrong += cable(axis, kind, 100, kWide ? 1 : 67, kWide ? 20 : 331, [](AxisRig& r) {  // inward, past its target and back
               r.put(3000), r.trusted = true, r.move(700, 600);
             }).wrong;
    wrong += cable(axis, kind, 100, kWide ? 1 : 67, kWide ? 20 : 331, [](AxisRig& r) {  // out, from on top
               r.put(0), r.trusted = true, r.move(3000);
             }).wrong;
  }
  TEST_ASSERT_EQUAL_INT(0, wrong);
}

void test_a_cable_that_is_off() {
  AxisRig opens(defaults(), 2);  // reads as active
  opens.put(5000);
  opens.contact.cable_off = true;
  opens.home();
  TEST_ASSERT_TRUE(opens.finish() == End::kError1 && !opens.trusted);
  TEST_ASSERT_TRUE(opens.took() < 3000);
  AxisRig closes(defaults(), 1);  // never active: 1.1 times the travel
  closes.put(5000);
  closes.contact.cable_off = true;
  closes.home();
  TEST_ASSERT_TRUE(closes.finish() == End::kError1 && !closes.trusted);
  TEST_ASSERT_EQUAL_INT32(5000 - 66000, closes.place);

  // It came off at rest: a move is free up to 100 full steps from home.
  for (const std::int32_t to : {1600, 1700}) {
    AxisRig r(defaults(), 2);
    r.put(100, 0, true, true);
    r.trusted = true;
    r.contact.cable_off = true;
    r.move(to);
    TEST_ASSERT_TRUE(r.finish() == (to == 1600 ? End::kDone : End::kError1));
    TEST_ASSERT_EQUAL(to == 1600, r.trusted);
  }
}

// ---- the rule for moves

void test_a_move_with_the_right_count_never_homes() {
  for (const bool up : {false, true}) {
    for (const int kind : {1, 2}) {
      for (const int play : {0, 100, 1000}) {
        for (const int bounce : {0, 1, 4, 20}) {
          HomeAxis axis = defaults(up);
          axis.backlash = play;
          AxisRig r(axis, kind, play);
          r.contact.bounce_ms = bounce;
          r.put(0);
          r.trusted = true;
          std::int32_t at = 0;
          for (const std::int32_t to : {3000, 0, 50, 0, 1, 0, 199, 201, 0, 400, 150, 0, 1700, 20, 0, 0}) {
            if (to == at) continue;
            // As Stepper::past(), but not behind the switch (D2).
            const std::int32_t past = to < at && play != 0 ? (to > play ? to - play : 0) : to;
            r.move(to, past);
            const End end = r.finish();
            SAY("up %d kind %d play %d bounce %d: %d to %d", up, kind, play, bounce, static_cast<int>(at), static_cast<int>(to));
            TEST_ASSERT_TRUE_MESSAGE(end == End::kDone && r.trusted && r.error() == 0, text);
            TEST_ASSERT_EQUAL_INT32_MESSAGE(to, r.place, text);
            at = to;
          }
        }
      }
    }
  }
}

void test_a_wrong_count_is_found_at_the_switch() {
  for (const bool up : {false, true}) {
    for (const int kind : {1, 2}) {
      for (const int play : {0, 1000}) {
        for (const std::int32_t error : {16, 32, 48, 64, 80, 5000, 30000, -16, -32, -48, -64, -80, -5000}) {
          HomeAxis axis = defaults(up);
          axis.backlash = play;
          AxisRig r(axis, kind, play);
          r.put(6000, error);
          r.trusted = true;
          r.tolerance = 1 << 30;
          r.move(0);
          const End end = r.finish();
          SAY("up %d kind %d play %d error %d: end %d at %d", up, kind, play, static_cast<int>(error), static_cast<int>(end),
              static_cast<int>(r.place));
          if (error > 32) {  // the switch comes early
            TEST_ASSERT_TRUE_MESSAGE(end == End::kHomed && r.trusted && r.error() <= 1, text);
          } else {  // allowed, or the move ends in front of the switch
            TEST_ASSERT_TRUE_MESSAGE(end == End::kDone && r.place == -error, text);
          }
          r.home();  // finds each of them
          TEST_ASSERT_TRUE_MESSAGE(r.finish() == End::kHomed && r.trusted && r.error() <= 1, text);
        }
      }
    }
  }
}

void test_a_switch_that_is_active_at_the_start() {
  // Trusted, and further out than the switch can be active: the first step is already one of the homing.
  AxisRig far(defaults(), 1);
  far.put(100, 4900, true, true);
  far.trusted = true;
  far.tolerance = 1 << 30;
  far.move(6000);
  TEST_ASSERT_TRUE(far.finish() == End::kHomed && far.error() <= 1);
  // Not trusted: away from the switch is free, towards it is a homing.
  AxisRig out(defaults(), 1);
  out.put(100, 4900, true, true);
  out.move(6000);
  TEST_ASSERT_TRUE(out.finish() == End::kDone && !out.trusted);
  AxisRig in(defaults(), 1);
  in.put(100, 4900, true, true);
  in.move(0);
  TEST_ASSERT_TRUE(in.finish() == End::kHomed && in.trusted && in.error() <= 1);
  AxisRig hit(defaults(), 1);  // and so is a hit
  hit.put(3000, 4900);
  hit.move(0);
  TEST_ASSERT_TRUE(hit.finish() == End::kHomed && hit.trusted && hit.error() <= 1);
}

// ---- bounce and noise

void test_bounce() {
  for (const int kind : {1, 2}) {
    for (int bounce = 0; bounce <= 20; ++bounce) {
      for (std::int32_t from = kWide ? -100 : 0; from < 3000; from += kWide ? 1 : 97) {
        for (const int accel : {2000, 100000}) {
          HomeAxis axis = defaults();
          axis.accel = accel;
          axis.speed = accel == 2000 ? 1000 : 20000;
          AxisRig r(axis, kind);
          r.contact.bounce_ms = bounce;
          r.tolerance = 1 + (bounce + 1) * 400 / 1000;  // 400 steps/s
          r.put(from, -4321);
          r.home();
          const End end = r.finish();
          SAY("kind %d bounce %d from %d accel %d: end %d, error %d", kind, bounce, static_cast<int>(from), accel,
              static_cast<int>(end), static_cast<int>(r.error()));
          TEST_ASSERT_TRUE_MESSAGE(end == End::kHomed && r.trusted && r.wrong == 0, text);
        }
      }
    }
  }
}

void test_single_false_reads() {
  for (const int kind : {1, 2}) {
    for (int at = 1; at < 6000; at += kWide ? 1 : 41) {
      AxisRig r(defaults(), kind);
      r.tolerance = 1;
      r.put(700, 99);
      r.false_at = r.now + at;
      r.home();
      TEST_ASSERT_TRUE(r.finish() == End::kHomed && r.trusted && r.error() <= 3 && r.parts == 5);
      AxisRig m(defaults(), kind);
      m.put(3000);
      m.trusted = true;
      m.false_at = m.now + at;
      m.move(0);
      TEST_ASSERT_TRUE(m.finish() == End::kDone && m.trusted && m.wrong == 0);
    }
  }
}

// ---- how it ends

void test_a_halt_at_every_moment() {
  int homed = 0;
  for (int at = 1; at < 7000; at += kWide ? 1 : 13) {
    AxisRig r(defaults(), 2);
    r.tolerance = 1;
    r.put(700, 50);
    r.trusted = false;
    r.home();
    for (int i = 0; i < at && r.end == End::kRuns; ++i) r.step();
    const bool ran = r.end == End::kRuns;
    if (ran) r.halt();
    const End end = r.finish();
    homed += end == End::kHomed;
    TEST_ASSERT_TRUE(end == (ran ? End::kHalted : End::kHomed) && r.trusted == !ran);
    // Nothing is left from before.
    TEST_ASSERT_TRUE(r.homing.state() == Homing::State::kIdle && !r.homing.caught(r.sensor));
    if (at % 5 != 0) continue;
    r.home();
    TEST_ASSERT_TRUE(r.finish() == End::kHomed && r.error() <= 1);
  }
  TEST_ASSERT_TRUE(homed > 0);
}

void test_a_halt_while_a_move_turns_into_a_homing() {
  for (int at = 1; at < 12000; at += kWide ? 1 : 29) {
    AxisRig r(defaults(), 2);
    r.tolerance = 1 << 30;
    r.put(3000, 5000);
    r.trusted = true;
    r.move(0);
    bool active = false;
    for (int i = 0; i < at && r.end == End::kRuns; ++i) r.step(), active = active || r.sensor.active();
    const bool ran = r.end == End::kRuns;
    if (ran) r.halt();
    while (r.end == End::kRuns) r.step(), active = active || r.sensor.active();  // it can hit while it slows down
    // Nobody knew of the wrong count before the hit.
    TEST_ASSERT_EQUAL(!ran || !active, r.trusted);
  }
}

void test_a_slow_main_loop_does_not_move_home() {
  for (int ms = 1; ms <= 20; ++ms) {
    AxisRig r(defaults(), 1);
    r.loop_ms = ms;
    r.tolerance = 1;
    r.put(2000, 50);
    r.home();
    TEST_ASSERT_TRUE(r.finish() == End::kHomed && r.trusted && r.wrong == 0);
  }
}

// A short contact, or a cable that is off for so long. The move does not search the travel, and `:75` does.
void test_a_false_hit_far_from_the_switch() {
  for (const int kind : {1, 2}) {
    for (const int ms : {4, 5, 6, 50, 500, 3000}) {
      for (int at = 25; at < 5900; at += kWide ? 1 : 83) {
        for (const bool inward : {true, false}) {
          AxisRig r(defaults(), kind);
          r.tolerance = 1;
          r.put(inward ? 9000 : 3000);
          r.trusted = true;
          r.false_at = r.now + at;
          r.false_ms = ms;
          r.move(inward ? 3000 : 9000);
          const End end = r.finish();
          SAY("kind %d for %d ms at %d, inward %d: end %d at %d", kind, ms, at, inward, static_cast<int>(end), static_cast<int>(r.place));
          TEST_ASSERT_TRUE_MESSAGE(end == (ms < 5 ? End::kDone : End::kError1) && r.trusted == (ms < 5), text);
          TEST_ASSERT_TRUE_MESSAGE(r.deepest > 3000 - 1900 && r.took() < 6600 + 20108, text);  // it did not go to the switch
          if (at % 5 != 0) continue;
          while (r.now < r.false_at + ms + 5) r.step();
          r.home();
          TEST_ASSERT_TRUE_MESSAGE(r.finish() == End::kHomed && r.trusted && r.error() <= 1, text);
        }
      }
    }
  }
}

void test_a_false_hit_in_a_homing_costs_no_approach() {
  AxisRig r(defaults(), 2);
  r.tolerance = 1;
  r.put(5000);
  r.home();
  r.false_at = r.now + 1000;
  r.false_ms = 10;
  TEST_ASSERT_TRUE(r.finish() == End::kHomed && r.trusted);
  TEST_ASSERT_EQUAL_INT(6, r.parts);  // it seeks twice
}

void test_a_refusal_stays() {
  HomeSwitch s;
  upbox::HomeRule rule;
  rule.start(defaults(), true, false);
  for (int i = 0; i < 5; ++i) s.tick(1, false, 500 - i);
  TEST_ASSERT_FALSE(rule.allows(s, 496, true));
  for (int i = 0; i < 5; ++i) s.tick(1, true, 490);
  TEST_ASSERT_FALSE(rule.allows(s, 490, true));
  TEST_ASSERT_TRUE(rule.hit().valid);
  TEST_ASSERT_EQUAL_INT32(500, rule.hit().at);
  rule.start(defaults(), true, false);  // nothing is left from before
  TEST_ASSERT_TRUE(rule.allows(s, 490, true));
  TEST_ASSERT_FALSE(rule.hit().valid);
}

void test_a_switch_that_becomes_active_on_the_way_out_without_trust() {
  AxisRig r(defaults(), 2);
  r.put(3000);
  r.off_at = r.now + 1000;
  r.move(9000);
  TEST_ASSERT_TRUE(r.finish() == End::kError1 && !r.trusted);
}

// ---- how far it goes behind the switch

void test_a_homing_stops_within_50_full_steps() {
  for (const int accel : {1, 100, 2000, 100000}) {
    HomeAxis axis = defaults();
    axis.speed = 20000;
    axis.accel = accel;
    AxisRig r(axis, 2);
    r.tolerance = 1;
    r.put(5000, 77);
    r.home();
    TEST_ASSERT_TRUE(r.finish() == End::kHomed && r.trusted);
    // And what the filter adds: 5 ms at up to 12649 steps/s.
    TEST_ASSERT_TRUE_MESSAGE(r.deepest >= -(800 + 2 + (accel == 100000 ? 64 : 9)), SAY("accel %d: %d", accel, static_cast<int>(r.deepest)));
  }
}

// A fast move goes further behind the switch than 100 full steps. The way back counts from the hit.
void test_a_fast_move_that_turns_into_a_homing() {
  HomeAxis axis = defaults();
  axis.speed = 10000;
  axis.accel = 10000;
  AxisRig r(axis, 2);
  r.put(20000, 20000);
  r.trusted = true;
  r.tolerance = 1 << 30;
  r.move(0);
  TEST_ASSERT_TRUE(r.finish() == End::kHomed && r.trusted && r.error() <= 1);
  TEST_ASSERT_TRUE(r.deepest < -4900);
  TEST_ASSERT_EQUAL_INT(5, r.parts);  // the hit of the move counts, so one approach is enough
}

// ---- the longest time

// Started on a switch that only just releases, with next to no travel: all parts have their full length.
void test_the_longest_homing() {
  HomeAxis axis = defaults();
  axis.travel = 1;
  AxisRig r(axis, 2);
  r.contact.hysteresis = 99 * 256;
  r.tolerance = 1;
  r.put(0);
  r.home();
  TEST_ASSERT_TRUE(r.finish() == End::kHomed);
  // The time also covers two more seeks, of up to 2.2 s each.
  TEST_ASSERT_TRUE(static_cast<std::uint64_t>(r.took()) <= Homing::longest(axis));
  TEST_ASSERT_TRUE(static_cast<std::uint64_t>(r.took()) <= Homing::longest_after_hit(axis, 1));
  TEST_ASSERT_TRUE(static_cast<std::uint64_t>(r.took()) * 100 > Homing::longest_after_hit(axis, 1) * 85);
}

// A cable that comes and goes makes the most parts.
void test_no_homing_takes_longer_than_said() {
  std::uint32_t seed = 288;
  const auto pick = [&seed](std::int32_t below) {
    seed = seed * 1664525U + 1013904223U;
    return static_cast<std::int32_t>((seed >> 8) % static_cast<std::uint32_t>(below));
  };
  double closest = 0, closest_hit = 0;
  for (int i = 0; i < (kWide ? 400000 : 4000); ++i) {
    HomeAxis axis = {pick(2) != 0, 0, 1 + pick(20000), pick(3) != 0 ? 0 : pick(1000), 1 << pick(9), 50 + pick(20000), 50 + pick(100000)};
    if (axis.up) axis.home = axis.travel;
    AxisRig r(axis, 1 + pick(2), pick(2) != 0 ? axis.backlash : 0);
    r.tolerance = axis.spread() + 1 + 20 * axis.usteps / 40;
    r.contact.bounce_ms = pick(3) == 0 ? pick(20) : 0;
    r.put(pick(axis.travel), pick(100));
    const bool move = pick(2) != 0;
    const std::int32_t to = pick(axis.travel);
    const auto steps = static_cast<std::uint32_t>(std::abs(to - (r.count - axis.home) * r.outward()));
    if (move) r.move(to); else r.home();
    int next = r.now + pick(3000);
    while (r.end == End::kRuns) {
      if (r.now == next) {
        r.contact.cable_off = !r.contact.cable_off;
        next += 1 + pick(pick(2) != 0 ? 200 : 5000);
      }
      r.step();
    }
    // `turned_at` is when the motor stood: the slowing before it is in the time too, so this is on the safe side.
    const int took = !move ? r.took() : r.turned_at < 0 ? 0 : r.now - r.turned_at;
    const std::uint64_t most = move ? Homing::longest_after_hit(axis, steps) : Homing::longest(axis);
    double& near = move ? closest_hit : closest;
    if (double(took) / double(most) > near) near = double(took) / double(most);
    SAY("%d: up %d travel %d backlash %d usteps %d speed %d accel %d move %d: %d of %d ms", i, axis.up, static_cast<int>(axis.travel),
        static_cast<int>(axis.backlash), static_cast<int>(axis.usteps), static_cast<int>(axis.speed), static_cast<int>(axis.accel),
        move, took, static_cast<int>(most));
    TEST_ASSERT_TRUE_MESSAGE(static_cast<std::uint64_t>(took) <= most, text);
  }
  std::printf("longest seen: %.2f of a homing, %.2f after a hit\n", closest, closest_hit);
}

void test_the_largest_values() {
  for (const bool up : {false, true}) {
    for (const std::int32_t count : {-1000000000, 1000000000}) {
      const HomeAxis axis = {up, up ? 10000000 : 0, 10000000, 10000, 256, 20000, 100000};
      HomeSwitch off;
      Homing h;
      TEST_ASSERT_TRUE(h.start(axis, off, count) == Homing::State::kMoves);
      TEST_ASSERT_EQUAL_INT32(up ? count + 11000000 : count - 11000000, h.part().to);
      TEST_ASSERT_EQUAL_INT32(20000, h.part().speed);
      TEST_ASSERT_TRUE(h.next(off, h.part().to) == Homing::State::kNotFound);
      HomeSwitch on;
      for (int i = 0; i < 5; ++i) on.tick(1, false, count);
      TEST_ASSERT_TRUE(h.start(axis, on, count) == Homing::State::kMoves);
      TEST_ASSERT_EQUAL_INT32(up ? count - 35600 : count + 35600, h.part().to);
      upbox::HomeRule rule;
      rule.start(axis, true, false);
      TEST_ASSERT_FALSE(rule.allows(on, count, true));
      TEST_ASSERT_EQUAL_INT32(count, rule.hit().at);
    }
  }
  // 1.1e7 steps at 20000/s and three times back are 10 minutes, at 1 step/s and 1 step/s2 more than 32 bits of ms.
  TEST_ASSERT_UINT32_WITHIN(20000, 580000, static_cast<std::uint32_t>(Homing::longest({false, 0, 10000000, 10000, 256, 20000, 100000})));
  TEST_ASSERT_TRUE(Homing::longest({false, 0, 10000000, 10000, 256, 1, 1}) > 11000000000ULL);
  TEST_ASSERT_TRUE(Homing::longest_after_hit({false, 0, 10000000, 10000, 256, 20000, 1}, 4000000000U) > 0);

  AxisRig r({false, 0, 10000000, 10000, 256, 20000, 100000}, 2, 10000);
  r.tolerance = 8;
  r.put(300000, 5);
  r.home();
  TEST_ASSERT_TRUE(r.finish() == End::kHomed && r.trusted && r.wrong == 0);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_five_equal_reads_are_a_change_and_the_first_one_counts);
  RUN_TEST(test_each_kind_of_switch);
  RUN_TEST(test_home_from_everywhere);
  RUN_TEST(test_how_long_and_how_many_parts);
  RUN_TEST(test_the_cable_comes_off_and_back_in_a_homing);
  RUN_TEST(test_the_cable_comes_off_and_back_in_a_move);
  RUN_TEST(test_a_cable_that_is_off);
  RUN_TEST(test_a_move_with_the_right_count_never_homes);
  RUN_TEST(test_a_wrong_count_is_found_at_the_switch);
  RUN_TEST(test_a_switch_that_is_active_at_the_start);
  RUN_TEST(test_bounce);
  RUN_TEST(test_single_false_reads);
  RUN_TEST(test_a_halt_at_every_moment);
  RUN_TEST(test_a_halt_while_a_move_turns_into_a_homing);
  RUN_TEST(test_a_slow_main_loop_does_not_move_home);
  RUN_TEST(test_a_false_hit_far_from_the_switch);
  RUN_TEST(test_a_false_hit_in_a_homing_costs_no_approach);
  RUN_TEST(test_a_refusal_stays);
  RUN_TEST(test_a_switch_that_becomes_active_on_the_way_out_without_trust);
  RUN_TEST(test_a_homing_stops_within_50_full_steps);
  RUN_TEST(test_a_fast_move_that_turns_into_a_homing);
  RUN_TEST(test_the_longest_homing);
  RUN_TEST(test_no_homing_takes_longer_than_said);
  RUN_TEST(test_the_largest_values);
  return UNITY_END();
}
