// SPDX-License-Identifier: GPL-3.0-or-later
// The Fan Output with a fan that turns as fast as its duty says, at once.
#pragma once

#include "upbox/fan_output.h"

struct FakeFan : upbox::FanPort {
  std::int32_t full_rpm = 3000;
  bool blocked = false, tripping = false;  // the eFuse signals while it is on
  bool answers = true;                     // the I/O expander
  int busy = 0, left = 0;                  // polls until a transfer ends
  bool on = false, to = false, switching = false, signal = false;
  std::int32_t duty = 0;
  std::uint32_t edges = 0xFFFFFF00;  // wraps
  double part = 0;
  int starts = 0, reads = 0;

  void step(bool powered) {  // 1 ms
    if (!on || !powered || blocked) return;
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
