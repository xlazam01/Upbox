// SPDX-License-Identifier: GPL-3.0-or-later
// The two status LEDs behind an I/O expander that can be slow or silent.
#pragma once

#include "upbox/status_leds.h"

struct FakeLeds : upbox::LedPort {
  bool green = false, red = false;
  bool to_green = false, to_red = false;
  bool answers = true;
  int busy = 0, left = 0;  // polls until a transfer ends
  int writes = 0;
  void show(bool g, bool r) override {
    ++writes;
    to_green = g, to_red = r;
    left = busy;
  }
  State state() override {
    if (left > 0) return --left, State::kBusy;
    if (!answers) return State::kFailed;
    green = to_green, red = to_red;
    return State::kDone;
  }
};
