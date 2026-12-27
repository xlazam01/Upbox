// SPDX-License-Identifier: GPL-3.0-or-later
// An STS3215 on its bus, and the supply it hangs on. Its packets are written here a second time, from the manual.
#pragma once

#include <cstdint>
#include <deque>
#include <string>
#include <vector>

#include "upbox/flat_panel.h"

using Bytes = std::vector<std::uint8_t>;

struct FakePanelSupply : upbox::PanelSupplyPort {
  bool answers = true;  // the I/O expander
  int busy = 0, left = 0;
  bool on = false, to = false, switching = false;
  bool tripping = false, signal = false;  // the eFuse signals, whoever switched it on
  int switches = 0, reads = 0;

  void switch_on(bool wanted) override {
    ++switches;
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
    if (switching) on = to;
    signal = tripping;
    return State::kDone;
  }
  bool fault() const override { return signal; }
};

struct FakeServo : upbox::ServoPort {
  const bool* supply = nullptr;  // without one it is always there
  bool there = true;
  std::uint8_t id = 1, status = 0;
  Bytes memory = Bytes(128, 0);
  Bytes before;          // noise before the answer
  int spoil = -1;        // flips a bit of this byte of the answer
  std::size_t keep = 99;  // so many bytes of the answer come
  int lose = 0;          // so many answers are lost
  std::vector<Bytes> sent;
  std::deque<std::uint8_t> line;

  static std::uint8_t sum(const Bytes& b, std::size_t from, std::size_t to) {
    int s = 0;
    for (std::size_t i = from; i < to; ++i) s += b[i];
    return static_cast<std::uint8_t>(255 - s % 256);
  }
  void send(const std::uint8_t* packet, std::size_t size) override {
    const Bytes p(packet, packet + size);
    sent.push_back(p);
    line.clear();
    if (!there || (supply != nullptr && !*supply)) return;
    line.insert(line.end(), before.begin(), before.end());
    if (size < 6 || p[0] != 0xFF || p[1] != 0xFF || p[2] != id || p[3] != size - 4 || p[size - 1] != sum(p, 2, size - 1)) return;
    if (lose > 0) {
      --lose;
      return;
    }
    Bytes a = {0xFF, 0xFF, id, 2, status};
    if (p[4] == 2) {
      a[3] = static_cast<std::uint8_t>(2 + p[6]);
      a.insert(a.end(), memory.begin() + p[5], memory.begin() + p[5] + p[6]);
    } else if (p[4] == 3) {
      for (std::size_t i = 6; i + 1 < size; ++i) memory[p[5] + i - 6] = p[i];
    }
    a.push_back(sum(a, 2, a.size()));
    if (spoil >= 0) a[static_cast<std::size_t>(spoil)] ^= 0x10;
    for (std::size_t i = 0; i < a.size() && i < keep; ++i) line.push_back(a[i]);
  }
  int receive() override {
    if (line.empty()) return -1;
    const int b = line.front();
    line.pop_front();
    return b;
  }
};
