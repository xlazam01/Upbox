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
  int halts = 0;
  bool moving() const override { return busy || channel != 0; }
  bool moving(int c) const override { return c == channel; }
  void distrust_position(int c) override { distrusted.insert(c); }
  bool take_timeout() override {
    const bool t = timeout;
    timeout = false;
    return t;
  }
  bool no_home = false;
  bool take_no_home() override {
    const bool n = no_home;
    no_home = false;
    return n;
  }
  bool unsettled = false, store_failure = false;
  bool settled() const override { return !unsettled; }
  bool take_store_failure() override {
    const bool f = store_failure;
    store_failure = false;
    return f;
  }
  // The commands are tested with the real motors (test_motor_moves).
  upbox::protocol::Error read(int, Reading&) const override { return upbox::protocol::Error::kNotAvailable; }
  upbox::protocol::Error move_to(int, std::int32_t) override { return upbox::protocol::Error::kNotAvailable; }
  upbox::protocol::Error move_by(int, std::int32_t) override { return upbox::protocol::Error::kNotAvailable; }
  upbox::protocol::Error halt(int) override { return upbox::protocol::Error::kNotAvailable; }
  void halt() override { ++halts; }
  upbox::protocol::Error set_position(int, std::int32_t) override { return upbox::protocol::Error::kNotAvailable; }
  upbox::protocol::Error home(int) override { return upbox::protocol::Error::kNotAvailable; }
};
