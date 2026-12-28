// SPDX-License-Identifier: GPL-3.0-or-later
// Something that moves, or not, as a test says.
#pragma once

#include <set>

#include "upbox/motion.h"

struct FakeMotion : upbox::Motion {
  bool busy = false;
  int channel = 0;  // the motor that moves
  bool timeout = false;
  std::set<int> distrusted;
  bool moving() const override { return busy || channel != 0; }
  bool moving(int c) const override { return c == channel; }
  void distrust_position(int c) override { distrusted.insert(c); }
  bool take_timeout() override {
    const bool t = timeout;
    timeout = false;
    return t;
  }
};
