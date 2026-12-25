// SPDX-License-Identifier: GPL-3.0-or-later
// The Light Output with a panel: LEDs that drop `led_mv` and `ohm`, as the one measured on the prototype.
#pragma once

#include <algorithm>

#include "upbox/light_output.h"

struct FakeLight : upbox::LightPort {
  enum class Wire { kPanel, kShorted, kGround, kOpen };
  Wire wire = Wire::kPanel;
  std::int32_t rail = 12000, led_mv = 2500, ohm = 6;
  double gain = 1.0, vdda = 3.301;  // of this board
  std::uint16_t code = 0;
  std::uint32_t full = 4095, ua = 47741;
  bool measured = true, answers = true;
  int busy = 0;  // polls until a switching ends
  int left = 0;
  bool on = false, to = false;
  int switches = 0, locks = 0;
  bool sank_without_supply = false;

  double ma() const { return on ? 1.0 * code / full * vdda * ua / 1000 * gain : 0; }
  std::int32_t pin_mv() const {
    if (!on || wire == Wire::kGround || wire == Wire::kOpen) return 0;
    if (wire == Wire::kShorted) return rail;
    return std::max<std::int32_t>(rail - led_mv - static_cast<std::int32_t>(ma() * ohm), 150);
  }
  double mw() const { return ma() * pin_mv() / 1000; }

  std::uint32_t ua_per_volt() const override { return ua; }
  std::uint32_t full_code() const override { return full; }
  void set(std::uint16_t c) override {
    code = c;
    if (c > 0 && !on) sank_without_supply = true;
  }
  bool sense_uv(std::int32_t& uv) override {
    uv = pin_mv() * 3000 / 23;
    return measured;
  }
  void switch_supply(bool wanted) override {
    ++switches;
    to = wanted;
    left = busy;
  }
  State state() override {
    if (left > 0) {
      --left;
      return State::kBusy;
    }
    if (!answers) return State::kFailed;
    on = to;
    return State::kDone;
  }
  void lock() override { ++locks; }
  void unlock() override { --locks; }
};
