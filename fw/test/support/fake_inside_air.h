// SPDX-License-Identifier: GPL-3.0-or-later
// The SHT40 inside the box. Every transfer takes one poll, or never ends while `hangs`.
#pragma once

#include "upbox/inside_air.h"

struct FakeInsideAir : upbox::InsideAirPort {
  bool fitted = true, hangs = false, garbled = false;
  int measured = 0, received = 0;
  std::uint8_t answer[upbox::sht40::kResultSize] = {};

  FakeInsideAir() { set(250, 500); }
  // 0.1 °C and 0.1 %
  void set(int temperature, int humidity) {
    encode(static_cast<std::uint16_t>(((temperature + 450) * 65535L + 875) / 1750), answer);
    encode(static_cast<std::uint16_t>(((humidity + 60) * 65535L + 625) / 1250), answer + 3);
  }

  void measure() override { ++measured, busy_ = true; }
  void receive(std::uint8_t data[upbox::sht40::kResultSize]) override {
    ++received, busy_ = true;
    if (!fitted) return;
    for (int i = 0; i < upbox::sht40::kResultSize; ++i) data[i] = answer[i];
    if (garbled) data[4] ^= 0x10;
  }
  State state() override {
    if (hangs) return State::kBusy;
    if (busy_) {
      busy_ = false;
      return State::kBusy;
    }
    return fitted ? State::kDone : State::kFailed;
  }

 private:
  static void encode(std::uint16_t raw, std::uint8_t* data) {
    data[0] = static_cast<std::uint8_t>(raw >> 8);
    data[1] = static_cast<std::uint8_t>(raw);
    data[2] = upbox::sht40::checksum(data[0], data[1]);
  }
  bool busy_ = false;
};
