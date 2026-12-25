// SPDX-License-Identifier: GPL-3.0-or-later
// The Fan Output with a fan that turns as fast as its duty says, at once or some time after its supply came.
#pragma once

#include "upbox/fan_output.h"

struct FakeFan : upbox::FanPort {
  std::int32_t full_rpm = 3000;
  bool blocked = false, tripping = false;  // the eFuse signals while it is on
  std::uint32_t start_ms = 0;              // from its supply until it turns, and it needs full speed then
  std::uint32_t coast_from = 0, coast_to = 0;  // after its supply came: pulses because it still turns
  bool answers = true;                     // the I/O expander
  int busy = 0, left = 0;                  // polls until a transfer ends
  bool on = false, to = false, switching = false, signal = false;
  std::int32_t duty = 0;
  std::uint32_t edges = 0xFFFFFF00;  // wraps
  double part = 0;
  std::uint32_t supplied_ms = 0;
  bool turning = false;
  int starts = 0, reads = 0;

  void step(bool powered) {  // 1 ms
    if (!on || !powered) {
      supplied_ms = 0;
      turning = false;
      return;
    }
    if (supplied_ms >= start_ms && (start_ms == 0 || duty == 100)) turning = true;
    const bool coasting = supplied_ms >= coast_from && supplied_ms < coast_to;
    ++supplied_ms;
    if (blocked || !(turning || coasting)) return;
    part += full_rpm * duty / 100.0 / 30000;
    while (part >= 1) part -= 1, ++edges;
  }

  void set_duty(std::int32_t percent) override { duty = percent; }
  std::uint32_t tach_edges() const override { return edges; }
  void switch_supply(bool wanted) override {
    to = wanted;
    switching = true;
    left = busy;
  }
  void read_fault() override {
    ++reads;
    switching = false;
    left = busy;
  }
  State state() override {
    if (left > 0) {
      --left;
      return State::kBusy;
    }
    if (!answers) return State::kFailed;
    if (switching) {
      if (to && !on) ++starts;
      on = to;
    }
    switching = false;
    signal = on && tripping;
    return State::kDone;
  }
  bool fault() const override { return signal; }
};
