// SPDX-License-Identifier: GPL-3.0-or-later
// A board that records what the session does with it.
#pragma once

#include <string>

#include "upbox/session.h"

struct FakeBoard : upbox::Board {
  std::string sent;
  int restarts = 0;
  Restart into = Restart::kFirmware;
  bool no_supply = false;  // without `power`: HSWAP_PGD is high all the same
  bool power = true, crystal = true, safe = false;
  void send(const char* t, std::size_t n) override { sent.append(t, n); }
  void restart(Restart r) override { ++restarts, into = r; }
  const char* model() const override { return "BASE1"; }
  const char* firmware() const override { return "0.1.0"; }
  const char* serial() const override { return "206B35645830"; }
  bool power_good() const override { return power; }
  bool switched_through() const override { return power || no_supply; }
  bool crystal_ok() const override { return crystal; }
  bool safe_mode() const override { return safe; }
  std::uint8_t reset_flags() const override { return 0x1C; }
  std::uint8_t last_marker() const override { return 3; }
};
