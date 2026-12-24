// SPDX-License-Identifier: GPL-3.0-or-later
// The Ambient Sensor on its cable. Every transfer takes 1 ms, or never ends while `hangs`.
#pragma once

#include "upbox/ambient.h"

struct FakeAmbient : upbox::AmbientPort {
  bool plugged = true, expander = true, hangs = false, garbled = false;
  int switched = 0, measured = 0;
  std::uint8_t answer[upbox::sht40::kResultSize] = {};

  FakeAmbient() { set(200, 500); }
  // 0.1 °C and 0.1 %
  void set(int temperature, int humidity) {
    set_raw(static_cast<std::uint16_t>((temperature + 450) * 65535L / 1750),
            static_cast<std::uint16_t>((humidity + 60) * 65535L / 1250));
  }
  void set_raw(std::uint16_t temperature, std::uint16_t humidity) {
    encode(temperature, answer);
    encode(humidity, answer + 3);
  }

  void switch_on() override { ++switched, begin(expander); }
  void measure() override { ++measured, begin(plugged); }
  void receive(std::uint8_t data[upbox::sht40::kResultSize]) override {
    begin(plugged);
    if (!plugged) return;
    for (int i = 0; i < upbox::sht40::kResultSize; ++i) data[i] = answer[i];
    if (garbled) data[4] ^= 0x10;
  }
  State state() override {
    if (hangs) return State::kBusy;
    if (busy_) {
      busy_ = false;
      return State::kBusy;
    }
    return ok_ ? State::kDone : State::kFailed;
  }

 private:
  void begin(bool ok) { busy_ = true, ok_ = ok; }
  static void encode(std::uint16_t raw, std::uint8_t* data) {
    data[0] = static_cast<std::uint8_t>(raw >> 8);
    data[1] = static_cast<std::uint8_t>(raw);
    data[2] = upbox::sht40::checksum(data[0], data[1]);
  }
  bool busy_ = false, ok_ = true;
};
