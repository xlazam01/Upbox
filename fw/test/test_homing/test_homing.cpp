// SPDX-License-Identifier: GPL-3.0-or-later
// The home switch, the homing, and the rule for all other moves (FW-36; #288).
#include <unity.h>

#include <algorithm>
#include <cmath>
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
  TEST_ASSERT_EQUAL_INT(5, far.parts);
  TEST_ASSERT_EQUAL_INT(6, on.parts);  // out, twice in and out, and the return: no hit was there before the slow one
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

// Off once and back once, with every setting and up to 4 ms of bounce: never more than 2 full steps off in this rig. In the
// simulator it was up to 4 at `speed` 20000 and `accel` 100000.
void test_a_home_found_in_a_cable_fault() {
  HomeAxis quick = defaults();
  quick.speed = 20000;
  quick.accel = 100000;
  for (int off = 600; off < 1000; off += 5) {  // the fast hit is late, and so is the false one
    quick.up = off % 2 != 0;
    quick.home = quick.up ? quick.travel : 0;
    AxisRig r(quick, 1);
    r.tolerance = 32;
    r.put(5000);
    r.off_at = r.now + off;
    r.on_at = r.off_at + 100;
    r.home();
    r.finish();
    TEST_ASSERT_EQUAL_INT_MESSAGE(0, r.wrong, SAY("off at %d: %d steps", off, static_cast<int>(r.error())));
  }
  std::uint32_t seed = 554;
  const auto pick = [&seed](std::int32_t below) {
    seed = seed * 1664525U + 1013904223U;
    return static_cast<std::int32_t>((seed >> 8) % static_cast<std::uint32_t>(below));
  };
  int homed = 0;
  for (int i = 0; i < (kWide ? 400000 : 3000); ++i) {
    const std::int32_t usteps = 1 << pick(9), slowest = 20 * usteps;
    HomeAxis axis = {pick(2) != 0, 0, 5000 * usteps, pick(3) != 0 ? 0 : pick(1000), usteps, 20000, 100000};
    if (pick(2) != 0) axis.speed = slowest + pick(20001 - slowest);
    if (pick(2) != 0) axis.accel = 200 + pick(99801);
    if (axis.up) axis.home = axis.travel;
    AxisRig r(axis, 1 + pick(2), pick(2) != 0 ? axis.backlash : 0);
    r.contact.bounce_ms = pick(5);
    r.tolerance = 1 << 30;
    r.put(pick(400 * usteps), pick(2) != 0 ? 77 : 5000);
    r.off_at = r.now + 1 + pick(pick(2) != 0 ? 300 : 4000);
    r.on_at = r.off_at + 1 + pick(pick(2) != 0 ? 300 : 4000);
    if (pick(3) == 0) r.move(0); else r.home();
    if (r.finish() != End::kHomed) continue;
    ++homed;
    SAY("%d: up %d kind %d usteps %d speed %d accel %d bounce %d: %d steps", i, axis.up, r.kind, static_cast<int>(usteps),
        static_cast<int>(axis.speed), static_cast<int>(axis.accel), r.contact.bounce_ms, static_cast<int>(r.error()));
    TEST_ASSERT_TRUE_MESSAGE(r.error() <= axis.spread(), text);
  }
  TEST_ASSERT_TRUE(homed > 1000);
}

// The room for a match gets smaller with the speed. From about 390 full steps/s there is none, and it takes one more approach.
void test_a_homing_at_each_speed() {
  for (const int usteps : {1, 2, 16, 256}) {
    for (const int full : {20, 62, 125, 250, 380, 800, 3000}) {
      if (full * usteps > 20000) continue;
      for (const int bounce : {0, 4}) {
        for (int i = 0; i < 20; ++i) {
          HomeAxis axis = defaults();
          axis.usteps = usteps;
          axis.speed = full * usteps;
          axis.accel = 100000;
          AxisRig r(axis, 1 + i % 2);
          r.contact.bounce_ms = bounce;
          r.tolerance = 1 + usteps / 8;
          r.put(20 * usteps + i * usteps / 7 + i, 77);
          r.home();
          const End end = r.finish();
          SAY("usteps %d, %d full steps/s, bounce %d: %d parts, end %d, error %d", usteps, full, bounce, r.parts,
              static_cast<int>(end), static_cast<int>(r.error()));
          TEST_ASSERT_TRUE_MESSAGE(end == End::kHomed && r.wrong == 0 && r.parts <= (full <= 380 ? 5 : 7), text);
        }
      }
    }
  }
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

// Five reads while the motor stands at `at`.
void read(HomeSwitch& s, bool active, std::int32_t at) {
  for (int i = 0; i < 5; ++i) s.tick(2, active, at);
}
// The part that runs ends with this change of the switch.
Homing::State change(Homing& h, HomeSwitch& s, bool active, std::int32_t at) {
  read(s, active, at);
  TEST_ASSERT_TRUE(h.caught(s));
  return h.next(s, at);
}

void test_two_fast_hits_are_not_enough() {
  HomeSwitch s;
  Homing h;
  h.start(defaults(), s, 5000);
  change(h, s, true, 3000);
  change(h, s, false, 3200);
  const Homing::Part slow = h.part();
  TEST_ASSERT_EQUAL_INT32(400, slow.speed);
  TEST_ASSERT_EQUAL_INT32(3200 - 1632, slow.to);
  TEST_ASSERT_TRUE(h.next(s, 3300) == Homing::State::kMoves);  // not found: it seeks again
  TEST_ASSERT_EQUAL_INT32(5000 - 66000, h.part().to);
  change(h, s, true, 3000);
  TEST_ASSERT_TRUE(change(h, s, false, 3200) == Homing::State::kMoves);
  TEST_ASSERT_EQUAL_INT32(400, h.part().speed);  // the second approach, and not the way home
  change(h, s, true, 3000);
  TEST_ASSERT_TRUE(change(h, s, false, 3200) == Homing::State::kMoves);
  TEST_ASSERT_EQUAL_INT32(3000, h.part().to);
  TEST_ASSERT_TRUE(h.next(s, 3000) == Homing::State::kHome);
}

// A fast hit is seen up to 5 ms late, so a slow one that is further in than that allows is not the same place.
void test_how_far_two_hits_may_be_apart() {
  for (const bool up : {false, true}) {
    const int in = up ? 1 : -1;
    HomeAxis axis = defaults(up);
    axis.speed = 5000, axis.accel = 100000;  // 25 steps in 5 ms, and one more
    for (const int apart : {-33, -32, 0, 6, 7}) {  // so many steps further in
      HomeSwitch s;
      Homing h;
      const std::int32_t at = 30000;
      h.start(axis, s, at - in * 2000);
      change(h, s, true, at);
      change(h, s, false, at - in * 200);
      TEST_ASSERT_EQUAL_INT32(400, h.part().speed);
      change(h, s, true, at + in * apart);
      change(h, s, false, at - in * 200);
      const bool same = h.part().to == at + in * apart && h.part().speed == 5000;
      TEST_ASSERT_EQUAL_MESSAGE(apart >= -32 && apart <= 6, same, SAY("up %d, %d steps apart", up, apart));
    }
  }
}

// A hit is taken as up to 5 ms and 1 step late. If that is more than 2 full steps, even the same place does not count, and only
// another slow hit confirms it.
void test_an_earlier_hit_that_was_too_fast() {
  const struct {
    int usteps, speed, accel, late;
  } cases[] = {{16, 1000, 2000, 6}, {16, 6399, 100000, 32}, {16, 6400, 100000, 33}, {1, 1000, 2000, 3}};  // the last at 447 steps/s
  for (const auto& c : cases) {
    const int spread = 2 * c.usteps, room = spread - c.late;
    for (const int apart : {-spread - 1, -spread, 0, room, room + 1}) {  // so many steps further in
      const HomeAxis axis = {false, 0, 1000000, 0, c.usteps, c.speed, c.accel};
      HomeSwitch s;
      Homing h;
      const std::int32_t at = 30000, out = at + 20 * c.usteps, slow = 25 * c.usteps;
      h.start(axis, s, at + 2000);
      change(h, s, true, at);
      change(h, s, false, out);
      TEST_ASSERT_TRUE(h.state() == Homing::State::kMoves);
      const int first = h.part().speed;
      TEST_ASSERT_EQUAL_INT32(c.speed < slow ? c.speed : slow, first);
      change(h, s, true, at - apart);
      change(h, s, false, out);
      const bool same = h.part().to == at - apart;
      TEST_ASSERT_EQUAL_MESSAGE(apart >= -spread && apart <= room, same, SAY("usteps %d speed %d, %d apart", c.usteps, c.speed, apart));
      if (same) continue;
      change(h, s, true, at - apart);  // the same place again, now after a slow hit
      change(h, s, false, out);
      TEST_ASSERT_EQUAL_INT32(at - apart, h.part().to);
    }
  }
}

// There the count of the box gets wrong, so the first two hits do not match. A slow approach goes 42 steps behind the switch:
// with less room than that no two hits match, and it ends with error 1. Bounce makes it up to 45 steps.
void test_a_wall_behind_the_switch() {
  for (const int wall : {3, 40, 44, 100, 200}) {
    for (std::int32_t from = 300; from < 700; from += 7) {
      AxisRig r(defaults(), 2);
      r.wall = wall;
      r.tolerance = 1;
      r.put(from, 99);
      r.home();
      const End end = r.finish();
      TEST_ASSERT_TRUE_MESSAGE(end == (wall < 42 ? End::kError1 : End::kHomed) && r.trusted == (wall > 42) && r.wrong == 0,
                               SAY("wall %d from %d: end %d, error %d", wall, static_cast<int>(from), static_cast<int>(end), static_cast<int>(r.error())));
    }
  }
}

void test_the_room_that_bounce_needs() {
  for (const int wall : {30, 43, 45, 60}) {
    for (int i = 0; i < 60; ++i) {
      AxisRig r(defaults(), 1 + i % 2);
      r.wall = wall;
      r.contact.bounce_ms = 4;
      r.tolerance = 10;  // the slow approach sees it up to 2 steps late
      r.put(300 + 7 * i, 99);
      r.home();
      const End end = r.finish();
      SAY("wall %d from %d: end %d, error %d", wall, 300 + 7 * i, static_cast<int>(end), static_cast<int>(r.error()));
      TEST_ASSERT_TRUE_MESSAGE(r.wrong == 0 && (wall < 45 || end == End::kHomed), text);
    }
  }
}

void test_the_next_homing_begins_anew() {
  HomeSwitch s;
  Homing h;
  h.start(defaults(), s, 5000);
  TEST_ASSERT_EQUAL_INT32(5000 - 66000, h.part().to);
  h.stop();
  h.start(defaults(), s, 900000);
  TEST_ASSERT_EQUAL_INT32(900000 - 66000, h.part().to);
}

void test_the_limits_count_the_backlash() {
  HomeAxis axis = defaults();
  axis.backlash = 700;
  HomeSwitch s;
  read(s, true, 0);
  Homing h;
  h.start(axis, s, 50);
  TEST_ASSERT_EQUAL_INT32(50 + 2300, h.part().to);
  for (const int over : {0, 1}) {
    upbox::HomeRule rule;
    rule.start(axis, true, true);
    TEST_ASSERT_EQUAL(over == 0, rule.allows(s, 2300 + over, false));
  }
}

// ---- it ends with error 1 although the switch works, and the position is not trusted

// The switch releases while the move slows down, so it is not found where the move was refused.
void test_an_outward_move_with_a_count_that_is_far_off() {
  for (const std::int32_t error : {1300, 1400, 1500, 1600}) {
    AxisRig r(defaults(), 2);
    r.tolerance = 1 << 30;
    r.put(0, error);
    r.trusted = true;
    r.move(6000);
    const End end = r.finish();
    SAY("error %d: end %d", static_cast<int>(error), static_cast<int>(end));
    if (error == 1300) {  // released before 100 full steps: not noticed
      TEST_ASSERT_TRUE_MESSAGE(end == End::kDone, text);
    } else if (error < 1600) {
      TEST_ASSERT_TRUE_MESSAGE(end == End::kError1 && !r.trusted, text);
      r.home();
      TEST_ASSERT_TRUE_MESSAGE(r.finish() == End::kHomed && r.error() <= 1, text);
    } else {
      TEST_ASSERT_TRUE_MESSAGE(end == End::kHomed && r.error() <= 1, text);
    }
  }
}

// It stands further behind the place where the switch releases than a homing backs off. Each one moves it 1600 steps outward.
void test_far_behind_the_switch_it_takes_several_homings() {
  for (const int deep : {1390, 1410, 3000, 4019, 10000}) {
    AxisRig r(defaults(), 2);
    r.tolerance = 1 << 30;
    r.put(-deep, 50);
    int tries = 1;
    for (r.home(); r.finish() != End::kHomed; r.home(), ++tries) {
      TEST_ASSERT_TRUE(r.end == End::kError1 && !r.trusted && tries < 20);
      TEST_ASSERT_EQUAL_INT32(-deep + 1600 * tries, r.place);
    }
    TEST_ASSERT_EQUAL_INT_MESSAGE((deep + 200 - 1) / 1600 + 1, tries, SAY("%d steps behind: %d homings", deep, tries));
    TEST_ASSERT_TRUE(r.trusted && r.error() <= 1);
  }
}

// With more play than `backlash` says the switch never releases in time.
void test_more_play_than_the_setting() {
  for (const int play : {1300, 1500}) {
    for (const int backlash : {0, 200}) {
      HomeAxis axis = defaults();
      axis.backlash = backlash;
      AxisRig r(axis, 2, play);
      r.tolerance = 1 << 30;
      r.put(3000, 50);
      for (int i = 0; i < 4; ++i) {
        r.home();
        TEST_ASSERT_EQUAL(play - backlash > 1400 ? End::kError1 : End::kHomed, r.finish());
      }
    }
  }
}

// On the switch only the position can tell that it is wrong, so the motor can go further in by up to that. And nothing tells
// it if the motor stops before the switch.
void test_wrong_counts_that_a_move_does_not_notice() {
  for (const int backlash : {0, 300}) {
    const std::int32_t most = 1600 + backlash;
    for (const std::int32_t error : {100, most, most + 1}) {
      HomeAxis axis = defaults();
      axis.backlash = backlash;
      AxisRig r(axis, 2);
      r.tolerance = 1 << 30;
      r.put(0, error);
      r.trusted = true;
      r.move(0);
      const End end = r.finish();
      if (error <= most) {
        TEST_ASSERT_TRUE(end == End::kDone && r.trusted);
        TEST_ASSERT_EQUAL_INT32(-error, r.deepest);
      } else {
        TEST_ASSERT_TRUE(end == End::kHomed && r.error() <= 1 && r.deepest >= -260);
      }
    }
  }
  AxisRig out(defaults(), 2);
  out.tolerance = 1 << 30;
  out.put(8000, -7000);
  out.trusted = true;
  out.move(0);
  TEST_ASSERT_TRUE(out.finish() == End::kDone && out.trusted && out.error() == 7000);
  AxisRig off(defaults(), 1);  // it closes at home
  off.tolerance = 1 << 30;
  off.contact.cable_off = true;
  off.put(1000, 3000);
  off.trusted = true;
  off.move(0);
  TEST_ASSERT_TRUE(off.finish() == End::kDone && off.trusted && off.deepest == -3000);
}

// At 1 to 4 microsteps the bounce of a few ms makes the hit of a very fast move so late that 100 full steps are too few. Seen
// in denser sweeps (#554) at 20000 steps/s: with 1 microstep from 4 ms on, with 2 from 8 ms and with 4 from 17 ms. At
// 5000 steps/s: with 1 microstep from 17 ms on. With 8 and more: never with up to 20 ms.
void test_a_fast_move_with_long_bounce() {
  for (const int usteps : {1, 2, 4}) {
    for (const int bounce : {0, 15}) {
      int failed = 0;
      for (int i = 0; i < 40; ++i) {
        HomeAxis axis = defaults();
        axis.usteps = usteps;
        axis.speed = 20000;
        axis.accel = 100000;
        AxisRig r(axis, 1 + i % 2);
        r.contact.bounce_ms = bounce;
        r.tolerance = 1 << 30;
        r.put(6000 + 37 * i, 20000);
        r.trusted = true;
        r.move(0);
        const End end = r.finish();
        TEST_ASSERT_TRUE(end == End::kError1 ? !r.trusted : end == End::kHomed && r.error() <= 1);
        failed += end == End::kError1;
        r.home();  // at 1 microstep it can seek so fast that the same happens
        const End again = r.finish();
        TEST_ASSERT_TRUE(again == End::kHomed ? r.error() <= 1 : usteps == 1 && bounce == 15 && !r.trusted);
      }
      TEST_ASSERT_TRUE_MESSAGE((failed != 0) == (usteps < 4 && bounce > 5), SAY("usteps %d bounce %d: %d", usteps, bounce, failed));
    }
  }
}

// The same with the bounce that is assumed, under 5 ms: only at 1 microstep. `:75` then finds home. The counts are those of this
// rig: none of 400 at 16000 steps/s, 119 at 20000. PROTOCOL says above about 13000, from the simulator.
void test_a_very_fast_move_at_1_microstep() {
  for (const int speed : {16000, 20000}) {
    int failed = 0;
    for (int i = 0; i < 400; ++i) {
      AxisRig r({false, 0, 1000000, 0, 1, speed, 100000}, 1 + i % 2);
      r.contact.bounce_ms = 4;
      r.tolerance = 1 << 30;
      r.put(6000 + 37 * i, 20000);
      r.trusted = true;
      r.move(0);
      const End end = r.finish();
      TEST_ASSERT_TRUE(end == End::kError1 ? !r.trusted : end == End::kHomed && r.error() <= 1);
      if (end != End::kError1) continue;
      ++failed;
      r.home();
      TEST_ASSERT_TRUE(r.finish() == End::kHomed && r.error() <= 1);
    }
    std::printf("1 microstep, %d steps/s: %d of 400 end with error 1\n", speed, failed);
    TEST_ASSERT_TRUE((failed != 0) == (speed == 20000));
  }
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

// 50 full steps of slowing, and what the switch makes late: up to 4 ms of bounce and 5 reads. That is the most at 1 microstep:
// 9 ms at 3162 steps/s are 28.5 steps. Here it is 78, and 65 without bounce; in the simulator it was 81 and 68.
void test_a_homing_stops_within_100_full_steps() {
  double most = 0, most_ms = 0;
  for (const int usteps : {1, 2, 16, 256}) {
    for (const int accel : {100, 2000, 60000, 100000}) {
      for (const int speed : {1000, 5000, 20000}) {
        for (const int bounce : {0, 4}) {
          const double fast = std::min(double(speed), std::sqrt(100.0 * usteps * accel)), slowing = fast * fast / (2.0 * accel);
          for (int i = 0; i < 12; ++i) {
            AxisRig r({false, 0, 1000000, 0, usteps, speed, accel}, 1 + i % 2);
            r.contact.bounce_ms = bounce;
            r.tolerance = 1 << 30;
            r.put(static_cast<std::int32_t>(slowing * 1.1) + 20 * usteps + 8 * i, 77);
            r.home();
            while (r.parts < 2) r.step();
            SAY("usteps %d accel %d speed %d bounce %d: %d steps", usteps, accel, speed, bounce, -static_cast<int>(r.deepest));
            TEST_ASSERT_TRUE_MESSAGE(-r.deepest <= slowing * 1.003 + fast * 0.009 + 2, text);
            most = std::max(most, -double(r.deepest) / usteps);
            if (bounce == 0) most_ms = std::max(most_ms, -double(r.deepest) / usteps);
          }
        }
      }
    }
  }
  std::printf("a homing goes %.1f full steps behind the switch, %.1f without bounce\n", most, most_ms);
  TEST_ASSERT_TRUE(most > 75 && most <= 100);
}

// speed^2 / (2 * accel) + speed / 100: 260 steps with the defaults. The ramp can be 0.25 % longer.
void test_how_far_a_move_goes_behind_the_switch() {
  std::int32_t most = 0;
  for (const int accel : {500, 2000, 100000}) {
    for (const int speed : {200, 1000, 5000, 20000}) {
      const double said = double(speed) * speed / (2.0 * accel) + speed / 100.0;
      if (said > 110000) continue;
      for (int i = 0; i < 24; ++i) {
        AxisRig r({false, 0, 10000000, 0, 16, speed, accel}, 1 + i % 2);
        r.contact.bounce_ms = 4;
        r.tolerance = 1 << 30;
        r.put(static_cast<std::int32_t>(said * 1.1) + 320 + 8 * i, 300000);
        r.trusted = true;
        r.move(0);
        while (r.turned_at < 0) r.step();
        SAY("accel %d speed %d: %d steps, said %.0f", accel, speed, -static_cast<int>(r.deepest), said);
        TEST_ASSERT_TRUE_MESSAGE(-r.deepest <= said * 1.003 + 1, text);
        if (accel == 2000 && speed == 1000) most = std::max(most, -r.deepest);
      }
    }
  }
  TEST_ASSERT_INT32_WITHIN(5, 255, most);
}

// A fast move goes further behind the switch than 100 full steps. The way back counts from the hit.
void test_a_fast_move_that_turns_into_a_homing() {
  HomeAxis axis = defaults();
  axis.speed = 6000;
  axis.accel = 3600;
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

// Each part with its length and its turn, added up here once more.
void test_the_longest_time_counts_every_turn() {
  HomeAxis axis = defaults();
  axis.travel = 1;
  const auto part = [](std::uint32_t steps, std::int32_t speed) {
    return upbox::StepRamp::milliseconds(steps, speed, 2000) + Homing::kTurnMs;
  };
  // 257 steps behind the switch, after a move of one step only 2.
  const std::uint64_t others = 2 * part(1600 + 257, 1000) + 2 * part(1600 + 257 + 32, 400) + part(1600, 1000);
  const std::uint64_t after_move = part(1600 + 2, 1000) + others;
  const std::uint64_t all = part(2, 1000) + 3 * part(1600 + 257, 1000) + others;
  TEST_ASSERT_TRUE(Homing::longest_after_hit(axis, 1) >= after_move);
  TEST_ASSERT_TRUE(Homing::longest_after_hit(axis, 1) * 100 <= after_move * 102);
  TEST_ASSERT_TRUE(Homing::longest(axis) >= all);
  TEST_ASSERT_TRUE(Homing::longest(axis) * 100 <= all * 102);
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
  RUN_TEST(test_a_home_found_in_a_cable_fault);
  RUN_TEST(test_a_homing_at_each_speed);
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
  RUN_TEST(test_two_fast_hits_are_not_enough);
  RUN_TEST(test_how_far_two_hits_may_be_apart);
  RUN_TEST(test_an_earlier_hit_that_was_too_fast);
  RUN_TEST(test_a_wall_behind_the_switch);
  RUN_TEST(test_the_room_that_bounce_needs);
  RUN_TEST(test_the_next_homing_begins_anew);
  RUN_TEST(test_the_limits_count_the_backlash);
  RUN_TEST(test_an_outward_move_with_a_count_that_is_far_off);
  RUN_TEST(test_far_behind_the_switch_it_takes_several_homings);
  RUN_TEST(test_more_play_than_the_setting);
  RUN_TEST(test_wrong_counts_that_a_move_does_not_notice);
  RUN_TEST(test_a_fast_move_with_long_bounce);
  RUN_TEST(test_a_very_fast_move_at_1_microstep);
  RUN_TEST(test_a_refusal_stays);
  RUN_TEST(test_a_switch_that_becomes_active_on_the_way_out_without_trust);
  RUN_TEST(test_a_homing_stops_within_100_full_steps);
  RUN_TEST(test_how_far_a_move_goes_behind_the_switch);
  RUN_TEST(test_a_fast_move_that_turns_into_a_homing);
  RUN_TEST(test_the_longest_homing);
  RUN_TEST(test_the_longest_time_counts_every_turn);
  RUN_TEST(test_no_homing_takes_longer_than_said);
  RUN_TEST(test_the_largest_values);
  return UNITY_END();
}
