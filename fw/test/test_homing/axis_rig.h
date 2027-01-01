// SPDX-License-Identifier: GPL-3.0-or-later
// One motor behind a drive with play, with a home switch: how the Stepper is meant to run HomeRule and Homing. Time is in ms.
#pragma once

#include <unity.h>

#include <cstdint>
#include <cstdio>
#include <cstdlib>

#include "../../sim/home_switches.h"
#include "upbox/homing.h"
#include "upbox/step_ramp.h"

struct AxisRig {
  enum class End { kRuns, kDone, kHomed, kHalted, kError1 };
  static constexpr int kNever = 1 << 30;
  static constexpr int kSettle = 20;

  upbox::HomeAxis axis;
  int kind;  // `mot.n.home`
  sim::HomeContact contact;
  upbox::HomeSwitch sensor;
  upbox::HomeRule rule;
  upbox::Homing homing;
  upbox::StepRamp ramp;

  std::int32_t count = 0;   // the position of the box
  std::int32_t place = 0;   // where the motor is: 0 where it operates the switch on the way in, and more is further out
  bool trusted = false;
  End end = End::kDone;
  int now = 0, began = 0;
  std::int32_t wall = kNever;           // so far behind the switch the motor slips: it jumps back by four full steps
  int off_at = kNever, on_at = kNever;  // the cable
  int false_at = kNever, false_ms = 1;  // false reads
  int loop_ms = 1;                      // of the main loop
  int turned_at = -1;                   // when a move turned into a homing
  int homings = 0, parts = 0;
  std::int32_t deepest = 0;             // the most inward place

  AxisRig(const upbox::HomeAxis& a, int home, int play = 0) : axis(a), kind(home) {
    contact.opens = home == 2;
    contact.up = a.up;
    contact.play = std::int64_t{play} * unit();
    contact.hysteresis = 3200;
    contact.edge = 0;
  }
  int unit() const { return 256 / axis.usteps; }
  int outward() const { return axis.up ? -1 : 1; }

  // The motor stands `steps` out of home, and the box thinks that it is `error` further out. `held`: it came from the switch.
  void put(std::int32_t steps, std::int32_t error = 0, bool inward = true, bool held = false) {
    place = deepest = steps;
    count = axis.home + outward() * (steps + error);
    contact.place(shaft(), inward, held);
    for (int i = 0; i < 10; ++i) step();
  }
  std::int64_t shaft() const { return contact.home() + std::int64_t{outward()} * place * unit(); }
  // How far the position is from the truth.
  std::int32_t error() const { return std::abs(count - (axis.home + outward() * place)); }

  void home() {
    begin();
    act(homing.start(axis, sensor, count));
  }
  // `steps` out of home, first to `past`.
  void move(std::int32_t steps) { move(steps, steps); }
  void move(std::int32_t steps, std::int32_t past) {
    begin();
    target_ = axis.home + outward() * steps;
    const std::int32_t first = axis.home + outward() * past;
    returns_ = first != target_ && first != count;
    in_move_ = true;
    aim(returns_ ? first : target_, axis.speed);
    rule.start(axis, trusted, sensor.active());
  }
  void halt() {
    halting_ = true;
    if (running_) slow_down();
  }
  void step() {
    ++now;
    if (now == off_at) contact.cable_off = true;
    if (now == on_at) contact.cable_off = false;
    contact.flipped = now >= false_at && now < false_at + false_ms;
    for (left_ += running_ ? 8000 : 0; running_ && left_ >= wait_;) {
      left_ -= wait_;
      pulse();
    }
    contact.step(shaft());
    sensor.tick(kind, contact.high(), count);
    const bool caught = homing.caught(sensor);
    if (in_move_ && !rule.allows(sensor, count, inward_) && !refused_) {
      refused_ = true;
      if (running_) trusted = false, slow_down();  // also if a halt ends it before the homing begins
    }
    if (caught && running_) slow_down();
    if (now % loop_ms == 0) loop();
    if (trusted) check();
  }
  End finish() {
    while (end == End::kRuns) {
      step();
      TEST_ASSERT_TRUE_MESSAGE(now - began < 4000000, "endless");
    }
    return end;
  }
  int took() const { return now - began; }
  // The first read of a hit is up to one step late, bounce at the slow speed adds 0.5 full steps for 20 ms, and two hits
  // may be `spread` apart.
  void check() {
    if (error() <= tolerance) return;
    ++wrong;
  }
  std::int32_t tolerance = 0;
  int wrong = 0;

 private:
  void begin() {
    end = End::kRuns;
    began = now;
    halting_ = refused_ = returns_ = in_move_ = false;
    parts = 0;
  }
  void aim(std::int32_t to, std::int32_t speed) {
    const std::int32_t distance = std::abs(to - count);
    rises_ = to > count;
    inward_ = rises_ == axis.up;
    stood_ = now;
    waiting_ = true;
    running_ = false;
    if (distance == 0) return;
    ramp.start(static_cast<std::uint32_t>(distance), speed, axis.accel);
    ++parts;
  }
  void act(upbox::Homing::State state) {
    if (state == upbox::Homing::State::kMoves) {
      TEST_ASSERT_TRUE(homing.part().to != count);
      return aim(homing.part().to, homing.part().speed);
    }
    if (state == upbox::Homing::State::kHome) {
      count = axis.home;
      trusted = true;
      ++homings;
      return stop(End::kHomed);
    }
    trusted = false;
    stop(End::kError1);
  }
  void stop(End e) {
    end = e;
    waiting_ = running_ = in_move_ = false;
    homing.stop();
  }
  void slow_down() {
    if (ramp.slowest()) {
      running_ = false;
      stood_ = now;
    } else {
      ramp.halt();
    }
  }
  void pulse() {
    if (homing.state() == upbox::Homing::State::kMoves) trusted = false;
    count += rises_ ? 1 : -1;
    place += inward_ ? -1 : 1;
    if (place < -wall) place += 4 * axis.usteps;
    if (place < deepest) deepest = place;
    wait_ = static_cast<std::int64_t>(ramp.next());
    if (wait_ == 0) running_ = false, stood_ = now;
  }
  void loop() {
    if (end != End::kRuns || running_) return;
    if (waiting_) {
      if (halting_) return stop(End::kHalted);
      if (now - stood_ < kSettle) return;
      if (refused_) return turn();
      waiting_ = false;
      running_ = true;
      left_ = wait_ = 0;
      return;
    }
    if (halting_) return stop(End::kHalted);
    if (now - stood_ < kSettle) return;
    if (refused_) return turn();
    if (in_move_) {
      if (!returns_) return stop(End::kDone);
      returns_ = false;
      return aim(target_, axis.speed), stood_ = now - kSettle, void();
    }
    act(homing.next(sensor, count));
    if (waiting_) stood_ = now - kSettle;  // it has stood already
  }
  void turn() {
    in_move_ = false;
    refused_ = false;
    turned_at = now;
    act(homing.start_after(rule.hit(), axis, sensor, count));
    if (waiting_) stood_ = now - kSettle;
  }

  std::int32_t target_ = 0;
  std::int64_t left_ = 0, wait_ = 0;
  int stood_ = 0;
  bool rises_ = false, inward_ = false, waiting_ = false, running_ = false;
  bool halting_ = false, refused_ = false, returns_ = false, in_move_ = false;
};
